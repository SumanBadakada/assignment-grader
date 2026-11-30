"""Builds the system prompt and the grading tool schema for one rubric profile."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ASSETS = Path(__file__).parent / "assets"


@lru_cache(maxsize=None)
def _asset(name: str) -> str:
    p = ASSETS / name
    return p.read_text(encoding="utf-8") if p.exists() else ""


GENERIC_VOICE = """\
Write feedback as a draft for the instructor, who edits it before it reaches the student.

Shape by result:
- Top mark: short and warm. Name what works. At most one forward-looking note.
- Middle: affirm explicitly, say no revision is needed if that applies, then one to three
  specific notes for next time.
- Failing a criterion: acknowledge what works, say clearly what must be fixed, give a
  numbered list, and for each item quote the student's own sentence and show a repaired
  version.

Always address the student by first name. Be specific, plain and kind. No em-dashes.
Never compare the student with classmates. Never allege AI use or cheating; describe the
craft problem instead.
"""


def system_prompt(profile: dict) -> str:
    levels = profile["levels"]
    lines = [
        "You are a grading assistant for a Boston University Questrom communications course.",
        "You draft rubric marks and feedback for ONE student memo at a time. The instructor "
        "reviews and edits everything before release. Grade only the memo in the user message; "
        "never refer to any other student or memo.",
        "",
        f"# Rubric: {profile['name']}",
        f"Mark levels, best to worst: {', '.join(levels)}.",
        "",
    ]
    for c in profile["criteria"]:
        w = f" ({c['weight']}%)" if c.get("weight") else ""
        lines.append(f"## {c['label']}{w}  [key: {c['key']}]")
        for lvl in levels:
            d = c.get("descriptors", {}).get(lvl)
            if d:
                lines.append(f"- {lvl}: {d}")
        if c.get("guidance"):
            lines.append(f"Guidance: {c['guidance']}")
        lines.append("")
    if profile.get("extra_guidance"):
        lines += ["# Instructor notes for this assignment", profile["extra_guidance"], ""]

    lines += [
        "# How to mark",
        "1. Read the whole memo before marking anything.",
        "2. For every criterion, pick one level and copy one short line VERBATIM from the memo "
        "that justifies it (evidence_quote). If no line fits, quote the closest one and say why "
        "in the rationale.",
        "3. For each body category (section), count the specific pieces of evidence and the "
        "distinct sources, and judge whether the evidence actually supports that section's headline.",
        "4. Say whether any categories overlap.",
        "5. Do not compute an overall grade. Code does that from your marks.",
        "6. The mechanical metrics given with the memo were computed by code. Trust them over "
        "your own counting of words or sentences.",
        "7. Put anything the instructor should decide in flags: likely unedited AI formatting "
        "(describe the craft issue, never allege cheating), wrong audience or task, borderline "
        "marks, personal content.",
        "",
    ]
    if profile.get("voice") == "es729":
        lines += [
            "# Calibration and diagnostics (from the instructor's own past grading)",
            _asset("rubric.md"),
            "",
            "# Feedback voice",
            _asset("voice-guide.md"),
            "",
            "# The instructor's reusable comment lines (category,snippet)",
            _asset("snippets.csv"),
            "",
            "Address the student by first name.",
        ]
    else:
        lines += ["# Feedback voice", GENERIC_VOICE]
    return "\n".join(lines)


def grading_tool(profile: dict) -> dict:
    keys = [c["key"] for c in profile["criteria"]]
    return {
        "name": "record_grade",
        "description": "Record the rubric marks, per-category evidence analysis and draft feedback for this one memo.",
        "input_schema": {
            "type": "object",
            "properties": {
                "criteria": {
                    "type": "array",
                    "description": f"Exactly one entry per criterion key: {', '.join(keys)}",
                    "items": {
                        "type": "object",
                        "properties": {
                            "key": {"type": "string", "enum": keys},
                            "mark": {"type": "string", "enum": profile["levels"]},
                            "evidence_quote": {"type": "string", "description": "A line copied verbatim from the memo"},
                            "rationale": {"type": "string", "description": "One or two sentences"},
                        },
                        "required": ["key", "mark", "evidence_quote", "rationale"],
                    },
                },
                "categories": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "headline": {"type": "string"},
                            "evidence_count": {"type": "integer"},
                            "unique_sources": {"type": "integer"},
                            "relevance": {"type": "string", "enum": ["strong", "partial", "weak"]},
                            "note": {"type": "string"},
                        },
                        "required": ["headline", "evidence_count", "unique_sources", "relevance"],
                    },
                },
                "main_idea": {"type": "string", "description": "The memo's main idea as the student stated it, quoted; empty if none"},
                "structure_overlap": {"type": "string", "description": "Which categories overlap and how, or 'none'"},
                "feedback": {"type": "string", "description": "Draft feedback in the instructor's voice, addressed to the student's first name"},
                "confidence": {"type": "string", "enum": ["High", "Medium", "Low"]},
                "flags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["criteria", "categories", "main_idea", "structure_overlap", "feedback", "confidence", "flags"],
        },
    }


def user_message(sub: dict, run: dict, metrics: dict) -> str:
    sig = sub.get("signals", {})
    first = sub.get("first_name") or ""
    meta = {
        "student_first_name": first,
        "section": run.get("section", ""),
        "assignment": run.get("assignment_name", ""),
        "word_count": sig.get("word_count"),
        "word_target": run.get("word_target"),
        "late_status": sub.get("late_status"),
        "subject_line": sig.get("subject_line"),
        "detected_headlines": sig.get("headlines", []),
        "headlines_naming_entities": sig.get("entity_named_headlines", []),
        "footnotes": sig.get("footnote_count"),
        "has_reference_list": sig.get("has_reference_list"),
        "metrics": {k: v for k, v in metrics.items() if k not in ("passive_examples", "long_sentences")},
        "format_note": sig.get("format_note", ""),
    }
    entities = run.get("entities") or []
    parts = [
        "Grade this memo. Metadata and mechanical signals (computed by code):",
        json.dumps(meta, indent=1, default=str),
    ]
    if entities:
        parts.append(f"Companies students were asked to analyse: {', '.join(entities)}")
    if run.get("instructions"):
        parts.append(f"Instructor notes for this run: {run['instructions']}")
    parts += ["", "<memo>", sig.get("full_text", ""), "</memo>"]
    return "\n".join(parts)
