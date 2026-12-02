from conftest import FakeClient, es729_payload, tool_response

from app.engine import metrics, rules
from app.engine.grader import grade_submission, quote_in_memo
from app.engine.intake import run_intake
from app.engine.profiles import DEDUCTIVE_MEMO_A4, ES729_EMAIL_MEMO, INDUCTIVE_MEMO, validate_profile


def test_seed_profiles_valid():
    assert validate_profile(ES729_EMAIL_MEMO) == []
    assert validate_profile(INDUCTIVE_MEMO) == []
    assert validate_profile(DEDUCTIVE_MEMO_A4) == []


def _marks(profile, default, **over):
    m = {c["key"]: default for c in profile["criteria"]}
    m.update(over)
    return m


def test_es729_decision_rule():
    P = ES729_EMAIL_MEMO
    assert rules.derive_overall(P, _marks(P, "Excellent"))["overall"] == "High Pass"
    assert rules.derive_overall(P, _marks(P, "Excellent", evidence="Resubmit"))["overall"] == "Resubmit"
    four_with_keys = _marks(P, "Excellent", subject_line="Good", writing_style="Good")
    assert rules.derive_overall(P, four_with_keys)["overall"] == "High Pass"
    four_without = _marks(P, "Excellent", evidence="Good", writing_style="Good")
    assert rules.derive_overall(P, four_without)["overall"] == "Pass"


def test_late_caps_high_pass():
    P = ES729_EMAIL_MEMO
    fin = rules.finalize(P, _marks(P, "Excellent"), {"has_citations": True}, late=True)
    assert fin["overall"] == "Pass"
    assert any("late" in f.lower() for f in fin["rule_flags"])


def test_no_citations_fails_criterion():
    P = ES729_EMAIL_MEMO
    fin = rules.finalize(P, _marks(P, "Excellent"), {"has_citations": False}, late=False)
    assert fin["marks"]["evidence"] == "Resubmit"
    assert fin["overall"] == "Resubmit"


def test_weighted_profile_without_points_shows_mix():
    P = INDUCTIVE_MEMO
    res = rules.derive_overall(P, _marks(P, "Meets", synthesis="Below"))
    assert "1 Below" in res["overall"] and res["score"] is None


def test_metrics_strip_citations_and_passive():
    text = ("The plan was approved by the board [1]. We cut costs by 12% (Smith, 2024). "
            "Sales grew in every region.")
    m = metrics.style_metrics(text)
    assert m["sentences"] == 3
    assert m["passive_pct"] > 30
    assert metrics.count_intext_citations(text) == 2


def test_canary_detection():
    body = "First para.\nSecond para.\nThird para with pebble in it.\nLast para under an lighthouse."
    hits = metrics.check_canaries(body, [{"word": "lighthouse", "where": "last_paragraph"},
                                         {"word": "pebble", "where": "paragraph:3"}])
    assert {h["word"] for h in hits} == {"lighthouse", "pebble"}
    assert all(h["in_planted_position"] for h in hits)


def test_quote_check():
    memo = "Claude cut setup time to 4 minutes in a 2025 Gartner test."
    assert quote_in_memo("Claude cut setup time to 4 minutes", memo)
    assert not quote_in_memo("Ryan argued that pricing matters most", memo)


def test_intake_selects_attempt_and_keeps_everyone(export_zip, tmp_path):
    data = run_intake(export_zip, tmp_path / "out", due="2026-09-14 12:00", entities=["Claude", "Gemini"])
    subs = {s["full_name"]: s for s in data["submissions"]}
    assert set(subs) == {"Chen, Lily", "Patel, Raj"}
    assert subs["Chen, Lily"]["file"].endswith("final.docx")
    assert subs["Chen, Lily"]["late_status"] == "On-time"
    assert subs["Patel, Raj"]["late_status"].startswith("Late")
    assert subs["Patel, Raj"]["signals"]["entity_named_headlines"]


def test_grade_submission_flags_foreign_quote_and_applies_rules(export_zip, tmp_path):
    data = run_intake(export_zip, tmp_path / "out", due="2026-09-14 12:00")
    raj = next(s for s in data["submissions"] if s["full_name"] == "Patel, Raj")
    memo = raj["signals"]["full_text"]
    client = FakeClient(lambda kw: tool_response(
        es729_payload(memo, first="Raj", quote="Lily argued that onboarding is the main risk")))
    out = grade_submission(client, "test-model", ES729_EMAIL_MEMO, {"word_target": 500},
                           {"signals": raj["signals"], "first_name": "Raj", "late_status": raj["late_status"]})
    assert out["marks"]["evidence"] == "Resubmit"  # no citations
    assert out["overall"] == "Resubmit"
    assert any("not found in this memo" in f for f in out["flags"])
    assert out["confidence"] == "Low"
    call = client.messages.calls[0]
    assert "<memo>" in call["messages"][0]["content"]
    assert "Lily" not in call["messages"][0]["content"]  # only this student's memo is sent
    assert call["tool_choice"]["name"] == "record_grade"
    assert call["system"][0]["cache_control"]["type"] == "ephemeral"


def test_grade_submission_retries_bad_output(export_zip, tmp_path):
    data = run_intake(export_zip, tmp_path / "out", due="2026-09-14 12:00")
    lily = next(s for s in data["submissions"] if s["full_name"] == "Chen, Lily")
    memo = lily["signals"]["full_text"]
    seq = iter([{"criteria": [], "feedback": ""}, es729_payload(memo)])
    client = FakeClient(lambda kw: tool_response(next(seq)))
    out = grade_submission(client, "m", ES729_EMAIL_MEMO, {}, {"signals": lily["signals"], "first_name": "Lily",
                                                                "late_status": "On-time"})
    assert len(client.messages.calls) == 2
    assert out["overall"] == "High Pass"


def test_a4_canary_flags_via_rules():
    P = DEDUCTIVE_MEMO_A4
    body = "Para one.\nPara two.\nPara three mentions a pebble.\nClosing under an lighthouse."
    m = metrics.compute({"full_text": body, "footnote_count": 3},
                        [{"word": "lighthouse", "where": "last_paragraph"}, {"word": "pebble", "where": "paragraph:3"}])
    fin = rules.finalize(P, _marks(P, "Meets"), m, late=False)
    assert sum("letter grade" in f for f in fin["rule_flags"]) == 2


def test_postgres_url_normalized():
    from app.db import normalize_url
    assert normalize_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_url("postgresql://u:p@h/db?sslmode=require") == "postgresql+psycopg://u:p@h/db?sslmode=require"
    assert normalize_url("sqlite:///x.db") == "sqlite:///x.db"
