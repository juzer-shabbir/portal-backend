from django.urls import path

from .views import EnrolmentExportCSV, EnrolmentSummaryReport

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
]
