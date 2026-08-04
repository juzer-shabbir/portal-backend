"""
Wraps the OpenAI call for STRUCTURE-ONLY generation (stage 1 of the
generator's now-three-stage flow: outline -> review/edit -> full
content -> commit). Deliberately asks for titles only, no lesson body
text, quiz questions, or assignment instructions — that's stage 3's job,
once the admin has reviewed and possibly edited this outline. Keeping
this call cheap and fast is the whole point of splitting it out: getting
the *shape* wrong is much cheaper to redo than getting full content wrong.
"""
import json

from django.conf import settings
from openai import OpenAI

_SYSTEM_PROMPT = """You are an instructional designer planning the \
STRUCTURE of a corporate training course — titles only, no lesson \
content, no quiz questions, no assignment text.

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
        {"title": "string"}
      ]
    }
  ]
}
Rules:
- Each module's lesson titles should read as a logical, progressive
  sequence covering that module's sub-topic.
- Respect the lesson-count instruction for each module exactly as given.
- Do not invent quiz, assignment, or content fields — titles only.
"""


def generate_outline(
    topic: str,
    audience: str,
    num_modules: int,
    lesson_count_instruction: str,
) -> dict:
    """
    `lesson_count_instruction` is a pre-formatted natural-language
    instruction (e.g. "exactly 4 lessons", "at least 3 lessons", or
    "between 3 and 6 lessons, using your judgement on how much depth
    each module's sub-topic needs") — built by the view from whichever
    lesson-count mode the admin chose, so this client stays agnostic to
    that logic and just relays the instruction.
    """
    client = OpenAI(api_key=settings.OPENAI_API_KEY)
    user_prompt = (
        f"Topic: {topic}\n"
        f"Audience: {audience or 'general corporate employees'}\n"
        f"Number of modules: {num_modules}\n"
        f"Lessons per module: {lesson_count_instruction}"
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
    return json.loads(raw)
