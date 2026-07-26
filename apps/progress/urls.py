from rest_framework.routers import DefaultRouter

from .views import (
    AssignmentSubmissionViewSet,
    AssignmentViewSet,
    LessonProgressViewSet,
    QuestionViewSet,
    QuizAttemptViewSet,
    QuizViewSet,
)

router = DefaultRouter()
router.register("lesson-progress", LessonProgressViewSet, basename="lesson-progress")
router.register("quizzes", QuizViewSet, basename="quiz")
router.register("questions", QuestionViewSet, basename="question")
router.register("quiz-attempts", QuizAttemptViewSet, basename="quiz-attempt")
router.register("assignments", AssignmentViewSet, basename="assignment")
router.register(
    "assignment-submissions", AssignmentSubmissionViewSet, basename="assignment-submission"
)

urlpatterns = router.urls
