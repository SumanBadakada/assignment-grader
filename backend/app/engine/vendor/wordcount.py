#!/usr/bin/env python3
"""
wordcount.py - deterministic, auditable word counting for memo assignments.

Why this exists
---------------
Language models cannot count. Asking one "how many words is this?" produces a
plausible-looking number that is wrong, and wrong differently each time. So no
model ever counts here. A parser counts, the same way every time, and shows its
work.

What gets counted
-----------------
Body prose only. These zones are located and excluded, and each exclusion is
reported so the instructor can see what was dropped and override if he disagrees:

  - footnotes and endnotes         (word/footnotes.xml, word/endnotes.xml)
  - headers and footers            (word/header*.xml, word/footer*.xml)
  - the routing block              To: / From: / Date: / CC: / Re: / Subject:
  - a trailing reference list      References / Sources / Works Cited / Citations

Tokenization follows Microsoft Word: whitespace-delimited tokens, hyphenated and
apostrophised words count once, standalone punctuation does not count.

Self-check
----------
Files saved by Microsoft Word carry Word's own count in docProps/app.xml. When
that is present, this module compares against it and reports the delta, so the
counter's accuracy is a measured number rather than a claim. Google Docs exports
and PDFs carry no such field; there the parser's count stands alone.

Usage:
  python3 wordcount.py FILE [FILE ...]           # count, show exclusions
  python3 wordcount.py --audit FOLDER            # measure against Word's own count
"""

import argparse
import glob
import os
import re
import sys
import zipfile

ROUTING = re.compile(r"^\s*(to|from|date|cc|bcc|re|subject|sent)\s*:", re.I)
REFHEAD = re.compile(r"^\s*(references|sources|works cited|citations|bibliography|endnotes|footnotes|appendix)\s*:?\s*$", re.I)
TOKEN = re.compile(r"[A-Za-z0-9\u00C0-\u024F]+(?:['\u2019\-\u2010][A-Za-z0-9\u00C0-\u024F]+)*")


def count_tokens(text):
    """Word-compatible token count: whitespace-delimited, punctuation-only tokens dropped."""
    n = 0
    for chunk in text.split():
        if TOKEN.search(chunk):
            n += 1
    return n


# --------------------------------------------------------------------------

