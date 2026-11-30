from __future__ import annotations

import hmac
import logging
import re
import shutil
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlmodel import Session, select
from starlette.middleware.sessions import SessionMiddleware

from . import jobs
from .config import settings
from .db import Profile, Run, Submission, get_session, init_db
from .engine import export, rules
from .engine.intake import IntakeError, first_name, roster_first_names, roster_to_csv, run_intake
from .engine.profiles import SEED_PROFILES, validate_profile

logging.basicConfig(level=logging.INFO)
BB_NAME = re.compile(r"^(?P<assign>.+?)_(?P<who>[^_]+)_attempt_", re.I)
MAX_UPLOAD = 200 * 1024 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db(SEED_PROFILES)
    jobs.resume_pending()
    yield


app = FastAPI(title="Assignment Grader", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, same_site="lax",
                   https_only=settings.https_only, max_age=60 * 60 * 12)


# ---------------------------------------------------------------- auth

def current_user(request: Request) -> str:
    email = request.session.get("user")
    if not email or email not in settings.users:
        raise HTTPException(401, "Sign in first")
    return email


def is_admin(email: str) -> bool:
    return email in settings.admins


class LoginIn(BaseModel):
    email: str
    password: str


@app.post("/api/login")
def login(body: LoginIn, request: Request):
    email = body.email.strip().lower()
    pw = settings.users.get(email)
    if not pw or not hmac.compare_digest(pw.encode(), body.password.encode()):
        raise HTTPException(401, "Email or password is wrong")
    request.session["user"] = email
    return {"email": email, "admin": is_admin(email)}


