"""Grades one submission with one Anthropic API call.

One memo per call is deliberate: batching several memos in one context is what let
comments about one student leak into another's feedback.
"""

from __future__ import annotations

import re
import time

from . import metrics as metrics_mod
from . import prompts, rules


class GradingError(RuntimeError):
    pass


def _norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def quote_in_memo(quote: str, memo: str) -> bool:
    """True when the quote really comes from this memo (guards against cross-contamination)."""
    q = _norm(quote)
    if not q:
        return False
    m = _norm(memo)
    if q in m:
        return True
    # tolerate light trimming: accept if a 6-word window of the quote appears
    words = q.split()
    if len(words) < 6:
        return False
    return any(" ".join(words[i:i + 6]) in m for i in range(len(words) - 5))


def _extract_tool_input(resp) -> dict:
    for block in resp.content:
        if getattr(block, "type", None) == "tool_use" and block.name == "record_grade":
            return block.input
    raise GradingError("model did not return a grade")


def _check(profile: dict, data: dict) -> list[str]:
    errs = []
    keys = {c["key"] for c in profile["criteria"]}
    got = {c.get("key") for c in data.get("criteria", [])}
    if keys - got:
        errs.append(f"missing criteria: {sorted(keys - got)}")
    for c in data.get("criteria", []):
        if c.get("mark") not in profile["levels"]:
            errs.append(f"bad mark {c.get('mark')!r} for {c.get('key')}")
    if not (data.get("feedback") or "").strip():
        errs.append("empty feedback")
    return errs


def grade_submission(client, model: str, profile: dict, run: dict, sub: dict,
                     max_attempts: int = 3) -> dict:
    """
    sub: {"signals": {...}, "first_name": str, "late_status": str, ...}
    Returns a dict ready to store on the submission.
    """
    sig = sub.get("signals") or {}
    if "_error" in sig:
        raise GradingError(sig["_error"])
    memo = sig.get("full_text", "")
    if not memo.strip():
        raise GradingError("no text could be extracted from this submission")

    m = metrics_mod.compute(sig, profile.get("rules", {}).get("canaries", []))
    system = [{"type": "text", "text": prompts.system_prompt(profile),
               "cache_control": {"type": "ephemeral"}}]
    tool = prompts.grading_tool(profile)
    user = prompts.user_message(sub, run, m)

    last_err = None
    data = None
    for attempt in range(max_attempts):
        try:
            resp = client.messages.create(
                model=model,
                max_tokens=4096,
                system=system,
                tools=[tool],
                tool_choice={"type": "tool", "name": "record_grade"},
                messages=[{"role": "user", "content": user}],
            )
            data = _extract_tool_input(resp)
            errs = _check(profile, data)
            if not errs:
                break
            last_err = "; ".join(errs)
            data = None
        except GradingError as e:
            last_err = str(e)
        except Exception as e:  # network, rate limit, overload
            last_err = f"{type(e).__name__}: {e}"
            time.sleep(min(2 ** attempt * 2, 20))
    if data is None:
        raise GradingError(f"grading failed after {max_attempts} attempts: {last_err}")

    ai_marks = {c["key"]: c["mark"] for c in data["criteria"]}
    flags = list(data.get("flags") or [])
    confidence = data.get("confidence", "Medium")

    # every quote must come from this memo
    bad_quotes = [c["key"] for c in data["criteria"] if not quote_in_memo(c.get("evidence_quote", ""), memo)]
    if bad_quotes:
        flags.append("Quoted lines not found in this memo for: "
                     + ", ".join(k.replace("_", " ") for k in bad_quotes)
                     + ". Check these marks against the text.")
        confidence = "Low" if len(bad_quotes) > 1 else ("Medium" if confidence == "High" else confidence)

    late = str(sub.get("late_status", "")).startswith("Late")
    fin = rules.finalize(profile, ai_marks, m, late)
    flags += fin["rule_flags"]
    if fin["marks"] != ai_marks:
        confidence = "Medium" if confidence == "High" else confidence

    first = (sub.get("first_name") or "").strip()
    fb = data["feedback"].strip()
    if first and first.lower() not in fb[:200].lower():
        flags.append(f"Feedback does not open with the student's first name ({first}).")

    return {
        "ai_result": data,
        "metrics": m,
        "marks": fin["marks"],
        "overall": fin["overall"],
        "score": fin["score"],
        "overall_detail": fin["overall_detail"],
        "feedback": fb,
        "confidence": confidence,
        "flags": flags,
        "model": model,
    }
