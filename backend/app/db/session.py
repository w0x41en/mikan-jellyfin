from collections.abc import Generator

from sqlalchemy.engine import Engine
from sqlalchemy.engine.url import make_url
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.core.config import Settings, get_settings

_engine: Engine | None = None


def _ensure_sqlite_dir(database_url: str) -> None:
    """Create the parent directory for a file-backed SQLite database.

    Without this, pointing DATABASE_URL at a fresh data directory (e.g. a
    persistent volume that hasn't been populated yet) fails because SQLite
    won't create missing intermediate directories.
    """
    url = make_url(database_url)
    if not url.drivername.startswith("sqlite"):
        return
    database = url.database
    if not database or database == ":memory:":
        return
    from pathlib import Path

    Path(database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)


def get_engine(settings: Settings | None = None) -> Engine:
    global _engine
    if _engine is None:
        resolved = settings or get_settings()
        _ensure_sqlite_dir(resolved.database_url)
        connect_args = (
            {"check_same_thread": False}
            if resolved.database_url.startswith("sqlite")
            else {}
        )
        engine_kwargs = {"connect_args": connect_args}
        if resolved.database_url in {"sqlite://", "sqlite:///:memory:"}:
            engine_kwargs["poolclass"] = StaticPool
        _engine = create_engine(resolved.database_url, **engine_kwargs)
    return _engine


def init_db(engine: Engine | None = None) -> None:
    from app.models import entities  # noqa: F401

    resolved = engine or get_engine()
    SQLModel.metadata.create_all(resolved)
    _sync_missing_columns(resolved)


def _sync_missing_columns(engine: Engine) -> None:
    """Add columns that exist on the models but not yet in the database.

    This project has no migration tool; create_all() only creates missing
    tables, never alters existing ones. So when a model gains a column, an
    already-populated SQLite file would 500 on every query. This performs a
    minimal, additive `ALTER TABLE ... ADD COLUMN` for any missing column so
    persisted databases keep working across schema additions.
    """
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    with engine.begin() as connection:
        for table in SQLModel.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            present = {column["name"] for column in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in present:
                    continue
                ddl_type = column.type.compile(dialect=engine.dialect)
                default_sql = _column_default_sql(column)
                statement = f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {ddl_type}{default_sql}'
                connection.execute(text(statement))


def _column_default_sql(column) -> str:
    """Best-effort literal default for an added column (SQLite ADD COLUMN needs a constant)."""
    python_type: type | None = None
    try:
        python_type = column.type.python_type
    except (NotImplementedError, AttributeError):
        python_type = None

    if python_type is bool:
        return " NOT NULL DEFAULT 0"
    if python_type in (int, float):
        return " NOT NULL DEFAULT 0"
    if python_type in (list, dict):
        # JSON columns in this schema are NOT NULL with empty container defaults.
        empty = "[]" if python_type is list else "{}"
        return f" NOT NULL DEFAULT '{empty}'"
    if not column.nullable:
        return " NOT NULL DEFAULT ''"
    return ""


def get_session() -> Generator[Session, None, None]:
    with Session(get_engine()) as session:
        yield session
