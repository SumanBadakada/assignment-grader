#!/usr/bin/env python3
"""
publish.py - Stage 3 of the ES729 memo grading pipeline.

Takes the approved grades.csv and produces everything that leaves the pipeline:

  <out>/master_sheet_paste.csv   columns A-P, ready to paste into Master Sheet!A3
  <out>/feedback/<Name>.docx     one feedback sheet per student
  <out>/triage.md                what to look at first, and why
  optionally writes the rows straight into the .xlsm (--workbook)

Usage:
  python3 publish.py --grades grades.csv --rubric "Email_Memo_Grading_Workbook.xlsm" \
      --out out/ [--workbook Email_Memo_Grading_Workbook.xlsm] [--no-docs]

grades.csv columns (header row required):
  full_name, section, submitted, late_status, word_count,
  subject_line, introduction, headlines, inductive_structure, evidence,
  writing_style, overall, feedback, confidence, flags

Marks must be one of: Excellent | Good | Resubmit
overall must be one of: High Pass | Pass | Resubmit
feedback uses "\\n" or literal newlines for line breaks.
"""

import argparse
import csv
import math
import os
import re
import sys
from datetime import datetime

try:
    import docx
    from docx.shared import Pt, Inches, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
except ImportError:
    sys.exit("python-docx is required:  pip install python-docx --break-system-packages")

try:
    import openpyxl
except ImportError:
    openpyxl = None


CRITERIA = [
    ("subject_line", "Subject Line"),
    ("introduction", "Introduction with Main Idea"),
    ("headlines", "Headlines"),
    ("inductive_structure", "Inductive structure"),
    ("evidence", "Evidence"),
    ("writing_style", "Writing style"),
]
MARKS = {"Excellent", "Good", "Resubmit"}
OVERALLS = {"High Pass", "Pass", "Resubmit"}

DEFAULT_RUBRIC = {
    "Subject Line": (
        "Subject line clearly and concisely explains content of email",
        "Subject line clearly explains content of email",
        "Subject line is missing, is too wordy, or ambiguous",
    ),
    "Introduction with Main Idea": (
        "A fully formed, significant, and clear main idea is given in introduction\n"
        "A clear roadmap for the email is given",
        "A main idea is provided in the first paragraph",
        "Missing main idea in the first paragraph",
    ),
    "Headlines": (
        "Content-rich headlines clearly and fully synthesize the content of each section, "
        "including the why and/or the how",
        "Headlines express the 'so what' of each section",
        "Labels, e.g.: 'Product' or 'Marketing'\nHeadlines are not parallel in structure",
    ),
    "Inductive structure": (
        "3-5 independent, high-impact categories that cover broad set of findings",
        "3-5 independent categories",
        "Overlapping categories\nNot in inductive structure",
    ),
    "Evidence": (
        "4-5 pieces of specific evidence to support each category\nSeveral high-quality sources",
        "3 pieces of sufficiently specific evidence to support each category\n"
        "A few high-quality sources",
        "Only 1-2 pieces of evidence to support each category\nMissing high-quality sources\n"
        "Evidence is general",
    ),
    "Writing style": (
        "Well-written: clear, concise, and compelling\nAction-oriented, executive tone\n"
        "Clear introduction and conclusion\nEasy to follow format",
        "Well-written\nHas introduction and conclusion\nEasy to follow format",
        "Excessive bulleting (more of an outline without transitions)\n"
        "Missing conclusion (abrupt end)\nWordy, unclear, passive",
    ),
}


def load_rubric(path):
    """Read the live rubric text out of the workbook's 'Rubric Master' tab."""
    if not path or openpyxl is None or not os.path.exists(path):
        return dict(DEFAULT_RUBRIC)
    try:
        wb = openpyxl.load_workbook(path, data_only=True)
        ws = wb["Rubric Master"]
    except Exception:
        return dict(DEFAULT_RUBRIC)
    out = {}
    for r in range(2, ws.max_row + 1):
        name = ws.cell(r, 1).value
        if not name:
            continue
        out[str(name).strip()] = tuple(
            str(ws.cell(r, c).value or "").strip() for c in (2, 3, 4)
        )
    return out or dict(DEFAULT_RUBRIC)


# --------------------------------------------------------------------------

def shade(cell, hexcolor):
    el = OxmlElement("w:shd")
    el.set(qn("w:val"), "clear")
    el.set(qn("w:color"), "auto")
    el.set(qn("w:fill"), hexcolor)
    cell._tc.get_or_add_tcPr().append(el)


