"""Grade rules applied in code after the model has marked each criterion.

The model never decides the overall grade. It marks criteria; this module derives
the overall and applies the instructors' hard rules, recording every adjustment
as a flag so the instructor can see why.
"""

from __future__ import annotations


def derive_overall(profile: dict, marks: dict[str, str]) -> dict:
    """Return {"overall": str, "score": float|None, "detail": str}."""
    ov = profile["overall"]
    levels = profile["levels"]
    failing = profile["failing_level"]
    keys = [c["key"] for c in profile["criteria"]]
    values = [marks.get(k) for k in keys]

    if ov["type"] == "es729_rule":
        top, mid, low = ov.get("grades", ["High Pass", "Pass", "Resubmit"])
        best = levels[0]
        if failing in values:
            return {"overall": low, "score": None, "detail": "a criterion is at Resubmit"}
        n_best = sum(1 for v in values if v == best)
        key_crit = ov.get("key_criteria", [])
        if n_best >= 5:
            return {"overall": top, "score": None, "detail": f"{n_best} of {len(keys)} at {best}"}
        if n_best == 4 and all(marks.get(k) == best for k in key_crit):
            return {"overall": top, "score": None,
                    "detail": f"4 at {best} including {', '.join(key_crit)}"}
        return {"overall": mid, "score": None, "detail": f"{n_best} of {len(keys)} at {best}"}

    if ov["type"] == "weighted":
        pts = ov.get("level_points") or {}
        weights = {c["key"]: c.get("weight", 0) for c in profile["criteria"]}
        total_w = sum(weights.values()) or 1
        if pts and all(pts.get(l) is not None for l in levels):
            score = sum(weights[k] * float(pts[marks[k]]) for k in keys if marks.get(k) in pts)
            score = round(score / total_w, 1)
            return {"overall": f"{score}", "score": score, "detail": "weighted by rubric percentages"}
        mix = ", ".join(f"{sum(1 for v in values if v == l)} {l}" for l in levels)
        return {"overall": mix, "score": None,
                "detail": "points per level not set; showing the mix of levels"}

    return {"overall": "", "score": None, "detail": ""}


def apply_hard_rules(profile: dict, marks: dict[str, str], metrics: dict, late: bool) -> tuple[dict, list[str]]:
    """Mutates a copy of marks per the profile's rules. Returns (marks, flags)."""
    marks = dict(marks)
    flags: list[str] = []
    rules = profile.get("rules", {})
    failing = profile["failing_level"]

    cc = profile.get("citation_criterion")
    if rules.get("no_citations_fails") and cc and not metrics.get("has_citations", True):
        if marks.get(cc) != failing:
            flags.append(f"No citations, footnotes or reference list found: "
                         f"{cc.replace('_', ' ')} set to {failing} (instructor rule).")
        marks[cc] = failing

    for hit in metrics.get("canary_hits", []):
        pos = hit.get("in_planted_position")
        where = f"paragraph {', '.join(map(str, hit['paragraphs']))}"
        flags.append(
            f"Prompt-injection word '{hit['word']}' found in {where}"
            + (" (the planted position)" if pos else "")
            + ". Possible unedited AI output: instructor rule is a full letter grade deduction. "
              "Check before releasing."
        )
    return marks, flags


def finalize(profile: dict, marks: dict[str, str], metrics: dict, late: bool) -> dict:
    marks, flags = apply_hard_rules(profile, marks, metrics, late)
    result = derive_overall(profile, marks)
    rules = profile.get("rules", {})
    ov = profile["overall"]
    if late and rules.get("late_blocks_top_grade") and ov["type"] == "es729_rule":
        top, mid, _ = ov.get("grades", ["High Pass", "Pass", "Resubmit"])
        if result["overall"] == top:
            result["overall"] = mid
            result["detail"] += "; late, so not eligible for " + top
            flags.append(f"Submitted late: capped at {mid} (late work is not eligible for {top}).")
    return {"marks": marks, "overall": result["overall"], "score": result["score"],
            "overall_detail": result["detail"], "rule_flags": flags}


def overall_after_edit(profile: dict, marks: dict[str, str], late: bool) -> dict:
    """Recompute the overall when the instructor changes marks. Their marks are final; only
    the decision rule and the late cap apply."""
    result = derive_overall(profile, marks)
    ov = profile["overall"]
    if late and profile.get("rules", {}).get("late_blocks_top_grade") and ov["type"] == "es729_rule":
        top, mid, _ = ov.get("grades", ["High Pass", "Pass", "Resubmit"])
        if result["overall"] == top:
            result["overall"] = mid
            result["detail"] += "; late, so not eligible for " + top
    return result
