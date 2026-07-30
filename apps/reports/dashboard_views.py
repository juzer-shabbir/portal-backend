"""
Dashboard aggregation endpoints — separate module from the existing
reports/views.py (enrolment summary + CSV export) so this can be added
without needing to know or risk overwriting that file's content.
"""

import datetime

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole
from apps.audit.models import AuditLog
from apps.notifications.models import Notification
from apps.programs.models import Enrolment, EnrolmentStatus, Program
from apps.progress.models import AssignmentSubmission, LessonProgress, QuizAttempt

CanViewAdminDashboard = HasRole.for_roles(
    Role.TENANT_ADMIN, Role.PROVIDER_ADMIN, Role.INSTRUCTOR, Role.MANAGER
)


def _daily_counts(queryset, date_field, days):
    """Groups a queryset by day for the last N days. Returns a dict of
    {date_string: count} — callers merge this with other metrics and fill
    gaps so every day in the range appears, even with a zero count."""
    since = timezone.now() - datetime.timedelta(days=days)
    rows = (
        queryset.filter(**{f"{date_field}__gte": since})
        .annotate(day=TruncDate(date_field))
        .values("day")
        .annotate(count=Count("id"))
        .order_by("day")
    )
    return {row["day"].isoformat(): row["count"] for row in rows if row["day"]}


def _date_range(days):
    today = timezone.now().date()
    return [(today - datetime.timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]


class StudentDashboardView(APIView):
    """
    GET /api/reports/student-dashboard/

    Returns the current student's own lesson-completion trend (last 30
    days) and a recent activity feed merging their notifications AND
    their own lesson notes (each note shows when it was last saved),
    sorted newest first.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        days = 30
        completed_by_day = _daily_counts(
            LessonProgress.objects.filter(
                enrolment__student=request.user, status="completed"
            ),
            "completed_at",
            days,
        )
        trend = [
            {"date": d, "lessons_completed": completed_by_day.get(d, 0)}
            for d in _date_range(days)
        ]

        notif_activity = list(
            Notification.objects.filter(recipient=request.user)
            .order_by("-created_at")
            .values("id", "title", "body", "created_at")[:20]
        )

        from apps.lesson_viewer.models import LessonNote

        note_activity = [
            {
                "id": str(note.id),
                "title": f"Note saved: {note.lesson.title}",
                "body": note.content[:120],
                "created_at": note.updated_at,
            }
            for note in LessonNote.objects.filter(student=request.user)
            .select_related("lesson")
            .order_by("-updated_at")[:20]
            if note.content.strip()
        ]

        activity = sorted(
            notif_activity + note_activity, key=lambda a: a["created_at"], reverse=True
        )[:20]

        return Response({"trend": trend, "activity": activity})


class AdminDashboardView(APIView):
    """
    GET /api/reports/admin-dashboard/

    Returns a program overview (enrolment/completion counts), a 14-day
    login trend, a 14-day learning-activity trend (lessons/quizzes/
    assignments), and the most recent logins.
    """

    permission_classes = [CanViewAdminDashboard]

    def get(self, request):
        days = 14

        # --- Program overview ---
        programs = []
        for program in Program.objects.all():
            enrolments = Enrolment.objects.filter(
                batch__program=program
            ).exclude(status__in=[EnrolmentStatus.REJECTED, EnrolmentStatus.DROPPED])
            enrolled = enrolments.count()
            completed = enrolments.filter(status=EnrolmentStatus.COMPLETED).count()
            programs.append(
                {
                    "title": program.title,
                    "enrolled": enrolled,
                    "completed": completed,
                    "completion_rate": round((completed / enrolled) * 100, 1) if enrolled else 0,
                }
            )

        # --- Logins per day ---
        logins_by_day = _daily_counts(
            AuditLog.objects.filter(action="user.login"), "created_at", days
        )
        logins_per_day = [
            {"date": d, "count": logins_by_day.get(d, 0)} for d in _date_range(days)
        ]

        # --- Learning activity per day (lessons / quizzes / assignments) ---
        lessons_by_day = _daily_counts(
            LessonProgress.objects.filter(status="completed"), "completed_at", days
        )
        quizzes_by_day = _daily_counts(
            QuizAttempt.objects.exclude(submitted_at__isnull=True), "submitted_at", days
        )
        assignments_by_day = _daily_counts(
            AssignmentSubmission.objects.all(), "submitted_at", days
        )
        activity_per_day = [
            {
                "date": d,
                "lessons": lessons_by_day.get(d, 0),
                "quizzes": quizzes_by_day.get(d, 0),
                "assignments": assignments_by_day.get(d, 0),
            }
            for d in _date_range(days)
        ]

        # --- Latest logins ---
        latest_logins = [
            {
                "user_email": entry.actor.email if entry.actor else None,
                "user_name": f"{entry.actor.first_name} {entry.actor.last_name}".strip()
                if entry.actor
                else "Unknown",
                "created_at": entry.created_at,
            }
            for entry in AuditLog.objects.filter(action="user.login")
            .select_related("actor")
            .order_by("-created_at")[:10]
        ]

        return Response(
            {
                "programs": programs,
                "logins_per_day": logins_per_day,
                "activity_per_day": activity_per_day,
                "latest_logins": latest_logins,
            }
        )
