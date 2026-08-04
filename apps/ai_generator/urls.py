from django.urls import path

from .views import CommitProgramView, GenerateOutlineView, GenerateProgramDraftView

urlpatterns = [
    path("ai/generate-outline/", GenerateOutlineView.as_view(), name="ai-generate-outline"),
    path("ai/generate-program/", GenerateProgramDraftView.as_view(), name="ai-generate-program"),
    path("ai/commit-program/", CommitProgramView.as_view(), name="ai-commit-program"),
]
