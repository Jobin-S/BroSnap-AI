"""Current BroSnap schema baseline.

Revision ID: 0001_current_schema
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_current_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("projects",
        sa.Column("id", sa.String(), primary_key=True), sa.Column("name", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(220), nullable=False, unique=True), sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("location", sa.String(200)), sa.Column("event_type", sa.String(100)), sa.Column("input_folder", sa.Text(), nullable=False),
        sa.Column("output_folder", sa.Text(), nullable=False), sa.Column("notes", sa.Text()), sa.Column("recursive", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(40), nullable=False), sa.Column("archived_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_projects_name", "projects", ["name"])
    op.create_table("known_people",
        sa.Column("id", sa.String(), primary_key=True), sa.Column("display_name", sa.String(200), nullable=False, unique=True),
        sa.Column("folder_name", sa.String(220), nullable=False, unique=True), sa.Column("category", sa.String(40), nullable=False),
        sa.Column("notes", sa.Text()), sa.Column("representative_face_path", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("clusters",
        sa.Column("id", sa.String(), primary_key=True), sa.Column("project_id", sa.String(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False), sa.Column("display_name", sa.String(200)), sa.Column("folder_name", sa.String(220)),
        sa.Column("category", sa.String(40), nullable=False), sa.Column("status", sa.String(30), nullable=False), sa.Column("representative_face_id", sa.String()),
        sa.Column("suggested_known_person_id", sa.String(), sa.ForeignKey("known_people.id")), sa.Column("suggestion_confidence", sa.Float()),
        sa.Column("review_confidence", sa.Float(), nullable=False), sa.Column("review_priority", sa.Float(), nullable=False),
        sa.Column("ambiguity_reason", sa.String(120)), sa.Column("centroid_path", sa.Text()), sa.Column("quality_summary", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "code"))
    op.create_index("ix_clusters_project_id", "clusters", ["project_id"])
    op.create_table("photos",
        sa.Column("id", sa.String(), primary_key=True), sa.Column("project_id", sa.String(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False), sa.Column("file_name", sa.String(255), nullable=False), sa.Column("file_hash", sa.String(64), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False), sa.Column("height", sa.Integer(), nullable=False), sa.Column("taken_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(30), nullable=False), sa.Column("error", sa.Text()), sa.Column("processing_version", sa.String(40)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("project_id", "file_hash"))
    op.create_index("ix_photos_project_id", "photos", ["project_id"])
    op.create_table("faces",
        sa.Column("id", sa.String(), primary_key=True), sa.Column("project_id", sa.String(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("photo_id", sa.String(), sa.ForeignKey("photos.id", ondelete="CASCADE"), nullable=False), sa.Column("crop_path", sa.Text(), nullable=False),
        sa.Column("context_crop_path", sa.Text()), sa.Column("embedding_path", sa.Text()), sa.Column("landmarks_json", sa.Text()),
        sa.Column("yaw", sa.Float()), sa.Column("auxiliary_match_confidence", sa.Float()), sa.Column("bbox_x1", sa.Integer(), nullable=False),
        sa.Column("bbox_y1", sa.Integer(), nullable=False), sa.Column("bbox_x2", sa.Integer(), nullable=False), sa.Column("bbox_y2", sa.Integer(), nullable=False),
        sa.Column("detection_confidence", sa.Float(), nullable=False), sa.Column("blur_score", sa.Float(), nullable=False),
        sa.Column("brightness", sa.Float(), nullable=False), sa.Column("quality_score", sa.Float(), nullable=False), sa.Column("quality_status", sa.String(30), nullable=False),
        sa.Column("cluster_id", sa.String(), sa.ForeignKey("clusters.id", ondelete="SET NULL")), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_faces_project_id", "faces", ["project_id"])
    op.create_index("ix_faces_photo_id", "faces", ["photo_id"])
    op.create_index("ix_faces_cluster_id", "faces", ["cluster_id"])
    op.create_table("known_embeddings",
        sa.Column("id", sa.String(), primary_key=True), sa.Column("known_person_id", sa.String(), sa.ForeignKey("known_people.id", ondelete="CASCADE"), nullable=False),
        sa.Column("embedding_path", sa.Text(), nullable=False), sa.Column("source_project_id", sa.String()), sa.Column("source_face_id", sa.String()),
        sa.Column("quality_score", sa.Float(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_known_embeddings_known_person_id", "known_embeddings", ["known_person_id"])
    op.create_table("jobs",
        sa.Column("id", sa.String(), primary_key=True), sa.Column("project_id", sa.String(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False), sa.Column("status", sa.String(30), nullable=False), sa.Column("progress", sa.Float(), nullable=False),
        sa.Column("message", sa.Text()), sa.Column("cancel_requested", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_jobs_project_id", "jobs", ["project_id"])
    op.create_table("exports",
        sa.Column("id", sa.String(), primary_key=True), sa.Column("project_id", sa.String(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("export_path", sa.Text(), nullable=False), sa.Column("include_face_crops", sa.Boolean(), nullable=False), sa.Column("status", sa.String(30), nullable=False),
        sa.Column("manifest_path", sa.Text()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_exports_project_id", "exports", ["project_id"])
    op.create_table("audit_logs",
        sa.Column("id", sa.String(), primary_key=True), sa.Column("project_id", sa.String(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(40), nullable=False), sa.Column("payload", sa.Text(), nullable=False), sa.Column("undone", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_audit_logs_project_id", "audit_logs", ["project_id"])


def downgrade() -> None:
    for table in ("audit_logs", "exports", "jobs", "known_embeddings", "faces", "photos", "clusters", "known_people", "projects"):
        op.drop_table(table)
