#!/usr/bin/env python3
"""
intake.py - Stage 1 of the ES729 memo grading pipeline.

Reads a folder (or .zip) of student submissions, extracts the text and a set of
structural signals that map onto the rubric, and writes:

  <out>/submissions.json   machine-readable record for every submission
  <out>/packet_01.md ...   human/Claude-readable grading packets (batched)
  <out>/intake_report.txt  what was found, what needs attention

Usage:
  python3 intake.py --input SUBMISSIONS_DIR_OR_ZIP --out intake/ \
      --due "2025-09-14 12:01" --grace 60 \
      --words 500 --tolerance 0.10 \
      --entities "Claude,Gemini,Copilot,Perplexity,Llama,Grok,Mistral,DeepSeek" \
      --section B2 --batch 8 [--roster roster.csv]

--roster is optional. Use it when submission files are anonymised or numbered.
CSV with headers: file,full_name[,submitted]
  file        filename as it appears in the input folder (e.g. 7.docx)
  full_name   "Last, First Middle" - must match the Master Sheet exactly
  submitted   optional ISO timestamp, overrides anything parsed from the file

Nothing here assigns a grade. It only gathers evidence.
"""

import argparse
import csv
import json
import os
import re
import sys
import zipfile
from datetime import datetime, timedelta

try:
    import docx  # python-docx
except ImportError:
    sys.exit("python-docx is required:  pip install python-docx --break-system-packages")


# --------------------------------------------------------------------------
# filename / metadata parsing
# --------------------------------------------------------------------------

# Blackboard export convention:
#   <Assignment>_<username|Lastname Firstname>_attempt_YYYY-MM-DD-HH-MM-SS_<original>.docx
BB_ATTEMPT = re.compile(
    r"_attempt_(\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2})", re.I
)
BB_NAME = re.compile(r"^(?P<assign>.+?)_(?P<who>[^_]+)_attempt_", re.I)


def parse_blackboard_filename(fname):
    """Return (display_name_or_None, submitted_datetime_or_None)."""
    submitted = None
    m = BB_ATTEMPT.search(fname)
    if m:
        try:
            submitted = datetime.strptime(m.group(1), "%Y-%m-%d-%H-%M-%S")
        except ValueError:
            pass
    who = None
    m2 = BB_NAME.match(fname)
    if m2:
        who = m2.group("who").strip()
    return who, submitted


def parse_blackboard_txt(path):
    """Blackboard drops a .txt per student with Name / Date Submitted."""
    out = {}
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            body = fh.read()
    except OSError:
        return out
    m = re.search(r"^\s*Name:\s*(.+?)\s*$", body, re.M)
    if m:
        out["name_line"] = m.group(1).strip()
    m = re.search(r"Date Submitted:\s*(.+)", body)
    if m:
        out["submitted_raw"] = m.group(1).strip()
    return out


STOPWORDS = {"The","This","That","These","Those","Our","Their","However","Additionally",
    "Therefore","Moreover","Furthermore","While","Since","Although","Because","When","What",
    "With","From","Date","Subject","Group","Marketing","Director","General","Manager","Dear",
    "Hi","Best","Thanks","Sincerely","Regards","Product","Customer","Feedback","Research",
    "Report","Industry","January","February","March","April","May","June","July","August",
    "September","October","November","December","Please","Overall","First","Second","Third",
    "Finally","Instead","Given","Based","According","Recommendations","Summary","Conclusion",
    # research sources and their publishers are not competitors
    "IBISWorld","Mintel","Bazaarvoice","Nielsen","Circana","Statista","Euromonitor",
    "Terrier","Questrom","Boston","University","Business","School","Report","Rankings",
    "Qualitative","Comments","Analysis","Findings","Data","Survey","Reviews","Sales",
    # generic capitalised nouns that recur in this assignment family
    "Sausage","Sausages","Brats","Chorizo","Kielbasa","Andouille","Ground","Links",
    "Original","Recipe","Breakfast","Smoked","Cheddar","Customers","Consumers","Quality",
    "Competitor","Competitors","Taste","Price","Health","Healthiness","Variety",
    "Sustainability","International","Presence","Market","Share","Growth","Revenue"}


