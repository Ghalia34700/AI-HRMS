import json
import logging
import math

from crewai.flow import Flow, start
from django.db import transaction

from core.crews import AnswerEvaluationCrew
from core.models import AnswerEvaluation, InterviewSession
from core.utils import parse_json_output

from .schema import InterviewEvaluationState

logger = logging.getLogger(__name__)

SCREENING_WEIGHT = 0.4
INTERVIEW_WEIGHT = 0.6
VALID_RECOMMENDATIONS = {"hire", "hold", "reject"}


class InterviewEvaluationFlow(Flow[InterviewEvaluationState]):

    # No database code in here: async steps only touch self.state.
    @start()
    async def evaluate_answers(self):
        result = await (
            AnswerEvaluationCrew().crew().kickoff_async(
                inputs={
                    "job_title": self.state.job_title,
                    "job_description": self.state.job_description,
                    "required_skills": self.state.required_skills,
                    "screening_report": self.state.screening_report,
                    "qa_pairs": self.state.qa_pairs,
                }
            )
        )

        try:
            self.state.evaluation_output = parse_json_output(result.raw)
        except json.JSONDecodeError:
            logger.error("Answer evaluator returned invalid JSON: %s", result.raw)
            self.state.evaluation_output = {
                "error": "Invalid JSON returned by answer evaluation agent"
            }

        return self.state.evaluation_output

    def kickoff(self, session_id):
        session = InterviewSession.objects.select_related(
            "job_position", "screening_result"
        ).get(pk=session_id)

        answers = list(session.answers.all())
        if not answers:
            raise ValueError("This interview has no answers to evaluate.")

        job = session.job_position
        screening = session.screening_result

        self.state.session_id = session.id
        self.state.job_title = job.title
        self.state.job_description = job.description
        self.state.required_skills = ", ".join(job.required_skills or [])
        self.state.screening_report = json.dumps(
            screening.raw_report if screening else {}
        )
        self.state.qa_pairs = "\n\n".join(
            f"Q{a.order} ({a.category}): {a.question_text}\n"
            f"A{a.order}: {a.answer_text}"
            for a in answers
        )

        super().kickoff()

        return self._persist(session)

    def _persist(self, session):
        output = self.state.evaluation_output

        # Without a real score, save nothing. The session stays "completed",
        # so the evaluation can simply be run again.
        try:
            interview_score = float(output["interview_score"])
        except (KeyError, TypeError, ValueError):
            interview_score = math.nan
        if not math.isfinite(interview_score):
            raise RuntimeError("The evaluator did not return a usable score.")
        interview_score = max(0.0, min(100.0, interview_score))

        screening = session.screening_result
        if screening is None:
            final_score = interview_score
        else:
            final_score = (
                SCREENING_WEIGHT * screening.score
                + INTERVIEW_WEIGHT * interview_score
            )

        recommendation = str(output.get("recommendation") or "").strip().lower()
        if recommendation not in VALID_RECOMMENDATIONS:
            recommendation = "hold"

        with transaction.atomic():
            evaluation = AnswerEvaluation.objects.create(
                session=session,
                per_answer=output.get("answers") or [],
                interview_score=interview_score,
                final_score=round(final_score, 1),
                strengths=output.get("strengths") or [],
                concerns=output.get("concerns") or [],
                final_recommendation=recommendation,
                summary=str(output.get("summary") or ""),
                raw_report=output,
            )
            session.status = InterviewSession.Status.EVALUATED
            session.save(update_fields=["status"])

        return evaluation
