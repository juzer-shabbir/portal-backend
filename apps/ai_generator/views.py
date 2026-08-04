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

from .openai_client import generate_full_content
from .outline_client import generate_outline

CanGenerate = HasRole.for_roles(Role.TENANT_ADMIN, Role.PROVIDER_ADMIN)

VALID_QUESTION_TYPES = {"single_choice", "multiple_choice", "true_false", "text_answer"}


def _lesson_count_instruction(data):
    """
    Builds the natural-language instruction passed to the outline AI
    call, from whichever lesson-count mode the admin picked in the
    generator form. Keeping this as plain text (rather than a
    structured min/max the AI must interpret) matches how the rest of
    the prompt is written and gives the model room to use judgement
    within the stated bound, per mode.
    """
    mode = data.get("lesson_count_mode") or "exact"
    if mode == "at_least":
        n = max(1, min(int(data.get("lesson_count_min") or 3), 15))
        return f"at least {n} lessons (you may use more if the sub-topic warrants it)"
    if mode == "range":
        lo = max(1, min(int(data.get("lesson_count_min") or 3), 15))
        hi = max(lo, min(int(data.get("lesson_count_max") or 6), 15))
        return (
            f"between {lo} and {hi} lessons, using your judgement on how much "
            f"depth each module's sub-topic needs"
        )
    n = max(1, min(int(data.get("lesson_count_exact") or 3), 15))
    return f"exactly {n} lessons"


def _question_count_instruction(data):
    mode = data.get("question_count_mode") or "exact"
    if mode == "range":
        lo = max(1, min(int(data.get("question_count_min") or 3), 20))
        hi = max(lo, min(int(data.get("question_count_max") or 6), 20))
        return f"between {lo} and {hi} questions"
    n = max(1, min(int(data.get("question_count_exact") or 5), 20))
    return f"exactly {n} questions"


def _apply_quiz_assignment_flags(outline, quiz_scope, assignment_scope):
    """
    Placement is decided by this deterministic logic, not the AI — "one
    quiz per module" or "an assignment on every lesson" is a mechanical
    rule, not a creative judgement call, so computing it in code is more
    reliable than asking the model to figure out placement itself. The
    admin can still hand-toggle any flag afterward in the outline review
    step before full content gets generated.
    """
    modules = outline.get("modules") or []
    total_lessons = sum(len(m.get("lessons") or []) for m in modules)
    seen = 0
    for module in modules:
        lessons = module.get("lessons") or []
        for l_idx, lesson in enumerate(lessons):
            seen += 1
            is_last_in_module = l_idx == len(lessons) - 1
            is_last_overall = seen == total_lessons

            if quiz_scope == "every_lesson":
                lesson["has_quiz"] = True
            elif quiz_scope == "every_module":
                lesson["has_quiz"] = is_last_in_module
            else:
                lesson["has_quiz"] = False

            if assignment_scope == "every_lesson":
                lesson["has_assignment"] = True
            elif assignment_scope == "every_module":
                lesson["has_assignment"] = is_last_in_module
            elif assignment_scope == "capstone":
                lesson["has_assignment"] = is_last_overall
            else:
                lesson["has_assignment"] = False
    return outline