def detect_entities(records, floor=0.35):
    """
    Guess the competitor list from the submissions themselves.

    Asking the instructor for it is fine, but guessing wrongly is not: if the entity
    list is empty, the company-by-company structure check silently never fires, and
    that is the failure mode he cares most about. A proper noun that appears in a
    third or more of the memos is almost certainly a competitor being compared.
    """
    counts = {}
    for r in records:
        text = r["signals"].get("full_text", "")
        seen = set()
        for m in re.finditer(r"\b([A-Z][a-zA-Z]{3,})\b", text):
            w = m.group(1)
            if w in STOPWORDS:
                continue
            seen.add(w)
        for w in seen:
            counts[w] = counts.get(w, 0) + 1
    n = max(len(records), 1)
    ranked = sorted(((c, w) for w, c in counts.items() if c / n >= floor), reverse=True)
    # the subject company itself appears everywhere; it is not a competitor
    # candidates, not a verdict: the recipient's surname ranks as highly as a
    # competitor's, and only a reader can tell them apart
    return [(w, c) for c, w in ranked if c / n < 0.98][:8]


def select_attempts(entries, due, round_name, grace_minutes=0):
    """
    Students upload to the same Blackboard slot repeatedly: a draft before class,
    the graded version by the deadline, and (if asked) a resubmission weeks later.
    Picking the wrong one means grading a draft or re-grading work already marked.

    Rule, validated against the S26 X1 export:
      initial  -> the LAST attempt at or before the due date.
                  If every attempt is after the due date, the FIRST one (a late
                  submission, not a revision).
      resubmit -> the last attempt overall, but only if it is later than the one
                  the initial round used.

    entries: list of dicts with 'submitted' (datetime or None) and 'path'.
    """
    dated = [e for e in entries if e["submitted"]]
    if not dated:
        # no timestamps: fall back to the newest file on disk, and say so
        pick = max(entries, key=lambda e: os.path.getmtime(e["path"]))
        pick["attempt_note"] = "no timestamps available; chose most recently modified file"
        return pick
    dated.sort(key=lambda e: e["submitted"])

    if due is None:
        pick = dated[-1]
        pick["attempt_note"] = f"no due date given; chose latest of {len(dated)} attempts"
        return pick

    # the grace period applies here too: a file 30 seconds past the deadline is the
    # submission, not a late revision, and grading the earlier draft instead is wrong
    cutoff = due + timedelta(minutes=grace_minutes)
    on_or_before = [e for e in dated if e["submitted"] <= cutoff]
    initial = on_or_before[-1] if on_or_before else dated[0]

    if round_name == "resubmit":
        last = dated[-1]
        if last is initial:
            initial["attempt_note"] = (
                f"RESUBMIT ROUND: no attempt after the graded one "
                f"({initial['submitted']:%m/%d %H:%M}) - student has not resubmitted"
            )
            initial["missing_resubmit"] = True
            return initial
        last["attempt_note"] = (
            f"resubmission of {len(dated)} attempts; graded version was "
            f"{initial['submitted']:%m/%d %H:%M}"
        )
        return last

    later = [e for e in dated if e["submitted"] > cutoff]
    if later:
        # a file uploaded after the deadline may be a late FINAL (grade it, mark it
        # late) or a revision for the next round. Only the instructor knows which.
        initial["after_deadline"] = [f"{e['submitted']:%m/%d %H:%M}" for e in later]
    if len(dated) > 1:
        others = ", ".join(f"{e['submitted']:%m/%d %H:%M}" for e in dated if e is not initial)
        initial["attempt_note"] = f"chose {initial['submitted']:%m/%d %H:%M} of {len(dated)} attempts (also: {others})"
    return initial


def normalise_name(raw):
    """Coerce a name into 'Last, First' if it looks like 'First Last'."""
    if not raw:
        return ""
    raw = raw.strip()
    raw = re.sub(r"\s*\([^)]*\)\s*$", "", raw)  # strip trailing (username)
    if "," in raw:
        return raw
    parts = raw.split()
    if len(parts) >= 2:
        return f"{parts[-1]}, {' '.join(parts[:-1])}"
    return raw


# --------------------------------------------------------------------------
# docx reading
# --------------------------------------------------------------------------

SUBJECT_RE = re.compile(r"^\s*(subject|re|subject line)\s*[:\-]\s*(.+)$", re.I)
SALUTATION_RE = re.compile(r"^\s*(dear|hi|hello|hey|good (morning|afternoon))\b", re.I)
SIGNOFF_RE = re.compile(
    r"^\s*(best|best regards|regards|sincerely|thanks|thank you|warmly|cheers)\b[,.]?\s*$",
    re.I,
)
CONCLUSION_RE = re.compile(
    r"^\s*(conclusion|in conclusion|closing|summary|recap|next steps|takeaways?|key takeaways?)\b",
    re.I,
)
REFERENCES_RE = re.compile(r"^\s*(references|sources|works cited|citations|footnotes)\b", re.I)


