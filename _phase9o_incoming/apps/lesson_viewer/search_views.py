from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

MAX_RESULTS_PER_TYPE = 5


class GlobalSearchView(APIView):
    """
    GET /api/search/?q=...

    Searches across everything a student has access to: their enrolled
    programs, modules, lessons, quizzes, assignments, notifications, and
    their own lesson notes. Returns a flat list of typed results, each
    with a `url` the frontend can navigate straight to.

    Scoped to the requesting student only — never searches other
    students' notes or another program's content they aren't enrolled in.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        query = (request.query_params.get("q") or "").strip()
        if len(query) < 2:
            return Response({"results": []})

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

        for lesson in Lesson.objects.filter(
            module__program_id__in=enrolled_program_ids, title__icontains=query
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

        return Response({"results": results})
