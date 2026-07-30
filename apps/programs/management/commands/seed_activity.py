"""
Backfills realistic-looking login and learning activity for an existing
tenant, spread over the past N days — makes the admin/student dashboard
charts (Logins per day, Learning Activity, Lessons completed) show real
activity instead of a flat line, without inventing new users, programs,
or enrolments.

Usage:
    uv run manage.py seed_activity --tenant=acme --days=30

Notes on backdating: several of the timestamp fields here are
auto_now_add, which means passing a custom value to .create() gets
silently overridden with "now" at save time. The reliable way around
that — used throughout this command — is to create the row first, then
immediately run a queryset .update() on just that row's primary key,
which issues a raw UPDATE and bypasses the field's auto_now_add
behavior entirely.
"""

import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone
from django_tenants.utils import schema_context


class Command(BaseCommand):
    help = "Backfills realistic login/learning activity for an existing tenant."

    def add_arguments(self, parser):
        parser.add_argument("--tenant", required=True, help="Tenant schema name, e.g. acme")
        parser.add_argument("--days", type=int, default=30, help="How many days back to seed")

    def handle(self, *args, **options):
        schema_name = options["tenant"]
        days = options["days"]

        with schema_context(schema_name):
            self._seed(days, schema_name)

    def _seed(self, days, schema_name):
        from apps.accounts.models import User
        from apps.audit.models import AuditLog
        from apps.programs.models import Enrolment, EnrolmentStatus, Lesson
        from apps.progress.models import (
            Assignment,
            AssignmentSubmission,
            LessonProgress,
            Quiz,
            QuizAttempt,
        )

        students = list(User.objects.filter(role="student", is_active=True))
        if not students:
            self.stdout.write(self.style.WARNING("No active students found — nothing to seed."))
            return

        active_enrolments = list(
            Enrolment.objects.filter(
                student__in=students,
                status__in=[EnrolmentStatus.ENROLLED, EnrolmentStatus.IN_PROGRESS],
            ).select_related("batch__program", "student")
        )
        if not active_enrolments:
            self.stdout.write(
                self.style.WARNING("No active enrolments found — nothing to seed.")
            )
            return

        logins_created = 0
        lessons_created = 0
        quizzes_created = 0
        assignments_created = 0

        today = timezone.now().date()

        for offset in range(days, -1, -1):
            day = today - timedelta(days=offset)
            # Skip roughly a quarter of days entirely so the chart has
            # natural quiet spots rather than a suspiciously perfect
            # every-single-day pattern.
            if random.random() < 0.22:
                continue

            day_start = timezone.make_aware(
                timezone.datetime.combine(day, timezone.datetime.min.time())
            )

            # --- Logins: a busy-looking volume (40-60/day). Real students
            # can and do log in more than once a day, so sampling WITH
            # replacement here is a reasonable way to reach this volume
            # without inventing new accounts. ---
            daily_login_count = random.randint(40, 60)
            for _ in range(daily_login_count):
                student = random.choice(students)
                ts = day_start + timedelta(hours=random.randint(7, 22), minutes=random.randint(0, 59))
                entry = AuditLog.objects.create(actor=student, action="user.login")
                AuditLog.objects.filter(pk=entry.pk).update(created_at=ts)
                logins_created += 1

            # --- Quiz attempts: also a busy volume. Unlike lesson
            # completions, retaking a quiz has no uniqueness constraint,
            # so this can scale freely without a "ran out of lessons"
            # ceiling. ---
            all_quizzes = list(
                Quiz.objects.filter(
                    lesson__module__program_id__in={e.batch.program_id for e in active_enrolments},
                    is_active=True,
                )
            )
            if all_quizzes:
                daily_quiz_count = random.randint(20, 35)
                for _ in range(daily_quiz_count):
                    enrolment = random.choice(active_enrolments)
                    quiz = random.choice(all_quizzes)
                    ts = day_start + timedelta(
                        hours=random.randint(7, 22), minutes=random.randint(0, 59)
                    )
                    score = random.choice([55, 62, 68, 72, 80, 85, 88, 92, 95, 100])
                    attempt = QuizAttempt.objects.create(
                        quiz=quiz,
                        student=enrolment.student,
                        attempt_number=QuizAttempt.objects.filter(
                            quiz=quiz, student=enrolment.student
                        ).count()
                        + 1,
                        score=score,
                        passed=score >= quiz.pass_percentage,
                    )
                    QuizAttempt.objects.filter(pk=attempt.pk).update(
                        started_at=ts - timedelta(minutes=random.randint(5, 20)),
                        submitted_at=ts,
                    )
                    quizzes_created += 1

            # --- Lesson completions ---
            daily_enrolments = random.sample(
                active_enrolments, k=min(len(active_enrolments), random.randint(1, 3))
            )
            for enrolment in daily_enrolments:
                lessons = list(
                    Lesson.objects.filter(module__program=enrolment.batch.program).order_by(
                        "module__order", "order"
                    )
                )
                already_done = set(
                    LessonProgress.objects.filter(
                        enrolment=enrolment, status="completed"
                    ).values_list("lesson_id", flat=True)
                )
                remaining = [l for l in lessons if l.id not in already_done]
                if not remaining:
                    continue
                lesson = remaining[0]  # complete lessons roughly in order
                ts = day_start + timedelta(hours=random.randint(7, 22), minutes=random.randint(0, 59))
                progress, _ = LessonProgress.objects.get_or_create(
                    enrolment=enrolment, lesson=lesson, defaults={"status": "completed"}
                )
                LessonProgress.objects.filter(pk=progress.pk).update(
                    status="completed", completed_at=ts
                )
                lessons_created += 1

                # Assignment submission still tied to finishing a specific
                # lesson (quizzes are handled separately above at higher
                # volume, since assignments have a real one-per-student
                # ceiling that a "keep retrying" approach doesn't apply to).
                assignment = Assignment.objects.filter(lesson=lesson, is_active=True).first()
                if assignment and random.random() < 0.35:
                    already_submitted = AssignmentSubmission.objects.filter(
                        assignment=assignment, student=enrolment.student
                    ).exists()
                    if not already_submitted:
                        submission = AssignmentSubmission.objects.create(
                            assignment=assignment,
                            student=enrolment.student,
                            submission_text="Submitted as part of seeded demo activity.",
                            status="submitted",
                        )
                        AssignmentSubmission.objects.filter(pk=submission.pk).update(
                            submitted_at=ts
                        )
                        assignments_created += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {logins_created} logins, {lessons_created} lesson completions, "
                f"{quizzes_created} quiz attempts, {assignments_created} assignment "
                f"submissions across the last {days} days for schema '{schema_name}'."
            )
        )
