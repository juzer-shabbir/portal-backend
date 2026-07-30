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
