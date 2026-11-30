"""Runs the validated intake script from the original skill on an uploaded export.

The vendored script is run as a subprocess so it behaves exactly as it did in the
skill (it was checked against a real Blackboard export: names, timestamps and
attempt selection).
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

VENDOR = Path(__file__).parent / "vendor"


class IntakeError(RuntimeError):
    pass


def roster_to_csv(roster_path: Path, out_csv: Path) -> Path:
    """Accept a roster as CSV (used as is) or a Blackboard roster paste in .docx/.txt."""
    if roster_path.suffix.lower() == ".csv":
        return roster_path
    proc = subprocess.run(
        [sys.executable, "-I", str(VENDOR / "roster.py"), str(roster_path), "--out", str(out_csv)],
        capture_output=True, text=True, timeout=120,
    )
    if proc.returncode != 0:
        raise IntakeError(f"roster could not be read: {proc.stderr.strip()[-500:]}")
    return out_csv


def roster_first_names(roster_csv: Path | None) -> dict[str, str]:
    out = {}
    if not roster_csv or not roster_csv.exists():
        return out
    with open(roster_csv, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            full = (row.get("full_name") or "").strip()
            if "," in full:
                out[full] = full.split(",", 1)[1].strip().split()[0]
    return out


def first_name(full_name: str) -> str:
    if "," in full_name:
        rest = full_name.split(",", 1)[1].strip()
        return rest.split()[0] if rest else ""
    return full_name.split()[0] if full_name.split() else ""


def run_intake(input_path: Path, out_dir: Path, *, due: str = "", grace: int = 60,
               words: int = 500, tolerance: float = 0.10, entities: list[str] | None = None,
               section: str = "", assignment: str = "", roster_csv: Path | None = None,
               round_name: str = "initial", resubmit_due: str = "") -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, str(VENDOR / "intake.py"),
        "--input", str(input_path), "--out", str(out_dir),
        "--grace", str(grace), "--words", str(words), "--tolerance", str(tolerance),
        "--section", section, "--assignment", assignment or "Memo",
        "--round", round_name, "--batch", "1000",
    ]
    if due:
        cmd += ["--due", due]
    if resubmit_due:
        cmd += ["--resubmit-due", resubmit_due]
    if entities:
        cmd += ["--entities", ",".join(entities)]
    if roster_csv:
        cmd += ["--roster", str(roster_csv)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=str(VENDOR))
    if proc.returncode != 0:
        raise IntakeError((proc.stderr or proc.stdout).strip()[-1500:])
    data = json.loads((out_dir / "submissions.json").read_text(encoding="utf-8"))
    report = (out_dir / "intake_report.txt").read_text(encoding="utf-8")
    data["report"] = report
    return data