def set_cell(cell, text, size=8, bold=False, color=None):
    cell.text = ""
    p = cell.paragraphs[0]
    for i, line in enumerate(str(text).split("\n")):
        run = (p if i == 0 else cell.add_paragraph()).add_run(line)
        run.font.size = Pt(size)
        run.bold = bold
        if color:
            run.font.color.rgb = RGBColor(*color)
    for par in cell.paragraphs:
        par.paragraph_format.space_after = Pt(0)


MARK_FILL = {"Excellent": "C6E0B4", "Good": "FFE699", "Resubmit": "F8CBAD"}


def build_feedback_doc(row, rubric, assignment, out_path):
    d = docx.Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    for attr in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, attr, Inches(0.6))
    d.styles["Normal"].font.name = "Calibri"
    d.styles["Normal"].font.size = Pt(10)

    h = d.add_paragraph()
    r = h.add_run(assignment)
    r.bold = True
    r.font.size = Pt(14)

    meta = d.add_paragraph()
    name = row["full_name"]
    display = name.split(",")[1].strip() + " " + name.split(",")[0].strip() if "," in name else name
    bits = [display]
    if row.get("section"):
        bits.append(f"Section {row['section']}")
    if row.get("submitted"):
        bits.append(f"Submitted {row['submitted']}")
    if row.get("late_status") and row["late_status"] != "On-time":
        bits.append(row["late_status"])
    if row.get("word_count"):
        bits.append(f"{row['word_count']} words")
    mr = meta.add_run("  |  ".join(bits))
    mr.font.size = Pt(9)

    ov = d.add_paragraph()
    ovr = ov.add_run(f"Overall: {row['overall']}")
    ovr.bold = True
    ovr.font.size = Pt(12)

    t = d.add_table(rows=1, cols=4)
    t.style = "Table Grid"
    widths = [Inches(1.35), Inches(1.9), Inches(1.9), Inches(2.15)]
    hdr = ["Criterion", "Excellent (Pass)", "Good (Pass)", "Resubmit"]
    for i, htxt in enumerate(hdr):
        set_cell(t.rows[0].cells[i], htxt, size=9, bold=True)
        shade(t.rows[0].cells[i], "D9D9D9")

    for key, label in CRITERIA:
        mark = (row.get(key) or "").strip()
        exc, good, res = rubric.get(label, DEFAULT_RUBRIC.get(label, ("", "", "")))
        cells = t.add_row().cells
        set_cell(cells[0], label, size=9, bold=True)
        set_cell(cells[1], exc, size=8)
        set_cell(cells[2], good, size=8)
        set_cell(cells[3], res, size=8)
        col = {"Excellent": 1, "Good": 2, "Resubmit": 3}.get(mark)
        if col:
            shade(cells[col], MARK_FILL[mark])
            for par in cells[col].paragraphs:
                for run in par.runs:
                    run.bold = True
    for row_ in t.rows:
        for i, c in enumerate(row_.cells):
            c.width = widths[i]

    d.add_paragraph()
    cp = d.add_paragraph()
    cpr = cp.add_run("Comments")
    cpr.bold = True
    cpr.font.size = Pt(11)

    for line in re.split(r"\\n|\n", row.get("feedback", "")):
        line = line.strip()
        if not line:
            continue
        p = d.add_paragraph(line)
        p.paragraph_format.space_after = Pt(6)
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT

    d.save(out_path)


def safe_filename(name):
    return re.sub(r"[^A-Za-z0-9,._ -]", "_", name).strip() or "unnamed"


# --------------------------------------------------------------------------

def validate(rows):
    problems = []
    seen = set()
    for i, r in enumerate(rows, start=2):
        who = r.get("full_name", "").strip()
        if not who:
            problems.append(f"row {i}: missing full_name")
        elif who in seen:
            problems.append(f"row {i}: duplicate full_name {who!r}")
        seen.add(who)
        for key, label in CRITERIA:
            v = (r.get(key) or "").strip()
            if v and v not in MARKS:
                problems.append(f"row {i} ({who}): {label} = {v!r}, expected one of {sorted(MARKS)}")
        ov = (r.get("overall") or "").strip()
        if ov not in OVERALLS:
            problems.append(f"row {i} ({who}): overall = {ov!r}, expected one of {sorted(OVERALLS)}")
        marks = [(r.get(k) or "").strip() for k, _ in CRITERIA]
        if "Resubmit" in marks and ov != "Resubmit":
            problems.append(f"row {i} ({who}): has a Resubmit criterion but overall is {ov!r}")
        if ov == "Resubmit" and "resubmit" not in (r.get("feedback") or "").lower():
            problems.append(
                f"row {i} ({who}): overall is Resubmit but the feedback never asks them to resubmit"
            )
        if not (r.get("feedback") or "").strip():
            problems.append(f"row {i} ({who}): empty feedback")
        # his own prose has no em-dashes; only quoted student text should carry one
        fb = r.get("feedback") or ""
        outside = re.sub(r'"[^"]*"', "", fb)
        if "\u2014" in outside:
            problems.append(f"row {i} ({who}): em-dash outside a quotation "
                            f"- use a colon, comma or full stop")
        for phrase in ("in the section", "one of the most", "tightest", "best in the",
                       "strongest in the", "than your peers", "than most"):
            if phrase in outside.lower():
                problems.append(f"row {i} ({who}): comparative phrase {phrase!r} "
                                f"- do not rank students against each other")
    return problems


