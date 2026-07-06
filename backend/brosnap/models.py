from __future__ import annotations

import enum
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def uid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class ProjectStatus(str, enum.Enum):
    DRAFT = "Draft"
    PHOTOS_IMPORTED = "Photos Imported"
    PROCESSING = "Processing"
    REVIEW_PENDING = "Review Pending"
    REVIEW_IN_PROGRESS = "Review In Progress"
    READY_TO_EXPORT = "Ready to Export"
    EXPORTED = "Exported"
    ERROR = "Error"
    ARCHIVED = "Archived"


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(200), index=True)
    slug: Mapped[str] = mapped_column(String(220), unique=True)
    event_date: Mapped[date] = mapped_column(Date)
    location: Mapped[str | None] = mapped_column(String(200))
    event_type: Mapped[str | None] = mapped_column(String(100))
    input_folder: Mapped[str] = mapped_column(Text)
    output_folder: Mapped[str] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    recursive: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(40), default=ProjectStatus.DRAFT.value)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    photos: Mapped[list[Photo]] = relationship(back_populates="project", cascade="all, delete-orphan")
    clusters: Mapped[list[Cluster]] = relationship(back_populates="project", cascade="all, delete-orphan")


class Photo(Base):
    __tablename__ = "photos"
    __table_args__ = (UniqueConstraint("project_id", "file_hash"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    file_path: Mapped[str] = mapped_column(Text)
    file_name: Mapped[str] = mapped_column(String(255))
    file_hash: Mapped[str] = mapped_column(String(64))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(30), default="imported")
    error: Mapped[str | None] = mapped_column(Text)
    processing_version: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    project: Mapped[Project] = relationship(back_populates="photos")
    faces: Mapped[list[Face]] = relationship(back_populates="photo", cascade="all, delete-orphan")


class Face(Base):
    __tablename__ = "faces"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    photo_id: Mapped[str] = mapped_column(ForeignKey("photos.id", ondelete="CASCADE"), index=True)
    crop_path: Mapped[str] = mapped_column(Text)
    context_crop_path: Mapped[str | None] = mapped_column(Text)
    embedding_path: Mapped[str | None] = mapped_column(Text)
    landmarks_json: Mapped[str | None] = mapped_column(Text)
    yaw: Mapped[float | None] = mapped_column(Float)
    auxiliary_match_confidence: Mapped[float | None] = mapped_column(Float)
    bbox_x1: Mapped[int] = mapped_column(Integer)
    bbox_y1: Mapped[int] = mapped_column(Integer)
    bbox_x2: Mapped[int] = mapped_column(Integer)
    bbox_y2: Mapped[int] = mapped_column(Integer)
    detection_confidence: Mapped[float] = mapped_column(Float)
    blur_score: Mapped[float] = mapped_column(Float)
    brightness: Mapped[float] = mapped_column(Float)
    quality_score: Mapped[float] = mapped_column(Float)
    quality_status: Mapped[str] = mapped_column(String(30))
    cluster_id: Mapped[str | None] = mapped_column(ForeignKey("clusters.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    photo: Mapped[Photo] = relationship(back_populates="faces")
    cluster: Mapped[Cluster | None] = relationship(back_populates="faces", foreign_keys=[cluster_id])


class Cluster(Base):
    __tablename__ = "clusters"
    __table_args__ = (UniqueConstraint("project_id", "code"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    display_name: Mapped[str | None] = mapped_column(String(200))
    folder_name: Mapped[str | None] = mapped_column(String(220))
    category: Mapped[str] = mapped_column(String(40), default="Staff")
    status: Mapped[str] = mapped_column(String(30), default="unreviewed")
    representative_face_id: Mapped[str | None] = mapped_column(String)
    suggested_known_person_id: Mapped[str | None] = mapped_column(ForeignKey("known_people.id"))
    suggestion_confidence: Mapped[float | None] = mapped_column(Float)
    review_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    review_priority: Mapped[float] = mapped_column(Float, default=0.0)
    ambiguity_reason: Mapped[str | None] = mapped_column(String(120))
    centroid_path: Mapped[str | None] = mapped_column(Text)
    quality_summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    project: Mapped[Project] = relationship(back_populates="clusters")
    faces: Mapped[list[Face]] = relationship(back_populates="cluster", foreign_keys=[Face.cluster_id])


class KnownPerson(Base):
    __tablename__ = "known_people"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    display_name: Mapped[str] = mapped_column(String(200), unique=True)
    folder_name: Mapped[str] = mapped_column(String(220), unique=True)
    category: Mapped[str] = mapped_column(String(40), default="Staff")
    notes: Mapped[str | None] = mapped_column(Text)
    representative_face_path: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    embeddings: Mapped[list[KnownEmbedding]] = relationship(cascade="all, delete-orphan")


class KnownEmbedding(Base):
    __tablename__ = "known_embeddings"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    known_person_id: Mapped[str] = mapped_column(ForeignKey("known_people.id", ondelete="CASCADE"), index=True)
    embedding_path: Mapped[str] = mapped_column(Text)
    source_project_id: Mapped[str | None] = mapped_column(String)
    source_face_id: Mapped[str | None] = mapped_column(String)
    quality_score: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(30), default="queued")
    progress: Mapped[float] = mapped_column(Float, default=0)
    message: Mapped[str | None] = mapped_column(Text)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ExportRun(Base):
    __tablename__ = "exports"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    export_path: Mapped[str] = mapped_column(Text)
    include_face_crops: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(30), default="running")
    manifest_path: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(40))
    payload: Mapped[str] = mapped_column(Text)
    undone: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
