from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole
from apps.audit.models import log_action
from apps.notifications.models import NotificationType, notify

from .models import (
    Assignment,
    AssignmentSubmission,
    LessonProgress,
    Question,
    Quiz,
    QuizAnswer,
    QuizAttempt,
)
from .serializers import (
    AssignmentSerializer,
    AssignmentSubmissionSerializer,
    GradeSubmissionSerializer,
    LessonProgressSerializer,
    QuestionSerializer,
    QuizAnswerInputSerializer,
    QuizAttemptSerializer,
    QuizSerializer,
)

CanManageContent = HasRole.for_roles(Role.TENANT_ADMIN, Role.PROVIDER_ADMIN, Role.INSTRUCTOR)
CanGrade = HasRole.for_roles(Role.TENANT_ADMIN, Role.PROVIDER_ADMIN, Role.INSTRUCTOR, Role.MANAGER)


class LessonProgressViewSet(viewsets.ModelViewSet):
    serializer_class = LessonProgressSerializer

    def get_permissions(self):
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        qs = LessonProgress.objects.select_related("enrolment", "lesson")
        if user.role == Role.STUDENT:
            qs = qs.filter(enrolment__student=user)
        enrolment_id = self.request.query_params.get("enrolment")
        if enrolment_id:
            qs = qs.filter(enrolment_id=enrolment_id)
        return qs

    def perform_create(self, serializer):
        instance = serializer.save(started_at=timezone.now())
        return instance

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        """POST /api/lesson-progress/{id}/complete/ — mark this lesson done."""
        progress = self.get_object()
        progress.mark_completed()
        return Response(LessonProgressSerializer(progress).data)


class QuizViewSet(viewsets.ModelViewSet):
    queryset = Quiz.objects.all().prefetch_related("questions__choices")
    serializer_class = QuizSerializer

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [CanManageContent()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        lesson_id = self.request.query_params.get("lesson")
        if lesson_id:
            qs = qs.filter(lesson_id=lesson_id)
        # Students never see a quiz that's been switched off.
        if self.request.user.role == Role.STUDENT:
            qs = qs.filter(is_active=True)
        return qs

    def get_serializer_context(self):
        context = super().get_serializer_context()
        # Only reveal correct answers to staff, never to a student fetching
        # the quiz to take it.
        context["reveal_answers"] = self.request.user.role != Role.STUDENT
        return context


class QuestionViewSet(viewsets.ModelViewSet):
    queryset = Question.objects.all().prefetch_related("choices")
    serializer_class = QuestionSerializer
    permission_classes = [CanManageContent]

    def get_queryset(self):
        qs = super().get_queryset()
        quiz_id = self.request.query_params.get("quiz")
        if quiz_id:
            qs = qs.filter(quiz_id=quiz_id)
        return qs

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["reveal_answers"] = True  # only staff can reach this viewset at all
        return context


class QuizAttemptViewSet(viewsets.ModelViewSet):
    serializer_class = QuizAttemptSerializer

    def get_permissions(self):
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        qs = QuizAttempt.objects.select_related("quiz", "student")
        if user.role == Role.STUDENT:
            qs = qs.filter(student=user)
        else:
            # Staff may look up a specific student's history (e.g. a
            # progress-review page) — students can only ever see their own.
            student_id = self.request.query_params.get("student")
            if student_id:
                qs = qs.filter(student_id=student_id)
        quiz_id = self.request.query_params.get("quiz")
        if quiz_id:
            qs = qs.filter(quiz_id=quiz_id)
        return qs

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        """
        POST /api/quiz-attempts/{id}/submit/
        Body: {"answers": [{"question": "<id>", "selected_choices": ["<id>", ...], "text_answer": "..."}, ...]}
        """
        attempt = self.get_object()
        if attempt.student != request.user:
            return Response({"detail": "Not your attempt."}, status=status.HTTP_403_FORBIDDEN)
        if attempt.submitted_at is not None:
            return Response(
                {"detail": "This attempt has already been submitted."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        answers_data = request.data.get("answers", [])
        input_serializer = QuizAnswerInputSerializer(data=answers_data, many=True)
        input_serializer.is_valid(raise_exception=True)

        for item in input_serializer.validated_data:
            answer, _ = QuizAnswer.objects.get_or_create(
                attempt=attempt, question=item["question"]
            )
            answer.selected_choices.set(item.get("selected_choices", []))
            answer.text_answer = item.get("text_answer", "")
            answer.save(update_fields=["text_answer"])

        score = attempt.grade()
        log_action(
            request.user, "quiz_attempt.submitted", attempt,
            quiz=str(attempt.quiz_id), score=score, passed=attempt.passed,
        )
        notify(
            attempt.student,
            NotificationType.QUIZ_RESULT,
            title=f"Quiz result: {attempt.quiz.title}",
            body=f"Score: {score}% — {'Passed' if attempt.passed else 'Not passed'}",
        )
        return Response(
            {
                "score": score,
                "passed": attempt.passed,
                "pass_percentage": attempt.quiz.pass_percentage,
            }
        )


class AssignmentViewSet(viewsets.ModelViewSet):
    queryset = Assignment.objects.all()
    serializer_class = AssignmentSerializer

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [CanManageContent()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        lesson_id = self.request.query_params.get("lesson")
        if lesson_id:
            qs = qs.filter(lesson_id=lesson_id)
        if self.request.user.role == Role.STUDENT:
            qs = qs.filter(is_active=True)
        return qs


class AssignmentSubmissionViewSet(viewsets.ModelViewSet):
    serializer_class = AssignmentSubmissionSerializer

    def get_permissions(self):
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        qs = AssignmentSubmission.objects.select_related("assignment", "student")
        if user.role == Role.STUDENT:
            qs = qs.filter(student=user)
        else:
            student_id = self.request.query_params.get("student")
            if student_id:
                qs = qs.filter(student_id=student_id)
        assignment_id = self.request.query_params.get("assignment")
        if assignment_id:
            qs = qs.filter(assignment_id=assignment_id)
        return qs

    @action(detail=True, methods=["post"], permission_classes=[CanGrade])
    def grade(self, request, pk=None):
        """POST /api/assignment-submissions/{id}/grade/ — staff-only grading."""
        submission = self.get_object()
        serializer = GradeSubmissionSerializer(
            data=request.data, context={"request": request, "submission": submission}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        log_action(
            request.user, "assignment_submission.graded", submission,
            grade=submission.grade, status=submission.status,
        )
        notify(
            submission.student,
            NotificationType.ASSIGNMENT_GRADED,
            title=f"Assignment graded: {submission.assignment.title}",
            body=f"Grade: {submission.grade}/{submission.assignment.max_score}",
        )
        return Response(AssignmentSubmissionSerializer(submission).data)
