from .department import DepartmentCreateView
from .candidate import CandidateCreateView
from .interview_question_set import InterviewQuestionSetDetailView
from .job_position import JobPositionCreateView
from .resume import ResumeUploadView
from .screening_result import ScreeningResultDetailView
from .whatsapp import TwilioWhatsAppWebhookView
from .interview_views import (
    EvaluateInterviewView,
    InterviewSessionDetailView,
    RecordAnswerView,
    SendInterviewView,
)