def read_bb_textfield(path):
    """
    Blackboard lets students type the email straight into the submission box instead
    of attaching a file. That text lands in the attempt's .txt sidecar, as HTML,
    under "Submission Field:". Without this reader those students are invisible.
    """
    import html as _html
    with open(path, encoding="utf-8", errors="ignore") as fh:
        raw = fh.read()
    m = re.search(r"^Submission Field:\s*$(.*?)(?=^Comments:\s*$|^Files:\s*$|\Z)",
                  raw, re.S | re.M)
    if not m or not m.group(1).strip():
        return [], {"footnote_count": 0, "hyperlink_count": 0, "format_note": ""}
    body = m.group(1)

    links = len(re.findall(r"<a\s[^>]*href=", body, re.I))
    # block boundaries -> newlines, then one entry per resulting line
    body = re.sub(r"(?i)</(p|div|h[1-6]|li|tr)>", "\n", body)
    body = re.sub(r"(?i)<br\s*/?>", "\n", body)
    paras = []
    for block in body.split("\n"):
        if not block.strip():
            continue
        stripped = re.sub(r"<[^>]+>", "", block)
        text = _html.unescape(stripped).replace("\xa0", " ").strip()
        if not text:
            continue
        # a block whose visible text sits entirely inside <strong>/<b> is a headline
        bolded = " ".join(
            _html.unescape(re.sub(r"<[^>]+>", "", b)).strip()
            for b in re.findall(r"(?is)<(?:strong|b)\b[^>]*>(.*?)</(?:strong|b)>", block)
        ).strip()
        heading = bool(re.search(r"(?i)<h[1-6]\b", block))
        all_bold = heading or (bool(bolded) and bolded.rstrip(":.") == text.rstrip(":."))
        is_list = bool(re.search(r"(?i)<li\b", block))
        paras.append({"text": text, "style": "normal", "is_list": is_list,
                      "is_heading_style": heading, "all_bold": all_bold,
                      "font_pt": None, "words": len(text.split())})
    return paras, {"footnote_count": 0, "hyperlink_count": links,
                   "format_note": "Typed into the Blackboard submission box rather than "
                                  "attached as a file. Bold text is preserved; footnotes "
                                  "are not possible in this format, so judge sourcing from "
                                  "the text itself."}


def read_pdf(path):
    try:
        import pdfplumber
    except ImportError:
        raise RuntimeError("pip install pdfplumber (needed for PDF submissions)")
    paras = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for line in (page.extract_text() or "").split("\n"):
                if line.strip():
                    paras.append({"text": line.strip(), "style": "normal", "is_list": False,
                                  "is_heading_style": False, "all_bold": False,
                                  "font_pt": None, "words": len(line.split())})
    return paras, {"footnote_count": 0, "hyperlink_count": 0, "format_note":
                   "PDF: bold/heading formatting is not recoverable, so headline detection "
                   "is unreliable. Judge headlines from the text itself."}


def read_odt(path):
    with zipfile.ZipFile(path) as z:
        xml = z.read("content.xml").decode("utf-8", "ignore")
    notes = len(re.findall(r"<text:note\b", xml))
    xml = re.sub(r"<text:note\b.*?</text:note>", " ", xml, flags=re.S)
    xml = re.sub(r"</text:(p|h)>", "\n", xml)
    paras = []
    for line in re.sub(r"<[^>]+>", "", xml).split("\n"):
        line = line.strip()
        if line:
            paras.append({"text": line, "style": "normal", "is_list": False,
                          "is_heading_style": False, "all_bold": False,
                          "font_pt": None, "words": len(line.split())})
    return paras, {"footnote_count": notes, "hyperlink_count": 0,
                   "format_note": "ODT: formatting not parsed; headline detection unreliable."}


def read_docx(path):
    """Return a list of paragraph dicts and document-level flags."""
    d = docx.Document(path)
    paras = []
    for p in d.paragraphs:
        raw = p.text.strip()
        if not raw:
            continue
        style = ((p.style.name if p.style is not None else "") or "").strip()
        runs = [r for r in p.runs if r.text.strip()]
        all_bold = bool(runs) and all(bool(r.bold) for r in runs)
        try:
            size = runs[0].font.size.pt if runs and runs[0].font.size else None
        except Exception:
            size = None
        # Word keeps soft line breaks inside one paragraph, so a To/From/Date/Subject
        # block is often a single paragraph. Split it, or the subject line is invisible.
        for line in [l.strip() for l in raw.split("\n") if l.strip()]:
            paras.append(
                {
                    "text": line,
                    "style": style,
                    "is_list": style.lower().startswith("list") or style.lower() == "list paragraph",
                    "is_heading_style": style.lower().startswith("heading") or style.lower() == "title",
                    "all_bold": all_bold,
                    "font_pt": size,
                    "words": len(line.split()),
                }
            )

    flags = {"footnote_count": 0, "hyperlink_count": 0, "format_note": ""}
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if "word/footnotes.xml" in names:
                xml = z.read("word/footnotes.xml").decode("utf-8", "ignore")
                # ids 0 and 1 are the separator/continuation placeholders
                ids = re.findall(r'w:footnote[^>]*w:id="(-?\d+)"', xml)
                flags["footnote_count"] = len([i for i in ids if int(i) > 1])
            if "word/_rels/document.xml.rels" in names:
                rels = z.read("word/_rels/document.xml.rels").decode("utf-8", "ignore")
                flags["hyperlink_count"] = rels.count('TargetMode="External"')
    except Exception:
        pass
    return paras, flags


