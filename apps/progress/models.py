"""
Progress tracking, quizzes (auto-graded), and assignments (manually graded).

All models here are TENANT-scoped, alongside apps.accounts and apps.programs.
"""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.programs.models import Enrolment, Lesson


# ---------------------------------------------------------------------------
# Lesson progress
# ---------------------------------------------------------------------------

class ProgressStatus(models.TextChoices):
    NOT_STARTED = "not_started", "Not Started"
    IN_PROGRESS = "in_progress", "In Progress"
    COMPLETED = "completed", "Completed"


class LessonProgress(models.Model):
    """A student's progress through one Lesson, within one Enrolment."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    enrolment = models.ForeignKey(
        Enrolment, on_delete=models.CASCADE, related_name="lesson_progress"
    )
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="+")

    status = models.CharField(
        max_length=20, choices=ProgressStatus.choices, default=ProgressStatus.NOT_STARTED
    )
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        app_label = "progress"
        unique_together = ("enrolment", "lesson")

    def __str__(self):
        return f"{self.enrolment.student} — {self.lesson.title} ({self.status})"

    def mark_completed(self):
        self.status = ProgressStatus.COMPLETED
        self.completed_at = timezone.now()
        self.save(update_fields=["status", "completed_at"])
        self._maybe_complete_enrolment()

    def _maybe_complete_enrolment(self):
        """
        If every lesson in the enrolment's program has been completed,
        mark the Enrolment itself as completed.
        """
        program = self.enrolment.batch.program
        total_lessons = Lesson.objects.filter(module__program=program).count()
        if total_lessons == 0:
            return

        completed_count = LessonProgress.objects.filter(
            enrolment=self.enrolment,
            lesson__module__program=program,
            status=ProgressStatus.COMPLETED,
        ).count()

        if completed_count >= total_lessons:
            from apps.programs.models import EnrolmentStatus

            enrolment = self.enrolment
            enrolment.status = EnrolmentStatus.COMPLETED
            enrolment.completed_at = timezone.now()
            enrolment.save(update_fields=["status", "completed_at"])


# ---------------------------------------------------------------------------
# Quizzes (auto-graded)
# ---------------------------------------------------------------------------

class Quiz(models.Model):
    """An auto-graded quiz attached to a single Lesson."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lesson = models.OneToOneField(Lesson, on_delete=models.CASCADE, related_name="quiz")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    pass_percentage = models.PositiveIntegerField(default=70)
    time_limit_minutes = models.PositiveIntegerField(default=0, help_text="0 = no limit")
    max_attempts = models.PositiveIntegerField(default=0, help_text="0 = unlimited")
    # Lets staff hide a quiz from students (e.g. still being drafted, or
    # temporarily disabled) without deleting all its questions/history.
    is_active = models.BooleanField(default=True)

    class Meta:
        app_label = "progress"

    def __str__(self):
        return self.title


class QuestionType(models.TextChoices):
    SINGLE_CHOICE = "single_choice", "Single Choice"
    MULTIPLE_CHOICE = "multiple_choice", "Multiple Choice"
    TRUE_FALSE = "true_false", "True / False"
    TEXT_ANSWER = "text_answer", "Text Answer"


class Question(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="questions")
    text = models.TextField()
    question_type = models.CharField(max_length=20, choices=QuestionType.choices)
    order = models.PositiveIntegerField(default=0)
    points = models.PositiveIntegerField(default=1)
    # Only used for TEXT_ANSWER questions. Grading is a simple
    # case-insensitive exact match — genuinely free-form short-answer
    # grading (partial credit, synonyms, etc.) is out of scope for now.
    # Left blank, a text-answer question is never auto-graded (scores 0) —
    # a documented simplification, not a bug.
    expected_answer = models.CharField(max_length=500, blank=True)

    class Meta:
        app_label = "progress"
        ordering = ["order"]

    def __str__(self):
        return self.text[:60]


