from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, Column
from sqlmodel import Field, Session, SQLModel, create_engine, select

from .config import settings


class Profile(SQLModel, table=True):
    id: str = Field(primary_key=True)
    name: str
    data: dict = Field(sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Run(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    owner: str = Field(index=True)
    profile_id: str
    profile_snapshot: dict = Field(sa_column=Column(JSON))
    assignment_name: str = ""
    section: str = ""
    due: str = ""
    grace: int = 60
    word_target: int = 500
    tolerance: float = 0.10
    entities: list = Field(default_factory=list, sa_column=Column(JSON))
    round_name: str = "initial"
    instructions: str = ""
    status: str = "created"  # created, intake_done, grading, graded, error
    intake_report: str = ""
    missing: list = Field(default_factory=list, sa_column=Column(JSON))
    notes: list = Field(default_factory=list, sa_column=Column(JSON))
    error: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Submission(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: int = Field(index=True, foreign_key="run.id")
    full_name: str
    first_name: str = ""
    username: str = ""
    file: str = ""
    submitted: str = ""
    late_status: str = ""
    attempts: int = 1
    attempt_note: str = ""
    signals: dict = Field(default_factory=dict, sa_column=Column(JSON))
    status: str = "pending"  # pending, grading, graded, error, skipped
    error: str = ""
    ai_result: dict = Field(default_factory=dict, sa_column=Column(JSON))
    metrics: dict = Field(default_factory=dict, sa_column=Column(JSON))
    ai_marks: dict = Field(default_factory=dict, sa_column=Column(JSON))
    marks: dict = Field(default_factory=dict, sa_column=Column(JSON))
    overall: str = ""
    overall_detail: str = ""
    feedback: str = ""
    ai_feedback: str = ""
    confidence: str = ""
    flags: list = Field(default_factory=list, sa_column=Column(JSON))
    approved: bool = False
    edited: bool = False
    model: str = ""
    graded_at: Optional[datetime] = None


def normalize_url(url: str) -> str:
    """Hosted Postgres providers (Neon, Supabase, Render) hand out postgres:// or
    postgresql:// URLs; SQLAlchemy needs the psycopg driver named explicitly."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def make_engine(url: str | None = None):
    url = normalize_url(url or settings.database_url)
    if url.startswith("sqlite:///"):
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True)


engine = make_engine()


def init_db(seed_profiles: list[dict[str, Any]]) -> None:
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        for p in seed_profiles:
            if not s.get(Profile, p["id"]):
                s.add(Profile(id=p["id"], name=p["name"], data=p))
        s.commit()


def get_session():
    with Session(engine) as s:
        yield s


__all__ = ["Profile", "Run", "Submission", "engine", "init_db", "get_session", "select", "Session"]