# --------------------------------------------------------------------------
# structural signal extraction
# --------------------------------------------------------------------------

def detect_headlines(paras):
    """
    A headline is a paragraph that opens a section. Detected by:
      - a Word heading style, or
      - an entirely-bold paragraph whose following paragraph is NOT bold, or
      - a short numbered line.

    Deliberately NO short-length requirement on bold headlines. The rubric's
    Excellent band rewards content-rich headlines that carry the why and the how,
    and those run long. An earlier version capped headlines at 14 words and so
    missed the strongest work in the sample entirely.
    """
    out = []
    for i, p in enumerate(paras):
        t = p["text"]
        short = p["words"] <= 14
        numbered = bool(re.match(r"^\s*(\d+[\.\):]|[IVX]+\.)\s+\S", t))
        nxt = paras[i + 1] if i + 1 < len(paras) else None
        bold_opener = p["all_bold"] and (nxt is None or not nxt["all_bold"]) and p["words"] <= 45
        looks_like = p["is_heading_style"] or bold_opener or (numbered and short)
        if not looks_like:
            continue
        if SUBJECT_RE.match(t) or SALUTATION_RE.match(t) or SIGNOFF_RE.match(t):
            continue
        if re.match(r"^\s*(to|from|re|cc|date)\s*:", t, re.I):
            continue
        if REFERENCES_RE.match(t):
            continue
        out.append({"index": i, "text": t, "words": p["words"]})
    return out


def parallelism_check(headlines):
    """Crude parallel-structure check on the first word's grammatical shape."""
    if len(headlines) < 2:
        return None
    firsts = []
    for h in headlines:
        t = re.sub(r"^\s*(\d+[\.\):]|[IVX]+\.)\s*", "", h["text"]).strip()
        firsts.append(t.split()[0] if t.split() else "")
    return {"first_words": firsts}


EVIDENCE_NUM = re.compile(r"(\d+(?:\.\d+)?\s?%|\$\s?\d|\b\d{2,}\b|\b\d+\s?(million|billion|out of)\b)", re.I)
QUOTE = re.compile(r"[\u201c\"][^\u201d\"]{12,}[\u201d\"]")
PAREN_CITE = re.compile(r"\((?:\d{1,3}(?:\s*,\s*\d{1,3})*)\)")
NAMED_SOURCE = re.compile(
    r"\b(survey|respondent|study|report|according to|research|data show|findings|reviews?)\b", re.I
)


def evidence_signals(body_text):
    return {
        "numeric_datapoints": len(EVIDENCE_NUM.findall(body_text)),
        "direct_quotes": len(QUOTE.findall(body_text)),
        "parenthetical_citations": len(PAREN_CITE.findall(body_text)),
        "source_language_mentions": len(NAMED_SOURCE.findall(body_text)),
    }


def section_split(paras, headlines):
    """Split the body into sections at each headline so evidence can be counted per section."""
    if not headlines:
        return []
    bounds = [h["index"] for h in headlines] + [len(paras)]
    sections = []
    for n, h in enumerate(headlines):
        chunk = paras[bounds[n] + 1: bounds[n + 1]]
        text = " ".join(p["text"] for p in chunk)
        sections.append(
            {
                "headline": h["text"],
                "words": sum(p["words"] for p in chunk),
                "bullets": sum(1 for p in chunk if p["is_list"]),
                "evidence": evidence_signals(text),
            }
        )
    return sections


READERS = {".docx": read_docx, ".docm": read_docx, ".pdf": read_pdf, ".odt": read_odt,
           ".txt": read_bb_textfield}


