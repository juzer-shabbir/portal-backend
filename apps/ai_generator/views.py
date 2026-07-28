import html
import re

from django.db import transaction
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole
from apps.audit.models import log_action
from apps.programs.models import Lesson, Module, Program
from apps.programs.serializers import ProgramSerializer
from apps.progress.models import Assignment, Choice, Question, Quiz

from .openai_client import generate_program_draft

CanGenerate = HasRole.for_roles(Role.TENANT_ADMIN, Role.PROVIDER_ADMIN)

VALID_QUESTION_TYPES = {"single_choice", "multiple_choice", "true_false", "text_answer"}


class GenerateProgramDraftView(APIView):
    """
    POST /api/ai/generate-program/
    Body: {topic, audience, num_modules, lessons_per_module, include_quizzes, include_assignment}

    Calls OpenAI and returns a DRAFT — nothing is saved to the database
    here. The admin reviews/edits the draft in the UI, then POSTs the
    (possibly edited) result to /api/ai/commit-program/ to actually
    create it.
    """

    permission_classes = [CanGenerate]

    def post(self, request):
        topic = (request.data.get("topic") or "").strip()
        if not topic:
            return Response({"detail": "A topic is required."}, status=400)

        audience = (request.data.get("audience") or "").strip()
        num_modules = int(request.data.get("num_modules") or 3)
        lessons_per_module = int(request.data.get("lessons_per_module") or 3)
        include_quizzes = bool(request.data.get("include_quizzes", True))
        include_assignment = bool(request.data.get("include_assignment", True))

        num_modules = max(1, min(num_modules, 10))
        lessons_per_module = max(1, min(lessons_per_module, 8))

        try:
            draft = generate_program_draft(
                topic=topic,
                audience=audience,
                num_modules=num_modules,
                lessons_per_module=lessons_per_module,
                include_quizzes=include_quizzes,
                include_assignment=include_assignment,
            )
        except ValueError:
            return Response(
                {"detail": "The AI response wasn't valid JSON. Try generating again."},
                status=502,
            )
        except Exception:
            return Response(
                {"detail": "Couldn't reach the AI service. Try again in a moment."},
                status=502,
            )

        log_action(request.user, "ai_generator.draft_generated", None, topic=topic)
        return Response(draft)


def _validate_choices(choices, question_type, question_index):
    if question_type == "text_answer":
        return None
    if not choices or len(choices) < 2:
        return f"Question {question_index + 1}: needs at least 2 choices."
    correct_count = sum(1 for c in choices if c.get("is_correct"))
    if correct_count == 0:
        return f"Question {question_index + 1}: mark at least one choice as correct."
    if question_type in ("single_choice", "true_false") and correct_count > 1:
        return f"Question {question_index + 1}: only one correct choice is allowed for this type."
    return None


def _validate_draft(draft):
    """Returns an error string, or None if the draft is well-formed."""
    if not draft.get("title", "").strip():
        return "Program title is required."
    modules = draft.get("modules") or []
    if not modules:
        return "At least one module is required."

    for m_idx, module in enumerate(modules):
        if not module.get("title", "").strip():
            return f"Module {m_idx + 1}: title is required."
        lessons = module.get("lessons") or []
        if not lessons:
            return f"Module {m_idx + 1}: needs at least one lesson."
        for l_idx, lesson in enumerate(lessons):
            if not lesson.get("title", "").strip():
                return f"Module {m_idx + 1}, lesson {l_idx + 1}: title is required."

        quiz = module.get("quiz")
        if quiz:
            questions = quiz.get("questions") or []
            if not questions:
                return f"Module {m_idx + 1}: quiz has no questions."
            for q_idx, q in enumerate(questions):
                if q.get("question_type") not in VALID_QUESTION_TYPES:
                    return f"Module {m_idx + 1}, question {q_idx + 1}: invalid question type."
                if not q.get("text", "").strip():
                    return f"Module {m_idx + 1}, question {q_idx + 1}: text is required."
                error = _validate_choices(q.get("choices"), q["question_type"], q_idx)
                if error:
                    return f"Module {m_idx + 1}: {error}"

    assignment = draft.get("assignment")
    if assignment and not assignment.get("title", "").strip():
        return "Assignment title is required."

    return None


