from django.urls import path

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
]
