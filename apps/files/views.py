"""
Generic file upload endpoint, backed by the S3Boto3Storage configured in
settings (MinIO in dev, real S3 in production — same code either way).

Used for: assignment submission attachments, lesson video/document content.
Returns a storage key the caller stores on their own model
(Lesson.content_url, AssignmentSubmission.submission_file_url, etc.) —
this app has no models of its own.
"""

import uuid

from django.core.files.storage import default_storage
from rest_framework import permissions
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

# Keeps uploads organized in the bucket and prevents arbitrary path traversal.
ALLOWED_PREFIXES = {"lessons", "assignment-submissions"}


class FileUploadView(APIView):
    """
    POST /api/uploads/?prefix=lessons
    Multipart body: file=<the file>

    Returns: {"key": "lessons/<uuid>-<original-name>", "url": "<signed/public URL>"}
    """

    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser]

    def post(self, request):
        upload = request.FILES.get("file")
        if not upload:
            return Response({"detail": "No file provided (expected form field 'file')."}, status=400)

        prefix = request.query_params.get("prefix", "misc")
        if prefix not in ALLOWED_PREFIXES:
            prefix = "misc"

        safe_name = upload.name.replace("/", "_").replace("\\", "_")
        key = f"{prefix}/{uuid.uuid4()}-{safe_name}"

        saved_key = default_storage.save(key, upload)
        url = default_storage.url(saved_key)

        return Response({"key": saved_key, "url": url}, status=201)
