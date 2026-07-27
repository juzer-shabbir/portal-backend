"""
Seeds realistic, varied demo data across multiple tenants for local
development and demos.

Usage:
    uv run manage.py seed_demo_data
    uv run manage.py seed_demo_data --reset   # wipe demo tenants and redo

This deliberately targets NEW tenants (slugs ending in "-demo") rather than
touching whatever you've manually created (e.g. "acme") — safe to run
alongside real test data.

Idempotent: if a demo tenant already has data, seeding for it is skipped
unless --reset is passed.
"""

import random
from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django_tenants.utils import schema_context
from faker import Faker

from apps.tenants.models import Domain, Tenant, TenantStatus

fake = Faker()

DEMO_TENANTS = [
    {"name": "Globex Industries", "slug": "globex-demo", "domain": "globex-demo.localhost"},
    {"name": "Initech Solutions", "slug": "initech-demo", "domain": "initech-demo.localhost"},
]

PROGRAM_LIBRARY = [
    ("New Employee Orientation", "Onboarding", True, True),
    ("Workplace Safety Fundamentals", "Compliance", True, False),
    ("Effective Communication Skills", "Professional Development", False, True),
    ("Data Privacy & Security Basics", "Compliance", True, False),
    ("Leadership Essentials", "Leadership", True, True),
]


