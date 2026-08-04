import html
import re

from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.ai_generator.assistant_client import ACTION_PROMPTS, ask_lesson_assistant

MAX_CONTENT_CHARS = 6000


def _strip_html(raw_html: str) -> str:
    """
    Lesson content_text is stored as escaped, paragraph-wrapped HTML (see
    apps.ai_generator._text_to_safe_html) — strip tags and unescape
    entities to get plain text for the AI prompt.
    """
    text = re.sub(r"<[^>]+>", "\n", raw_html or "")
    return html.unescape(text).strip()


class LessonAssistantView(APIView):
    """
    POST /api/lessons/{lesson_id}/assistant/
    Body: {action: "explain"|"example"|"summarize"|"eli5"|"flashcards",
           selected_text: optional string}

    Student-facing AI helper scoped to fixed quick actions on the
    current lesson's content (or a specific paragraph the student
    selected/pasted in) — not an open-ended chat, which keeps cost and
    moderation surface small and predictable. Requires the requesting
    student to actually be enrolled in this lesson's program, same as
    any other student-facing lesson data.

    Every successful call is saved as a LessonAIInteraction so the
    student can revisit past explanations/flashcards for this lesson
    later — see LessonAIHistoryView.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, lesson_id):
        from apps.lesson_viewer.models import LessonAIInteraction
        from apps.programs.models import Enrolment, EnrolmentStatus, Lesson

        action = request.data.get("action")
        if action not in ACTION_PROMPTS:
            return Response({"detail": "Invalid action."}, status=400)

        target_language = (request.data.get("target_language") or "").strip()
        if action == "translate" and not target_language:
            return Response({"detail": "Pick a language to translate to."}, status=400)

        lesson = Lesson.objects.filter(id=lesson_id).select_related("module__program").first()
        if not lesson:
            return Response({"detail": "Lesson not found."}, status=404)

        is_enrolled = (
            Enrolment.objects.filter(
                student=request.user, batch__program=lesson.module.program
            )
            .exclude(status__in=[EnrolmentStatus.REJECTED, EnrolmentStatus.DROPPED])
            .exists()
        )
        if not is_enrolled:
            return Response({"detail": "You don't have access to this lesson."}, status=403)

        selected_text = (request.data.get("selected_text") or "").strip()
        content = selected_text if selected_text else _strip_html(lesson.content_text)
        if not content:
            return Response(
                {"detail": "This lesson doesn't have text content to work with."}, status=400
            )
        content = content[:MAX_CONTENT_CHARS]

        try:
            result = ask_lesson_assistant(
                lesson_title=lesson.title,
                content=content,
                action=action,
                target_language=target_language,
            )
        except ValueError:
            return Response(
                {"detail": "The AI response wasn't valid. Try again."}, status=502
            )
        except Exception:
            return Response(
                {"detail": "Couldn't reach the AI service. Try again in a moment."}, status=502
            )

        LessonAIInteraction.objects.create(
            student=request.user,
            lesson=lesson,
            action=action,
            selected_text=selected_text,
            target_language=target_language,
            result=result.get("result", ""),
            flashcards=result.get("flashcards"),
            diagram=result.get("diagram"),
        )

        return Response(result)


class LessonAIHistoryView(APIView):
    """
    GET /api/lessons/{lesson_id}/ai-history/

    Returns this student's own past AI Assistant interactions for this
    lesson, newest first — lets them revisit a previous "explain this"
    or flashcard set without spending another AI call to regenerate it.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, lesson_id):
        from apps.lesson_viewer.models import LessonAIInteraction

        interactions = LessonAIInteraction.objects.filter(
            student=request.user, lesson_id=lesson_id
        )[:50]
        return Response(
            [
                {
                    "id": str(i.id),
                    "action": i.action,
                    "selected_text": i.selected_text,
                    "target_language": i.target_language,
                    "result": i.result,
                    "flashcards": i.flashcards,
                    "diagram": i.diagram,
                    "created_at": i.created_at,
                }
                for i in interactions
            ]
        )
