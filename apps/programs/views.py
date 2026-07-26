from rest_framework import permissions, viewsets

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole
from apps.audit.models import log_action
from apps.notifications.models import NotificationType, notify

from .models import Batch, Enrolment, Lesson, Module, Program
from .serializers import (
    BatchSerializer,
    EnrolmentSerializer,
    LessonSerializer,
    ModuleSerializer,
    ProgramSerializer,
)

CanManageContent = HasRole.for_roles(Role.TENANT_ADMIN, Role.PROVIDER_ADMIN, Role.INSTRUCTOR)
CanManagePrograms = HasRole.for_roles(Role.TENANT_ADMIN, Role.PROVIDER_ADMIN)


class ProgramViewSet(viewsets.ModelViewSet):
    """
    Any authenticated tenant member can list/view programs.
    Only Tenant Admin / Provider Admin can create, update, or delete one.
    """

    queryset = Program.objects.all().prefetch_related("modules__lessons")
    serializer_class = ProgramSerializer

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [CanManagePrograms()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        program_status = self.request.query_params.get("status")
        if program_status:
            qs = qs.filter(status=program_status)
        return qs

    def perform_create(self, serializer):
        instance = serializer.save()
        log_action(self.request.user, "program.created", instance, title=instance.title)

    def perform_update(self, serializer):
        instance = serializer.save()
        log_action(self.request.user, "program.updated", instance, title=instance.title)

    def perform_destroy(self, instance):
        log_action(self.request.user, "program.deleted", instance, title=instance.title)
        instance.delete()


class ModuleViewSet(viewsets.ModelViewSet):
    queryset = Module.objects.all()
    serializer_class = ModuleSerializer

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [CanManageContent()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        program_id = self.request.query_params.get("program")
        if program_id:
            qs = qs.filter(program_id=program_id)
        return qs


class LessonViewSet(viewsets.ModelViewSet):
    queryset = Lesson.objects.all()
    serializer_class = LessonSerializer

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [CanManageContent()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        module_id = self.request.query_params.get("module")
        if module_id:
            qs = qs.filter(module_id=module_id)
        return qs


class BatchViewSet(viewsets.ModelViewSet):
    queryset = Batch.objects.select_related("program", "instructor").all()
    serializer_class = BatchSerializer

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [CanManageContent()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        program_id = self.request.query_params.get("program")
        if program_id:
            qs = qs.filter(program_id=program_id)
        return qs


class EnrolmentViewSet(viewsets.ModelViewSet):
    """
    - Students can create their own enrolment and view only their own.
    - Instructor/Manager/Tenant Admin/Provider Admin can view and manage all.
    """

    serializer_class = EnrolmentSerializer

    def get_permissions(self):
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        qs = Enrolment.objects.select_related("batch__program", "student")

        if user.role == Role.STUDENT:
            qs = qs.filter(student=user)

        batch_id = self.request.query_params.get("batch")
        if batch_id:
            qs = qs.filter(batch_id=batch_id)
        return qs

    def perform_create(self, serializer):
        user = self.request.user
        # Students may only enrol themselves; staff roles may enrol anyone.
        if user.role == Role.STUDENT:
            enrolment = serializer.save(student=user)
        else:
            enrolment = serializer.save()

        log_action(
            user, "enrolment.created", enrolment,
            batch=str(enrolment.batch_id), student=str(enrolment.student_id),
        )
        notify(
            enrolment.student,
            NotificationType.ENROLMENT,
            title=f"You're enrolled in {enrolment.batch.program.title}",
            body=f"Batch: {enrolment.batch.name}",
        )
        if enrolment.batch.instructor:
            notify(
                enrolment.batch.instructor,
                NotificationType.ENROLMENT,
                title=f"New enrolment in {enrolment.batch.name}",
                body=f"{enrolment.student.full_name} joined {enrolment.batch.program.title}",
            )
