from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

MAX_RESULTS_PER_TYPE = 5

ADMIN_ROLES = {"tenant_admin", "provider_admin", "instructor", "manager"}


class GlobalSearchView(APIView):
    """
    GET /api/search/?q=...

    Student: searches their own enrolled programs, modules, lessons,
    quizzes, assignments, notifications, and their own lesson notes.

    Tenant Admin / Instructor / Manager: searches across the whole
    tenant's programs, batches, and users instead — an admin isn't
    "enrolled" anywhere, so the student-shaped query wouldn't return
    anything useful for them.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        query = (request.query_params.get("q") or "").strip()
        if len(query) < 2:
            return Response({"results": []})

        if request.user.role in ADMIN_ROLES:
            return Response({"results": self._admin_results(query)})
        program_id = request.query_params.get("program")
        return Response({"results": self._student_results(request, query, program_id)})

    def _admin_results(self, query):
        from apps.accounts.models import User
        from apps.programs.models import Batch, Lesson, Module, Program
        from apps.progress.models import Assignment, AssignmentSubmission, Quiz

        results = []

        for program in Program.objects.filter(title__icontains=query)[:MAX_RESULTS_PER_TYPE]:
            results.append(
                {
                    "type": "program",
                    "title": program.title,
                    "context": program.status,
                    "url": f"/admin/programs/{program.id}",
                }
            )

        for batch in Batch.objects.filter(name__icontains=query).select_related("program")[
            :MAX_RESULTS_PER_TYPE
        ]:
            results.append(
                {
                    "type": "batch",
                    "title": batch.name,
                    "context": batch.program.title,
                    "url": f"/admin/batches/{batch.id}",
                }
            )

        for module in Module.objects.filter(title__icontains=query).select_related("program")[
            :MAX_RESULTS_PER_TYPE
        ]:
            results.append(
                {
                    "type": "module",
                    "title": module.title,
                    "context": module.program.title,
                    "url": f"/admin/programs/{module.program_id}",
                }
            )

        for lesson in Lesson.objects.filter(title__icontains=query).select_related(
            "module__program"
        )[:MAX_RESULTS_PER_TYPE]:
            results.append(
                {
                    "type": "lesson",
                    "title": lesson.title,
                    "context": lesson.module.program.title,
                    "url": f"/admin/programs/{lesson.module.program_id}",
                }
            )

        for quiz in Quiz.objects.filter(title__icontains=query).select_related(
            "lesson__module__program"
        )[:MAX_RESULTS_PER_TYPE]:
            results.append(
                {
                    "type": "quiz",
                    "title": quiz.title,
                    "context": quiz.lesson.module.program.title,
                    "url": f"/admin/programs/{quiz.lesson.module.program_id}",
                }
            )

        for assignment in Assignment.objects.filter(title__icontains=query).select_related(
            "lesson__module__program"
        )[:MAX_RESULTS_PER_TYPE]:
            results.append(
                {
                    "type": "assignment",
                    "title": assignment.title,
                    "context": assignment.lesson.module.program.title,
                    "url": f"/admin/programs/{assignment.lesson.module.program_id}",
                }
            )

        for submission in AssignmentSubmission.objects.filter(
            assignment__title__icontains=query
        ).select_related("assignment", "student")[:MAX_RESULTS_PER_TYPE]:
            results.append(
                {
                    "type": "grading",
                    "title": f"{submission.assignment.title} — {submission.student.first_name} {submission.student.last_name}",
                    "context": submission.status,
                    "url": "/admin/submissions",
                }
            )

        for user in User.objects.filter(
            first_name__icontains=query
        ) | User.objects.filter(last_name__icontains=query) | User.objects.filter(
            email__icontains=query
        ):
            results.append(
                {
                    "type": "user",
                    "title": f"{user.first_name} {user.last_name}",
                    "context": user.email,
                    "url": "/admin/users",
                }
            )
            if len(results) >= MAX_RESULTS_PER_TYPE * 8:
                break

        return results

    def _student_results(self, request, query, program_id=None):
        from apps.lesson_viewer.models import LessonNote
        from apps.notifications.models import Notification
        from apps.programs.models import Enrolment, EnrolmentStatus, Lesson, Module, Program
        from apps.progress.models import Assignment, Quiz

        enrolled_program_ids = list(
            Enrolment.objects.filter(student=request.user)
            .exclude(status__in=[EnrolmentStatus.REJECTED, EnrolmentStatus.DROPPED])
            .values_list("batch__program_id", flat=True)
            .distinct()
        )
        if program_id:
            # Scope to just this one program — powers the in-course search
            # in the lesson viewer, as opposed to the global search bar
            # which looks across everything the student is enrolled in.
            enrolled_program_ids = [
                pid for pid in enrolled_program_ids if str(pid) == str(program_id)
            ]

        results = []

        for program in Program.objects.filter(
            id__in=enrolled_program_ids, title__icontains=query
        )[:MAX_RESULTS_PER_TYPE]:
            results.append(
                {
                    "type": "program",
                    "title": program.title,
                    "context": None,
                    "url": f"/student/programs/{program.id}",
                }
            )

        for module in Module.objects.filter(
            program_id__in=enrolled_program_ids, title__icontains=query
        ).select_related("program")[:MAX_RESULTS_PER_TYPE]:
            results.append(
                {
                    "type": "module",
                    "title": module.title,
                    "context": module.program.title,
                    "url": f"/student/programs/{module.program_id}",
                }
            )

        from django.db.models import Q

        for lesson in Lesson.objects.filter(
            Q(title__icontains=query) | Q(content_text__icontains=query),
            module__program_id__in=enrolled_program_ids,
        ).select_related("module__program")[:MAX_RESULTS_PER_TYPE]:
            results.append(
                {
                    "type": "lesson",
                    "title": lesson.title,
                    "context": lesson.module.program.title,
                    "url": f"/learn/{lesson.module.program_id}/{lesson.id}",
                }
            )

        for quiz in Quiz.objects.filter(
            lesson__module__program_id__in=enrolled_program_ids, title__icontains=query
        ).select_related("lesson__module__program")[:MAX_RESULTS_PER_TYPE]:
            results.append(
                {
                    "type": "quiz",
                    "title": quiz.title,
                    "context": quiz.lesson.module.program.title,
                    "url": f"/learn/{quiz.lesson.module.program_id}/{quiz.lesson_id}",
                }
            )

        for assignment in Assignment.objects.filter(
            lesson__module__program_id__in=enrolled_program_ids, title__icontains=query
        ).select_related("lesson__module__program")[:MAX_RESULTS_PER_TYPE]:
            results.append(
                {
                    "type": "assignment",
                    "title": assignment.title,
                    "context": assignment.lesson.module.program.title,
                    "url": f"/learn/{assignment.lesson.module.program_id}/{assignment.lesson_id}",
                }
            )

        for notif in Notification.objects.filter(recipient=request.user).filter(
            title__icontains=query
        )[:MAX_RESULTS_PER_TYPE]:
            results.append(
                {
                    "type": "notification",
                    "title": notif.title,
                    "context": None,
                    "url": notif.link or "/student/notifications",
                }
            )

        for note in LessonNote.objects.filter(
            student=request.user, content__icontains=query
        ).select_related("lesson__module__program")[:MAX_RESULTS_PER_TYPE]:
            results.append(
                {
                    "type": "note",
                    "title": f"Note on: {note.lesson.title}",
                    "context": note.content[:80],
                    "url": f"/learn/{note.lesson.module.program_id}/{note.lesson_id}",
                }
            )

        return results
