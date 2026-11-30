"""Exports: one .docx feedback sheet per student, Master Sheet rows, CSVs, a zip."""

from __future__ import annotations

import csv
import io
import re
import zipfile

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

LEVEL_FILLS = ["C6EFCE", "FFF2CC", "F8CBAD", "E7E6E6"]  # best .. worst


def _shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hexcolor)
    tcPr.append(shd)


def _set(cell, text, size=8, bold=False):
    cell.text = ""
    p = cell.paragraphs[0]
    for i, line in enumerate(str(text).split("\n")):
        if i:
            p = cell.add_paragraph()
        r = p.add_run(line)
        r.font.size = Pt(size)
        r.bold = bold


def display_name(full_name: str) -> str:
    if "," in full_name:
        last, first = full_name.split(",", 1)
        return f"{first.strip()} {last.strip()}"
    return full_name


def safe_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9,._ -]", "_", name).strip() or "unnamed"


def feedback_docx(profile: dict, run: dict, sub: dict) -> bytes:
    d = docx.Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    for attr in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, attr, Inches(0.6))
    d.styles["Normal"].font.name = "Calibri"
    d.styles["Normal"].font.size = Pt(10)

    h = d.add_paragraph()
    r = h.add_run(run.get("assignment_name") or profile["name"])
    r.bold = True
    r.font.size = Pt(14)

    bits = [display_name(sub["full_name"])]
    if run.get("section"):
        bits.append(f"Section {run['section']}")
    if sub.get("submitted"):
        bits.append(f"Submitted {sub['submitted'][:16]}")
    if sub.get("late_status") and sub["late_status"] not in ("On-time", "Unknown"):
        bits.append(sub["late_status"])
    wc = (sub.get("signals") or {}).get("word_count")
    if wc:
        bits.append(f"{wc} words")
    mr = d.add_paragraph().add_run("  |  ".join(bits))
    mr.font.size = Pt(9)

    ov = d.add_paragraph().add_run(f"Overall: {sub.get('overall') or ''}")
    ov.bold = True
    ov.font.size = Pt(12)

    levels = profile["levels"]
    t = d.add_table(rows=1, cols=1 + len(levels))
    t.style = "Table Grid"
    _set(t.rows[0].cells[0], "Criterion", 9, True)
    _shade(t.rows[0].cells[0], "D9D9D9")
    for i, lvl in enumerate(levels, 1):
        _set(t.rows[0].cells[i], lvl, 9, True)
        _shade(t.rows[0].cells[i], "D9D9D9")
    marks = sub.get("marks") or {}
    for c in profile["criteria"]:
        cells = t.add_row().cells
        label = c["label"] + (f" ({c['weight']}%)" if c.get("weight") else "")
        _set(cells[0], label, 9, True)
        for i, lvl in enumerate(levels, 1):
            _set(cells[i], c.get("descriptors", {}).get(lvl, ""), 8)
            if marks.get(c["key"]) == lvl:
                _shade(cells[i], LEVEL_FILLS[min(i - 1, len(LEVEL_FILLS) - 1)])
                for par in cells[i].paragraphs:
                    for run_ in par.runs:
                        run_.bold = True

    d.add_paragraph()
    cp = d.add_paragraph().add_run("Comments")
    cp.bold = True
    cp.font.size = Pt(11)
    for line in (sub.get("feedback") or "").split("\n"):
        if line.strip():
            p = d.add_paragraph(line.strip())
            p.paragraph_format.space_after = Pt(6)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT

    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def grades_csv(profile: dict, subs: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    keys = [c["key"] for c in profile["criteria"]]
    w.writerow(["full_name", "first_name", "submitted", "late_status", "word_count"]
               + [c["label"] for c in profile["criteria"]]
               + ["overall", "confidence", "approved", "flags", "feedback"])
    for s in subs:
        m = s.get("marks") or {}
        w.writerow([s["full_name"], s.get("first_name", ""), s.get("submitted", ""),
                    s.get("late_status", ""), (s.get("signals") or {}).get("word_count", "")]
                   + [m.get(k, "") for k in keys]
                   + [s.get("overall", ""), s.get("confidence", ""), "yes" if s.get("approved") else "no",
                      " | ".join(s.get("flags") or []), s.get("feedback", "")])
    return buf.getvalue()


def master_sheet_csv(profile: dict, run: dict, subs: list[dict]) -> str:
    """ES729 Master Sheet columns A-P, ready to paste at A3 (same order as the skill's publish.py)."""
    buf = io.StringIO()
    w = csv.writer(buf)
    order = ["subject_line", "introduction", "headlines", "inductive_structure", "evidence", "writing_style"]
    for s in subs:
        name = s["full_name"]
        last = name.split(",")[0].strip() if "," in name else name
        first = name.split(",")[1].strip() if "," in name else ""
        m = s.get("marks") or {}
        w.writerow([name, last, first, "", run.get("section", ""), s.get("submitted", ""),
                    s.get("late_status", ""), (s.get("signals") or {}).get("word_count", "")]
                   + [m.get(k, "") for k in order]
                   + [s.get("overall", ""), s.get("feedback", "")])
    return buf.getvalue()


def blackboard_csv(subs: list[dict], column_name: str) -> str:
    """Grade Center offline upload shape. Username comes from the export filename; check it before uploading."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Last Name", "First Name", "Username", column_name, "Feedback to Learner", "Feedback Format"])
    for s in subs:
        name = s["full_name"]
        last = name.split(",")[0].strip() if "," in name else name
        first = name.split(",")[1].strip() if "," in name else ""
        w.writerow([last, first, s.get("username", ""), s.get("overall", ""), s.get("feedback", ""), "SMART_TEXT"])
    return buf.getvalue()


def export_zip(profile: dict, run: dict, subs: list[dict]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for s in subs:
            z.writestr(f"feedback/{safe_filename(s['full_name'])}.docx", feedback_docx(profile, run, s))
        z.writestr("grades.csv", grades_csv(profile, subs))
        if profile["overall"]["type"] == "es729_rule":
            z.writestr("master_sheet_paste.csv", master_sheet_csv(profile, run, subs))
        z.writestr("blackboard_upload.csv", blackboard_csv(subs, run.get("assignment_name") or "Grade"))
    return buf.getvalue()
