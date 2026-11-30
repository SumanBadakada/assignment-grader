"""Local demo only: runs the app with a stand-in for the Anthropic API so the UI can be
tried without a key. Marks and feedback it produces are placeholders, not grades.

    cd backend && APP_USERS=demo@bu.edu:demo ADMIN_EMAILS=demo@bu.edu python scripts/demo_server.py
"""
import random
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn  # noqa: E402

from app import jobs  # noqa: E402


class _DemoMessages:
    def create(self, **kw):
        tool = kw["tools"][0]["input_schema"]["properties"]["criteria"]["items"]["properties"]
        keys, levels = tool["key"]["enum"], tool["mark"]["enum"]
        memo = kw["messages"][0]["content"].split("<memo>")[1].split("</memo>")[0].strip()
        lines = [l for l in memo.split("\n") if len(l.split()) > 5] or [memo[:80]]
        rnd = random.Random(memo)
        first = '"student_first_name": "'
        name = kw["messages"][0]["content"].split(first)[1].split('"')[0] if first in kw["messages"][0]["content"] else ""
        payload = {
            "criteria": [{"key": k, "mark": rnd.choice(levels[:2] if rnd.random() > 0.2 else levels),
                          "evidence_quote": rnd.choice(lines)[:120], "rationale": "Demo placeholder rationale."}
                         for k in keys],
            "categories": [{"headline": l[:60], "evidence_count": rnd.randint(1, 5), "unique_sources": rnd.randint(0, 4),
                            "relevance": rnd.choice(["strong", "partial", "weak"])} for l in lines[:3]],
            "main_idea": lines[0][:160], "structure_overlap": "none",
            "feedback": f"{name}, this is a demo placeholder comment. Real feedback needs an API key.",
            "confidence": rnd.choice(["High", "Medium", "Low"]), "flags": ["Demo mode: not a real grade."],
        }
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="record_grade", input=payload)])


jobs.set_client_factory(lambda: SimpleNamespace(messages=_DemoMessages()))

if __name__ == "__main__":
    from app.main import app
    uvicorn.run(app, host="127.0.0.1", port=8000)