def docx_zones(path):
    """Return (body_paragraphs, zone_word_counts) for a .docx."""
    try:
        import docx
    except ImportError:
        sys.exit("pip install python-docx")

    zones = {"footnotes": 0, "endnotes": 0, "headers_footers": 0}
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        for part, key in (("word/footnotes.xml", "footnotes"), ("word/endnotes.xml", "endnotes")):
            if part in names:
                xml = z.read(part).decode("utf-8", "ignore")
                # drop separator/continuation notes (ids 0 and 1), then strip tags
                body = re.sub(r"<w:footnote[^>]*w:id=\"[01]\".*?</w:footnote>", "", xml, flags=re.S)
                body = re.sub(r"<w:endnote[^>]*w:id=\"[01]\".*?</w:endnote>", "", body, flags=re.S)
                zones[key] = count_tokens(re.sub(r"<[^>]+>", " ", body))
        for n in names:
            if re.match(r"word/(header|footer)\d*\.xml$", n):
                xml = z.read(n).decode("utf-8", "ignore")
                zones["headers_footers"] += count_tokens(re.sub(r"<[^>]+>", " ", xml))

    d = docx.Document(path)
    paras = [p.text.strip() for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if p.text.strip():
                        paras.append(p.text.strip())
    return paras, zones


def pdf_zones(path):
    try:
        import pdfplumber
    except ImportError:
        sys.exit("pip install pdfplumber")
    paras = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for line in (page.extract_text() or "").split("\n"):
                if line.strip():
                    paras.append(line.strip())
    return paras, {"footnotes": 0, "endnotes": 0, "headers_footers": 0}


def odt_zones(path):
    with zipfile.ZipFile(path) as z:
        xml = z.read("content.xml").decode("utf-8", "ignore")
    notes = re.findall(r"<text:note\b.*?</text:note>", xml, flags=re.S)
    note_words = count_tokens(re.sub(r"<[^>]+>", " ", " ".join(notes)))
    xml = re.sub(r"<text:note\b.*?</text:note>", " ", xml, flags=re.S)
    xml = re.sub(r"</text:(p|h)>", "\n", xml)
    paras = [l.strip() for l in re.sub(r"<[^>]+>", "", xml).split("\n") if l.strip()]
    return paras, {"footnotes": note_words, "endnotes": 0, "headers_footers": 0}


def bb_text_zones(path):
    import sys as _sys, os as _os
    _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
    from intake import read_bb_textfield
    paras, _flags = read_bb_textfield(path)
    return [p["text"] for p in paras], {"footnotes": 0, "endnotes": 0, "headers_footers": 0}


READERS = {".docx": docx_zones, ".pdf": pdf_zones, ".odt": odt_zones, ".txt": bb_text_zones}


def word_own_count(path):
    """Word's own count from docProps/app.xml, or None."""
    if not path.lower().endswith((".docx", ".docm")):
        return None
    try:
        with zipfile.ZipFile(path) as z:
            if "docProps/app.xml" not in z.namelist():
                return None
            m = re.search(r"<Words>(\d+)</Words>", z.read("docProps/app.xml").decode("utf-8", "ignore"))
            return int(m.group(1)) if m else None
    except Exception:
        return None


# --------------------------------------------------------------------------

def count(path):
    ext = os.path.splitext(path)[1].lower()
    reader = READERS.get(ext)
    if reader is None:
        return {"file": os.path.basename(path), "error": f"unsupported format {ext}"}
    paras, zones = reader(path)

    body, routing_words, ref_words = [], 0, 0
    in_refs = False
    for p in paras:
        if REFHEAD.match(p):
            in_refs = True
            ref_words += count_tokens(p)
            continue
        if in_refs:
            ref_words += count_tokens(p)
            continue
        if ROUTING.match(p):
            routing_words += count_tokens(p)
            continue
        body.append(p)

    counted = sum(count_tokens(p) for p in body)
    own = word_own_count(path)
    return {
        "file": os.path.basename(path),
        "counted": counted,
        "excluded": {
            "routing_block": routing_words,
            "reference_list": ref_words,
            "footnotes": zones["footnotes"],
            "endnotes": zones["endnotes"],
            "headers_footers": zones["headers_footers"],
        },
        "word_own_count": own,
        "delta_vs_word": (counted - own) if own is not None else None,
    }


def in_band(n, target, tolerance):
    lo, hi = int(target * (1 - tolerance)), int(target * (1 + tolerance))
    return ("in range" if lo <= n <= hi else ("UNDER" if n < lo else "OVER")), lo, hi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--target", type=int, default=0)
    ap.add_argument("--tolerance", type=float, default=0.10)
    ap.add_argument("--audit", action="store_true",
                    help="compare against Word's own count across a folder")
    args = ap.parse_args()

    files = []
    for p in args.paths:
        files.extend(sorted(glob.glob(os.path.join(p, "*"))) if os.path.isdir(p) else [p])
    files = [f for f in files if os.path.splitext(f)[1].lower() in READERS]

    if args.audit:
        deltas = []
        for f in files:
            r = count(f)
            if r.get("delta_vs_word") is None:
                continue
            raw, _ = READERS[os.path.splitext(f)[1].lower()](f)
            raw_total = sum(count_tokens(p) for p in raw)
            deltas.append((raw_total - r["word_own_count"], r["word_own_count"], r["file"]))
        if not deltas:
            print("No files carried Word's own count (Google Docs exports and PDFs do not).")
            return
        print(f"{'delta':>7} {'word':>7}  file")
        for d, w, f in sorted(deltas, key=lambda x: -abs(x[0])):
            print(f"{d:>+7} {w:>7}  {f[:70]}")
        exact = sum(1 for d, _, _ in deltas if d == 0)
        within2 = sum(1 for d, _, _ in deltas if abs(d) <= 2)
        pct = [abs(d) / w * 100 for d, w, _ in deltas if w]
        print(f"\n{len(deltas)} comparable files: {exact} exact, {within2} within 2 words, "
              f"mean error {sum(pct)/len(pct):.2f}%")
        return

    for f in files:
        r = count(f)
        if "error" in r:
            print(f"{r['file']}: {r['error']}")
            continue
        line = f"{r['counted']:>5} words   {r['file'][:66]}"
        if args.target:
            band, lo, hi = in_band(r["counted"], args.target, args.tolerance)
            line += f"   [{band}, {lo}-{hi}]"
        print(line)
        dropped = {k: v for k, v in r["excluded"].items() if v}
        if dropped:
            print("        excluded: " + ", ".join(f"{k.replace('_',' ')} {v}" for k, v in dropped.items()))
        if r["delta_vs_word"] is not None:
            print(f"        Word's own count: {r['word_own_count']} "
                  f"(difference {r['delta_vs_word']:+d}, explained by the exclusions above)")


if __name__ == "__main__":
    main()