def write_paste_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        for r in rows:
            name = r["full_name"]
            last = name.split(",")[0].strip() if "," in name else name
            first = name.split(",")[1].strip() if "," in name else ""
            w.writerow([
                name, last, first, "", r.get("section", ""),
                r.get("submitted", ""), r.get("late_status", ""), r.get("word_count", ""),
                r.get("subject_line", ""), r.get("introduction", ""), r.get("headlines", ""),
                r.get("inductive_structure", ""), r.get("evidence", ""), r.get("writing_style", ""),
                r.get("overall", ""),
                re.sub(r"\\n", "\n", r.get("feedback", "")),
            ])


def write_triage(rows, path):
    order = {"Resubmit": 0, "Pass": 1, "High Pass": 2}
    flagged = [r for r in rows if (r.get("flags") or "").strip()
               or (r.get("confidence") or "").strip().lower() in {"low", "medium"}]
    flagged.sort(key=lambda r: (order.get(r.get("overall", ""), 9), r["full_name"]))
    counts = {}
    for r in rows:
        counts[r.get("overall", "?")] = counts.get(r.get("overall", "?"), 0) + 1

    L = ["# Triage", "",
         "Distribution: " + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())),
         f"Total graded: {len(rows)}", ""]
    if not flagged:
        L += ["Nothing flagged. Still spot-check three at random before releasing."]
    else:
        L += [f"Review these {len(flagged)} before releasing anything:", ""]
        for r in flagged:
            L.append(f"## {r['full_name']} - {r.get('overall','?')} "
                     f"(confidence: {r.get('confidence','?')})")
            if r.get("flags"):
                L.append(f"- {r['flags']}")
            L.append("")
    L += ["", "Reminder: every Resubmit gets read in full by the instructor before it goes out."]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))


