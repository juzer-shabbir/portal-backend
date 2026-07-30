from django.urls import path

from .dashboard_views import AdminDashboardView, StudentDashboardView
from .views import EnrolmentExportAsync, EnrolmentExportCSV, EnrolmentSummaryReport

urlpatterns = [
    path(
        "reports/enrolment-summary/",
        EnrolmentSummaryReport.as_view(),
        name="enrolment-summary-report",
    ),
    path(
        "reports/export/enrolments.csv",
        EnrolmentExportCSV.as_view(),
        name="enrolment-export-csv",
    ),
    path(
        "reports/export/enrolments/async/",
        EnrolmentExportAsync.as_view(),
        name="enrolment-export-async",
    ),
    path(
        "reports/student-dashboard/",
        StudentDashboardView.as_view(),
        name="student-dashboard",
    ),
    path(
        "reports/admin-dashboard/",
        AdminDashboardView.as_view(),
        name="admin-dashboard",
    ),
]
