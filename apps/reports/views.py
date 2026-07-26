import csv

from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole
from apps.programs.models import Enrolment

CanViewReports = HasRole.for_roles(Role.TENANT_ADMIN, Role.PROVIDER_ADMIN, Role.MANAGER)


class EnrolmentSummaryReport(APIView):
    """
    GET /api/reports/enrolment-summary/
    Optional filter: ?program=<id>

    Returns enrolment counts by status, broken down by batch.
    """

    permission_classes = [CanViewReports]

    def get(self, request):
        qs = Enrolment.objects.select_related("batch", "batch__program")

        program_id = request.query_params.get("program")
        if program_id:
            qs = qs.filter(batch__program_id=program_id)

        summary = {}
        for enrolment in qs:
            batch = enrolment.batch
            key = str(batch.id)
            if key not in summary:
                summary[key] = {
                    "batch_id": key,
                    "batch_name": batch.name,
                    "program_title": batch.program.title,
                    "enrolled": 0,
                    "in_progress": 0,
                    "completed": 0,
                    "dropped": 0,
                    "total": 0,
                }
            summary[key][enrolment.status] += 1
            summary[key]["total"] += 1

        return Response({"batches": list(summary.values())})


class EnrolmentExportCSV(APIView):
    """
    GET /api/reports/export/enrolments.csv
    Optional filter: ?program=<id>&batch=<id>

    Streams a CSV of every enrolment matching the filters.
    """

    permission_classes = [CanViewReports]

    def get(self, request):
        qs = Enrolment.objects.select_related("batch", "batch__program", "student")

        program_id = request.query_params.get("program")
        if program_id:
            qs = qs.filter(batch__program_id=program_id)
        batch_id = request.query_params.get("batch")
        if batch_id:
            qs = qs.filter(batch_id=batch_id)

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="enrolments.csv"'

        writer = csv.writer(response)
        writer.writerow(
            ["student_email", "student_name", "program", "batch", "status",
             "enrolled_at", "completed_at"]
        )
        for e in qs:
            writer.writerow(
                [
                    e.student.email,
                    e.student.full_name,
                    e.batch.program.title,
                    e.batch.name,
                    e.status,
                    e.enrolled_at.isoformat() if e.enrolled_at else "",
                    e.completed_at.isoformat() if e.completed_at else "",
                ]
            )
        return response