@app.post("/api/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@app.get("/api/me")
def me(user: str = Depends(current_user)):
    return {"email": user, "admin": is_admin(user), "api_key_configured": bool(settings.anthropic_api_key) or jobs._client_factory is not None,
            "model": settings.model}


# ---------------------------------------------------------------- profiles

@app.get("/api/profiles")
def list_profiles(user: str = Depends(current_user), s: Session = Depends(get_session)):
    return [p.data for p in s.exec(select(Profile)).all()]


@app.put("/api/profiles/{pid}")
def save_profile(pid: str, body: dict, user: str = Depends(current_user), s: Session = Depends(get_session)):
    if not is_admin(user):
        raise HTTPException(403, "Only admins can edit rubric profiles")
    body["id"] = pid
    errs = validate_profile(body)
    if errs:
        raise HTTPException(422, "; ".join(errs))
    p = s.get(Profile, pid) or Profile(id=pid, name=body["name"], data=body)
    p.name, p.data = body["name"], body
    s.add(p)
    s.commit()
    return body


# ---------------------------------------------------------------- runs

def _run_or_404(s: Session, run_id: int, user: str) -> Run:
    run = s.get(Run, run_id)
    if not run or (run.owner != user and not is_admin(user)):
        raise HTTPException(404, "Run not found")
    return run


def _sub_summary(x: Submission) -> dict:
    return {
        "id": x.id, "full_name": x.full_name, "first_name": x.first_name, "submitted": x.submitted,
        "late_status": x.late_status, "attempts": x.attempts, "attempt_note": x.attempt_note,
        "word_count": (x.signals or {}).get("word_count"), "readable": "_error" not in (x.signals or {}),
        "status": x.status, "error": x.error, "marks": x.marks, "overall": x.overall,
        "confidence": x.confidence, "flags": x.flags, "approved": x.approved, "edited": x.edited,
    }


def _run_dict(run: Run, subs: list[Submission] | None = None) -> dict:
    d = run.model_dump(exclude={"profile_snapshot"})
    d["profile"] = run.profile_snapshot
    d["created_at"] = run.created_at.isoformat()
    if subs is not None:
        d["submissions"] = [_sub_summary(x) for x in subs]
    return d


@app.get("/api/runs")
def list_runs(user: str = Depends(current_user), s: Session = Depends(get_session)):
    q = select(Run).order_by(Run.created_at.desc())
    if not is_admin(user):
        q = q.where(Run.owner == user)
    out = []
    for r in s.exec(q).all():
        subs = s.exec(select(Submission).where(Submission.run_id == r.id)).all()
        d = _run_dict(r)
        d["counts"] = {
            "total": len(subs),
            "graded": sum(1 for x in subs if x.status == "graded"),
            "approved": sum(1 for x in subs if x.approved),
            "errors": sum(1 for x in subs if x.status == "error"),
        }
        out.append(d)
    return out


async def _save_upload(up: UploadFile, dest: Path) -> Path:
    size = 0
    with open(dest, "wb") as fh:
        while chunk := await up.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_UPLOAD:
                raise HTTPException(413, "File is larger than 200 MB")
            fh.write(chunk)
    return dest


@app.post("/api/runs")
async def create_run(
    profile_id: str = Form(...),
    assignment_name: str = Form(""),
    section: str = Form(""),
    due: str = Form(""),
    grace: int = Form(60),
    word_target: int = Form(500),
    tolerance: float = Form(0.10),
    entities: str = Form(""),
    round_name: str = Form("initial"),
    instructions: str = Form(""),
    submissions: UploadFile = File(...),
    roster: Optional[UploadFile] = File(None),
    user: str = Depends(current_user),
    s: Session = Depends(get_session),
):
    prof = s.get(Profile, profile_id)
    if not prof:
        raise HTTPException(422, "Unknown rubric profile")
    sub_name = Path(submissions.filename or "upload.zip").name
    if not sub_name.lower().endswith((".zip", ".docx", ".pdf")):
        raise HTTPException(422, "Upload the Blackboard export .zip")
    if round_name not in ("initial", "resubmit"):
        raise HTTPException(422, "round must be initial or resubmit")
    ent = [e.strip() for e in entities.split(",") if e.strip()]
    run = Run(owner=user, profile_id=profile_id, profile_snapshot=prof.data, assignment_name=assignment_name,
              section=section, due=due, grace=grace, word_target=word_target, tolerance=tolerance,
              entities=ent, round_name=round_name, instructions=instructions)
    s.add(run)
    s.commit()
    s.refresh(run)

    settings.data_dir.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f"run{run.id}_", dir=str(settings.data_dir)))
    try:
        upload_dir = work / "upload"
        upload_dir.mkdir()
        src = await _save_upload(submissions, upload_dir / sub_name)
        roster_csv = None
        if roster and roster.filename:
            rp = await _save_upload(roster, work / Path(roster.filename).name)
            roster_csv = roster_to_csv(rp, work / "roster.csv")
        data = run_intake(src if src.suffix.lower() == ".zip" else upload_dir, work / "intake",
                          due=due, grace=grace, words=word_target, tolerance=tolerance, entities=ent,
                          section=section, assignment=assignment_name, roster_csv=roster_csv,
                          round_name=round_name)
        firsts = roster_first_names(roster_csv)
        for rec in data["submissions"]:
            full = rec.get("full_name") or rec.get("file")
            m = BB_NAME.match(rec.get("file", ""))
            s.add(Submission(
                run_id=run.id, full_name=full, first_name=firsts.get(full) or first_name(full),
                username=m.group("who") if m else "", file=rec.get("file", ""),
                submitted=rec.get("submitted", ""), late_status=rec.get("late_status", ""),
                attempts=rec.get("attempts", 1), attempt_note=rec.get("attempt_note", ""),
                signals=rec.get("signals", {}),
                status="skipped" if "_error" in rec.get("signals", {}) else "pending",
                error=rec.get("signals", {}).get("_error", ""),
            ))
        run.intake_report = data.get("report", "")
        run.missing = data.get("missing", [])
        run.notes = data.get("notes", [])
        run.status = "intake_done"
        if ent == [] and data.get("config", {}).get("entities"):
            run.entities = data["config"]["entities"]
        s.add(run)
        s.commit()
    except IntakeError as e:
        run.status, run.error = "error", str(e)
        s.add(run)
        s.commit()
        raise HTTPException(422, f"Could not read the export: {e}")
    finally:
        # keep only extracted text in the database; the uploaded files are not retained
        shutil.rmtree(work, ignore_errors=True)
    subs = s.exec(select(Submission).where(Submission.run_id == run.id).order_by(Submission.full_name)).all()
    return _run_dict(run, subs)


@app.get("/api/runs/{run_id}")
def get_run(run_id: int, user: str = Depends(current_user), s: Session = Depends(get_session)):
    run = _run_or_404(s, run_id, user)
    subs = s.exec(select(Submission).where(Submission.run_id == run.id).order_by(Submission.full_name)).all()
    return _run_dict(run, subs)


