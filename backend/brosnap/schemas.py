from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    event_date: date
    input_folder: str
    output_folder: str
    location: str | None = None
    event_type: str | None = None
    notes: str | None = None
    recursive: bool = True


class ProjectOut(ORMModel):
    id: str
    name: str
    slug: str
    event_date: date
    input_folder: str
    output_folder: str
    location: str | None = None
    event_type: str | None = None
    notes: str | None = None
    recursive: bool
    status: str
    archived_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    total_photos: int = 0
    total_faces: int = 0
    total_clusters: int = 0
    named_people: int = 0
    unknown_people: int = 0
    ambiguous_people: int = 0
    low_quality_faces: int = 0
    clear_faces: int = 0
    auxiliary_attached_faces: int = 0
    unresolved_low_quality_faces: int = 0


class ClusterUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=200)
    category: Literal["Staff", "Student", "Guest", "Speaker", "Other"] | None = None
    status: Literal["unreviewed", "named", "unknown", "low_confidence"] | None = None


class ClusterOut(ORMModel):
    id: str
    project_id: str
    code: str
    display_name: str | None = None
    folder_name: str | None = None
    category: str
    status: str
    representative_face_id: str | None = None
    suggested_known_person_id: str | None = None
    suggestion_confidence: float | None = None
    face_count: int = 0
    auxiliary_face_count: int = 0
    photo_count: int = 0
    representative_url: str | None = None
    review_confidence: float = 0
    review_priority: float = 0
    ambiguity_reason: str | None = None
    quality_summary: dict = Field(default_factory=dict)
    distinct_photo_count: int = 0
    review_queue: str = "attention"


class FaceOut(ORMModel):
    id: str
    photo_id: str
    cluster_id: str | None
    quality_status: str
    quality_score: float
    crop_url: str
    context_crop_url: str | None = None
    original_url: str
    yaw: float | None = None
    auxiliary_match_confidence: float | None = None


class MergeRequest(BaseModel):
    source_cluster_id: str
    target_cluster_id: str


class MoveFacesRequest(BaseModel):
    face_ids: list[str] = Field(min_length=1)
    target_cluster_id: str | None = None
    create_status: Literal["unreviewed", "unknown", "low_confidence"] = "unknown"


class ExportRequest(BaseModel):
    include_face_crops: bool = False


class KnownPersonOut(ORMModel):
    id: str
    display_name: str
    folder_name: str
    category: str
    notes: str | None = None
    representative_face_path: str | None = None
    created_at: datetime
    embedding_count: int = 0
    representative_url: str | None = None


class JobOut(ORMModel):
    id: str
    project_id: str
    kind: str
    status: str
    progress: float
    message: str | None = None
    cancel_requested: bool
    created_at: datetime
    updated_at: datetime
