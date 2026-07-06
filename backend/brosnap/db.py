from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from .config import settings
from .models import Base

settings.prepare()
engine = create_engine(settings.database_url, connect_args={"check_same_thread": False, "timeout": 30})


@event.listens_for(engine, "connect")
def configure_sqlite(dbapi_connection, _):
    dbapi_connection.execute("PRAGMA foreign_keys=ON")
    dbapi_connection.execute("PRAGMA busy_timeout=30000")
    dbapi_connection.execute("PRAGMA journal_mode=WAL")


SessionLocal = sessionmaker(engine, expire_on_commit=False, class_=Session)


def _alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).resolve().parent / "migrations"))
    config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
    return config


def schema_revision() -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def _backup_database() -> Path | None:
    database = settings.database_path
    if not database.exists() or database.stat().st_size == 0:
        return None
    assert settings.data_dir is not None
    backup_dir = settings.data_dir / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    destination = backup_dir / f"brosnap_pre_migration_{stamp}.db"
    with sqlite3.connect(database) as source, sqlite3.connect(destination) as target:
        source.backup(target)
    backups = sorted(backup_dir.glob("brosnap_pre_migration_*.db"), key=lambda path: path.stat().st_mtime, reverse=True)
    for old in backups[3:]:
        old.unlink(missing_ok=True)
    return destination


def _prepare_legacy_schema() -> None:
    """Bring unversioned databases from pre-Alembic releases to the baseline."""
    Base.metadata.create_all(engine)
    additions = {
        "clusters": {
            "review_confidence": "FLOAT NOT NULL DEFAULT 0", "review_priority": "FLOAT NOT NULL DEFAULT 0",
            "ambiguity_reason": "VARCHAR(120)", "centroid_path": "TEXT", "quality_summary": "TEXT",
        },
        "faces": {
            "context_crop_path": "TEXT", "landmarks_json": "TEXT", "yaw": "FLOAT",
            "auxiliary_match_confidence": "FLOAT",
        },
        "photos": {"processing_version": "VARCHAR(40)"},
    }
    with engine.begin() as connection:
        inspector = inspect(connection)
        for table, columns in additions.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, ddl in columns.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
        connection.execute(text("UPDATE faces SET cluster_id = NULL WHERE quality_status = 'low_confidence'"))
        connection.execute(text("DELETE FROM clusters WHERE status = 'low_confidence'"))
        connection.execute(text("UPDATE clusters SET category = 'Staff' WHERE category = 'Other' AND status IN ('unreviewed', 'unknown')"))


def init_db() -> None:
    config = _alembic_config()
    scripts = ScriptDirectory.from_config(config)
    head = scripts.get_current_head()
    tables = set(inspect(engine).get_table_names())

    if tables and "alembic_version" not in tables:
        _backup_database()
        _prepare_legacy_schema()
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.stamp(config, head)
        return

    current = schema_revision() if "alembic_version" in tables else None
    if current != head:
        if current is not None:
            _backup_database()
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")


def get_db():
    with SessionLocal() as session:
        yield session