class GenerateOutlineView(APIView):
    """
    POST /api/ai/generate-outline/
    Body: {
      topic, audience, num_modules,
      lesson_count_mode: "exact"|"at_least"|"range", lesson_count_exact,
      lesson_count_min, lesson_count_max,
      quiz_scope: "none"|"every_lesson"|"every_module",
      assignment_scope: "none"|"every_lesson"|"every_module"|"capstone",
    }

    Stage 1 of 3. Returns titles only (no lesson content, no quiz
    questions, no assignment text) — fast and cheap, so the admin can
    correct structure before paying for full content generation. Each
    lesson in the response carries has_quiz/has_assignment booleans the
    frontend renders as toggles; the admin's edits to those (and to
    lesson titles/counts) are what stage 2 (generate-content) receives.
    """

    permission_classes = [CanGenerate]

    def post(self, request):
        topic = (request.data.get("topic") or "").strip()
        if not topic:
            return Response({"detail": "A topic is required."}, status=400)

        audience = (request.data.get("audience") or "").strip()
        num_modules = max(1, min(int(request.data.get("num_modules") or 3), 10))
        quiz_scope = request.data.get("quiz_scope") or "none"
        assignment_scope = request.data.get("assignment_scope") or "none"

        try:
            outline = generate_outline(
                topic=topic,
                audience=audience,
                num_modules=num_modules,
                lesson_count_instruction=_lesson_count_instruction(request.data),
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

        outline = _apply_quiz_assignment_flags(outline, quiz_scope, assignment_scope)
        log_action(request.user, "ai_generator.outline_generated", None, topic=topic)
        return Response(outline)


class GenerateProgramDraftView(APIView):
    """
    POST /api/ai/generate-program/
    Body: {
      outline: <the outline from generate-outline, possibly admin-edited>,
      topic, audience,
      question_types: ["single_choice", ...],
      question_count_mode, question_count_exact, question_count_min, question_count_max,
    }

    Stage 2 of 3 (the endpoint name predates the outline step, kept
    unchanged so nothing else needs to know about the URL rename).
    Fills in real content for exactly the structure it's given — titles,
    order, and has_quiz/has_assignment placement all come from the
    (possibly edited) outline, not from the model.
    """

    permission_classes = [CanGenerate]

    def post(self, request):
        outline = request.data.get("outline")
        if not outline or not outline.get("modules"):
            return Response({"detail": "An outline is required."}, status=400)

        topic = (request.data.get("topic") or "").strip()
        audience = (request.data.get("audience") or "").strip()
        question_types = request.data.get("question_types") or []
        question_types = [t for t in question_types if t in VALID_QUESTION_TYPES]

        try:
            draft = generate_full_content(
                outline_skeleton=outline,
                topic=topic,
                audience=audience,
                question_types=question_types,
                question_count_instruction=_question_count_instruction(request.data),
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

            quiz = lesson.get("quiz")
            if quiz:
                questions = quiz.get("questions") or []
                if not questions:
                    return f"Module {m_idx + 1}, lesson {l_idx + 1}: quiz has no questions."
                for q_idx, q in enumerate(questions):
                    if q.get("question_type") not in VALID_QUESTION_TYPES:
                        return (
                            f"Module {m_idx + 1}, lesson {l_idx + 1}, "
                            f"question {q_idx + 1}: invalid question type."
                        )
                    if not q.get("text", "").strip():
                        return (
                            f"Module {m_idx + 1}, lesson {l_idx + 1}, "
                            f"question {q_idx + 1}: text is required."
                        )
                    error = _validate_choices(q.get("choices"), q["question_type"], q_idx)
                    if error:
                        return f"Module {m_idx + 1}, lesson {l_idx + 1}: {error}"

            assignment = lesson.get("assignment")
            if assignment and not assignment.get("title", "").strip():
                return f"Module {m_idx + 1}, lesson {l_idx + 1}: assignment title is required."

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

    Validates thoroughly, then creates the full Program -> Module -> Lesson
    -> Quiz/Question/Choice -> Assignment tree in one atomic transaction.
    Quiz and Assignment now attach to whichever specific lesson the draft
    says (lesson-level, not module/program-level) — this is what lets
    "every lesson", "every module", and "one capstone" all be expressed
    the same way. Always lands as status="draft" — same as any
    manually-created program — so nothing AI-written reaches students
    before a human reviews and publishes it.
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

        for m_order, module_data in enumerate(draft["modules"], start=1):
            module = Module.objects.create(
                program=program,
                title=module_data["title"],
                description=module_data.get("description", ""),
                order=m_order,
            )

            for l_order, lesson_data in enumerate(module_data["lessons"], start=1):
                lesson = Lesson.objects.create(
                    module=module,
                    title=lesson_data["title"],
                    content_type="text",
                    content_text=_text_to_safe_html(lesson_data.get("content_text", "")),
                    order=l_order,
                    duration_minutes=0,
                )

                quiz_data = lesson_data.get("quiz")
                if quiz_data:
                    pass_pct = quiz_data.get("pass_percentage", 70)
                    pass_pct = max(0, min(int(pass_pct), 100))
                    quiz = Quiz.objects.create(
                        lesson=lesson,
                        title=quiz_data.get("title", f"{lesson.title} Quiz"),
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

                assignment_data = lesson_data.get("assignment")
                if assignment_data:
                    Assignment.objects.create(
                        lesson=lesson,
                        title=assignment_data["title"],
                        instructions=assignment_data.get("instructions", ""),
                        max_score=assignment_data.get("max_score", 100),
                    )

        log_action(request.user, "ai_generator.program_committed", program, title=program.title)

        return Response(ProgramSerializer(program).data, status=201)
