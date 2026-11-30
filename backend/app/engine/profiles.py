"""Rubric profiles.

A profile describes one assignment's rubric: its criteria, the mark levels, how the
overall grade is derived, and the hard rules applied in code after the model has
marked each criterion. Profiles are stored as JSON in the database so instructors
can add new ones (for example ES729 Assignment 4) without a code change. The two
below are seeded on first start.
"""

from __future__ import annotations

ES729_EMAIL_MEMO = {
    "id": "es729-email-memo",
    "name": "ES729 Email Memo (High Pass / Pass / Resubmit)",
    "course": "ES729",
    "levels": ["Excellent", "Good", "Resubmit"],
    "failing_level": "Resubmit",
    "overall": {
        "type": "es729_rule",
        "grades": ["High Pass", "Pass", "Resubmit"],
        "key_criteria": ["inductive_structure", "evidence"],
    },
    "citation_criterion": "evidence",
    "voice": "es729",
    "word_target": 500,
    "tolerance": 0.10,
    "criteria": [
        {
            "key": "subject_line",
            "label": "Subject Line",
            "descriptors": {
                "Excellent": "Subject line clearly and concisely explains content of email",
                "Good": "Subject line clearly explains content of email",
                "Resubmit": "Subject line is missing, is too wordy, or ambiguous",
            },
            "guidance": (
                "Never a gate. Default to Good (about four times in five). Excellent only when "
                "the line carries the actual takeaway or the number of actions, not just the topic. "
                "Resubmit essentially never; note a missing or bloated subject line in feedback instead."
            ),
        },
        {
            "key": "introduction",
            "label": "Introduction with Main Idea",
            "descriptors": {
                "Excellent": "A fully formed, significant, and clear main idea is given in introduction; a clear roadmap for the email is given",
                "Good": "A main idea is provided in the first paragraph",
                "Resubmit": "Missing main idea in the first paragraph",
            },
            "guidance": (
                "The introduction should open with a one-sentence synthesis of the whole memo, then "
                "preview the specific points. Main idea plus roadmap = Excellent. An intro that "
                "describes the task ('I reviewed X') instead of asserting a position is Good at best."
            ),
        },
        {
            "key": "headlines",
            "label": "Headlines",
            "descriptors": {
                "Excellent": "Content-rich headlines clearly and fully synthesize the content of each section, including the why and/or the how",
                "Good": "Headlines express the 'so what' of each section",
                "Resubmit": "Labels, e.g. 'Product' or 'Marketing'; headlines are not parallel in structure",
            },
            "guidance": "Topic labels are Resubmit. No headline is needed on the conclusion of a short memo.",
        },
        {
            "key": "inductive_structure",
            "label": "Inductive structure",
            "descriptors": {
                "Excellent": "3-5 independent, high-impact categories that cover a broad set of findings",
                "Good": "3-5 independent categories",
                "Resubmit": "Overlapping categories; not in inductive structure",
            },
            "guidance": (
                "Failure mode #1: one section per competitor is a catalogue, not a synthesis (Resubmit). "
                "Also Resubmit: overlapping categories, findings-then-recommendations split, sections "
                "that are recommendations rather than synthesized findings. Wanted shape: claim, "
                "evidence, evidence, implication, per category."
            ),
        },
        {
            "key": "evidence",
            "label": "Evidence",
            "descriptors": {
                "Excellent": "4-5 pieces of specific evidence to support each category; several high-quality sources",
                "Good": "3 pieces of sufficiently specific evidence to support each category; a few high-quality sources",
                "Resubmit": "Only 1-2 pieces of evidence to support each category; missing high-quality sources; evidence is general",
            },
            "guidance": (
                "Failure mode #2. Count specific datapoints per section. Evidence that is present but "
                "parked in parentheses instead of argued from caps the mark at Good. Strict criterion: "
                "it splits evenly between Excellent and Good."
            ),
        },
        {
            "key": "writing_style",
            "label": "Writing style",
            "descriptors": {
                "Excellent": "Well-written: clear, concise, compelling; action-oriented executive tone; clear introduction and conclusion; easy to follow format",
                "Good": "Well-written; has introduction and conclusion; easy to follow format",
                "Resubmit": "Excessive bulleting (outline without transitions); missing conclusion (abrupt end); wordy, unclear, passive",
            },
            "guidance": (
                "Carries the most Resubmits. Visible mechanical failure is Resubmit: leftover markdown, "
                "run-ons, fused words, pasted source text, template scaffolding, roughly double the "
                "target length. When marking Resubmit, quote the offending sentence."
            ),
        },
    ],
    "rules": {
        "late_blocks_top_grade": True,
        "no_citations_fails": True,
        "canaries": [],
    },
}

