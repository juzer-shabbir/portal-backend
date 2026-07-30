from django.apps import AppConfig


class LessonViewerConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.lesson_viewer"
    label = "lesson_viewer"
    verbose_name = "Lesson Viewer (Notes + Navigator)"