def _slugify(value):
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "program"


def _text_to_safe_html(text):
    """
    AI-generated lesson content arrives as plain paragraph text, but our
    lesson viewer renders content_text as HTML (RichTextView uses
    dangerouslySetInnerHTML). Escape first — so any stray HTML/script the
    model produces becomes inert visible text rather than executing — then
    wrap paragraphs, since this content is reviewed/edited but not
    necessarily sanitized line-by-line before being shown to students.
    """
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    escaped = [html.escape(p).replace("\n", "<br>") for p in paragraphs]
    return "".join(f"<p>{p}</p>" for p in escaped)


class CommitProgramView(APIView):
    """
    POST /api/ai/commit-program/
    Body: the (possibly admin-edited) draft from /generate-program/, plus
    optional overrides for slug/category.

    Validates thoroughly, then creates the full Program → Module → Lesson
    → Quiz/Question/Choice → Assignment tree in one atomic transaction.
    Always lands as status="draft" — same as any manually-created
    program — so nothing AI-written reaches students before a human
    reviews and publishes it.
    """

    permission_classes = [CanGenerate]

    @transaction.atomic
    def post(self, request):
        draft = request.data

        error = _validate_draft(draft)
        if error:
            return Response({"detail": error}, status=400)

        base_slug = _slugify(draft["title"])
        slug = base_slug
        suffix = 1
        while Program.objects.filter(slug=slug).exists():
            suffix += 1
            slug = f"{base_slug}-{suffix}"

        program = Program.objects.create(
            title=draft["title"],
            slug=slug,
            description=draft.get("description", ""),
            category=draft.get("category", ""),
            status="draft",
            created_by=request.user,
        )

        last_lesson_overall = None

        for m_order, module_data in enumerate(draft["modules"], start=1):
            module = Module.objects.create(
                program=program,
                title=module_data["title"],
                description=module_data.get("description", ""),
                order=m_order,
            )

            lesson_objs = []
            for l_order, lesson_data in enumerate(module_data["lessons"], start=1):
                lesson = Lesson.objects.create(
                    module=module,
                    title=lesson_data["title"],
                    content_type="text",
                    content_text=_text_to_safe_html(lesson_data.get("content_text", "")),
                    order=l_order,
                    duration_minutes=0,
                )
                lesson_objs.append(lesson)

            last_lesson_overall = lesson_objs[-1]

            quiz_data = module_data.get("quiz")
            if quiz_data:
                pass_pct = quiz_data.get("pass_percentage", 70)
                pass_pct = max(0, min(int(pass_pct), 100))
                quiz = Quiz.objects.create(
                    lesson=lesson_objs[-1],
                    title=quiz_data.get("title", f"{module.title} Quiz"),
                    description=quiz_data.get("description", ""),
                    pass_percentage=pass_pct,
                )
                for q_order, q_data in enumerate(quiz_data["questions"], start=1):
                    question = Question.objects.create(
                        quiz=quiz,
                        text=q_data["text"],
                        question_type=q_data["question_type"],
                        order=q_order,
                        points=q_data.get("points", 1),
                        expected_answer=q_data.get("expected_answer", ""),
                    )
                    for choice_data in q_data.get("choices", []) or []:
                        Choice.objects.create(
                            question=question,
                            text=choice_data["text"],
                            is_correct=bool(choice_data.get("is_correct")),
                        )

        assignment_data = draft.get("assignment")
        if assignment_data and last_lesson_overall:
            Assignment.objects.create(
                lesson=last_lesson_overall,
                title=assignment_data["title"],
                instructions=assignment_data.get("instructions", ""),
                max_score=assignment_data.get("max_score", 100),
            )

        log_action(request.user, "ai_generator.program_committed", program, title=program.title)

        return Response(ProgramSerializer(program).data, status=201)
