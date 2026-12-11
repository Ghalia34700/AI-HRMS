from django.urls import path

from core.views import *

urlpatterns = [
    path(
        "departments/",
        DepartmentCreateView.as_view(),
        name="department-create"
    ),
    path(
        "job-positions/",
        JobPositionCreateView.as_view(),
        name="job-position-create"
    ),
    path(
        "candidates/",
        CandidateCreateView.as_view(),
        name="candidate-create"
    ),
    path(
        "candidates/<int:candidate_id>/resumes/",
        ResumeUploadView.as_view(),
        name="resume-upload",
    ),
    path(
        "screening-results/<int:pk>/",
        ScreeningResultDetailView.as_view(),
        name="screening-result-detail",
    ),
    path(
        "interview-question-sets/<int:pk>/",
        InterviewQuestionSetDetailView.as_view(),
        name="interview-question-set-detail",
    ),
    path(
        "whatsapp/webhook/",
        TwilioWhatsAppWebhookView.as_view(),
        name="whatsapp-webhook",
    ),

# --- Interview (HRMS-201) ---
    path(
        "interviews/send/",
        SendInterviewView.as_view(),
        name="interview-send"
    ),

    path(
        "interviews/<int:pk>/",
        InterviewSessionDetailView.as_view(),
        name="interview-detail"
    ),

    path(
        "interviews/<int:pk>/answer/",
        RecordAnswerView.as_view(),
        name="interview-answer"
    ),

    path(
        "interviews/<int:pk>/evaluate/",
        EvaluateInterviewView.as_view(),
        name="interview-evaluate"
    ),
]