@app.delete("/api/runs/{run_id}")
def delete_run(run_id: int, user: str = Depends(current_user), s: Session = Depends(get_session)):
    run = _run_or_404(s, run_id, user)
    for x in s.exec(select(Submission).where(Submission.run_id == run.id)).all():
        s.delete(x)
    s.delete(run)
    s.commit()
    return {"ok": True}


class GradeIn(BaseModel):
    submission_ids: list[int] | None = None
    only_ungraded: bool = True


@app.post("/api/runs/{run_id}/grade")
def grade_run(run_id: int, body: GradeIn, user: str = Depends(current_user), s: Session = Depends(get_session)):
    run = _run_or_404(s, run_id, user)
    if not settings.anthropic_api_key and jobs._client_factory is None:
        raise HTTPException(409, "No Anthropic API key is configured on the server yet.")
    subs = s.exec(select(Submission).where(Submission.run_id == run.id)).all()
    ids = []
    for x in subs:
        if x.status == "skipped":
            continue
        if body.submission_ids is not None and x.id not in body.submission_ids:
            continue
        if body.only_ungraded and x.status == "graded":
            continue
        if x.status == "grading":
            continue
        ids.append(x.id)
    jobs.enqueue(run.id, ids)
    return {"queued": len(ids)}


# ---------------------------------------------------------------- submissions

def _sub_or_404(s: Session, sid: int, user: str) -> tuple[Submission, Run]:
    sub = s.get(Submission, sid)
    if not sub:
        raise HTTPException(404, "Not found")
    run = _run_or_404(s, sub.run_id, user)
    return sub, run


@app.get("/api/submissions/{sid}")
def get_submission(sid: int, user: str = Depends(current_user), s: Session = Depends(get_session)):
    sub, run = _sub_or_404(s, sid, user)
    d = sub.model_dump()
    d["graded_at"] = sub.graded_at.isoformat() if sub.graded_at else None
    return d


class SubPatch(BaseModel):
    marks: dict[str, str] | None = None
    feedback: str | None = None
    approved: bool | None = None


@app.patch("/api/submissions/{sid}")
def patch_submission(sid: int, body: SubPatch, user: str = Depends(current_user), s: Session = Depends(get_session)):
    sub, run = _sub_or_404(s, sid, user)
    prof = run.profile_snapshot
    if body.marks is not None:
        keys = {c["key"] for c in prof["criteria"]}
        for k, v in body.marks.items():
            if k not in keys or v not in prof["levels"]:
                raise HTTPException(422, f"Invalid mark {k}={v}")
        marks = dict(sub.marks or {})
        marks.update(body.marks)
        sub.marks = marks
        res = rules.overall_after_edit(prof, marks, str(sub.late_status).startswith("Late"))
        sub.overall, sub.overall_detail = res["overall"], res["detail"]
        sub.edited = True
    if body.feedback is not None:
        sub.feedback = body.feedback
        sub.edited = True
    if body.approved is not None:
        if body.approved and sub.status != "graded":
            raise HTTPException(409, "Only graded submissions can be approved")
        sub.approved = body.approved
    s.add(sub)
    s.commit()
    return _sub_summary(sub)


@app.get("/api/submissions/{sid}/feedback.docx")
def submission_docx(sid: int, user: str = Depends(current_user), s: Session = Depends(get_session)):
    sub, run = _sub_or_404(s, sid, user)
    data = export.feedback_docx(run.profile_snapshot, _run_dict(run), sub.model_dump())
    fname = export.safe_filename(sub.full_name) + ".docx"
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@app.get("/api/runs/{run_id}/export.zip")
def export_run(run_id: int, approved_only: bool = True, user: str = Depends(current_user),
               s: Session = Depends(get_session)):
    run = _run_or_404(s, run_id, user)
    subs = s.exec(select(Submission).where(Submission.run_id == run.id).order_by(Submission.full_name)).all()
    chosen = [x.model_dump() for x in subs if x.status == "graded" and (x.approved or not approved_only)]
    if not chosen:
        raise HTTPException(409, "Nothing to export yet: approve at least one graded student")
    data = export.export_zip(run.profile_snapshot, _run_dict(run), chosen)
    name = export.safe_filename(f"{run.assignment_name or 'grades'} {run.section}".strip()) + ".zip"
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/health")
def health():
    return {"ok": True}


# ---------------------------------------------------------------- front end

if settings.static_dir.exists():
    app.mount("/assets", StaticFiles(directory=settings.static_dir / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        return FileResponse(settings.static_dir / "index.html")