INDUCTIVE_MEMO = {
    "id": "inductive-memo",
    "name": "Inductive Memo (Below / Meets / Exceeds, weighted)",
    "course": "SM275 / ES730",
    "levels": ["Exceeds", "Meets", "Below"],
    "failing_level": "Below",
    "overall": {
        "type": "weighted",
        # Points per level are not yet confirmed by the instructors; leave null
        # and the overall shows the weighted level mix instead of a number.
        "level_points": {"Exceeds": None, "Meets": None, "Below": None},
    },
    "citation_criterion": "support_outside_research",
    "voice": "generic",
    "word_target": 500,
    "tolerance": 0.10,
    "criteria": [
        {
            "key": "inductive_structure", "label": "Inductive Structure", "weight": 10,
            "descriptors": {
                "Below": "0-2 or more than 5 categories; a category depends on others; categories at different levels of abstraction",
                "Meets": "3-5 supporting categories, each independent, all at the same level of abstraction",
                "Exceeds": "Meets, plus categories and supporting points presented clearly as a hierarchy of understanding",
            },
        },
        {
            "key": "synthesis", "label": "Synthesis (Main Idea)", "weight": 10,
            "descriptors": {
                "Below": "Main idea missing from introduction and/or subject line, not a claim, or only a summary",
                "Meets": "Main idea in the introduction and subject line, framed as a claim that synthesizes the memo",
                "Exceeds": "Meets, plus a clear claim fitted to the question asked, synthesizing the full discussion; topic sentences synthesize each paragraph",
            },
            "guidance": "Synthesis refers primarily to the main idea in the introduction: a one-sentence synthesis of the entire paper, followed by the specific points to be expanded upon.",
        },
        {
            "key": "audience", "label": "Audience's Needs", "weight": 10,
            "descriptors": {
                "Below": "Does not anticipate or address the audience's specific needs; persuasion would not succeed",
                "Meets": "Responds to the problem posed by the audience; persuasion would find some success",
                "Exceeds": "Meets, plus responds directly to the key concerns stated or implied by the audience's question and role",
            },
        },
        {
            "key": "subject_headlines", "label": "Subject Line and Headlines", "weight": 20,
            "descriptors": {
                "Below": "Subject line or headlines missing, not claims, too brief or long, or only summaries",
                "Meets": "Subject line and headlines are claims framed as conclusions",
                "Exceeds": "Meets, plus subject line synthesizes the full document and headlines synthesize each category",
            },
        },
        {
            "key": "support_outside_research", "label": "Support from Outside Research (Sources, Citations)", "weight": 10,
            "descriptors": {
                "Below": "Low-quality or low-credibility sources; a category has 0-2 sources; citations missing or incomplete",
                "Meets": "Credible sources; at least 3 distinct sources per category; cited to course requirements",
                "Exceeds": "Meets, plus high-quality, highly credible sources that add significant credibility; flawless citation format",
            },
            "guidance": "Company blogs and opinion pieces are weak sources; data beats opinion. Worksheet or issue-tree codes with no key are not citations.",
        },
        {
            "key": "integration_outside_research", "label": "Integration of Outside Research (Evidence)", "weight": 20,
            "descriptors": {
                "Below": "A category has fewer than 3 supporting points, or evidence does not support the category's headline",
                "Meets": "Each category has 3-5 supporting points that support its headline",
                "Exceeds": "Meets, plus categories show the validity of the main idea and every piece of evidence directly supports its point",
            },
        },
        {
            "key": "five_cs", "label": "The 5 Cs, Introduction/Conclusion and Logistics", "weight": 20,
            "descriptors": {
                "Below": "Language does not follow the 5 Cs; introduction or conclusion missing, unprofessional, or wrong length; below Questrom document standards",
                "Meets": "Language follows the 5 Cs; professional, concise introduction and conclusion; meets most document standards",
                "Exceeds": "Meets, plus language exemplifies the 5 Cs; introduction and conclusion frame the argument; meets all document standards",
            },
            "guidance": "Exceeds cannot read as unedited AI output. Note the craft problem; never allege cheating.",
        },
    ],
    "rules": {
        "late_blocks_top_grade": False,
        "no_citations_fails": True,
        "canaries": [],
    },
}

SEED_PROFILES = [ES729_EMAIL_MEMO, INDUCTIVE_MEMO]


def validate_profile(p: dict) -> list[str]:
    """Return a list of problems; empty means the profile is usable."""
    errs = []
    for k in ("id", "name", "levels", "failing_level", "criteria", "overall"):
        if k not in p:
            errs.append(f"missing '{k}'")
    if errs:
        return errs
    if p["failing_level"] not in p["levels"]:
        errs.append("failing_level must be one of levels")
    keys = set()
    for c in p["criteria"]:
        if "key" not in c or "label" not in c:
            errs.append("every criterion needs key and label")
            continue
        if c["key"] in keys:
            errs.append(f"duplicate criterion key {c['key']}")
        keys.add(c["key"])
    if p["overall"].get("type") not in ("es729_rule", "weighted", "none"):
        errs.append("overall.type must be es729_rule, weighted or none")
    cc = p.get("citation_criterion")
    if cc and cc not in keys:
        errs.append("citation_criterion must name a criterion key")
    for can in p.get("rules", {}).get("canaries", []):
        if not can.get("word"):
            errs.append("each canary needs a word")
    return errs
