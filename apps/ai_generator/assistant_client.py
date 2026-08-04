"""
Wraps the OpenAI call for the student-facing "AI Assistant" panel in the
lesson viewer — a handful of fixed quick actions on the current lesson's
content (or a specific paragraph the student selected), rather than an
open-ended chat. Keeping it to fixed actions (vs. free-form chat) keeps
cost and moderation surface small and predictable.
"""
import json

from django.conf import settings
from openai import OpenAI

_SCOPE_GUARD = (
    " Stay strictly within the lesson content given below — do not answer "
    "questions unrelated to it, do not fetch or reference external links, "
    "files, or resources, and do not perform any task other than what's "
    "asked here. If the given content is empty, nonsensical, or clearly "
    "not real lesson material, say so briefly instead of inventing content."
)

ACTION_PROMPTS = {
    "explain": (
        "Explain the following lesson content clearly and accurately, in a "
        "few short paragraphs. Assume the reader already has some context "
        "from the course but wants the idea explained more plainly."
        + _SCOPE_GUARD
    ),
    "example": (
        "Give one concrete, realistic, real-world example that illustrates "
        "the following lesson content. Keep it specific and practical, not "
        "abstract."
        + _SCOPE_GUARD
    ),
    "summarize": (
        "Summarize the following lesson content in 3-5 concise bullet "
        "points, capturing only the most important ideas."
        + _SCOPE_GUARD
    ),
    "eli5": (
        "Explain the following lesson content as simply as possible, as if "
        "to a complete beginner with no background in the subject. Use "
        "plain language and a simple analogy if it helps."
        + _SCOPE_GUARD
    ),
    "flashcards": (
        "Turn the following lesson content into 5-8 flashcards for study "
        "review. Respond with ONLY a JSON object of this exact shape (no "
        "markdown fences, no commentary): "
        '{"flashcards": [{"front": "question or term", "back": "answer or definition"}]}'
        + _SCOPE_GUARD
    ),
    "diagram": (
        "Look at the following lesson content and decide whether it "
        "genuinely lends itself to a diagram — a process flow, timeline, "
        "comparison table, or mind map. Purely narrative or opinion-based "
        "content with no real structure, sequence, or comparison usually "
        "does NOT. Do not force a diagram onto content that doesn't have "
        "one — say so instead."
        + _SCOPE_GUARD
        + "\n\n"
        "Respond with ONLY a JSON object of this exact shape (no markdown "
        "fences, no commentary):\n"
        '{"possible": true, "diagram_type": "flowchart|timeline|mindmap|comparison", '
        '"reason": "one short sentence", "mermaid_code": "valid Mermaid syntax"}\n'
        "If a diagram would NOT genuinely help, respond instead with:\n"
        '{"possible": false, "reason": "one short sentence explaining why", "mermaid_code": ""}\n'
        "When possible is true, mermaid_code must be syntactically valid "
        "Mermaid — use 'graph TD' for flowcharts/mindmaps, 'timeline' for "
        "timelines. Keep it to a reasonable size (under 15 nodes)."
    ),
    "translate": (
        "Translate the following lesson content into {language}. Preserve "
        "meaning and tone; do not summarize or shorten it. Respond with "
        "only the translated text, nothing else."
        + _SCOPE_GUARD
    ),
}

# Actions whose result is itself a JSON object to parse (vs. plain text).
_JSON_ACTIONS = {"flashcards", "diagram"}


def ask_lesson_assistant(
    lesson_title: str, content: str, action: str, target_language: str | None = None
) -> dict:
    """
    `action` must be one of ACTION_PROMPTS' keys — validated by the view
    before this is called. `target_language` is required for "translate"
    and ignored otherwise.

    Returns:
    - {"result": "..."} for explain/example/summarize/eli5/translate
    - {"flashcards": [...]} for "flashcards"
    - {"diagram": {"possible": bool, "diagram_type": str, "reason": str,
       "mermaid_code": str}} for "diagram" — always returned even when
       possible is False, so the frontend can show the reason instead of
       silently failing or forcing irrelevant output.
    """
    client = OpenAI(api_key=settings.OPENAI_API_KEY)
    instruction = ACTION_PROMPTS[action]
    if action == "translate":
        instruction = instruction.format(language=target_language or "the requested language")

    user_prompt = f"Lesson: {lesson_title}\n\nContent:\n{content}"

    kwargs = {
        "model": "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.6,
    }
    if action in _JSON_ACTIONS:
        kwargs["response_format"] = {"type": "json_object"}

    response = client.chat.completions.create(**kwargs)
    raw = response.choices[0].message.content

    if action == "flashcards":
        parsed = json.loads(raw)  # ValueError bubbles up to the view on malformed JSON
        return {"flashcards": parsed.get("flashcards", [])}
    if action == "diagram":
        parsed = json.loads(raw)
        return {
            "diagram": {
                "possible": bool(parsed.get("possible")),
                "diagram_type": parsed.get("diagram_type", ""),
                "reason": parsed.get("reason", ""),
                "mermaid_code": parsed.get("mermaid_code", ""),
            }
        }
    return {"result": raw}