class Command(BaseCommand):
    help = "Seed realistic demo data across multiple tenants."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset", action="store_true", help="Delete and recreate demo tenants first."
        )

    def handle(self, *args, **options):
        if options["reset"]:
            self._reset_demo_tenants()

        for spec in DEMO_TENANTS:
            tenant = self._get_or_create_tenant(spec)
            with schema_context(tenant.schema_name):
                self._seed_tenant_data(tenant)

        self.stdout.write(self.style.SUCCESS("\nDemo data seeding complete."))

    # -- Tenant provisioning ------------------------------------------------

    def _reset_demo_tenants(self):
        for spec in DEMO_TENANTS:
            try:
                tenant = Tenant.objects.get(slug=spec["slug"])
            except Tenant.DoesNotExist:
                continue
            tenant.auto_drop_schema = True
            tenant.delete()
            self.stdout.write(f"Dropped existing tenant '{spec['slug']}'")

    def _get_or_create_tenant(self, spec):
        try:
            return Tenant.objects.get(slug=spec["slug"])
        except Tenant.DoesNotExist:
            pass

        with transaction.atomic():
            tenant = Tenant(
                name=spec["name"],
                slug=spec["slug"],
                schema_name=spec["slug"],
                status=TenantStatus.PROVISIONING,
            )
            tenant.save()
            Domain.objects.create(
                domain=spec["domain"], tenant=tenant, is_primary=True, is_verified=True
            )
            tenant.status = TenantStatus.ACTIVE
            tenant.provisioning_status = "complete"
            tenant.save()

        self.stdout.write(self.style.SUCCESS(f"Provisioned tenant '{spec['slug']}'"))
        return tenant

    # -- Per-tenant data seeding ---------------------------------------------

    def _seed_tenant_data(self, tenant):
        from apps.accounts.models import Role, User

        if User.objects.filter(role=Role.TENANT_ADMIN).exists():
            self.stdout.write(f"  '{tenant.slug}' already has data — skipping (use --reset to redo).")
            return

        self.stdout.write(f"  Seeding data for '{tenant.slug}'…")

        tenant_admin = self._create_user(tenant.slug, Role.TENANT_ADMIN, "admin")
        instructors = [self._create_user(tenant.slug, Role.INSTRUCTOR) for _ in range(2)]
        managers = [self._create_user(tenant.slug, Role.MANAGER) for _ in range(2)]
        students = [self._create_user(tenant.slug, Role.STUDENT) for _ in range(15)]

        programs = self._create_programs(tenant_admin)
        batches = self._create_batches(programs, instructors)
        self._create_enrolments(students, batches)

        self.stdout.write(
            f"    Created {1 + len(instructors) + len(managers) + len(students)} users, "
            f"{len(programs)} programs, {len(batches)} batches."
        )

    def _create_user(self, tenant_slug, role, prefix=None):
        from apps.accounts.models import User

        first_name = fake.first_name()
        last_name = fake.last_name()
        local_part = prefix or f"{first_name}.{last_name}".lower()
        email = f"{local_part}@{tenant_slug}.demo".replace(" ", "")

        user = User(
            email=email,
            first_name=first_name,
            last_name=last_name,
            role=role,
            is_staff=(role != "student"),
        )
        user.set_password("demopass123")
        user.save()
        return user

    def _create_programs(self, created_by):
        from apps.programs.models import (
            Lesson,
            LessonContentType,
            Module,
            Program,
            ProgramStatus,
        )

        programs = []
        chosen = random.sample(PROGRAM_LIBRARY, k=3)
        for title, category, has_quiz, has_assignment in chosen:
            program = Program.objects.create(
                title=title,
                slug=title.lower().replace(" ", "-").replace("&", "and"),
                description=fake.paragraph(nb_sentences=3),
                category=category,
                status=ProgramStatus.PUBLISHED,
                created_by=created_by,
            )
            module1 = Module.objects.create(program=program, title="Getting Started", order=1)
            module2 = Module.objects.create(program=program, title="Deep Dive", order=2)

            lesson1 = Lesson.objects.create(
                module=module1,
                title="Introduction",
                content_type=LessonContentType.TEXT,
                content_text=fake.paragraph(nb_sentences=5),
                order=1,
                duration_minutes=10,
            )
            Lesson.objects.create(
                module=module1,
                title="Key Concepts",
                content_type=LessonContentType.TEXT,
                content_text=fake.paragraph(nb_sentences=5),
                order=2,
                duration_minutes=15,
            )
            lesson3 = Lesson.objects.create(
                module=module2,
                title="Applying What You've Learned",
                content_type=LessonContentType.TEXT,
                content_text=fake.paragraph(nb_sentences=4),
                order=1,
                duration_minutes=20,
            )

            if has_quiz:
                self._create_quiz(lesson1, title)
            if has_assignment:
                self._create_assignment(lesson3, title)

            programs.append(program)
        return programs

    def _create_quiz(self, lesson, program_title):
        from apps.progress.models import Choice, Question, QuestionType, Quiz

        quiz = Quiz.objects.create(
            lesson=lesson,
            title=f"{program_title} — Knowledge Check",
            description="Quick check of the material covered so far.",
            pass_percentage=70,
            max_attempts=3,
        )
        for i in range(3):
            question = Question.objects.create(
                quiz=quiz,
                text=fake.sentence(nb_words=8) + "?",
                question_type=QuestionType.SINGLE_CHOICE,
                order=i + 1,
                points=1,
            )
            correct_idx = random.randint(0, 2)
            for j in range(3):
                Choice.objects.create(
                    question=question,
                    text=fake.sentence(nb_words=4),
                    is_correct=(j == correct_idx),
                )
        return quiz

    def _create_assignment(self, lesson, program_title):
        from apps.progress.models import Assignment

        return Assignment.objects.create(
            lesson=lesson,
            title=f"{program_title} — Reflection",
            instructions=fake.paragraph(nb_sentences=2),
            max_score=100,
            due_at=timezone.now() + timedelta(days=14),
        )

    def _create_batches(self, programs, instructors):
        from apps.programs.models import Batch, BatchStatus

        batches = []
        for program in programs:
            past_start = date.today() - timedelta(days=90)
            batches.append(
                Batch.objects.create(
                    program=program,
                    name="Cohort 1 (Completed)",
                    instructor=random.choice(instructors),
                    start_date=past_start,
                    end_date=past_start + timedelta(days=30),
                    capacity=20,
                    status=BatchStatus.COMPLETED,
                )
            )
            batches.append(
                Batch.objects.create(
                    program=program,
                    name="Cohort 2 (Active)",
                    instructor=random.choice(instructors),
                    start_date=date.today() - timedelta(days=10),
                    end_date=date.today() + timedelta(days=20),
                    capacity=25,
                    status=BatchStatus.ACTIVE,
                )
            )
        return batches

    def _create_enrolments(self, students, batches):
        from apps.programs.models import Enrolment, EnrolmentStatus, Lesson
        from apps.progress.models import (
            AssignmentSubmission,
            LessonProgress,
            ProgressStatus,
            QuizAttempt,
        )

        status_weights = [
            (EnrolmentStatus.ENROLLED, 0.15),
            (EnrolmentStatus.IN_PROGRESS, 0.35),
            (EnrolmentStatus.COMPLETED, 0.4),
            (EnrolmentStatus.DROPPED, 0.1),
        ]
        statuses = [s for s, _ in status_weights]
        weights = [w for _, w in status_weights]

        for student in students:
            for batch in random.sample(batches, k=random.randint(1, 3)):
                if Enrolment.objects.filter(batch=batch, student=student).exists():
                    continue

                status = random.choices(statuses, weights=weights, k=1)[0]
                enrolment = Enrolment.objects.create(batch=batch, student=student, status=status)
                if status == EnrolmentStatus.COMPLETED:
                    enrolment.completed_at = timezone.now() - timedelta(days=random.randint(1, 60))
                    enrolment.save(update_fields=["completed_at"])

                if status in (EnrolmentStatus.IN_PROGRESS, EnrolmentStatus.COMPLETED):
                    lessons = list(Lesson.objects.filter(module__program=batch.program))
                    complete_fraction = 1.0 if status == EnrolmentStatus.COMPLETED else 0.5
                    for lesson in lessons:
                        if random.random() > complete_fraction:
                            continue
                        progress = LessonProgress.objects.create(
                            enrolment=enrolment,
                            lesson=lesson,
                            status=ProgressStatus.COMPLETED,
                            started_at=timezone.now() - timedelta(days=random.randint(5, 60)),
                            completed_at=timezone.now() - timedelta(days=random.randint(1, 4)),
                        )

                        quiz = getattr(lesson, "quiz", None)
                        if quiz and random.random() < 0.7:
                            attempt = QuizAttempt.objects.create(quiz=quiz, student=student)
                            # Randomly answer correctly ~65% of the time per question
                            for question in quiz.questions.all():
                                correct = question.choices.filter(is_correct=True).first()
                                wrong = question.choices.filter(is_correct=False).first()
                                choice = correct if random.random() < 0.65 else wrong
                                answer = attempt.answers.create(question=question)
                                if choice:
                                    answer.selected_choices.set([choice])
                            attempt.grade()

                        assignment = getattr(lesson, "assignment", None)
                        if assignment and random.random() < 0.6:
                            submitted = AssignmentSubmission.objects.create(
                                assignment=assignment,
                                student=student,
                                submission_text=fake.paragraph(nb_sentences=3),
                            )
                            if random.random() < 0.7:
                                submitted.grade = random.randint(60, 100)
                                submitted.feedback = fake.sentence(nb_words=10)
                                submitted.status = "graded"
                                submitted.graded_at = timezone.now()
                                submitted.save()
