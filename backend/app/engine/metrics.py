"""Deterministic writing metrics.

Everything here is computed in code so the numbers are the same on every run and
never depend on the model. Citations are stripped before style metrics are
measured, as the instructors asked.
"""

from __future__ import annotations

import re


# --- citation handling ---------------------------------------------------

_CITE_PATTERNS = [
    re.compile(r"\[(?:\d{1,3}(?:\s*[-,]\s*\d{1,3})*|[^\]]{1,40}?\d{4}[^\]]*)\]"),  # [1], [2-4], [Smith 2020]
    re.compile(r"\((?:[A-Z][^()]{0,60}?,?\s(?:19|20)\d{2}[a-z]?(?:;[^()]*)?)\)"),  # (Smith, 2020)
    re.compile(r"\((?:\d{1,3}(?:\s*,\s*\d{1,3})*)\)"),  # (1), (2, 3)
    re.compile(r"\(\s*(?:source|see|via)\s*:[^)]*\)", re.I),
    re.compile(r"https?://\S+|www\.\S+"),
]
# a footnote marker glued to a word or punctuation: "growth.12" / "share12 "
_FOOTNOTE_MARK = re.compile(r"(?<=[a-z\.,;:%\)\"”])\d{1,2}(?=\s|$)")


def count_intext_citations(text: str) -> int:
    n = 0
    for pat in _CITE_PATTERNS[:4]:
        n += len(pat.findall(text))
    n += len(_CITE_PATTERNS[4].findall(text))
    return n


def strip_citations(text: str) -> str:
    out = text
    for pat in _CITE_PATTERNS:
        out = pat.sub("", out)
    out = _FOOTNOTE_MARK.sub("", out)
    return re.sub(r"[ \t]{2,}", " ", out)


# --- sentences and passive voice ----------------------------------------

_ABBREV = re.compile(r"\b(e\.g|i\.e|etc|vs|Mr|Ms|Mrs|Dr|Inc|Co|Corp|Ltd|U\.S|approx)\.", re.I)
_SENT_SPLIT = re.compile(r"(?<=[.!?])[\"”']?\s+(?=[A-Z0-9\"“])")

_BE = r"(?:am|is|are|was|were|be|been|being|is\s+not|are\s+not|was\s+not|were\s+not|isn't|aren't|wasn't|weren't)"
_IRREGULAR = (
    "built|bought|brought|caught|chosen|done|driven|drawn|eaten|fallen|felt|found|given|gone|"
    "grown|held|hidden|hit|kept|known|laid|led|left|lent|lost|made|meant|met|paid|put|read|run|"
    "said|seen|sent|set|shown|shut|sold|spent|spoken|stolen|struck|taken|taught|thought|told|"
    "understood|won|worn|written|hurt|cut|begun|broken|forgotten|frozen|ridden|risen|shaken|"
    "beaten|bitten|blown|flown|known|thrown|undertaken|overtaken|withdrawn"
)
_PASSIVE = re.compile(
    rf"\b{_BE}\s+(?:\w+ly\s+)?(?:\w+ed|{_IRREGULAR})\b", re.I
)
# "is interested", "are based" etc. are still passive in form; we count form, as
# readability tools do, and say so in the UI.


def split_sentences(text: str) -> list[str]:
    protected = _ABBREV.sub(lambda m: m.group(0).replace(".", "<DOT>"), text)
    sentences = []
    for block in re.split(r"\n+", protected):
        block = block.strip()
        if not block:
            continue
        for s in _SENT_SPLIT.split(block):
            s = s.replace("<DOT>", ".").strip()
            if len(s.split()) >= 3:
                sentences.append(s)
    return sentences


def passive_sentences(sentences: list[str]) -> list[str]:
    return [s for s in sentences if _PASSIVE.search(s)]


def style_metrics(body_text: str) -> dict:
    clean = strip_citations(body_text)
    sentences = split_sentences(clean)
    words = [w for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-]*", clean)]
    passive = passive_sentences(sentences)
    n_sent = len(sentences) or 1
    grade = fk_grade(words, len(sentences))
    return {
        "sentences": len(sentences),
        "words_measured": len(words),
        "avg_words_per_sentence": round(len(words) / n_sent, 1),
        "passive_pct": round(100 * len(passive) / n_sent, 1),
        "passive_examples": passive[:5],
        "grade_level": grade,
        "long_sentences": [s for s in sentences if len(s.split()) > 35][:5],
    }


# --- readability ----------------------------------------------------------

def count_syllables(word: str) -> int:
    """Heuristic English syllable count (no dictionary download needed)."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = re.findall(r"[aeiouy]{1,2}", w)
    return max(1, len(groups))


def fk_grade(words: list[str], n_sentences: int) -> float:
    """Flesch-Kincaid grade level."""
    if not words or not n_sentences:
        return 0.0
    syl = sum(count_syllables(w) for w in words)
    g = 0.39 * (len(words) / n_sentences) + 11.8 * (syl / len(words)) - 15.59
    return round(max(g, 0.0), 1)


# --- prompt-injection canaries -------------------------------------------

def _paragraphs(body_text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n+", body_text) if p.strip()]


def check_canaries(body_text: str, canaries: list[dict]) -> list[dict]:
    """
    A canary is {"word": "lighthouse", "where": "last_paragraph" | "paragraph:3" | "anywhere"}.
    Returns hits with where they were found. A hit is a flag for the instructor,
    never an automatic penalty.
    """
    paras = _paragraphs(body_text)
    hits = []
    for c in canaries or []:
        word = c.get("word", "").strip()
        if not word:
            continue
        pat = re.compile(rf"\b{re.escape(word)}\w*\b", re.I)
        where = c.get("where", "anywhere")
        found_in = [i + 1 for i, p in enumerate(paras) if pat.search(p)]
        if not found_in:
            continue
        expected = None
        if where == "last_paragraph":
            expected = len(paras)
        elif where.startswith("paragraph:"):
            try:
                expected = int(where.split(":", 1)[1])
            except ValueError:
                expected = None
        hits.append({
            "word": word,
            "paragraphs": found_in,
            "in_planted_position": expected in found_in if expected else None,
        })
    return hits


# --- citations present at all? ------------------------------------------

def has_any_citation(signals: dict, body_text: str) -> bool:
    return bool(
        signals.get("footnote_count")
        or signals.get("has_reference_list")
        or signals.get("hyperlink_count")
        or count_intext_citations(body_text)
    )


def compute(signals: dict, canaries: list[dict] | None = None) -> dict:
    body = signals.get("full_text", "")
    m = style_metrics(body)
    m["intext_citations"] = count_intext_citations(body)
    m["footnotes"] = signals.get("footnote_count", 0)
    m["has_reference_list"] = bool(signals.get("has_reference_list"))
    m["has_citations"] = has_any_citation(signals, body)
    m["canary_hits"] = check_canaries(body, canaries or [])
    return m
