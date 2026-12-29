import logging
import threading

from django.db import close_old_connections
from django.http import HttpResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from core.models import InterviewSession
from core.services.interview_session_service import InterviewSessionService
from core.services.whatsapp import WhatsAppService, split_message

logger = logging.getLogger(__name__)


def build_twiml_reply(text: str) -> HttpResponse:
    from twilio.twiml.messaging_response import MessagingResponse

    response = MessagingResponse()
    for piece in split_message(text):
        response.message(piece)
    return HttpResponse(str(response), content_type="application/xml")


def run_pipeline_in_background(to_number: str, parsed) -> None:
    close_old_connections()
    try:
        reply_text = WhatsAppService.handle(parsed, to_number)  # runs the AI agents
        WhatsAppService.send(to_number, reply_text)      # sends the result back
    except Exception:  # noqa: BLE001
        logger.exception("Background WhatsApp job failed")
        WhatsAppService.send(
            to_number,
            "⚠️ Sorry, the screening job failed. Please try again.",
        )
    finally:
        close_old_connections()



def run_evaluation_in_background(session_id: int) -> None:
    """Score a finished interview and send HR the result."""
    close_old_connections()
    try:
        session = InterviewSession.objects.select_related(
            "candidate", "job_position"
        ).get(pk=session_id)

        try:
            evaluation = InterviewSessionService.evaluate(session)
            text = InterviewSessionService.format_evaluation_for_hr(evaluation)
        except Exception:  # noqa: BLE001
            logger.exception("Evaluation failed for session %s", session_id)
            text = f"⚠️ Evaluation failed for {session.candidate.full_name}."

        if session.hr_number:
            WhatsAppService.send(session.hr_number, text)
        else:
            logger.warning("Session %s has no HR number to notify.", session_id)
    except Exception:  # noqa: BLE001
        logger.exception("Background evaluation job failed")
    finally:
        close_old_connections()


@method_decorator(csrf_exempt, name="dispatch")
class TwilioWhatsAppWebhookView(View):

    def get(self, request, *args, **kwargs):
        return HttpResponse("WhatsApp webhook is live. Set this URL in Twilio.")

    def post(self, request, *args, **kwargs):
        message_text = request.POST.get("Body", "")
        from_number = request.POST.get("From", "")

        # A candidate with an active interview is answering, not giving a command.
        session = InterviewSessionService.find_active_session(from_number)
        if session is not None:
            result = InterviewSessionService.record_reply(session, message_text)
            if result["finished"] and WhatsAppService.can_send():
                threading.Thread(
                    target=run_evaluation_in_background,
                    args=(session.id,),
                    daemon=True,
                ).start()
            return build_twiml_reply(result["reply"])

        parsed = WhatsAppService.parse(message_text)

        can_reply_later = WhatsAppService.can_send() and from_number
        if WhatsAppService.is_slow(parsed) and can_reply_later:
            threading.Thread(
                target=run_pipeline_in_background,
                args=(from_number, parsed),
                daemon=True,
            ).start()
            return build_twiml_reply(
                "⏳ Screening started. I'll send the report and interview "
                "questions here in a moment."
            )

        reply_text = WhatsAppService.handle(parsed, from_number)
        return build_twiml_reply(reply_text)