from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import desc, func, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, selectinload

from .config import settings
from .db import SessionLocal, get_db, init_db, schema_revision
from .models import AuditLog, Cluster, Face, Job, KnownEmbedding, KnownPerson, Photo, Project, ProjectStatus
from .recognition import get_provider
from .runtime import configure_logging, provision_model
from .schemas import ClusterOut, ClusterUpdate, ExportRequest, FaceOut, JobOut, KnownPersonOut, MergeRequest, MoveFacesRequest, ProjectCreate, ProjectOut
from .services import (
    _save_cluster_metrics,
    cluster_faces as rebuild_clusters,
    create_export,
    import_photos,
    process_project,
    project_counts,
    unique_slug,
)
from .utils import is_child_path, safe_slug
from .version import APP_VERSION

shutdown_requested = threading.Event()
model_provisioning: dict = {"ready": False, "copied": False, "missing": []}


def startup():
    global model_provisioning
    assert settings.data_dir is not None and settings.model_dir is not None
    configure_logging(settings.data_dir / "logs", settings.packaged)
    model_provisioning = provision_model(
        settings.model_dir / settings.face_model,
        settings.bundled_model_dir / settings.face_model if settings.bundled_model_dir else None,
        settings.model_download_url,
        settings.model_download_sha256,
    )
    init_db()
    # Worker threads cannot survive an application restart. Preserve resumability
    # by making interrupted jobs actionable instead of leaving them "running" forever.
    with SessionLocal() as db:
        db.execute(
            update(Job)
            .where(Job.status.in_(["queued", "running"]))
            .values(status="failed", message="Interrupted by an app restart. Start processing to resume.")
        )
        db.commit()


def shutdown():
    shutdown_requested.set()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    shutdown_requested.clear()
    startup()
    try:
        yield
    finally:
        shutdown()


app = FastAPI(title="BroSnap API", version=APP_VERSION, lifespan=lifespan)
allowed_origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
if settings.packaged:
    allowed_origins.extend(["http://tauri.localhost", "https://tauri.localhost"])
app.add_middleware(CORSMiddleware, allow_origins=allowed_origins, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def require_local_session(request, call_next):
    if settings.api_token and request.method != "OPTIONS":
        supplied = request.headers.get("X-BroSnap-Token") or request.query_params.get("token")
        if supplied != settings.api_token:
            from fastapi.responses import JSONResponse
            return JSONResponse({"detail": "Invalid local application session"}, status_code=401)
    return await call_next(request)


def get_project(project_id: str, db: Session) -> Project:
    project = db.get(Project, project_id)
    if not project: raise HTTPException(404, "Project not found")
    return project


def serialize_project(db: Session, project: Project) -> ProjectOut:
    return ProjectOut.model_validate({**project.__dict__, **project_counts(db, project)})


@app.get("/api/health")
def health(): return {"status": "ok", "version": APP_VERSION, "model": get_provider().metadata()}


@app.get("/api/version")
def version_info():
    return {
        "app_version": APP_VERSION,
        "backend_version": APP_VERSION,
        "schema_revision": schema_revision(),
        "packaged": settings.packaged,
        "data_dir": str(settings.data_dir),
    }


@app.get("/api/model")
def model_info(): return {**get_provider().metadata(), "provisioning": model_provisioning}


@app.get("/api/filesystem")
def browse_filesystem(path: str = Query(default=str(Path.home()))):
    target = Path(path).expanduser().resolve()
    if not target.is_dir(): raise HTTPException(400, "Folder does not exist")
    try:
        entries = [{"name": item.name, "path": str(item), "writable": __import__("os").access(item, __import__("os").W_OK)} for item in sorted(target.iterdir(), key=lambda p: p.name.lower()) if item.is_dir() and not item.name.startswith(".")]
    except PermissionError: raise HTTPException(403, "Folder cannot be read")
    return {
        "path": str(target),
        "parent": str(target.parent) if target.parent != target else None,
        "writable": __import__("os").access(target, __import__("os").W_OK),
        "entries": entries,
    }


@app.post("/api/filesystem/pick-folder")
def pick_native_folder(purpose: str = Query(default="input")):
    """Open the host operating system's folder picker.

    Browser file inputs cannot return absolute local paths, so the localhost
    backend invokes the native dialog and returns the selected mounted path.
    """
    if purpose not in {"input", "output"}:
        raise HTTPException(400, "Purpose must be input or output")
    prompt = "Select the event photo folder" if purpose == "input" else "Select the export destination"

    try:
        if sys.platform == "darwin":
            result = subprocess.run(
                ["osascript", "-e", f'POSIX path of (choose folder with prompt "{prompt}")'],
                capture_output=True,
                text=True,
                check=False,
            )
        elif sys.platform == "win32":
            script = (
                "Add-Type -AssemblyName System.Windows.Forms;"
                "$dialog=New-Object System.Windows.Forms.FolderBrowserDialog;"
                f"$dialog.Description='{prompt}';"
                "if($dialog.ShowDialog() -eq 'OK'){Write-Output $dialog.SelectedPath}else{exit 1}"
            )
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", script],
                capture_output=True,
                text=True,
                check=False,
            )
        else:
            picker = shutil.which("zenity") or shutil.which("kdialog")
            if not picker:
                raise HTTPException(501, "Install zenity or kdialog to use the native folder picker")
            command = [picker, "--file-selection", "--directory", f"--title={prompt}"] if picker.endswith("zenity") else [picker, "--getexistingdirectory", str(Path.home()), "--title", prompt]
            result = subprocess.run(command, capture_output=True, text=True, check=False)
    except OSError as exc:
        raise HTTPException(500, f"Could not open the system folder picker: {exc}")

    if result.returncode != 0:
        return {"path": None, "cancelled": True}
    selected = Path(result.stdout.strip()).expanduser().resolve()
    if not selected.is_dir():
        raise HTTPException(400, "The selected folder is no longer available")
    if purpose == "output" and not __import__("os").access(selected, __import__("os").W_OK):
        raise HTTPException(400, "The selected output folder is read-only")
    return {"path": str(selected), "cancelled": False}


