"""Background grading. Each submission is its own task; every one ends graded or with a visible error."""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from sqlmodel import Session, select

from .config import settings
from .db import Run, Submission, engine
from .engine.grader import GradingError, grade_submission

log = logging.getLogger("grader.jobs")

_executor = ThreadPoolExecutor(max_workers=max(1, settings.concurrency))
_lock = threading.Lock()
_client_factory = None


def set_client_factory(factory) -> None:
    """Tests inject a fake client here."""
    global _client_factory
    _client_factory = factory


def _client():
    if _client_factory:
        return _client_factory()
    if not settings.anthropic_api_key:
        raise GradingError("No Anthropic API key is configured on the server (ANTHROPIC_API_KEY).")
    import anthropic
    return anthropic.Anthropic(api_key=settings.anthropic_api_key, max_retries=4)


def _run_dict(run: Run) -> dict:
    return {
        "assignment_name": run.assignment_name, "section": run.section,
        "word_target": run.word_target, "entities": run.entities, "instructions": run.instructions,
    }


def _grade_one(sub_id: int) -> None:
    with Session(engine) as s:
        sub = s.get(Submission, sub_id)
        run = s.get(Run, sub.run_id)
        sub.status, sub.error = "grading", ""
        s.add(sub)
        s.commit()
        profile = run.profile_snapshot
        payload = {"signals": sub.signals, "first_name": sub.first_name, "late_status": sub.late_status}
        run_d = _run_dict(run)
    try:
        result = grade_submission(_client(), settings.model, profile, run_d, payload)
    except Exception as e:  # keep the student visible with the reason
        log.exception("grading failed for submission %s", sub_id)
        with Session(engine) as s:
            sub = s.get(Submission, sub_id)
            sub.status, sub.error = "error", str(e)[:1000]
            s.add(sub)
            s.commit()
        _maybe_finish(sub.run_id)
        return
    with Session(engine) as s:
        sub = s.get(Submission, sub_id)
        sub.ai_result = result["ai_result"]
        sub.metrics = result["metrics"]
        sub.ai_marks = dict(result["marks"])
        sub.marks = dict(result["marks"])
        sub.overall = result["overall"]
        sub.overall_detail = result["overall_detail"]
        sub.feedback = sub.ai_feedback = result["feedback"]
        sub.confidence = result["confidence"]
        sub.flags = result["flags"]
        sub.model = result["model"]
        sub.status = "graded"
        sub.approved = False
        sub.edited = False
        sub.graded_at = datetime.now(timezone.utc)
        s.add(sub)
        s.commit()
        run_id = sub.run_id
    _maybe_finish(run_id)


def _maybe_finish(run_id: int) -> None:
    with _lock, Session(engine) as s:
        subs = s.exec(select(Submission).where(Submission.run_id == run_id)).all()
        if all(x.status in ("graded", "error", "skipped") for x in subs):
            run = s.get(Run, run_id)
            run.status = "graded"
            s.add(run)
            s.commit()


def enqueue(run_id: int, sub_ids: list[int]) -> None:
    with Session(engine) as s:
        run = s.get(Run, run_id)
        run.status = "grading"
        s.add(run)
        for sid in sub_ids:
            sub = s.get(Submission, sid)
            sub.status = "pending"
            s.add(sub)
        s.commit()
    for sid in sub_ids:
        _executor.submit(_grade_one, sid)


def resume_pending() -> None:
    """After a restart, requeue anything that was pending or mid-grade."""
    with Session(engine) as s:
        subs = s.exec(select(Submission).where(Submission.status.in_(["pending", "grading"]))).all()
        by_run: dict[int, list[int]] = {}
        for x in subs:
            run = s.get(Run, x.run_id)
            if run and run.status == "grading":
                by_run.setdefault(x.run_id, []).append(x.id)
    for rid, ids in by_run.items():
        enqueue(rid, ids)
