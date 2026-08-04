from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import LessonNote


class LessonNoteView(APIView):
    """
    GET  /api/lessons/{lesson_id}/note/  — the requesting student's own
                                            note for this lesson (empty
                                            content if none exists yet)
    PUT  /api/lessons/{lesson_id}/note/  — create or update it

    Notes are strictly private: scoped to request.user, never exposed to
    instructors or other students, and there is no endpoint that lists
    another user's notes.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, lesson_id):
        note = LessonNote.objects.filter(student=request.user, lesson_id=lesson_id).first()
        return Response({"content": note.content if note else ""})

    def put(self, request, lesson_id):
        from apps.programs.models import Lesson

        if not Lesson.objects.filter(id=lesson_id).exists():
            return Response({"detail": "Lesson not found."}, status=404)

        content = request.data.get("content", "")
        note, _ = LessonNote.objects.update_or_create(
            student=request.user, lesson_id=lesson_id, defaults={"content": content}
        )
        return Response({"content": note.content})


class ProgramNavigatorView(APIView):
    """
    GET /api/programs/{program_id}/navigator/?enrolment={enrolment_id}

    Returns the full module -> lesson tree for a program, with per-lesson
    completion status for the requesting student's enrolment. Powers the
    persistent course-navigator sidebar in the lesson viewer — one call
    up front, then the frontend just highlights/updates locally as the
    student moves between lessons.

    `enrolment` is optional — if omitted, uses the student's most recent
    enrolment in this program (covers the common case of one enrolment
    per program without requiring the frontend to already know its id).
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, program_id):
        from apps.programs.models import Enrolment, Lesson, Module, Program
        from apps.progress.models import LessonProgress

        from .models import LessonAIInteraction

        program = Program.objects.filter(id=program_id).first()
        if not program:
            return Response({"detail": "Program not found."}, status=404)

        enrolment_id = request.query_params.get("enrolment")
        enrolment = None
        if enrolment_id:
            enrolment = Enrolment.objects.filter(id=enrolment_id, student=request.user).first()
        if not enrolment:
            enrolment = (
                Enrolment.objects.filter(student=request.user, batch__program=program)
                .order_by("-enrolled_at")
                .first()
            )

        completed_lesson_ids = set()
        if enrolment:
            completed_lesson_ids = set(
                LessonProgress.objects.filter(
                    enrolment=enrolment, status="completed"
                ).values_list("lesson_id", flat=True)
            )

        # Which lessons in this program already have a saved note or AI
        # interaction for this student — powers small flag icons in the
        # sidebar so a returning student can spot "I left something here"
        # without opening every lesson.
        lesson_ids_with_notes = set(
            LessonNote.objects.filter(
                student=request.user, lesson__module__program=program
            )
            .exclude(content="")
            .values_list("lesson_id", flat=True)
        )
        lesson_ids_with_ai = set(
            LessonAIInteraction.objects.filter(
                student=request.user, lesson__module__program=program
            ).values_list("lesson_id", flat=True)
        )

        modules_data = []
        total = 0
        completed = 0
        for module in Module.objects.filter(program=program).order_by("order"):
            lessons_data = []
            for lesson in Lesson.objects.filter(module=module).order_by("order"):
                total += 1
                is_done = lesson.id in completed_lesson_ids
                if is_done:
                    completed += 1
                lessons_data.append(
                    {
                        "id": str(lesson.id),
                        "title": lesson.title,
                        "content_type": lesson.content_type,
                        "duration_minutes": lesson.duration_minutes,
                        "completed": is_done,
                        "has_notes": lesson.id in lesson_ids_with_notes,
                        "has_ai_history": lesson.id in lesson_ids_with_ai,
                    }
                )
            modules_data.append(
                {"id": str(module.id), "title": module.title, "lessons": lessons_data}
            )

        return Response(
            {
                "program_title": program.title,
                "enrolment_id": str(enrolment.id) if enrolment else None,
                "total_lessons": total,
                "completed_lessons": completed,
                "modules": modules_data,
            }
        )
