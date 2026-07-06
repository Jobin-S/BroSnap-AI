from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from .config import settings
from .models import Base

settings.prepare()
engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})


@event.listens_for(engine, "connect")
def enable_foreign_keys(dbapi_connection, _):
    dbapi_connection.execute("PRAGMA foreign_keys=ON")


SessionLocal = sessionmaker(engine, expire_on_commit=False, class_=Session)


def init_db() -> None:
    Base.metadata.create_all(engine)
    # Lightweight additive migrations keep existing local projects usable.
    additions = {
        "review_confidence": "FLOAT NOT NULL DEFAULT 0",
        "review_priority": "FLOAT NOT NULL DEFAULT 0",
        "ambiguity_reason": "VARCHAR(120)",
        "centroid_path": "TEXT",
        "quality_summary": "TEXT",
    }
    face_additions = {
        "context_crop_path": "TEXT",
        "landmarks_json": "TEXT",
        "yaw": "FLOAT",
        "auxiliary_match_confidence": "FLOAT",
    }
    photo_additions = {"processing_version": "VARCHAR(40)"}
    with engine.begin() as connection:
        columns = {row[1] for row in connection.execute(text("PRAGMA table_info(clusters)"))}
        for name, ddl in additions.items():
            if name not in columns:
                connection.execute(text(f"ALTER TABLE clusters ADD COLUMN {name} {ddl}"))
        face_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(faces)"))}
        for name, ddl in face_additions.items():
            if name not in face_columns:
                connection.execute(text(f"ALTER TABLE faces ADD COLUMN {name} {ddl}"))
        photo_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(photos)"))}
        for name, ddl in photo_additions.items():
            if name not in photo_columns:
                connection.execute(text(f"ALTER TABLE photos ADD COLUMN {name} {ddl}"))
        # Older versions created a fake person cluster for every poor-quality face.
        # Detach those faces first; ON DELETE SET NULL then makes cluster removal safe.
        connection.execute(text("UPDATE faces SET cluster_id = NULL WHERE quality_status = 'low_confidence'"))
        connection.execute(text("DELETE FROM clusters WHERE status = 'low_confidence'"))
        connection.execute(text("UPDATE clusters SET category = 'Staff' WHERE category = 'Other' AND status IN ('unreviewed', 'unknown')"))


def get_db():
    with SessionLocal() as session:
        yield session
