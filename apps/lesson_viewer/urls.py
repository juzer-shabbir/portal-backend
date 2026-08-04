from django.urls import path

from .assistant_views import LessonAIHistoryView, LessonAssistantView
from .search_views import GlobalSearchView
from .views import LessonNoteView, ProgramNavigatorView

urlpatterns = [
    path("lessons/<uuid:lesson_id>/note/", LessonNoteView.as_view(), name="lesson-note"),
    path(
        "lessons/<uuid:lesson_id>/assistant/",
        LessonAssistantView.as_view(),
        name="lesson-assistant",
    ),
    path(
        "lessons/<uuid:lesson_id>/ai-history/",
        LessonAIHistoryView.as_view(),
        name="lesson-ai-history",
    ),
    path(
        "programs/<uuid:program_id>/navigator/",
        ProgramNavigatorView.as_view(),
        name="program-navigator",
    ),
    path("search/", GlobalSearchView.as_view(), name="global-search"),
]
