from django.urls import path

from .views import CommitProgramView, GenerateProgramDraftView

urlpatterns = [
    path("ai/generate-program/", GenerateProgramDraftView.as_view(), name="ai-generate-program"),
    path("ai/commit-program/", CommitProgramView.as_view(), name="ai-commit-program"),
]