def analyse(path, entities):
    reader = READERS.get(os.path.splitext(path)[1].lower())
    if reader is None:
        raise RuntimeError(f"unsupported format {os.path.splitext(path)[1]}")
    paras, flags = reader(path)
    if not paras:
        return None

    subject, subject_source = "", "none found"
    for p in paras[:9]:
        m = SUBJECT_RE.match(p["text"])
        if m:
            subject, subject_source = m.group(2).strip(), "labeled"
            break
    if not subject and paras:
        t = paras[0]["text"]
        bare = (
            paras[0]["words"] <= 20
            and not SALUTATION_RE.match(t)
            and not re.match(r"^\s*(to|from|cc|date)\s*:", t, re.I)
            and not t.rstrip().endswith((".", "!", "?"))
        )
        if bare:
            subject, subject_source = t, "inferred from first line (not labeled 'Subject:')"

    # body = everything that isn't subject/salutation/signoff/references
    ref_start = next(
        (i for i, p in enumerate(paras) if REFERENCES_RE.match(p["text"])), len(paras)
    )
    body_paras = []
    for i, p in enumerate(paras[:ref_start]):
        t = p["text"]
        if SUBJECT_RE.match(t) or SALUTATION_RE.match(t) or SIGNOFF_RE.match(t):
            continue
        body_paras.append(p)

    body_text = "\n".join(p["text"] for p in body_paras)
    try:
        from wordcount import count as wc_count
        wc = wc_count(path)
        word_count = wc.get("counted", 0)
        word_count_detail = wc.get("excluded", {})
    except Exception:
        word_count = sum(p["words"] for p in body_paras)
        word_count_detail = {}

    headlines = detect_headlines(paras[:ref_start])
    sections = section_split(paras[:ref_start], headlines)

    # the professor's #1 failure mode: sections named after competitors
    entity_headlines = []
    for h in headlines:
        hit = [e for e in entities if e and re.search(rf"\b{re.escape(e)}\b", h["text"], re.I)]
        if hit:
            entity_headlines.append({"headline": h["text"], "entities": hit})

    intro = body_paras[0]["text"] if body_paras else ""
    intro_2 = " ".join(p["text"] for p in body_paras[:2])

    bullets = sum(1 for p in body_paras if p["is_list"])
    bullet_words = sum(p["words"] for p in body_paras if p["is_list"])

    has_conclusion = any(CONCLUSION_RE.match(p["text"]) for p in paras[:ref_start])
    has_references = ref_start < len(paras)

    return {
        "file": os.path.basename(path),
        "subject_line": subject,
        "subject_line_source": subject_source,
        "word_count": word_count,
        "word_count_excluded": word_count_detail,
        "format_note": flags.get("format_note", ""),
        "paragraph_count": len(body_paras),
        "intro_first_paragraph": intro,
        "intro_first_two_paragraphs": intro_2,
        "headline_count": len(headlines),
        "headlines": [h["text"] for h in headlines],
        "parallelism": parallelism_check(headlines),
        "entity_named_headlines": entity_headlines,
        "sections": sections,
        "bullet_paragraphs": bullets,
        "bullet_word_share": round(bullet_words / word_count, 3) if word_count else 0,
        "evidence_totals": evidence_signals(body_text),
        "footnote_count": flags["footnote_count"],
        "hyperlink_count": flags["hyperlink_count"],
        "has_conclusion_section": has_conclusion,
        "has_reference_list": has_references,
        "full_text": body_text,
    }


# --------------------------------------------------------------------------
# lateness
# --------------------------------------------------------------------------

def late_status(submitted, due, grace_minutes):
    if not submitted or not due:
        return "Unknown"
    if submitted <= due + timedelta(minutes=grace_minutes):
        return "On-time"
    delta = submitted - due
    hours = delta.total_seconds() / 3600
    if hours < 24:
        return f"Late {int(delta.total_seconds() // 3600)}h {int((delta.total_seconds() % 3600) // 60)}m"
    return f"Late {delta.days}d {int((delta.seconds // 3600))}h"


# --------------------------------------------------------------------------
# packet rendering
# --------------------------------------------------------------------------