class Choice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="choices")
    text = models.CharField(max_length=500)
    is_correct = models.BooleanField(default=False)

    class Meta:
        app_label = "progress"

    def __str__(self):
        return self.text


class QuizAttempt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="attempts")
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quiz_attempts"
    )
    attempt_number = models.PositiveIntegerField(default=1)

    started_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    score = models.FloatField(null=True, blank=True)
    passed = models.BooleanField(null=True)

    class Meta:
        app_label = "progress"
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.student} — {self.quiz.title} (attempt {self.attempt_number})"

    def grade(self):
        """
        Auto-grade: for choice-based questions, sum points where the
        student's selected choices exactly match the correct set. For
        text-answer questions, award points on a case-insensitive exact
        match against the question's expected_answer (if one was set).
        """
        total_points = 0
        earned_points = 0

        for question in self.quiz.questions.all():
            total_points += question.points
            answer = self.answers.filter(question=question).first()
            if not answer:
                continue

            if question.question_type == QuestionType.TEXT_ANSWER:
                expected = question.expected_answer.strip().lower()
                given = (answer.text_answer or "").strip().lower()
                if expected and given == expected:
                    earned_points += question.points
                continue

            correct_choice_ids = set(
                question.choices.filter(is_correct=True).values_list("id", flat=True)
            )
            selected_choice_ids = set(answer.selected_choices.values_list("id", flat=True))

            if correct_choice_ids and correct_choice_ids == selected_choice_ids:
                earned_points += question.points

        self.score = round((earned_points / total_points) * 100, 2) if total_points else 0
        self.passed = self.score >= self.quiz.pass_percentage
        self.submitted_at = timezone.now()
        self.save(update_fields=["score", "passed", "submitted_at"])
        return self.score


class QuizAnswer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    attempt = models.ForeignKey(QuizAttempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="+")
    selected_choices = models.ManyToManyField(Choice, blank=True, related_name="+")
    # Only used for TEXT_ANSWER questions.
    text_answer = models.TextField(blank=True)

    class Meta:
        app_label = "progress"
        unique_together = ("attempt", "question")


# ---------------------------------------------------------------------------
# Assignments (manually graded)
# ---------------------------------------------------------------------------

class Assignment(models.Model):
    """A manually-graded assignment attached to a single Lesson."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lesson = models.OneToOneField(Lesson, on_delete=models.CASCADE, related_name="assignment")
    title = models.CharField(max_length=255)
    instructions = models.TextField(blank=True)
    max_score = models.PositiveIntegerField(default=100)
    due_at = models.DateTimeField(null=True, blank=True)
    # Same purpose as Quiz.is_active — hide without deleting submission history.
    is_active = models.BooleanField(default=True)

    class Meta:
        app_label = "progress"

    def __str__(self):
        return self.title


class SubmissionStatus(models.TextChoices):
    SUBMITTED = "submitted", "Submitted"
    GRADED = "graded", "Graded"
    RETURNED = "returned", "Returned for Revision"


class AssignmentSubmission(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assignment = models.ForeignKey(
        Assignment, on_delete=models.CASCADE, related_name="submissions"
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="assignment_submissions"
    )

    submission_text = models.TextField(blank=True)
    # Populated via the same /api/uploads/ endpoint lessons use — the
    # frontend just wasn't exposing an upload control for this field yet.
    submission_file_url = models.CharField(max_length=1000, blank=True)

    status = models.CharField(
        max_length=20, choices=SubmissionStatus.choices, default=SubmissionStatus.SUBMITTED
    )
    submitted_at = models.DateTimeField(auto_now_add=True)

    grade = models.PositiveIntegerField(null=True, blank=True)
    feedback = models.TextField(blank=True)
    graded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    graded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        app_label = "progress"
        unique_together = ("assignment", "student")
        ordering = ["-submitted_at"]

    def __str__(self):
        return f"{self.student} — {self.assignment.title} ({self.status})"
