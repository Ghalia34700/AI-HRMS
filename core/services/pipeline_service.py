
import logging

from core.models import (
    Candidate,
    JobPosition,
    ScreeningResult,
    InterviewQuestionSet,
)

logger = logging.getLogger(__name__)


class ResolutionError(ValueError):
    """Raised when a candidate or job cannot be resolved."""


class PipelineService:

    @staticmethod
    def resolve_candidate(reference: str) -> Candidate:
        """Resolve a candidate using their ID or full name."""

        ref = str(reference).strip()

        if not ref:
            raise ResolutionError("Candidate reference is empty.")

        if ref.isdigit():
            try:
                return Candidate.objects.get(pk=int(ref))
            except Candidate.DoesNotExist:
                raise ResolutionError(
                    f"Candidate with ID {ref} does not exist."
                )

        matches = list(
            Candidate.objects.filter(full_name__iexact=ref)
        )

        if not matches:
            raise ResolutionError(
                f"No candidate found with name '{ref}'."
            )

        if len(matches) > 1:
            names = ", ".join(
                f"{candidate.full_name} (id {candidate.id})"
                for candidate in matches[:5]
            )

            raise ResolutionError(
                f"Multiple candidates found with name '{ref}': "
                f"{names}. Please use an ID."
            )

        return matches[0]

    @staticmethod
    def resolve_job(reference: str) -> JobPosition:
        """Resolve a job using its ID or title."""

        ref = str(reference).strip()

        if not ref:
            raise ResolutionError("Job reference is empty.")

        if ref.isdigit():
            try:
                return JobPosition.objects.get(pk=int(ref))
            except JobPosition.DoesNotExist:
                raise ResolutionError(
                    f"Job with ID {ref} does not exist."
                )

        matches = list(
            JobPosition.objects.filter(title__iexact=ref)
        )

        if not matches:
            raise ResolutionError(
                f"No job found with title '{ref}'."
            )

        if len(matches) > 1:
            titles = ", ".join(
                f"{job.title} (id {job.id})"
                for job in matches[:5]
            )

            raise ResolutionError(
                f"Multiple jobs found with title '{ref}': "
                f"{titles}. Please use an ID."
            )

        return matches[0]

    @staticmethod
    def run(
        candidate: Candidate,
        job: JobPosition
    ) -> tuple:
        """Execute the HR pipeline and retrieve its results."""

        from core.flows.hr_pipeline.flow import HrPipelineFlow

        logger.info(
            "Starting HR pipeline for candidate %s and job %s",
            candidate.id,
            job.id,
        )

        HrPipelineFlow.kickoff(
            candidate_id=candidate.id,
            job_position_id=job.id,
            persist=True,
        )

        return PipelineService.latest(candidate, job)

    @staticmethod
    def latest(candidate: Candidate, job: JobPosition):
        """Retrieve the latest screening and interview questions."""

        screening = (
            ScreeningResult.objects
            .filter(
                candidate=candidate,
                job_position=job,
            )
            .order_by("-generated_at")
            .first()
        )

        questions = (
            InterviewQuestionSet.objects
            .filter(
                candidate=candidate,
                job_position=job,
            )
            .order_by("-generated_at")
            .first()
        )

        return screening, questions
