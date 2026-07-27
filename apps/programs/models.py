"""
Core training-content domain: Programs (with a Module -> Lesson content
hierarchy and self-referential prerequisites), Batches (a scheduled run of
a Program), and Enrolments (a Student's participation in a Batch).

All models here are TENANT-scoped (see settings.TENANT_APPS) — every tenant
has its own completely isolated set of programs, batches, and enrolments.
"""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class ProgramStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PUBLISHED = "published", "Published"
    ARCHIVED = "archived", "Archived"


class Program(models.Model):
    """
    A training program/course, e.g. 'New Manager Onboarding'.
    Owns a hierarchy of Modules -> Lessons, and may require other Programs
    to be completed first (prerequisites).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=100, blank=True)
    status = models.CharField(
        max_length=20, choices=ProgramStatus.choices, default=ProgramStatus.DRAFT
    )

    prerequisites = models.ManyToManyField(
        "self",
        symmetrical=False,
        blank=True,
        related_name="required_for",
        help_text="Programs a student must complete before enrolling in this one.",
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "programs"
        ordering = ["title"]

    def __str__(self):
        return self.title

    def clean(self):
        # Prevent a program from requiring itself, directly or via a cycle,
        # as a prerequisite. Direct self-reference is checked here; deeper
        # cycle detection happens in the serializer at write time.
        if self.pk and self.prerequisites.filter(pk=self.pk).exists():
            raise ValidationError("A program cannot be a prerequisite of itself.")


class Module(models.Model):
    """A named grouping of Lessons within a Program, in display order."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name="modules")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        app_label = "programs"
        ordering = ["program", "order"]
        unique_together = ("program", "order")

    def __str__(self):
        return f"{self.program.title} — {self.title}"


class LessonContentType(models.TextChoices):
    VIDEO = "video", "Video"
    DOCUMENT = "document", "Document"
    TEXT = "text", "Text"
    LINK = "link", "External Link"


class Lesson(models.Model):
    """A single unit of content within a Module."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    module = models.ForeignKey(Module, on_delete=models.CASCADE, related_name="lessons")
    title = models.CharField(max_length=255)
    content_type = models.CharField(max_length=20, choices=LessonContentType.choices)

    # For VIDEO/DOCUMENT: an S3/MinIO object key (resolved to a URL by the
    # storage backend). For LINK: an external URL. For TEXT: unused.
    content_url = models.CharField(max_length=1000, blank=True)
    content_text = models.TextField(blank=True)

    order = models.PositiveIntegerField(default=0)
    duration_minutes = models.PositiveIntegerField(default=0)

    class Meta:
        app_label = "programs"
        ordering = ["module", "order"]
        unique_together = ("module", "order")

    def __str__(self):
        return f"{self.module.title} — {self.title}"


class BatchStatus(models.TextChoices):
    SCHEDULED = "scheduled", "Scheduled"
    ACTIVE = "active", "Active"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


class Batch(models.Model):
    """A scheduled run of a Program that students enrol into."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name="batches")
    name = models.CharField(max_length=255)

    instructor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="instructed_batches",
    )

    start_date = models.DateField()
    end_date = models.DateField()
    capacity = models.PositiveIntegerField(default=0, help_text="0 = unlimited")
    status = models.CharField(
        max_length=20, choices=BatchStatus.choices, default=BatchStatus.SCHEDULED
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "programs"
        ordering = ["-start_date"]

    def __str__(self):
        return f"{self.program.title} — {self.name}"

    @property
    def seats_taken(self):
        return self.enrolments.exclude(
            status__in=[EnrolmentStatus.DROPPED, EnrolmentStatus.REJECTED]
        ).count()

    @property
    def is_full(self):
        return self.capacity > 0 and self.seats_taken >= self.capacity


class EnrolmentStatus(models.TextChoices):
    PENDING = "pending", "Pending Approval"
    ENROLLED = "enrolled", "Enrolled"
    IN_PROGRESS = "in_progress", "In Progress"
    COMPLETED = "completed", "Completed"
    DROPPED = "dropped", "Dropped"
    REJECTED = "rejected", "Rejected"


class Enrolment(models.Model):
    """A single student's participation in a single Batch."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="enrolments")
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="enrolments"
    )

    status = models.CharField(
        max_length=20, choices=EnrolmentStatus.choices, default=EnrolmentStatus.ENROLLED
    )
    enrolled_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        app_label = "programs"
        unique_together = ("batch", "student")
        ordering = ["-enrolled_at"]

    def __str__(self):
        return f"{self.student} in {self.batch}"

    def unmet_prerequisites(self):
        """
        Returns the queryset of Programs this student has NOT yet completed
        that are required before enrolling in this batch's program.
        """
        required = self.batch.program.prerequisites.all()
        if not required.exists():
            return Program.objects.none()

        completed_program_ids = Enrolment.objects.filter(
            student=self.student, status=EnrolmentStatus.COMPLETED
        ).values_list("batch__program_id", flat=True)

        return required.exclude(id__in=completed_program_ids)
