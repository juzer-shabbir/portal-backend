import uuid

from django.db import models


class LessonNote(models.Model):
    """
    A student's private notes for one lesson — never visible to
    instructors or other students. One note per (student, lesson); the
    student edits it in place rather than keeping a history of versions.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="lesson_notes"
    )
    lesson = models.ForeignKey(
        "programs.Lesson", on_delete=models.CASCADE, related_name="student_notes"
    )
    content = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "lesson_viewer"
        unique_together = ["student", "lesson"]

    def __str__(self):
        return f"Note by {self.student_id} on lesson {self.lesson_id}"


class LessonAIInteraction(models.Model):
    """
    A saved record of one AI Assistant query on a lesson — unlike
    LessonNote, this is a HISTORY (multiple rows per student/lesson
    allowed), so a student can revisit "explain this" from last week
    without re-asking. Private to the student who made it, same as
    notes. `result` holds the plain-text answer for the four
    text-answer actions; `flashcards` holds the structured deck for the
    "flashcards" action — exactly one of the two is populated per row.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="lesson_ai_interactions"
    )
    lesson = models.ForeignKey(
        "programs.Lesson", on_delete=models.CASCADE, related_name="ai_interactions"
    )
    action = models.CharField(max_length=20)
    selected_text = models.TextField(blank=True)
    target_language = models.CharField(max_length=50, blank=True)
    result = models.TextField(blank=True)
    flashcards = models.JSONField(blank=True, null=True)
    diagram = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "lesson_viewer"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.action} on lesson {self.lesson_id} by {self.student_id}"
