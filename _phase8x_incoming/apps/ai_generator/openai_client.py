"""
Wraps the OpenAI call for one-shot program generation.

Design: the model is asked to return ONE strict JSON object matching a
fixed schema (title/description/category + modules → lessons, with an
optional quiz per module and an optional single assignment on the whole
program). Using response_format={"type": "json_object"} makes the API
itself refuse to return anything that isn't valid JSON, but it does NOT
guarantee our specific schema — validate everything from an untrusted
source, whether or not the source is "supposed" to be well-formed.
"""

import json

from django.conf import settings
from openai import OpenAI

_SYSTEM_PROMPT = """You are an instructional designer creating a corporate \
training course. Given a topic, audience, and structure, generate complete, \
substantive course content — not placeholders. Lesson content should be \
several paragraphs of real, accurate instructional text.

Respond with ONLY a single JSON object matching this exact shape (no \
markdown fences, no commentary):

{
  "title": "string",
  "description": "string (1-2 sentences)",
  "category": "string (a short category label)",
  "modules": [
    {
      "title": "string",
      "lessons": [
        {"title": "string", "content_text": "string (multi-paragraph lesson content)"}
      ],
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
      }
    }
  ],
  "assignment": {
    "title": "string",
    "instructions": "string",
    "max_score": 100
  }
}

Rules:
- question_type must be one of: single_choice, multiple_choice, true_false, text_answer
- single_choice and true_false questions must have EXACTLY one choice with is_correct: true
- multiple_choice questions must have AT LEAST one choice with is_correct: true
- true_false questions must have exactly 2 choices (True / False)
- text_answer questions have no "choices" field; omit it or leave it empty
- Omit the top-level "assignment" key entirely if assignments were not requested
- Omit a module's "quiz" key entirely if quizzes were not requested
"""


def generate_program_draft(
    topic: str,
    audience: str,
    num_modules: int,
    lessons_per_module: int,
    include_quizzes: bool,
    include_assignment: bool,
) -> dict:
    client = OpenAI(api_key=settings.OPENAI_API_KEY)

    user_prompt = (
        f"Topic: {topic}\n"
        f"Audience: {audience or 'general corporate employees'}\n"
        f"Number of modules: {num_modules}\n"
        f"Lessons per module: {lessons_per_module}\n"
        f"Include a quiz for each module: {'yes' if include_quizzes else 'no'}\n"
        f"Include one closing assignment for the whole program: "
        f"{'yes' if include_assignment else 'no'}"
    )

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.7,
    )

    raw = response.choices[0].message.content
    return json.loads(raw)  # ValueError bubbles up to the view on malformed JSON
