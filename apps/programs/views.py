from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole
from apps.audit.models import log_action
from apps.notifications.models import NotificationType, notify

from .models import Batch, Enrolment, EnrolmentStatus, Lesson, Module, Program, ProgramStatus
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
        # Students only ever see published programs — draft/archived are
        # for staff eyes only until explicitly published.
        if self.request.user.role == Role.STUDENT:
            qs = qs.filter(status=ProgramStatus.PUBLISHED)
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
        # A batch under a draft/archived program shouldn't be browsable or
        # joinable by students, even if the batch itself is "active".
        if self.request.user.role == Role.STUDENT:
            qs = qs.filter(program__status=ProgramStatus.PUBLISHED)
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
        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs

    def perform_create(self, serializer):
        user = self.request.user
        # Students REQUEST enrolment (pending admin approval); staff roles
        # enrolling someone directly bypasses the request step entirely,
        # since they ARE the approver.
        if user.role == Role.STUDENT:
            enrolment = serializer.save(student=user, status=EnrolmentStatus.PENDING)
        else:
            enrolment = serializer.save()

        log_action(
            user, "enrolment.created", enrolment,
            batch=str(enrolment.batch_id), student=str(enrolment.student_id),
            status=enrolment.status,
        )

        if enrolment.status == EnrolmentStatus.PENDING:
            notify(
                enrolment.student,
                NotificationType.ENROLMENT,
                title=f"Enrolment request sent: {enrolment.batch.program.title}",
                body=f"Waiting for approval to join {enrolment.batch.name}.",
            )
            if enrolment.batch.instructor:
                notify(
                    enrolment.batch.instructor,
                    NotificationType.ENROLMENT,
                    title=f"New enrolment request: {enrolment.batch.name}",
                    body=f"{enrolment.student.full_name} wants to join {enrolment.batch.program.title}.",
                )
            # The instructor may not be the one who approves — every Tenant
            # Admin needs to know a request is waiting on them too.
            from apps.accounts.models import User as AccountUser

            for admin in AccountUser.objects.filter(role=Role.TENANT_ADMIN):
                if admin.id == getattr(enrolment.batch.instructor, "id", None):
                    continue  # already notified above
                notify(
                    admin,
                    NotificationType.ENROLMENT,
                    title=f"New enrolment request: {enrolment.batch.name}",
                    body=f"{enrolment.student.full_name} wants to join {enrolment.batch.program.title}.",
                )
        else:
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

    @action(detail=True, methods=["post"], permission_classes=[HasRole.for_roles(
        Role.TENANT_ADMIN, Role.PROVIDER_ADMIN, Role.INSTRUCTOR
    )])
    def approve(self, request, pk=None):
        """POST /api/enrolments/{id}/approve/ — approve a pending request."""
        enrolment = self.get_object()
        if enrolment.status != EnrolmentStatus.PENDING:
            return Response(
                {"detail": "Only pending requests can be approved."}, status=400
            )
        enrolment.status = EnrolmentStatus.ENROLLED
        enrolment.save(update_fields=["status"])

        log_action(request.user, "enrolment.approved", enrolment, batch=str(enrolment.batch_id))
        notify(
            enrolment.student,
            NotificationType.ENROLMENT,
            title=f"Enrolment approved: {enrolment.batch.program.title}",
            body=f"You're now enrolled in {enrolment.batch.name}.",
        )
        return Response(EnrolmentSerializer(enrolment).data)

    @action(detail=True, methods=["post"], permission_classes=[HasRole.for_roles(
        Role.TENANT_ADMIN, Role.PROVIDER_ADMIN, Role.INSTRUCTOR
    )])
    def reject(self, request, pk=None):
        """POST /api/enrolments/{id}/reject/ — decline a pending request."""
        enrolment = self.get_object()
        if enrolment.status != EnrolmentStatus.PENDING:
            return Response(
                {"detail": "Only pending requests can be rejected."}, status=400
            )
        enrolment.status = EnrolmentStatus.REJECTED
        enrolment.save(update_fields=["status"])

        log_action(request.user, "enrolment.rejected", enrolment, batch=str(enrolment.batch_id))
        notify(
            enrolment.student,
            NotificationType.ENROLMENT,
            title=f"Enrolment request declined: {enrolment.batch.program.title}",
            body="Contact your administrator for details.",
        )
        return Response(EnrolmentSerializer(enrolment).data)
