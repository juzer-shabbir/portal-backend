"""
Generic file upload endpoint, backed by the S3Boto3Storage configured in
settings (MinIO in dev, real S3 in production — same code either way).

Used for: assignment submission attachments, lesson video/document content.
Returns a storage key the caller stores on their own model
(Lesson.content_url, AssignmentSubmission.submission_file_url, etc.) —
this app has no models of its own.

Enforces the current tenant's configured file type/size limits
(apps.tenant_settings.models.TenantSettings) before accepting an upload.
"""

import os
import uuid

from django.core.files.storage import default_storage
from rest_framework import permissions
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

# Keeps uploads organized in the bucket and prevents arbitrary path traversal.
ALLOWED_PREFIXES = {"lessons", "assignment-submissions", "tenant-logo"}


class FileUploadView(APIView):
    """
    POST /api/uploads/?prefix=lessons
    Multipart body: file=<the file>

    Returns: {"key": "lessons/<uuid>-<original-name>", "url": "<signed/public URL>"}
    Rejects with 400 if the file's extension or size violates this tenant's
    configured limits (see /api/settings/).
    """

    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser]

    def post(self, request):
        from apps.tenant_settings.models import TenantSettings

        upload = request.FILES.get("file")
        if not upload:
            return Response({"detail": "No file provided (expected form field 'file')."}, status=400)

        settings_obj = TenantSettings.get_solo()

        ext = os.path.splitext(upload.name)[1].lower()
        if ext not in settings_obj.extensions_list():
            return Response(
                {
                    "detail": (
                        f"File type '{ext}' isn't allowed. Allowed types: "
                        f"{settings_obj.allowed_file_extensions}"
                    )
                },
                status=400,
            )

        max_bytes = settings_obj.max_upload_size_mb * 1024 * 1024
        if upload.size > max_bytes:
            return Response(
                {
                    "detail": (
                        f"File is too large ({upload.size / (1024 * 1024):.1f}MB). "
                        f"Maximum allowed is {settings_obj.max_upload_size_mb}MB."
                    )
                },
                status=400,
            )

        prefix = request.query_params.get("prefix", "misc")
        if prefix not in ALLOWED_PREFIXES:
            prefix = "misc"

        safe_name = upload.name.replace("/", "_").replace("\\", "_")
        key = f"{prefix}/{uuid.uuid4()}-{safe_name}"

        saved_key = default_storage.save(key, upload)
        url = default_storage.url(saved_key)

        return Response({"key": saved_key, "url": url}, status=201)