@app.get("/api/projects", response_model=list[ProjectOut])
def list_projects(include_archived: bool = False, db: Session = Depends(get_db)):
    stmt = select(Project).order_by(desc(Project.updated_at))
    if not include_archived: stmt = stmt.where(Project.archived_at.is_(None))
    return [serialize_project(db, project) for project in db.scalars(stmt)]


@app.post("/api/projects", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectCreate, db: Session = Depends(get_db)):
    input_path, output_path = Path(body.input_folder).expanduser(), Path(body.output_folder).expanduser()
    if not input_path.is_dir(): raise HTTPException(400, "Input folder does not exist")
    try: output_path.mkdir(parents=True, exist_ok=True)
    except OSError as exc: raise HTTPException(400, f"Output folder cannot be created: {exc}")
    project = Project(**body.model_dump(), slug=unique_slug(db, body.name))
    db.add(project); db.commit(); return serialize_project(db, project)


@app.get("/api/projects/{project_id}", response_model=ProjectOut)
def project_detail(project_id: str, db: Session = Depends(get_db)): return serialize_project(db, get_project(project_id, db))


@app.post("/api/projects/{project_id}/import", response_model=JobOut, status_code=202)
def run_import(project_id: str, db: Session = Depends(get_db)):
    project = get_project(project_id, db)
    active = db.scalar(select(Job).where(Job.project_id == project.id, Job.kind == "import", Job.status.in_(["queued", "running"])))
    if active:
        return active
    job = Job(project_id=project.id, kind="import", message="Waiting to import")
    db.add(job)
    db.commit()
    threading.Thread(target=_run_import, args=(job.id,), daemon=True).start()
    return job


