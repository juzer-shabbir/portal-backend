"""
Wraps the OpenAI calls for program generation. Two stages live here:

- generate_full_content(): stage 3 — takes an already-reviewed outline
  (titles + which lessons should get a quiz/assignment) and fills in
  real lesson content, quiz questions, and assignment instructions for
  exactly that structure. This is deliberately NOT allowed to invent its
  own modules/lessons/placement — that was stage 1 (outline_client.py)
  and the admin's own edits after it.

Using response_format={"type": "json_object"} makes the API itself
refuse to return anything that isn't valid JSON, but it does NOT
guarantee our specific schema — validate everything from an untrusted
source, whether or not the source is "supposed" to be well-formed.

Quiz/assignment now live at the LESSON level (not module/program level
as in the original one-shot design) — this is what makes flexible scope
(every lesson / every module / a hand-picked few / a single capstone)
possible: "per module" is just "the flag happens to be set on one
lesson per module" from this schema's point of view, so one shape
covers every scope without special-casing.
"""
import json

from django.conf import settings
from openai import OpenAI

_SYSTEM_PROMPT_TEMPLATE = """You are an instructional designer writing the \
FULL CONTENT for a corporate training course whose structure has already \
been decided. Given the outline below (titles only, plus flags marking \
which lessons need a quiz and/or assignment), write real, substantive \
content — not placeholders. Lesson content should be several paragraphs \
of accurate instructional text.

Respond with ONLY a single JSON object matching this exact shape (no \
markdown fences, no commentary) — same modules/lessons order and titles \
as given, enriched with content:
{
  "title": "string",
  "description": "string (1-2 sentences)",
  "category": "string (a short category label)",
  "modules": [
    {
      "title": "string (must match the given outline exactly)",
      "lessons": [
        {
          "title": "string (must match the given outline exactly)",
          "content_text": "string (multi-paragraph lesson content)",
          "quiz": {
            "title": "string",
            "pass_percentage": 70,
            "questions": [
              {
                "text": "string",
                "question_type": "single_choice",
                "points": 1,
                "choices": [
                  {"text": "string", "is_correct": true},
                  {"text": "string", "is_correct": false}
                ]
              }
            ]
          },
          "assignment": {
            "title": "string",
            "instructions": "string",
            "max_score": 100
          }
        }
      ]
    }
  ]
}
Rules:
- Only include a lesson's "quiz" key if that lesson was flagged for one
  in the outline below — omit it entirely otherwise.
- Only include a lesson's "assignment" key if that lesson was flagged
  for one in the outline below — omit it entirely otherwise.
{question_type_rule}
- question_type must be one of: single_choice, multiple_choice,
  true_false, text_answer
- single_choice and true_false questions must have EXACTLY one choice
  with is_correct: true
- multiple_choice questions must have AT LEAST one choice with
  is_correct: true
- true_false questions must have exactly 2 choices (True / False)
- text_answer questions have no "choices" field; omit it or leave it
  empty
{question_count_rule}
"""


def generate_full_content(
    outline_skeleton: dict,
    topic: str,
    audience: str,
    question_types: list[str],
    question_count_instruction: str,
) -> dict:
    """
    `outline_skeleton` is the (possibly admin-edited) result of
    generate_outline(), with each lesson annotated with boolean
    `has_quiz` / `has_assignment` flags — see GenerateOutlineView and
    the frontend outline-review step for how those get set.

    `question_types` is the list of allowed question_type values for
    any quiz generated here — if the admin picked a subset, the model
    is told to only use those.

    `question_count_instruction` is a pre-formatted natural-language
    instruction (e.g. "exactly 5 questions", "between 3 and 6
    questions"), same pattern as outline_client's lesson-count
    instruction.
    """
    if question_types:
        allowed = ", ".join(question_types)
        question_type_rule = f"- Only use these question types: {allowed}."
    else:
        question_type_rule = "- Use whichever question type best fits each question."

    question_count_rule = f"- Each quiz should have {question_count_instruction}."

    system_prompt = _SYSTEM_PROMPT_TEMPLATE.replace(
        "{question_type_rule}", question_type_rule
    ).replace("{question_count_rule}", question_count_rule)

    client = OpenAI(api_key=settings.OPENAI_API_KEY)
    user_prompt = (
        f"Topic: {topic}\n"
        f"Audience: {audience or 'general corporate employees'}\n\n"
        f"Outline to fill in (respect titles, module/lesson order, and "
        f"which lessons need a quiz/assignment exactly as given):\n"
        f"{json.dumps(outline_skeleton, indent=2)}"
    )
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.7,
    )
    raw = response.choices[0].message.content
    return json.loads(raw)
