"""PostgreSQL persistence for Roadwise.

SQLite is intentionally unsupported.  A missing or non-PostgreSQL
``DATABASE_URL`` fails fast so development and production cannot silently use
different database semantics.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, Integer, String, Text, create_engine, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
if not DATABASE_URL.startswith("postgresql+psycopg://"):
    raise RuntimeError("DATABASE_URL 必须配置为 PostgreSQL，例如 postgresql+psycopg://user:password@host:5432/roadwise")

engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=1800)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class UserRecord(Base):
    __tablename__ = "users"
    user_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(32), default="member")
    avatar_data_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SessionRecord(Base):
    __tablename__ = "sessions"
    session_id: Mapped[str] = mapped_column(String(180), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(80), index=True)
    messages_json: Mapped[str] = mapped_column(Text, default="[]")
    title: Mapped[str] = mapped_column(String(240), default="新会话")
    started: Mapped[int] = mapped_column(Integer, default=0)
    pinned: Mapped[bool] = mapped_column(default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class ProjectRecord(Base):
    __tablename__ = "projects"
    project_id: Mapped[str] = mapped_column(String(180), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(80), index=True)
    state_json: Mapped[str] = mapped_column(Text, default="{}")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class UsageRecord(Base):
    __tablename__ = "usage_stats"
    owner_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[int] = mapped_column(Integer, default=0)


def init_db() -> None:
    """Kept for compatibility; schema changes are managed by Alembic."""
    return None


def _session_messages(record: SessionRecord) -> list[dict[str, Any]]:
    try:
        messages = json.loads(record.messages_json)
    except (TypeError, ValueError):
        return []
    return messages if isinstance(messages, list) else []


def get_session_snapshot(session_id: str, owner_id: str = "system") -> tuple[list[dict[str, Any]], bool]:
    with SessionLocal() as db:
        record = db.get(SessionRecord, session_id)
        if not record or record.owner_id != owner_id:
            return [], False
        if record.deleted_at is not None:
            return [], True
        return _session_messages(record), False


def get_session(session_id: str, owner_id: str = "system") -> list[dict[str, Any]]:
    messages, _ = get_session_snapshot(session_id, owner_id)
    return messages


def list_sessions(owner_id: str = "system") -> list[dict[str, Any]]:
    with SessionLocal() as db:
        records = db.scalars(select(SessionRecord).where(
            SessionRecord.owner_id == owner_id, SessionRecord.deleted_at.is_(None), SessionRecord.started == 1,
        ).order_by(SessionRecord.pinned.desc(), SessionRecord.updated_at.desc())).all()
        return [{"id": item.session_id, "title": item.title, "time": item.updated_at.isoformat(),
                 "started": True, "pinned": item.pinned} for item in records]


def _lock_session(db, session_id: str, owner_id: str, *, create: bool) -> SessionRecord | None:
    if create:
        db.execute(insert(SessionRecord).values(session_id=session_id, owner_id=owner_id)
                   .on_conflict_do_nothing(index_elements=[SessionRecord.session_id]))
    record = db.scalar(select(SessionRecord).where(SessionRecord.session_id == session_id).with_for_update())
    if record and record.owner_id != owner_id:
        raise PermissionError("无权修改该会话")
    return record


def save_session(
    session_id: str, messages: list[dict[str, Any]] | None, title: str | None = None,
    owner_id: str = "system", *, pinned: bool | None = None,
) -> bool:
    with SessionLocal.begin() as db:
        record = _lock_session(db, session_id, owner_id, create=bool(messages))
        if not record or record.deleted_at is not None:
            return False
        if messages:
            record.messages_json = json.dumps(messages, ensure_ascii=False)
            record.started = 1
        if title:
            record.title = title
        if pinned is not None:
            record.pinned = pinned
        return True


def append_session_message(
    session_id: str, message: dict[str, Any], owner_id: str, *, title: str | None = None, create: bool = False,
) -> list[dict[str, Any]] | None:
    with SessionLocal.begin() as db:
        record = _lock_session(db, session_id, owner_id, create=create)
        if not record or record.deleted_at is not None:
            return None
        messages = [*_session_messages(record), message]
        record.messages_json = json.dumps(messages, ensure_ascii=False)
        record.started = 1
        if title and record.title == "新会话":
            record.title = title
        return messages


def delete_session(session_id: str, owner_id: str = "system") -> bool:
    with SessionLocal.begin() as db:
        record = _lock_session(db, session_id, owner_id, create=True)
        if record.deleted_at is not None:
            return False
        record.deleted_at = datetime.now(timezone.utc)
        return True


def get_project_state(project_id: str, owner_id: str = "system") -> dict[str, Any] | None:
    with SessionLocal() as db:
        record = db.get(ProjectRecord, project_id)
        if not record or record.owner_id != owner_id:
            return None
        try:
            return json.loads(record.state_json)
        except (TypeError, ValueError):
            return None


def list_project_states(owner_id: str = "system") -> list[dict[str, Any]]:
    with SessionLocal() as db:
        records = db.scalars(select(ProjectRecord).where(ProjectRecord.owner_id == owner_id).order_by(ProjectRecord.updated_at.desc())).all()
        result = []
        for item in records:
            try:
                result.append(json.loads(item.state_json))
            except (TypeError, ValueError):
                result.append({"projectId": item.project_id})
        return result


def save_project_state(project_id: str, state: dict[str, Any], owner_id: str = "system") -> None:
    with SessionLocal.begin() as db:
        record = db.get(ProjectRecord, project_id)
        if record is None:
            record = ProjectRecord(project_id=project_id, owner_id=owner_id)
            db.add(record)
        if record.owner_id != owner_id:
            raise PermissionError("无权修改该项目")
        record.state_json = json.dumps({**state, "projectId": project_id}, ensure_ascii=False)


def increment_usage(input_chars: int, output_chars: int, owner_id: str = "system") -> dict[str, int]:
    with SessionLocal.begin() as db:
        for name, amount in (("requests", 1), ("inputChars", input_chars), ("outputChars", output_chars)):
            record = db.get(UsageRecord, {"owner_id": owner_id, "name": name})
            if record is None:
                db.add(UsageRecord(owner_id=owner_id, name=name, value=amount))
            else:
                record.value += amount
        return {item.name: item.value for item in db.scalars(select(UsageRecord).where(UsageRecord.owner_id == owner_id)).all()}