def _run_import(job_id: str):
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        project = db.get(Project, job.project_id)
        job.status = "running"
        job.progress = 0.01
        job.message = "Starting import"
        db.commit()

        def progress(value, message):
            db.refresh(job)
            job.progress = value
            job.message = message
            db.commit()

        try:
            result = import_photos(db, project, progress)
            job.status = "completed"
            job.progress = 1
            job.message = (
                f"Import complete: {result['imported']} imported, "
                f"{result['duplicates']} duplicates skipped"
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            with SessionLocal() as failure_db:
                failed = failure_db.get(Job, job_id)
                failed.status = "failed"
                failed.progress = 0
                failed.message = str(exc)
                failure_db.commit()


def _run_processing(job_id: str):
    with SessionLocal() as db:
        job = db.get(Job, job_id); project = db.get(Project, job.project_id)
        job.status = "running"; db.commit()
        def progress(value, message):
            db.refresh(job); job.progress, job.message = value, message; db.commit()
        def cancelled(): db.refresh(job); return job.cancel_requested or shutdown_requested.is_set()
        try:
            process_project(db, project, progress, cancelled)
            db.refresh(job); job.status = "cancelled" if job.cancel_requested else "completed"; job.progress = 1 if not job.cancel_requested else job.progress
        except Exception as exc:
            # A flush/constraint failure leaves SQLAlchemy's transaction unusable.
            # Roll it back before recording the durable job failure.
            db.rollback()
            job = db.get(Job, job_id)
            project = db.get(Project, job.project_id) if job else None
            if job:
                job.status, job.message = "failed", str(exc)
            if project:
                project.status = ProjectStatus.ERROR.value
        db.commit()


@app.post("/api/projects/{project_id}/process", response_model=JobOut, status_code=202)
def start_processing(project_id: str, db: Session = Depends(get_db)):
    project = get_project(project_id, db)
    active = db.scalar(select(Job).where(Job.project_id == project.id, Job.kind == "processing", Job.status.in_(["queued", "running"])))
    if active: return active
    job = Job(project_id=project.id, kind="processing", message="Waiting to start")
    db.add(job); db.commit()
    threading.Thread(target=_run_processing, args=(job.id,), daemon=True).start()
    return job


@app.get("/api/projects/{project_id}/jobs", response_model=list[JobOut])
def jobs(project_id: str, limit: int = Query(default=10, ge=1, le=100), db: Session = Depends(get_db)):
    get_project(project_id, db)
    return list(
        db.scalars(
            select(Job)
            .where(Job.project_id == project_id)
            .order_by(desc(Job.created_at))
            .limit(limit)
        )
    )


@app.post("/api/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job: raise HTTPException(404, "Job not found")
    job.cancel_requested = True; db.commit(); return job


@app.get("/api/jobs/{job_id}/events")
async def job_events(job_id: str):
    async def stream():
        while True:
            with SessionLocal() as db:
                job = db.get(Job, job_id)
                if not job: yield "event: error\ndata: {\"message\":\"Job not found\"}\n\n"; return
                yield f"data: {json.dumps(JobOut.model_validate(job).model_dump(mode='json'))}\n\n"
                if job.status in {"completed", "failed", "cancelled"}: return
            await asyncio.sleep(0.75)
    return StreamingResponse(stream(), media_type="text/event-stream")


def cluster_out(db: Session, cluster: Cluster) -> ClusterOut:
    face_count = db.scalar(select(func.count(Face.id)).where(Face.cluster_id == cluster.id, Face.quality_status == "valid")) or 0
    auxiliary_face_count = db.scalar(select(func.count(Face.id)).where(Face.cluster_id == cluster.id, Face.quality_status == "auxiliary")) or 0
    photo_count = db.scalar(select(func.count(func.distinct(Face.photo_id))).where(Face.cluster_id == cluster.id)) or 0
    try:
        summary = json.loads(cluster.quality_summary or "{}")
    except json.JSONDecodeError:
        summary = {}
    queue = (
        "reviewed" if cluster.status == "named"
        else "unknown" if cluster.status == "unknown"
        else "confident" if cluster.review_confidence >= 0.72
        else "attention"
    )
    return ClusterOut.model_validate({
        **cluster.__dict__,
        "face_count": face_count,
        "auxiliary_face_count": auxiliary_face_count,
        "photo_count": photo_count,
        "distinct_photo_count": photo_count,
        "quality_summary": summary,
        "review_queue": queue,
        "representative_url": f"/api/media/face/{cluster.representative_face_id}" if cluster.representative_face_id else None,
    })


def face_out(face: Face) -> FaceOut:
    return FaceOut.model_validate({
        **face.__dict__,
        "crop_url": f"/api/media/face/{face.id}",
        "context_crop_url": f"/api/media/face/{face.id}/context" if face.context_crop_path else None,
        "original_url": f"/api/media/photo/{face.photo_id}",
    })


@app.get("/api/projects/{project_id}/clusters", response_model=list[ClusterOut])
def clusters(
    project_id: str,
    status: str | None = None,
    queue: str | None = None,
    search: str | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    get_project(project_id, db)
    stmt = select(Cluster).where(Cluster.project_id == project_id, Cluster.status != "low_confidence")
    if status: stmt = stmt.where(Cluster.status == status)
    if queue == "confident": stmt = stmt.where(Cluster.status == "unreviewed", Cluster.review_confidence >= 0.72)
    elif queue == "attention": stmt = stmt.where(Cluster.status == "unreviewed", Cluster.review_confidence < 0.72)
    elif queue == "unknown": stmt = stmt.where(Cluster.status == "unknown")
    elif queue == "reviewed": stmt = stmt.where(Cluster.status == "named")
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where((Cluster.display_name.ilike(pattern)) | (Cluster.code.ilike(pattern)))
    stmt = stmt.order_by(desc(Cluster.review_priority), desc(Cluster.created_at)).offset(offset).limit(limit)
    return [cluster_out(db, c) for c in db.scalars(stmt)]


@app.post("/api/projects/{project_id}/clusters/rebuild")
def rebuild_project_clusters(project_id: str, db: Session = Depends(get_db)):
    project = get_project(project_id, db)
    rebuild_clusters(db, project)
    return project_counts(db, project)


@app.get("/api/projects/{project_id}/low-quality-faces", response_model=list[FaceOut])
def low_quality_faces(
    project_id: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    db: Session = Depends(get_db),
):
    get_project(project_id, db)
    faces = db.scalars(
        select(Face)
        .where(Face.project_id == project_id, Face.cluster_id.is_(None), Face.quality_status.in_(["low_confidence", "auxiliary"]))
        .order_by(desc(Face.quality_score))
        .offset(offset)
        .limit(limit)
    )
    return [face_out(face) for face in faces]


@app.post("/api/projects/{project_id}/low-quality-faces/promote")
def promote_low_quality_face(project_id: str, body: MoveFacesRequest, db: Session = Depends(get_db)):
    faces = list(db.scalars(select(Face).where(Face.project_id == project_id, Face.id.in_(body.face_ids), Face.cluster_id.is_(None), Face.quality_status.in_(["low_confidence", "auxiliary"]))))
    if len(faces) != len(set(body.face_ids)):
        raise HTTPException(400, "Some selected faces are not low-quality faces in this project")
    target = db.get(Cluster, body.target_cluster_id) if body.target_cluster_id else None
    if target and target.project_id != project_id:
        raise HTTPException(400, "Target person belongs to another project")
    if not target:
        count = db.scalar(select(func.count(Cluster.id)).where(Cluster.project_id == project_id)) or 0
        target = Cluster(project_id=project_id, code=f"Recovered_{count + 1:03d}", status="unknown", representative_face_id=faces[0].id)
        db.add(target); db.flush()
    for face in faces:
        face.quality_status = "valid"
        face.cluster_id = target.id
    db.flush()
    _save_cluster_metrics(db, get_project(project_id, db), target)
    db.commit()
    return cluster_out(db, target)


@app.get("/api/clusters/{cluster_id}", response_model=ClusterOut)
def cluster_detail(cluster_id: str, db: Session = Depends(get_db)):
    cluster = db.get(Cluster, cluster_id)
    if not cluster: raise HTTPException(404, "Person group not found")
    return cluster_out(db, cluster)


@app.get("/api/clusters/{cluster_id}/similar", response_model=list[ClusterOut])
def similar_clusters(cluster_id: str, limit: int = Query(default=5, ge=1, le=20), db: Session = Depends(get_db)):
    cluster = db.get(Cluster, cluster_id)
    if not cluster or not cluster.centroid_path or not Path(cluster.centroid_path).exists():
        return []
    source = __import__("numpy").load(cluster.centroid_path)
    candidates = db.scalars(select(Cluster).where(Cluster.project_id == cluster.project_id, Cluster.id != cluster.id, Cluster.centroid_path.is_not(None)))
    scored = []
    for candidate in candidates:
        if candidate.centroid_path and Path(candidate.centroid_path).exists():
            score = float(__import__("numpy").dot(source, __import__("numpy").load(candidate.centroid_path)))
            if score >= 0.45:
                scored.append((score, candidate))
    return [cluster_out(db, candidate) for _, candidate in sorted(scored, key=lambda item: item[0], reverse=True)[:limit]]


@app.get("/api/clusters/{cluster_id}/faces", response_model=list[FaceOut])
def cluster_faces(cluster_id: str, db: Session = Depends(get_db)):
    cluster = db.get(Cluster, cluster_id)
    if not cluster: raise HTTPException(404, "Person group not found")
    faces = db.scalars(select(Face).where(Face.cluster_id == cluster_id).order_by(desc(Face.quality_score)))
    return [face_out(f) for f in faces]


@app.patch("/api/clusters/{cluster_id}", response_model=ClusterOut)
def update_cluster(cluster_id: str, body: ClusterUpdate, db: Session = Depends(get_db)):
    cluster = db.get(Cluster, cluster_id)
    if not cluster: raise HTTPException(404, "Person group not found")
    values = body.model_dump(exclude_unset=True)
    for key, value in values.items(): setattr(cluster, key, value)
    if "display_name" in values:
        cluster.folder_name = safe_slug(values["display_name"] or cluster.code)
        if values["display_name"] and "status" not in values:
            cluster.status = "named"
    cluster.project.status = ProjectStatus.REVIEW_IN_PROGRESS.value
    db.commit(); return cluster_out(db, cluster)


@app.post("/api/projects/{project_id}/clusters/merge")
def merge_clusters(project_id: str, body: MergeRequest, db: Session = Depends(get_db)):
    source, target = db.get(Cluster, body.source_cluster_id), db.get(Cluster, body.target_cluster_id)
    if not source or not target or source.project_id != project_id or target.project_id != project_id: raise HTTPException(400, "Both groups must belong to this project")
    face_ids = [f.id for f in source.faces]
    for face in source.faces: face.cluster_id = target.id
    db.add(AuditLog(project_id=project_id, action="merge", payload=json.dumps({"source": source.id, "source_data": {"code": source.code, "display_name": source.display_name, "category": source.category, "status": source.status}, "target": target.id, "face_ids": face_ids})))
    db.delete(source); db.flush()
    _save_cluster_metrics(db, get_project(project_id, db), target)
    db.commit(); return cluster_out(db, target)


@app.post("/api/projects/{project_id}/faces/move")
def move_faces(project_id: str, body: MoveFacesRequest, db: Session = Depends(get_db)):
    faces = list(db.scalars(select(Face).where(Face.project_id == project_id, Face.id.in_(body.face_ids))))
    if len(faces) != len(set(body.face_ids)): raise HTTPException(400, "Some faces do not belong to this project")
    if body.create_status == "low_confidence":
        previous = {face.id: face.cluster_id for face in faces}
        previous_quality = {face.id: face.quality_status for face in faces}
        for face in faces:
            face.quality_status = "low_confidence"
            face.cluster_id = None
        db.add(AuditLog(project_id=project_id, action="move", payload=json.dumps({"previous": previous, "previous_quality": previous_quality, "target": None})))
        db.commit()
        return {"moved": len(faces), "target_cluster_id": None}
    target = db.get(Cluster, body.target_cluster_id) if body.target_cluster_id else None
    if target and target.project_id != project_id: raise HTTPException(400, "Target group belongs to another project")
    if not target:
        count = db.scalar(select(func.count(Cluster.id)).where(Cluster.project_id == project_id)) or 0
        target = Cluster(project_id=project_id, code=f"Person_{count+1:03d}", status=body.create_status, representative_face_id=faces[0].id)
        db.add(target); db.flush()
    previous = {face.id: face.cluster_id for face in faces}
    for face in faces: face.cluster_id = target.id
    db.add(AuditLog(project_id=project_id, action="move", payload=json.dumps({"previous": previous, "target": target.id})))
    db.flush()
    _save_cluster_metrics(db, get_project(project_id, db), target)
    db.commit(); return {"moved": len(faces), "target_cluster_id": target.id}


@app.post("/api/projects/{project_id}/undo")
def undo(project_id: str, db: Session = Depends(get_db)):
    log = db.scalar(select(AuditLog).where(AuditLog.project_id == project_id, AuditLog.undone.is_(False)).order_by(desc(AuditLog.created_at)))
    if not log: raise HTTPException(409, "Nothing to undo")
    payload = json.loads(log.payload)
    if log.action == "move":
        for face_id, cluster_id in payload["previous"].items():
            face = db.get(Face, face_id)
            if face:
                face.cluster_id = cluster_id
                if face_id in payload.get("previous_quality", {}):
                    face.quality_status = payload["previous_quality"][face_id]
    elif log.action == "merge":
        data = payload["source_data"]; source = Cluster(id=payload["source"], project_id=project_id, **data)
        db.add(source); db.flush()
        for face_id in payload["face_ids"]:
            face = db.get(Face, face_id)
            if face: face.cluster_id = source.id
    log.undone = True; db.commit(); return {"undone": log.action}


@app.post("/api/clusters/{cluster_id}/known-person", response_model=KnownPersonOut)
def save_known_person(cluster_id: str, db: Session = Depends(get_db)):
    cluster = db.scalar(select(Cluster).options(selectinload(Cluster.faces)).where(Cluster.id == cluster_id))
    if not cluster or not cluster.display_name: raise HTTPException(400, "Name this person first")
    person = db.scalar(select(KnownPerson).where(KnownPerson.display_name == cluster.display_name))
    if not person:
        rep = db.get(Face, cluster.representative_face_id) if cluster.representative_face_id else None
        person = KnownPerson(display_name=cluster.display_name, folder_name=safe_slug(cluster.display_name), category=cluster.category, representative_face_path=rep.crop_path if rep else None)
        db.add(person); db.flush()
    existing_sources = {e.source_face_id for e in person.embeddings}
    clear_faces = [face for face in cluster.faces if face.quality_status == "valid"]
    for face in sorted(clear_faces, key=lambda f: f.quality_score, reverse=True)[:5]:
        if face.embedding_path and face.id not in existing_sources: db.add(KnownEmbedding(known_person_id=person.id, embedding_path=face.embedding_path, source_project_id=cluster.project_id, source_face_id=face.id, quality_score=face.quality_score))
    db.commit(); db.refresh(person)
    return KnownPersonOut.model_validate({**person.__dict__, "embedding_count": len(person.embeddings), "representative_url": f"/api/media/known/{person.id}" if person.representative_face_path else None})


@app.get("/api/known-people", response_model=list[KnownPersonOut])
def known_people(db: Session = Depends(get_db)):
    people = db.scalars(select(KnownPerson).options(selectinload(KnownPerson.embeddings)).order_by(KnownPerson.display_name))
    return [KnownPersonOut.model_validate({**p.__dict__, "embedding_count": len(p.embeddings), "representative_url": f"/api/media/known/{p.id}" if p.representative_face_path else None}) for p in people]


@app.delete("/api/known-people/{person_id}", status_code=204)
def delete_known_person(person_id: str, db: Session = Depends(get_db)):
    person = db.get(KnownPerson, person_id)
    if not person: raise HTTPException(404, "Known person not found")
    db.delete(person); db.commit()


@app.post("/api/projects/{project_id}/export", response_model=JobOut, status_code=202)
def export_project(project_id: str, body: ExportRequest, db: Session = Depends(get_db)):
    project = get_project(project_id, db)
    active = db.scalar(select(Job).where(Job.project_id == project.id, Job.kind == "export", Job.status.in_(["queued", "running"])))
    if active:
        return active
    job = Job(project_id=project.id, kind="export", message="Waiting to export")
    db.add(job)
    db.commit()
    threading.Thread(target=_run_export, args=(job.id, body.include_face_crops), daemon=True).start()
    return job


def _run_export(job_id: str, include_face_crops: bool):
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        project = db.get(Project, job.project_id)
        job.status = "running"
        job.progress = 0.01
        job.message = "Starting export"
        db.commit()

        def progress(value, message):
            db.refresh(job)
            job.progress = value
            job.message = message
            db.commit()

        run = None
        try:
            for attempt in range(4):
                try:
                    run = create_export(db, project, include_face_crops, progress)
                    break
                except OperationalError as exc:
                    db.rollback()
                    if "database is locked" not in str(exc).lower() or attempt == 3:
                        raise
                    job.progress = 0.02
                    job.message = "Waiting for the local database"
                    db.commit()
                    time.sleep(0.35 * (attempt + 1))
                except FileExistsError:
                    db.rollback()
                    raise RuntimeError("An export with this timestamp already exists; try again in one second")
            job.status = "completed"
            job.progress = 1
            job.message = f"Export complete: {run.export_path}" if run else "Export complete"
            db.commit()
        except Exception as exc:
            db.rollback()
            with SessionLocal() as failure_db:
                failed = failure_db.get(Job, job_id)
                failed.status = "failed"
                failed.progress = 0
                failed.message = str(exc)
                failure_db.commit()


@app.post("/api/projects/{project_id}/export-now")
def export_project_now(project_id: str, body: ExportRequest, db: Session = Depends(get_db)):
    project = get_project(project_id, db)
    for attempt in range(4):
        try:
            run = create_export(db, project, body.include_face_crops)
            return {
                "id": run.id,
                "status": run.status,
                "export_path": run.export_path,
                "manifest_path": run.manifest_path,
            }
        except OperationalError as exc:
            db.rollback()
            if "database is locked" not in str(exc).lower() or attempt == 3:
                raise
            time.sleep(0.35 * (attempt + 1))
        except FileExistsError:
            db.rollback()
            raise HTTPException(
                409,
                "An export with this timestamp already exists; try again in one second",
            )


@app.post("/api/projects/{project_id}/archive", response_model=ProjectOut)
def archive_project(project_id: str, db: Session = Depends(get_db)):
    from datetime import datetime, timezone
    project = get_project(project_id, db); project.archived_at = datetime.now(timezone.utc); project.status = ProjectStatus.ARCHIVED.value; db.commit(); return serialize_project(db, project)


@app.post("/api/projects/{project_id}/restore", response_model=ProjectOut)
def restore_project(project_id: str, db: Session = Depends(get_db)):
    project = get_project(project_id, db); project.archived_at = None; project.status = ProjectStatus.REVIEW_IN_PROGRESS.value if project.clusters else ProjectStatus.DRAFT.value; db.commit(); return serialize_project(db, project)


@app.delete("/api/projects/{project_id}", status_code=204)
def delete_project(project_id: str, confirm: str, db: Session = Depends(get_db)):
    project = get_project(project_id, db)
    if confirm != project.name: raise HTTPException(400, "Confirmation does not match project name")
    derived = settings.data_dir / "projects" / project.id
    if derived.exists() and not is_child_path(derived, settings.data_dir / "projects"): raise HTTPException(500, "Unsafe derived data path")
    db.delete(project); db.commit()
    if derived.exists(): __import__("shutil").rmtree(derived)


@app.get("/api/media/face/{face_id}")
def face_media(face_id: str, db: Session = Depends(get_db)):
    face = db.get(Face, face_id)
    if not face or not Path(face.crop_path).is_file(): raise HTTPException(404, "Face preview not found")
    return FileResponse(face.crop_path)


@app.get("/api/media/face/{face_id}/context")
def face_context_media(face_id: str, db: Session = Depends(get_db)):
    face = db.get(Face, face_id)
    if not face or not face.context_crop_path or not Path(face.context_crop_path).is_file():
        raise HTTPException(404, "Face context preview not found")
    return FileResponse(face.context_crop_path)


@app.get("/api/media/photo/{photo_id}")
def photo_media(photo_id: str, db: Session = Depends(get_db)):
    photo = db.get(Photo, photo_id)
    if not photo or not Path(photo.file_path).is_file(): raise HTTPException(404, "Original photo not found")
    return FileResponse(photo.file_path)


@app.get("/api/media/known/{person_id}")
def known_media(person_id: str, db: Session = Depends(get_db)):
    person = db.get(KnownPerson, person_id)
    if not person or not person.representative_face_path or not Path(person.representative_face_path).is_file(): raise HTTPException(404, "Preview not found")
    return FileResponse(person.representative_face_path)


frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/assets", StaticFiles(directory=frontend_dist / "assets"), name="frontend-assets")

    @app.get("/{spa_path:path}", include_in_schema=False)
    def frontend_app(spa_path: str):
        return FileResponse(frontend_dist / "index.html")