def write_into_workbook(rows, wb_path, keep_macros=False, due_cell=None):
    """
    Writes into a copy of the workbook. By default the result is saved as .xlsx:
    the grading workbook's VBA project is an empty stub with no procedures in it,
    and shipping .xlsm makes Excel raise a security prompt on every open for
    macros that do not exist. Pass keep_macros=True if real macros get added.
    """
    if openpyxl is None:
        return "openpyxl not installed - skipped workbook write"
    wb = openpyxl.load_workbook(wb_path, keep_vba=keep_macros)
    ws = wb["Master Sheet"]
    existing = {}
    for r in range(3, ws.max_row + 1):
        v = ws.cell(r, 1).value
        if v:
            existing[str(v).strip()] = r
    # start at the first genuinely empty row, not below stale formatting: a cleared
    # sheet still reports a large max_row, which would strand every row at the bottom
    next_row = 3
    while ws.cell(next_row, 1).value not in (None, ""):
        next_row += 1
    written = 0
    for row in rows:
        name = row["full_name"]
        r = existing.get(name)
        if r is None:
            r = next_row
            next_row += 1
            ws.cell(r, 1).value = name
        existing[name] = r
        # B and C were formulas in the blank template; write them directly so a
        # cleared workbook still splits the name. D (Preferred Name) is the
        # instructor's to fill. F (Submission Time) was previously skipped entirely.
        name_val = name
        ws.cell(r, 2).value = name_val.split(",")[0].strip() if "," in name_val else name_val
        ws.cell(r, 3).value = name_val.split(",", 1)[1].strip() if "," in name_val else ""
        ws.cell(r, 5).value = row.get("section", "")
        # write real types, not strings: the template formats F as a date and H as
        # a number, and a string in either left-aligns and ignores the format
        sub = (row.get("submitted") or "").strip()
        parsed = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
            try:
                parsed = datetime.strptime(sub, fmt)
                break
            except ValueError:
                continue
        ws.cell(r, 6).value = parsed if parsed else sub
        ws.cell(r, 7).value = row.get("late_status", "")
        wc = (row.get("word_count") or "").strip()
        ws.cell(r, 8).value = int(wc) if wc.isdigit() else wc
        for i, (key, _label) in enumerate(CRITERIA):
            ws.cell(r, 9 + i).value = (row.get(key) or "").strip()
        ws.cell(r, 15).value = row.get("overall", "")
        ws.cell(r, 16).value = re.sub(r"\\n", "\n", row.get("feedback", ""))
        written += 1
    last = next_row - 1

    # Row heights carry over from whatever data the template last held, so a long
    # comment gets crushed and a short one sits in a tall empty row. Size each row
    # to its own feedback text.
    try:
        width = ws.column_dimensions["P"].width or 100
    except Exception:
        width = 100
    chars_per_line = max(int(width * 1.05), 20)
    for row in rows:
        r = existing.get(row["full_name"])
        if r is None:
            continue
        fb = re.sub(r"\\n", "\n", row.get("feedback", ""))
        lines = sum(max(1, math.ceil(len(seg) / chars_per_line)) for seg in fb.split("\n"))
        ws.row_dimensions[r].height = min(max(lines * 14.5 + 4, 30), 300)

    # The template arrives carrying whatever filter was last left on it. In the
    # Spring workbook that was "Overall = Pass", which hid 13 of 23 rows, and those
    # hidden flags survive the copy. Clear the filter and unhide everything, or the
    # instructor opens the file and sees half his students missing.
    for t in getattr(ws, "tables", {}).values():
        if t.autoFilter is not None:
            t.autoFilter.filterColumn = []
            t.autoFilter.sortState = None
    if ws.auto_filter is not None:
        ws.auto_filter.filterColumn = []
        ws.auto_filter.sortState = None
    for r in range(1, max(ws.max_row, last) + 1):
        if ws.row_dimensions[r].hidden:
            ws.row_dimensions[r].hidden = False

    # the header carries the assignment due date; a stale one is worse than none
    if due_cell:
        ws.cell(1, 6).value = due_cell

    # trim the table to the rows that actually hold data, so Excel does not show
    # empty rows inside the table, and clear anything left below them
    for t in getattr(ws, "tables", {}).values():
        start, _, end = t.ref.partition(":")
        col = re.match(r"([A-Z]+)", end).group(1)
        t.ref = f"{start}:{col}{max(last, 3)}"
    for r in range(last + 1, ws.max_row + 1):
        for c in range(1, 20):
            ws.cell(r, c).value = None

    ext = ".xlsm" if keep_macros else ".xlsx"
    out = re.sub(r"\.(xlsm|xlsx)$", "_filled" + ext, wb_path)
    wb.save(out)
    return f"wrote {written} rows -> {out}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grades", required=True)
    ap.add_argument("--rubric", default="", help="workbook to read live rubric text from")
    ap.add_argument("--out", default="out")
    ap.add_argument("--assignment", default="Email Memo - Feedback")
    ap.add_argument("--workbook", default="", help="also write rows into this .xlsm copy")
    ap.add_argument("--no-docs", action="store_true")
    ap.add_argument("--due", default="", help='assignment due date for the header cell, '
                    '"YYYY-MM-DD HH:MM"')
    ap.add_argument("--keep-macros", action="store_true",
                    help="save as .xlsm (only if the workbook has real VBA); "
                         "default .xlsx avoids Excel's macro prompt")
    ap.add_argument("--force", action="store_true", help="publish despite validation problems")
    args = ap.parse_args()

    with open(args.grades, newline="", encoding="utf-8-sig") as fh:
        rows = [r for r in csv.DictReader(fh) if (r.get("full_name") or "").strip()]
    if not rows:
        sys.exit("No rows in grades.csv")

    problems = validate(rows)
    if problems:
        print("VALIDATION PROBLEMS:")
        for p in problems:
            print("  -", p)
        if not args.force:
            sys.exit("\nFix these, or rerun with --force. Nothing was written.")
        print("\n--force given; continuing anyway.\n")

    os.makedirs(args.out, exist_ok=True)
    rubric = load_rubric(args.rubric)

    write_paste_csv(rows, os.path.join(args.out, "master_sheet_paste.csv"))
    write_triage(rows, os.path.join(args.out, "triage.md"))

    made = 0
    if not args.no_docs:
        fdir = os.path.join(args.out, "feedback")
        os.makedirs(fdir, exist_ok=True)
        for r in rows:
            build_feedback_doc(
                r, rubric, args.assignment,
                os.path.join(fdir, safe_filename(r["full_name"]) + ".docx"),
            )
            made += 1

    print(f"master_sheet_paste.csv  ({len(rows)} rows)")
    print(f"triage.md")
    print(f"feedback/               ({made} documents)")
    if args.workbook:
        due_cell = None
        if args.due:
            for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
                try:
                    due_cell = datetime.strptime(args.due, fmt)
                    break
                except ValueError:
                    continue
        print(write_into_workbook(rows, args.workbook, args.keep_macros, due_cell))


if __name__ == "__main__":
    main()
