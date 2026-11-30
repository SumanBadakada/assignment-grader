import os
import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

import docx
import pytest

_tmp = tempfile.mkdtemp(prefix="grader-test-")
os.environ["DATA_DIR"] = _tmp
os.environ["APP_USERS"] = "ta@bu.edu:pw1,prof@bu.edu:pw2"
os.environ["ADMIN_EMAILS"] = "ta@bu.edu"
os.environ["ANTHROPIC_API_KEY"] = ""
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

GOOD_MEMO = [
    ("Subject: Three moves to defend GPT-5's lead in enterprise AI", False),
    ("Dear Ms. Chen,", False),
    ("GPT-5 risks losing enterprise buyers because rivals ship easier interfaces, cheaper plans and "
     "stronger privacy. Below are three findings and what each means for our roadmap.", False),
    ("Rivals win on usability, so we must simplify onboarding", True),
    ("Claude cut setup time to 4 minutes in a 2025 Gartner test [1]. Gemini reached 62% weekly "
     "retention [2]. Copilot ships inside Office for 400 million users [3]. Simpler setup drives adoption.", False),
    ("Price pressure is rising, so we should add a team tier", True),
    ("Perplexity charges $20 per seat [4]. Gemini bundles AI into Workspace at no extra cost [2]. "
     "Our churn rose 8% after the last price change [5].", False),
    ("Privacy now decides deals, so we should publish data controls", True),
    ("71% of CIOs rank data residency first [6]. Claude offers zero retention [1]. "
     "Copilot inherits Microsoft compliance [3].", False),
    ("In conclusion, acting on all three keeps us ahead through 2026.", False),
    ("Best regards,", False),
    ("References", True),
    ("[1] Gartner 2025. [2] Google I/O 2025. [3] Microsoft FY25 10-K. [4] Perplexity pricing page. "
     "[5] Internal churn data. [6] IDC CIO survey 2025.", False),
]

NO_CITE_MEMO = [
    ("Subject: AI tools", False),
    ("Hi,", False),
    ("I looked at the tools. They are all good in different ways.", False),
    ("Claude", True),
    ("Claude is good at writing and many people like it a lot.", False),
    ("Gemini", True),
    ("Gemini is made by Google and it is used by many people.", False),
]


def _write_docx(path: Path, paras):
    d = docx.Document()
    for text, bold in paras:
        p = d.add_paragraph()
        r = p.add_run(text)
        r.bold = bold
    d.save(path)


@pytest.fixture
def export_zip(tmp_path):
    """A small Blackboard-style export: two students, one with two attempts, one late."""
    files = tmp_path / "files"
    files.mkdir()
    entries = [
        ("Memo_chenl_attempt_2026-09-14-10-00-00_draft.docx", "Name: Lily Chen (chenl)", GOOD_MEMO[:5]),
        ("Memo_chenl_attempt_2026-09-14-11-30-00_final.docx", "Name: Lily Chen (chenl)", GOOD_MEMO),
        ("Memo_patelr_attempt_2026-09-16-09-00-00_memo.docx", "Name: Raj Patel (patelr)", NO_CITE_MEMO),
    ]
    for fname, name_line, paras in entries:
        _write_docx(files / fname, paras)
        stem = fname.split("_attempt_")[0] + "_attempt_" + fname.split("_attempt_")[1].split("_")[0]
        (files / f"{stem}.txt").write_text(f"{name_line}\nDate Submitted: x\n")
    zpath = tmp_path / "export.zip"
    with zipfile.ZipFile(zpath, "w") as z:
        for f in files.iterdir():
            z.write(f, f.name)
    return zpath


class FakeMessages:
    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.calls = []

    def create(self, **kw):
        self.calls.append(kw)
        return self.behaviour(kw)


class FakeClient:
    def __init__(self, behaviour):
        self.messages = FakeMessages(behaviour)


def tool_response(payload):
    return SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="record_grade", input=payload)])


def es729_payload(memo_text, mark="Excellent", first="Lily", quote=None):
    keys = ["subject_line", "introduction", "headlines", "inductive_structure", "evidence", "writing_style"]
    q = quote or memo_text.split("\n")[0][:80]
    return {
        "criteria": [{"key": k, "mark": mark, "evidence_quote": q, "rationale": "ok"} for k in keys],
        "categories": [{"headline": "x", "evidence_count": 3, "unique_sources": 2, "relevance": "strong"}],
        "main_idea": q, "structure_overlap": "none",
        "feedback": f"{first}, this is excellent.", "confidence": "High", "flags": [],
    }