def render_packet(records, index, total, cfg):
    L = []
    L.append(f"# Grading packet {index} of {total}")
    L.append("")
    L.append(f"Assignment: {cfg['assignment']}   Section: {cfg['section']}")
    L.append(f"Round: {cfg['round']}")
    L.append(f"Due: {cfg['due']}   Grace: {cfg['grace']} min   "
             f"Target length: {cfg['words']} words +/- {int(cfg['tolerance']*100)}%")
    L.append("")
    L.append("Signals below are mechanical counts, not judgements. Read the full text "
             "and use the signals to check yourself.")
    L.append("")
    for r in records:
        s = r["signals"]
        if "_error" in s:
            L.append(f"## {r['full_name'] or r['file']}: NOT READABLE ({s['_error']})")
            continue
        L.append("=" * 78)
        L.append(f"## {r['full_name'] or r['file']}   [{r['file']}]")
        L.append(f"Submitted: {r['submitted'] or 'unknown'}   Status: {r['late_status']}")
        if r.get("attempt_note"):
            L.append(f"Attempt: {r['attempt_note']}")
        if s.get("format_note"):
            L.append(f"NOTE: {s['format_note']}")
        wc = s["word_count"]
        lo = int(cfg["words"] * (1 - cfg["tolerance"]))
        hi = int(cfg["words"] * (1 + cfg["tolerance"]))
        band = "in range" if lo <= wc <= hi else ("UNDER" if wc < lo else "OVER")
        dropped = {k: v for k, v in (s.get("word_count_excluded") or {}).items() if v}
        extra = ("  excluding " + ", ".join(f"{k.replace('_',' ')} {v}" for k, v in dropped.items())) if dropped else ""
        L.append(f"Word count: {wc} ({band}; range {lo}-{hi}){extra}")
        L.append("")
        L.append("### Signals")
        L.append(f"- Subject line: {s['subject_line'] or '(NONE FOUND)'}  "
                 f"[{s['subject_line_source']}]")
        L.append(f"- Headlines ({s['headline_count']}): "
                 + ("; ".join(s["headlines"]) if s["headlines"] else "(NONE FOUND)"))
        if s["parallelism"]:
            L.append(f"- Headline opening words: {s['parallelism']['first_words']} "
                     f"(hint only - judge parallelism yourself)")
        if s["entity_named_headlines"]:
            names = ", ".join(
                f"'{e['headline']}' -> {'/'.join(e['entities'])}" for e in s["entity_named_headlines"]
            )
            L.append(f"- ** Headlines named after entities (possible company-by-company structure): {names}")
        ev = s["evidence_totals"]
        L.append(f"- Evidence totals: {ev['numeric_datapoints']} numeric, "
                 f"{ev['direct_quotes']} quoted passages, "
                 f"{ev['parenthetical_citations']} parenthetical cites, "
                 f"{s['footnote_count']} footnotes, {s['hyperlink_count']} links")
        if s["sections"]:
            L.append("- Evidence per section:")
            for sec in s["sections"]:
                e = sec["evidence"]
                L.append(f"    * {sec['headline'][:60]!r}: {sec['words']}w, "
                         f"{sec['bullets']} bullets, {e['numeric_datapoints']} numeric, "
                         f"{e['direct_quotes']} quotes")
        L.append(f"- Bullet paragraphs: {s['bullet_paragraphs']} "
                 f"({int(s['bullet_word_share']*100)}% of words)")
        L.append(f"- Conclusion section: {'yes' if s['has_conclusion_section'] else 'NO'}   "
                 f"Reference list: {'yes' if s['has_reference_list'] else 'no'}")
        L.append("")
        L.append("### Full text")
        L.append("```")
        L.append(s["full_text"])
        L.append("```")
        L.append("")
    return "\n".join(L)


# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", default="intake")
    ap.add_argument("--due", default="", help='"YYYY-MM-DD HH:MM"')
    ap.add_argument("--grace", type=int, default=60)
    ap.add_argument("--words", type=int, default=500)
    ap.add_argument("--tolerance", type=float, default=0.10)
    ap.add_argument("--entities", default="")
    ap.add_argument("--section", default="")
    ap.add_argument("--assignment", default="Email memo")
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--roster", default="")
    ap.add_argument("--resubmit-due", default="",
                    help='deadline for the revision, "YYYY-MM-DD HH:MM". Without it, '
                         "resubmissions are not judged late at all.")
    ap.add_argument("--round", choices=["initial", "resubmit"], default="initial",
                    help="which attempt to grade when a student uploaded several")
    args = ap.parse_args()

    entities = [e.strip() for e in args.entities.split(",") if e.strip()]
    due = None
    if args.due:
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%m/%d/%y %H:%M", "%m/%d/%Y %H:%M"):
            try:
                due = datetime.strptime(args.due, fmt)
                break
            except ValueError:
                continue
        if due is None:
            sys.exit(f"Could not parse --due {args.due!r}")

    # resolve input to a directory
    src = args.input
    if src.lower().endswith(".zip"):
        dest = os.path.join(args.out, "_unzipped")
        os.makedirs(dest, exist_ok=True)
        with zipfile.ZipFile(src) as z:
            z.extractall(dest)
        src = dest
    if not os.path.isdir(src):
        sys.exit(f"Not a folder: {src}")

    # --roster accepts two shapes, and both may be supplied at once:
    #   file,full_name[,submitted]                -> per-file override (anonymised exports)
    #   section,display_name,full_name[,ambiguous] -> the course roster, used as the
    #                                                 authority on how a name is written
    roster, name_authority = {}, {}
    for rpath in [r for r in args.roster.split(",") if r.strip()]:
        with open(rpath.strip(), newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                if row.get("file"):
                    roster[row["file"].strip()] = row
                elif row.get("display_name") and row.get("full_name"):
                    if args.section and row.get("section") and \
                       args.section.lower() not in row["section"].lower():
                        continue
                    key = re.sub(r"[^a-z]", "", row["display_name"].lower())
                    name_authority[key] = row["full_name"].strip()
                    last = row["full_name"].split(",")[0].strip()
                    name_authority.setdefault(re.sub(r"[^a-z]", "", last.lower()), row["full_name"].strip())

    os.makedirs(args.out, exist_ok=True)

    # gather every submission file, grouped by student
    exts = tuple(k for k in READERS if k != ".txt")
    cand, txt_meta, txt_paths = [], {}, {}
    for root, _dirs, names in os.walk(src):
        for n in names:
            p = os.path.join(root, n)
            if n.startswith("~$"):
                continue
            if n.lower().endswith(".txt"):
                txt_meta[os.path.splitext(n)[0]] = parse_blackboard_txt(p)
                txt_paths[os.path.splitext(n)[0]] = p
            elif n.lower().endswith(exts):
                cand.append(p)

    # A resubmission is late against the revision deadline, not the original one.
    # Measuring it against the original marks every revision late, which is wrong.
    late_due = due
    if args.round == "resubmit":
        late_due = None
        if args.resubmit_due:
            for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%m/%d/%y %H:%M", "%m/%d/%Y %H:%M"):
                try:
                    late_due = datetime.strptime(args.resubmit_due, fmt)
                    break
                except ValueError:
                    continue
            if late_due is None:
                sys.exit(f"Could not parse --resubmit-due {args.resubmit_due!r}")

    # an attempt with no attached file may still hold a typed email in its .txt
    attached = {os.path.splitext(os.path.basename(c))[0] for c in cand}
    for stem, tpath in txt_paths.items():
        if any(a.startswith(stem) for a in attached):
            continue
        paras, _f = read_bb_textfield(tpath)
        if paras:
            cand.append(tpath)

    groups, notes = {}, []
    for path in cand:
        fname = os.path.basename(path)
        who, submitted = parse_blackboard_filename(fname)
        full_name = ""

        # Blackboard writes a sidecar .txt per attempt holding the real name
        stem = os.path.splitext(fname)[0]
        meta = txt_meta.get(stem)
        if meta is None:
            for tstem, m in txt_meta.items():
                if stem.startswith(tstem):
                    meta = m
                    break
        if meta and meta.get("name_line"):
            full_name = normalise_name(meta["name_line"])
        if not full_name and who:
            full_name = normalise_name(who)

        if fname in roster:
            r = roster[fname]
            full_name = r.get("full_name", full_name) or full_name
            if r.get("submitted"):
                try:
                    submitted = datetime.fromisoformat(r["submitted"].strip())
                except ValueError:
                    notes.append(f"{fname}: bad roster timestamp {r['submitted']!r}")

        # the roster decides how the name is written: "Billings Pearce, Regan",
        # not the surname guess a filename invites
        if name_authority:
            probe = re.sub(r"[^a-z]", "", (meta or {}).get("name_line", "").split("(")[0].lower())
            canon = name_authority.get(probe)
            if canon is None and full_name:
                canon = name_authority.get(re.sub(r"[^a-z]", "", full_name.replace(",", " ").lower()))
            if canon is None and full_name:
                canon = name_authority.get(re.sub(r"[^a-z]", "", full_name.split(",")[0].lower()))
            if canon:
                full_name = canon
            elif full_name:
                notes.append(f"{fname}: {full_name!r} is not on the roster - check enrolment/spelling.")

        key = full_name or who or fname
        groups.setdefault(key, []).append(
            {"path": path, "submitted": submitted, "full_name": full_name, "file": fname}
        )

    records = []
    for key in sorted(groups):
        entries = groups[key]
        pick = select_attempts(entries, due, args.round, args.grace)
        fname, submitted = pick["file"], pick["submitted"]
        full_name = pick["full_name"]

        if not full_name:
            notes.append(f"{fname}: NO NAME resolved - supply a --roster mapping.")
        if not submitted:
            notes.append(f"{fname}: no submission time found - lateness unknown.")

        try:
            sig = analyse(pick["path"], entities)
        except Exception as exc:
            notes.append(f"{fname}: FAILED to read ({exc})")
            sig = {"_error": f"could not read file ({exc})"}
        if sig is None:
            notes.append(f"{fname}: document appears empty.")
            sig = {"_error": "document appears empty"}

        records.append({
            "file": fname,
            "full_name": full_name,
            "section": args.section,
            "submitted": submitted.isoformat(sep=" ") if submitted else "",
            "late_status": late_status(submitted, late_due, args.grace)
                           if late_due else "n/a (resubmission)",
            "attempts": len(entries),
            "attempt_note": pick.get("attempt_note", ""),
            "missing_resubmit": pick.get("missing_resubmit", False),
            "after_deadline": pick.get("after_deadline", []),
            "signals": sig,
        })

    # who is enrolled but has no submission at all
    missing = []
    if name_authority:
        submitted_names = {r["full_name"] for r in records}
        for canon in sorted(set(name_authority.values())):
            if canon not in submitted_names:
                missing.append(canon)

    if not entities:
        guessed = detect_entities(records)
        entities = [w for w, _c in guessed]
        if entities:
            # re-run the headline check now that we know who the competitors are
            for r in records:
                sig = r["signals"]
                if "_error" in sig:
                    continue
                sig["entity_named_headlines"] = [
                    {"headline": h,
                     "entities": [e for e in entities if re.search(rf"\b{re.escape(e)}\b", h, re.I)]}
                    for h in sig.get("headlines", [])
                    if any(re.search(rf"\b{re.escape(e)}\b", h, re.I) for e in entities)
                ]
            notes.append("ENTITIES: none supplied. Frequent proper nouns across the memos, "
                         "as candidates: " + ", ".join(f"{w} ({c}/{len(records)})" for w, c in guessed)
                         + ". Some are competitors, some are the recipient or a source. "
                         "Pick the companies and rerun with --entities to make the "
                         "company-by-company headline check reliable.")

    cfg = {
        "assignment": args.assignment,
        "section": args.section,
        "due": args.due or "(not set)",
        "grace": args.grace,
        "words": args.words,
        "tolerance": args.tolerance,
        "entities": entities,
        "round": args.round,
    }

    with open(os.path.join(args.out, "submissions.json"), "w", encoding="utf-8") as fh:
        json.dump({"config": cfg, "submissions": records, "missing": missing, "notes": notes}, fh, indent=2)

    batches = [records[i:i + args.batch] for i in range(0, len(records), args.batch)] or [[]]
    for i, b in enumerate(batches, 1):
        with open(os.path.join(args.out, f"packet_{i:02d}.md"), "w", encoding="utf-8") as fh:
            fh.write(render_packet(b, i, len(batches), cfg))

    report = [
        f"Submissions found: {len(records)}",
        f"Packets written:   {len(batches)} (batch size {args.batch})",
        f"Named:             {sum(1 for r in records if r['full_name'])}",
        f"Timestamped:       {sum(1 for r in records if r['submitted'])}",
        f"Late (beyond {args.grace}m grace): "
        f"{sum(1 for r in records if r['late_status'].startswith('Late'))}",
        f"Multiple attempts:  {sum(1 for r in records if r.get('attempts', 1) > 1)} "
        f"(selected by --round {args.round})",
        f"Not yet resubmitted:{sum(1 for r in records if r.get('missing_resubmit'))}",
        (f"No submission:      {len(missing)} of {len(set(name_authority.values()))} on roster"
         if name_authority else "No roster supplied - cannot check for missing submissions"),
        "",
    ]
    after = [r for r in records if r.get("after_deadline")]
    if after:
        report.append("")
        report.append("UPLOADED SOMETHING AFTER THE DEADLINE - is it a late final or a revision?")
        for r in after:
            report.append(f"  - {r['full_name']}: graded {r['submitted'][:16]}, "
                          f"also uploaded {', '.join(r['after_deadline'])}")

    if missing:
        report.append("")
        report.append("ON THE ROSTER, NOTHING SUBMITTED:")
        for m in missing:
            report.append(f"  - {m}")

    if notes:
        groups = {}
        for n in notes:
            fname, _, msg = n.partition(": ")
            groups.setdefault(msg, []).append(fname)
        report.append("ATTENTION:")
        for msg, fnames in groups.items():
            shown = ", ".join(fnames[:8]) + (f" (+{len(fnames)-8} more)" if len(fnames) > 8 else "")
            report.append(f"  - {msg}")
            report.append(f"      {shown}")
    else:
        report.append("No issues.")
    text = "\n".join(report)
    with open(os.path.join(args.out, "intake_report.txt"), "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)


if __name__ == "__main__":
    main()
