#!/usr/bin/env python3
"""
roster.py - turn a Blackboard course-roster copy/paste into a canonical name list.

Why this exists
---------------
Blackboard filenames carry a username, and the sidecar .txt carries a display name
like "Regan Billings Pearce". Neither tells you where the surname starts. Guessing
produces "Pearce, Regan Billings" when the roster says "Billings Pearce, Regan",
and a Master Sheet lookup on the wrong string silently fails.

So the roster becomes the authority. Ambiguous names (three or more tokens) are
flagged once, the instructor confirms them once, and the corrected file is reused
every term.

Input: a .docx or .txt of the roster pasted out of Blackboard, in the usual shape

    ES740 X1 Leadership Communication MON
    Samuel Engel
    Instructor
    Eugenia Asikabeng
    yoo-gee-nea she/her/hers
    Student
    ...

Usage:
  python3 roster.py Rosters_combined.docx --out roster.csv
  python3 roster.py Rosters_combined.docx --out roster.csv --section "S26"

Output CSV: section,display_name,full_name,ambiguous
  full_name is "Last, First Middle" for the Master Sheet.
  ambiguous is 1 when the surname boundary was guessed - fix those by hand once.
"""

import argparse
import csv
import re
import sys

SECTION = re.compile(r"^([A-Z]{2,4}\s?\d{3}.*)$")
ROLE = {"student", "instructor", "course builder", "teaching assistant", "ta",
        "grader", "access not allowed", "guest", "observer"}
PRONOUN = re.compile(r"(he/him|she/her|they/them|ze/|xe/)", re.I)

# Surname particles that belong with the following token, so "Van Loon" stays whole.
PARTICLES = {"van", "von", "de", "del", "della", "di", "da", "dos", "du", "la",
             "le", "el", "al", "bin", "ibn", "mac", "mc", "st", "st.", "san",
             "santa", "ter", "ten", "op", "abu"}


def read_lines(path):
    if path.lower().endswith(".docx"):
        try:
            import docx
        except ImportError:
            sys.exit("pip install python-docx")
        return [p.text.strip() for p in docx.Document(path).paragraphs if p.text.strip()]
    with open(path, encoding="utf-8-sig", errors="ignore") as fh:
        return [l.strip() for l in fh if l.strip()]


STAFF = {"instructor", "course builder", "teaching assistant", "ta", "grader"}


def looks_like_name(line):
    low = line.strip().lower().rstrip(".")
    if low in ROLE or PRONOUN.search(line) or SECTION.match(line):
        return False
    if "_previewuser" in low or "@" in line:
        return False
    # Blackboard prints a pronunciation hint under some names: "Bowls, KATE-lin",
    # "yoo-gee-nea". A comma or a shouted token means it is a hint, not a name.
    if "," in line:
        return False
    toks = line.split()
    if not 2 <= len(toks) <= 5:
        return False
    # a run of two capitals inside a token marks a pronunciation hint
    # ("KATE-lin Bowls"), never a real name. "McCoy" and "T.C." are unaffected.
    if any(re.search(r"[A-Z]{2}", t) for t in toks):
        return False
    return all(re.match(r"^[A-Za-z'\-\.\u00C0-\u024F]+$", t) for t in toks)


def to_last_first(display):
    """Return (full_name, ambiguous_flag)."""
    toks = display.split()
    if len(toks) == 2:
        return f"{toks[1]}, {toks[0]}", 0
    # pull a particle-led surname off the end: "Emma van Loon" -> "van Loon, Emma"
    for i in range(len(toks) - 2, 0, -1):
        if toks[i].lower().rstrip(".") in PARTICLES:
            return f"{' '.join(toks[i:])}, {' '.join(toks[:i])}", 0
    # three or more plain tokens: cannot tell a middle name from a double surname
    return f"{toks[-1]}, {' '.join(toks[:-1])}", 1


def parse(lines, want_section=None, include_staff=False):
    out, section = [], ""
    for idx, line in enumerate(lines):
        m = SECTION.match(line)
        if m:
            section = m.group(1)
            continue
        if not looks_like_name(line):
            continue
        # the role marker sits a line or two below the name; skip teaching staff
        role = ""
        for look in lines[idx + 1: idx + 4]:
            if look.strip().lower().rstrip(".") in ROLE:
                role = look.strip().lower().rstrip(".")
                break
        if role in STAFF and not include_staff:
            continue
        if want_section and want_section.lower() not in section.lower():
            continue
        full, amb = to_last_first(line)
        out.append({"section": section, "display_name": line,
                    "full_name": full, "ambiguous": amb})
    # de-duplicate on (section, display_name), preserving order
    seen, uniq = set(), []
    for r in out:
        k = (r["section"], r["display_name"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--out", default="roster.csv")
    ap.add_argument("--section", default="")
    ap.add_argument("--include-staff", action="store_true")
    args = ap.parse_args()

    rows = parse(read_lines(args.path), args.section or None, args.include_staff)
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["section", "display_name", "full_name", "ambiguous"])
        w.writeheader()
        w.writerows(rows)

    by_sec = {}
    for r in rows:
        by_sec.setdefault(r["section"], []).append(r)
    for sec, rs in by_sec.items():
        print(f"{len(rs):>3}  {sec}")
    amb = [r for r in rows if r["ambiguous"]]
    print(f"\n{len(rows)} names -> {args.out}")
    if amb:
        print(f"\n{len(amb)} need a one-time check (surname boundary guessed):")
        for r in amb:
            print(f"  {r['display_name']:<30} -> {r['full_name']}")
        print("\nEdit the full_name column for any that are wrong. Done once, reused every term.")


if __name__ == "__main__":
    main()
