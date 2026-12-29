import logging

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from core.models import Candidate, InterviewSession, JobPosition
from core.serializers.interview_session import (
    AnswerEvaluationSerializer,
    InterviewSessionSerializer,
    RecordAnswerSerializer,
    SendInterviewSerializer,
)
from core.services.interview_session_service import InterviewSessionService
from core.services.whatsapp import WhatsAppService

logger = logging.getLogger(__name__)


def _error(exc):
    """ValueError is a broken rule (400); anything else is our fault (500)."""
    if isinstance(exc, ValueError):
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    logger.exception("Interview request failed")
    return Response(
        {"error": "Something went wrong."},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


class SendInterviewView(APIView):
    def post(self, request):
        serializer = SendInterviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        candidate = get_object_or_404(Candidate, pk=data["candidate_id"])
        job = get_object_or_404(JobPosition, pk=data["job_position_id"])

        try:
            session, invite = InterviewSessionService.send_invite(candidate, job)
        except Exception as exc:  # noqa: BLE001
            return _error(exc)

        body = {
            "session": InterviewSessionSerializer(session).data,
            "invite_text": invite,
        }

        # The session exists even if delivery fails, so this is only a warning.
        if WhatsAppService.can_send():
            try:
                WhatsAppService.send("whatsapp:" + session.candidate_number, invite)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Invite not delivered: %s", exc)
                body["warning"] = f"Invite not delivered: {exc}"

        return Response(body, status=status.HTTP_201_CREATED)


class InterviewSessionDetailView(APIView):
    def get(self, request, pk):
        session = get_object_or_404(InterviewSession, pk=pk)
        return Response(InterviewSessionSerializer(session).data)


class RecordAnswerView(APIView):
    def post(self, request, pk):
        session = get_object_or_404(InterviewSession, pk=pk)
        serializer = RecordAnswerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            result = InterviewSessionService.record_reply(
                session, serializer.validated_data["text"]
            )
        except Exception as exc:  # noqa: BLE001
            return _error(exc)

        return Response({**result, "status": session.status})


class EvaluateInterviewView(APIView):
    def post(self, request, pk):
        session = get_object_or_404(InterviewSession, pk=pk)

        try:
            evaluation = InterviewSessionService.evaluate(session)
        except Exception as exc:  # noqa: BLE001
            return _error(exc)

        return Response(
            AnswerEvaluationSerializer(evaluation).data,
            status=status.HTTP_201_CREATED,
        )
