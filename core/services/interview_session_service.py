"""Business rules for the WhatsApp interview (HRMS-201).

This service never talks to Twilio: it returns text and the caller sends it.
"""

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from core.models import (
    InterviewAnswer,
    InterviewQuestionSet,
    InterviewSession,
    ScreeningResult,
)

ACTIVE_STATUSES = [
    InterviewSession.Status.INVITED,
    InterviewSession.Status.IN_PROGRESS,
]


class InterviewSessionService:

    @staticmethod
    def normalize_phone(raw: str) -> str:
        """'whatsapp:+962 79-123 4567' -> '+962791234567'. Empty stays empty."""
        number = (raw or "").strip()
        if number.lower().startswith("whatsapp:"):
            number = number[len("whatsapp:"):]
        number = number.replace(" ", "").replace("-", "")
        if number and not number.startswith("+"):
            number = "+" + number
        return number

    @staticmethod
    def send_invite(candidate, job_position, hr_number: str = ""):
        """Create a session and return (session, invite_text).

        Raises ValueError if the candidate cannot be interviewed.
        """
        screening = (
            ScreeningResult.objects
            .filter(candidate=candidate, job_position=job_position)
            .order_by("-generated_at", "-id")
            .first()
        )
        if screening is None:
            raise ValueError("Run screening first.")
        if screening.recommendation == ScreeningResult.Recommendation.REJECT:
            raise ValueError(
                f"{candidate.full_name} was rejected at screening, "
                "so no interview is sent."
            )

        question_set = (
            InterviewQuestionSet.objects
            .filter(candidate=candidate, job_position=job_position)
            .order_by("-generated_at", "-id")
            .first()
        )
        if question_set is None:
            raise ValueError("No interview questions yet. Run the pipeline first.")

        candidate_number = InterviewSessionService.normalize_phone(candidate.phone)
        if not candidate_number:
            raise ValueError("Candidate has no phone number.")

        # One active interview per candidate, whatever the job: an incoming
        # message only carries a phone number, so two could not be told apart.
        if InterviewSession.objects.filter(
            candidate=candidate, status__in=ACTIVE_STATUSES
        ).exists():
            raise ValueError(f"{candidate.full_name} already has an interview in progress.")

        questions = InterviewSessionService._flatten_questions(question_set)
        if not questions:
            raise ValueError("The question set is empty. Run the pipeline again.")

        # Optional testing limit; leave the setting out to ask every question.
        limit = getattr(settings, "INTERVIEW_MAX_QUESTIONS", None)
        if limit:
            questions = questions[:limit]

        session = InterviewSession.objects.create(
            candidate=candidate,
            job_position=job_position,
            question_set=question_set,
            screening_result=screening,
            questions=questions,
            status=InterviewSession.Status.INVITED,
            candidate_number=candidate_number,
            hr_number=hr_number,
        )

        name_parts = candidate.full_name.split()
        first_name = name_parts[0] if name_parts else "there"
        count = session.total_questions
        invite_text = (
            f"Hi {first_name}, you've been invited to a short written interview "
            f"for {job_position.title} ({count} question{'s' if count != 1 else ''}). "
            "Reply START when you're ready."
        )
        return session, invite_text

    @staticmethod
    def find_active_session(from_number: str):
        """Return the invited/in_progress session for this phone, or None."""
        number = InterviewSessionService.normalize_phone(from_number)
        if not number:
            return None
        return (
            InterviewSession.objects
            .filter(candidate_number=number, status__in=ACTIVE_STATUSES)
            .order_by("-created_at", "-id")
            .first()
        )

    @staticmethod
    def record_reply(session, text: str) -> dict:
        """Handle one candidate message. Return {"reply": str, "finished": bool}."""
        text = (text or "").strip()

        with transaction.atomic():
            # Reload and lock the row, so two messages arriving together
            # cannot both answer the same question.
            session.refresh_from_db(
                from_queryset=InterviewSession.objects.select_for_update()
            )

            if session.status == InterviewSession.Status.INVITED:
                if text.upper() != "START":
                    return {"reply": "Reply START when you're ready.", "finished": False}
                session.status = InterviewSession.Status.IN_PROGRESS
                session.started_at = timezone.now()
                session.save(update_fields=["status", "started_at"])
                return {
                    "reply": InterviewSessionService.format_question(session),
                    "finished": False,
                }

            if session.status != InterviewSession.Status.IN_PROGRESS:
                # finished stays False so the evaluation is not started twice.
                return {"reply": "This interview is already closed.", "finished": False}

            if not text:
                return {
                    "reply": InterviewSessionService.format_question(session),
                    "finished": False,
                }

            question = session.questions[session.current_index]
            InterviewAnswer.objects.create(
                session=session,
                order=session.current_index + 1,
                category=question["category"],
                question_text=question["text"],
                answer_text=text,
            )
            session.current_index += 1

            finished = session.current_index >= session.total_questions
            if finished:
                session.status = InterviewSession.Status.COMPLETED
                session.completed_at = timezone.now()
                reply = "Thank you, that's everything. HR will be in touch."
            else:
                reply = InterviewSessionService.format_question(session)

            session.save(update_fields=["current_index", "status", "completed_at"])

        return {"reply": reply, "finished": finished}

    @staticmethod
    def evaluate(session):
        """Run the evaluation flow and return the AnswerEvaluation."""
        if session.status != InterviewSession.Status.COMPLETED:
            raise ValueError("Only a completed interview can be evaluated.")
        # TODO (branch 05): import InterviewEvaluationFlow here, run
        # kickoff(session_id=session.id), refresh, return session.evaluation.
        raise NotImplementedError("Evaluation is added in branch 05.")

    @staticmethod
    def format_question(session) -> str:
        """'Question 3 of 12 (technical):\\n<text>'"""
        question = session.questions[session.current_index]
        category = question["category"].replace("_", "-")
        return (
            f"Question {session.current_index + 1} of {session.total_questions} "
            f"({category}):\n{question['text']}"
        )

    @staticmethod
    def format_evaluation_for_hr(evaluation) -> str:
        """The WhatsApp message HR receives at the end."""
        session = evaluation.session
        screening = session.screening_result
        screening_score = f"{screening.score}/100" if screening else "—"

        def bullets(items):
            return "\n".join(f"  - {item}" for item in items) if items else "  —"

        return (
            f"*Interview result* — {session.candidate.full_name} / "
            f"{session.job_position.title}\n"
            f"Screening score: {screening_score}\n"
            f"Interview score: {evaluation.interview_score:g}/100\n"
            f"Final score: {evaluation.final_score:g}/100\n"
            f"Recommendation: {evaluation.get_final_recommendation_display()}\n"
            f"Strengths:\n{bullets(evaluation.strengths)}\n"
            f"Concerns:\n{bullets(evaluation.concerns)}\n"
            f"Summary: {evaluation.summary or '—'}"
        )

    @staticmethod
    def _flatten_questions(question_set) -> list:
        """Technical first, then behavioral, then follow-up."""
        groups = [
            ("technical", question_set.technical_questions),
            ("behavioral", question_set.behavioral_questions),
            ("follow_up", question_set.follow_up_questions),
        ]
        return [
            {"category": category, "text": text}
            for category, items in groups
            for text in (items or [])
        ]
