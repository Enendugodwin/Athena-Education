"""Database engine, session and tenant (RLS) context handling."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    echo=settings.db_echo,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)

# Migrations and seeds connect as the schema owner, which bypasses RLS by
# ownership. The API never uses this engine.
owner_engine = create_engine(
    settings.database_owner_url,
    pool_pre_ping=True,
    pool_size=2,
    max_overflow=2,
    echo=False,
    future=True,
)
OwnerSession = sessionmaker(bind=owner_engine, autoflush=False, expire_on_commit=False, future=True)


@contextmanager
def owner_session() -> Iterator[Session]:
    session = OwnerSession()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@event.listens_for(Session, "after_begin")
def _apply_rls_context(session: Session, transaction, connection) -> None:  # pragma: no cover - hook
    """Re-apply the RLS context on every new transaction.

    A ``commit()`` inside a request (for example before dispatching a job) ends
    the transaction and therefore drops ``SET LOCAL``. Binding the context to
    the session and re-applying it in ``after_begin`` makes that impossible.
    """
    ctx = session.info.get("rls_context")
    if not ctx or not settings.rls_enabled:
        return
    connection.execute(
        text(
            "SELECT set_config('app.current_school_id', :sid, true),"
            "       set_config('app.current_user_id', :uid, true),"
            "       set_config('app.is_platform_admin', :adm, true)"
        ),
        {
            "sid": ctx.get("school_id") or "",
            "uid": ctx.get("user_id") or "",
            "adm": "true" if ctx.get("is_platform_admin") else "false",
        },
    )


@contextmanager
def session_scope(
    *,
    school_id: str | None = None,
    user_id: str | None = None,
    is_platform_admin: bool = False,
) -> Iterator[Session]:
    """Session bound to an explicit row-level-security context.

    ``SET LOCAL`` is transaction scoped, so a connection returned to the pool
    can never leak one tenant's context into another request.
    """
    session = SessionLocal()
    try:
        if settings.rls_enabled:
            session.info["rls_context"] = {
                "school_id": school_id,
                "user_id": user_id,
                "is_platform_admin": is_platform_admin,
            }
            # Apply immediately too, so the very first read is already scoped.
            set_tenant_context(
                session,
                school_id=school_id,
                user_id=user_id,
                is_platform_admin=is_platform_admin,
            )
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db_session(
    *,
    school_id: str | None = None,
    user_id: str | None = None,
    is_platform_admin: bool = False,
) -> Iterator[Session]:
    """FastAPI dependency implementation (context from the authenticated principal)."""
    with session_scope(
        school_id=school_id, user_id=user_id, is_platform_admin=is_platform_admin
    ) as session:
        yield session


@event.listens_for(engine, "connect")
def _set_utc(dbapi_connection, connection_record):  # pragma: no cover - driver hook
    """Force UTC so timestamps never depend on the host timezone."""
    with dbapi_connection.cursor() as cur:
        cur.execute("SET TIME ZONE 'UTC'")


def set_tenant_context(
    session: Session,
    *,
    school_id: str | None,
    user_id: str | None = None,
    is_platform_admin: bool = False,
) -> None:
    """Apply the RLS context to an already-open transaction.

    Used by bootstrap flows (registration, invitation acceptance) that must
    write tenant rows before an access token exists.
    """
    session.info["rls_context"] = {
        "school_id": school_id,
        "user_id": user_id,
        "is_platform_admin": is_platform_admin,
    }
    session.execute(
        text(
            "SELECT set_config('app.current_school_id', :sid, true),"
            "       set_config('app.current_user_id', :uid, true),"
            "       set_config('app.is_platform_admin', :adm, true)"
        ),
        {
            "sid": school_id or "",
            "uid": user_id or "",
            "adm": "true" if is_platform_admin else "false",
        },
    )


def healthcheck() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:  # pragma: no cover - defensive
        return False

