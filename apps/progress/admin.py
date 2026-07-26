from django.contrib import admin

from .models import (
    Assignment,
    AssignmentSubmission,
    Choice,
    LessonProgress,
    Question,
    Quiz,
    QuizAnswer,
    QuizAttempt,
)


@admin.register(LessonProgress)
class LessonProgressAdmin(admin.ModelAdmin):
    list_display = ["enrolment", "lesson", "status", "completed_at"]
    list_filter = ["status"]


class ChoiceInline(admin.TabularInline):
    model = Choice
    extra = 0


class QuestionInline(admin.TabularInline):
    model = Question
    extra = 0


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ["title", "lesson", "pass_percentage", "max_attempts"]
    inlines = [QuestionInline]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ["text", "quiz", "question_type", "points"]
    inlines = [ChoiceInline]


@admin.register(QuizAttempt)
class QuizAttemptAdmin(admin.ModelAdmin):
    list_display = ["student", "quiz", "attempt_number", "score", "passed", "submitted_at"]
    list_filter = ["passed"]


admin.site.register(QuizAnswer)


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ["title", "lesson", "max_score", "due_at"]


@admin.register(AssignmentSubmission)
class AssignmentSubmissionAdmin(admin.ModelAdmin):
    list_display = ["student", "assignment", "status", "grade", "submitted_at"]
    list_filter = ["status"]
