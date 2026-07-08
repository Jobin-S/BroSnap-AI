from __future__ import annotations

import csv
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from PIL import ExifTags, Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .config import settings
from .models import Cluster, ExportRun, Face, KnownPerson, Photo, Project, ProjectStatus
from .recognition import get_provider
from .utils import hash_file, safe_slug

SUPPORTED = {".jpg", ".jpeg", ".png", ".webp"}
PROCESSING_VERSION = "adaptive-face-v2"
AUXILIARY_MIN_CONFIDENCE = 0.60
AUXILIARY_MIN_WIDTH = 40
AUXILIARY_MIN_BLUR = 12.0
AUXILIARY_MATCH_THRESHOLD = 0.68
AUXILIARY_MATCH_MARGIN = 0.08


def bbox_iou(left: tuple[int, int, int, int], right: tuple[int, int, int, int]) -> float:
    lx1, ly1, lx2, ly2 = left
    rx1, ry1, rx2, ry2 = right
    intersection = max(0, min(lx2, rx2) - max(lx1, rx1)) * max(0, min(ly2, ry2) - max(ly1, ry1))
    if not intersection:
        return 0.0
    left_area = max(0, lx2 - lx1) * max(0, ly2 - ly1)
    right_area = max(0, rx2 - rx1) * max(0, ry2 - ry1)
    return intersection / max(left_area + right_area - intersection, 1)


def deduplicate_detections(detections, threshold: float = 0.45):
    """Keep the strongest detection when adaptive passes find the same face."""
    kept = []
    for detection in sorted(detections, key=lambda item: item.confidence, reverse=True):
        if all(bbox_iou(detection.bbox, other.bbox) < threshold for other in kept):
            kept.append(detection)
    return kept


def needs_adaptive_pass(image: np.ndarray, detections) -> bool:
    height, width = image.shape[:2]
    long_edge = max(height, width)
    widths = [max(0, face.bbox[2] - face.bbox[0]) for face in detections]
    relatively_small = not widths or float(np.median(widths)) / max(long_edge, 1) < 0.08
    uncertain = any(face.confidence < 0.80 or (face.yaw is not None and abs(face.yaw) >= 35) for face in detections)
    return len(detections) >= 4 or (long_edge >= 3000 and relatively_small) or uncertain


def _padded_crop(image: np.ndarray, bbox, padding: float = 0.30) -> np.ndarray:
    x1, y1, x2, y2 = bbox
    width, height = x2 - x1, y2 - y1
    px, py = int(width * padding), int(height * padding)
    return image[max(0, y1 - py):min(image.shape[0], y2 + py), max(0, x1 - px):min(image.shape[1], x2 + px)]


def aligned_face_crop(image: np.ndarray, landmarks: np.ndarray | None, bbox) -> np.ndarray:
    """Create an ArcFace-aligned crop, falling back to a safely padded crop."""
    if landmarks is not None and np.asarray(landmarks).shape == (5, 2):
        destination = np.array(
            [[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
             [41.5493, 92.3655], [70.7299, 92.2041]],
            dtype=np.float32,
        )
        transform, _ = cv2.estimateAffinePartial2D(np.asarray(landmarks, dtype=np.float32), destination, method=cv2.LMEDS)
        if transform is not None:
            return cv2.warpAffine(image, transform, (112, 112), borderMode=cv2.BORDER_REPLICATE)
    return _padded_crop(image, bbox)


def cosine_dbscan_min2(
    matrix: np.ndarray,
    eps: float,
    on_progress=lambda _: None,
    block_size: int = 256,
) -> np.ndarray:
    """DBSCAN-equivalent connectivity for cosine distance and min_samples=2.

    Chunking avoids the large neighbor-search/thread-pool handoff that can stall
    scikit-learn beside ONNX Runtime's CPU pool. Every non-isolated point with a
    neighbor is joined through density connectivity; isolated points are noise.
    """
    count = len(matrix)
    if count == 0:
        return np.empty(0, dtype=np.int32)
    parents = np.arange(count, dtype=np.int32)
    has_neighbor = np.zeros(count, dtype=bool)
    threshold = 1.0 - eps

    def find(item: int) -> int:
        while parents[item] != item:
            parents[item] = parents[parents[item]]
            item = int(parents[item])
        return item

    def union(left: int, right: int) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parents[right_root] = left_root

    for start in range(0, count, block_size):
        end = min(start + block_size, count)
        similarities = matrix[start:end] @ matrix.T
        rows, columns = np.where(similarities >= threshold)
        for local_row, column in zip(rows, columns, strict=True):
            row = start + int(local_row)
            column = int(column)
            if column <= row:
                continue
            has_neighbor[row] = has_neighbor[column] = True
            union(row, column)
        on_progress(end / count)

    labels = np.full(count, -1, dtype=np.int32)
    root_labels: dict[int, int] = {}
    for index in np.flatnonzero(has_neighbor):
        root = find(int(index))
        if root not in root_labels:
            root_labels[root] = len(root_labels)
        labels[index] = root_labels[root]
    return labels


def _cluster_metrics(members: list[Face]) -> tuple[np.ndarray | None, float, float, str | None, dict]:
    core_members = [face for face in members if face.quality_status == "valid"]
    vectors = [np.load(face.embedding_path) for face in core_members if face.embedding_path and Path(face.embedding_path).exists()]
    if not vectors:
        return None, 0.0, 0.0, "embedding unavailable", {}
    matrix = np.stack(vectors)
    centroid = matrix.mean(axis=0)
    centroid /= max(float(np.linalg.norm(centroid)), 1e-12)
    similarities = matrix @ centroid
    cohesion = float(np.median(similarities))
    quality = float(np.median([face.quality_score for face in core_members]))
    photos = len({face.photo_id for face in core_members})
    if len(core_members) == 1:
        confidence, reason = quality * 0.35, "Only one clear face"
    else:
        cohesion_score = max(0.0, min(1.0, (cohesion - 0.55) / 0.4))
        confidence = (
            cohesion_score * 0.55
            + quality * 0.20
            + min(photos / 4, 1.0) * 0.15
            + min(len(core_members) / 5, 1.0) * 0.10
        )
        reason = "Faces vary more than usual" if cohesion < 0.72 else None
    summary = {
        "clear_faces": len(core_members),
        "auxiliary_faces": sum(face.quality_status == "auxiliary" for face in members),
        "photos": photos,
        "median_quality": round(quality, 3),
        "median_similarity": round(cohesion, 3),
    }
    priority = confidence + min(photos, 20) / 200
    return centroid, round(confidence, 4), round(priority, 4), reason, summary


def _save_cluster_metrics(db: Session, project: Project, cluster: Cluster) -> None:
    members = list(db.scalars(select(Face).where(Face.cluster_id == cluster.id)))
    centroid, confidence, priority, reason, summary = _cluster_metrics(members)
    cluster.review_confidence = confidence
    cluster.review_priority = priority
    cluster.ambiguity_reason = reason
    cluster.quality_summary = json.dumps(summary)
    if centroid is not None:
        root = settings.data_dir / "projects" / project.id / "cluster_centroids"
        root.mkdir(parents=True, exist_ok=True)
        path = root / f"{cluster.id}.npy"
        np.save(path, centroid)
        cluster.centroid_path = str(path)


def unique_slug(db: Session, name: str) -> str:
    base = safe_slug(name).lower()
    candidate, suffix = base, 2
    while db.scalar(select(Project.id).where(Project.slug == candidate)):
        candidate, suffix = f"{base}_{suffix}", suffix + 1
    return candidate


def import_photos(db: Session, project: Project, progress=None) -> dict:
    def update_progress(value: float, message: str) -> None:
        if progress:
            progress(value, message)

    root = Path(project.input_folder).expanduser().resolve()
    if not root.is_dir():
        raise ValueError("Input folder does not exist or is not a directory")
    update_progress(0.02, "Scanning source folder")
    paths = [path for path in (root.rglob("*") if project.recursive else root.glob("*")) if path.is_file()]
    imported = duplicates = unsupported = failed = 0
    total = max(len(paths), 1)
    for index, path in enumerate(paths, start=1):
        if path.suffix.lower() not in SUPPORTED:
            unsupported += 1
            update_progress(0.02 + (index / total) * 0.88, f"Scanned {index} of {len(paths)} files")
            continue
        try:
            digest = hash_file(path)
            if db.scalar(select(Photo.id).where(Photo.project_id == project.id, Photo.file_hash == digest)):
                duplicates += 1
                update_progress(0.02 + (index / total) * 0.88, f"Scanned {index} of {len(paths)} files")
                continue
            with Image.open(path) as image:
                width, height = image.size
                taken_at = None
                try:
                    exif = image.getexif()
                    raw = exif.get(next(k for k, v in ExifTags.TAGS.items() if v == "DateTimeOriginal"))
                    if raw:
                        taken_at = datetime.strptime(raw, "%Y:%m:%d %H:%M:%S").replace(tzinfo=timezone.utc)
                except (StopIteration, ValueError, TypeError):
                    pass
            db.add(Photo(project_id=project.id, file_path=str(path), file_name=path.name, file_hash=digest, width=width, height=height, taken_at=taken_at))
            imported += 1
        except Exception:
            failed += 1
        update_progress(0.02 + (index / total) * 0.88, f"Scanned {index} of {len(paths)} files")
    update_progress(0.94, "Saving imported photos")
    project.status = ProjectStatus.PHOTOS_IMPORTED.value
    db.commit()
    result = {"imported": imported, "duplicates": duplicates, "unsupported": unsupported, "failed": failed}
    update_progress(1.0, f"Import complete: {imported} imported, {duplicates} duplicates skipped")
    return result


def _quality(image: np.ndarray, bbox, confidence: float) -> tuple[float, float, float, str]:
    x1, y1, x2, y2 = bbox
    crop = image[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.size else np.zeros((1, 1), dtype=np.uint8)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())
    width = x2 - x1
    good = width >= settings.min_face_width and confidence >= settings.min_detection_confidence and blur >= settings.min_blur_score and settings.min_brightness <= brightness <= settings.max_brightness
    score = min(1.0, width / 200) * 0.25 + min(1.0, blur / 150) * 0.25 + confidence * 0.35 + (1 - abs(brightness - 130) / 130) * 0.15
    return blur, brightness, float(max(0, min(score, 1))), "valid" if good else "low_confidence"


def _quality_role(image: np.ndarray, bbox, confidence: float, yaw: float | None) -> tuple[float, float, float, str]:
    blur, brightness, score, core_status = _quality(image, bbox, confidence)
    width = bbox[2] - bbox[0]
    is_profile = yaw is not None and abs(yaw) >= 35
    if core_status == "valid" and not is_profile:
        return blur, brightness, score, "valid"
    usable_light = settings.min_brightness - 20 <= brightness <= settings.max_brightness + 20
    if width >= AUXILIARY_MIN_WIDTH and confidence >= AUXILIARY_MIN_CONFIDENCE and blur >= AUXILIARY_MIN_BLUR and usable_light:
        return blur, brightness, score, "auxiliary"
    return blur, brightness, score, "low_confidence"


def process_project(db: Session, project: Project, progress=lambda *_: None, cancelled=lambda: False) -> None:
    provider = get_provider()
    if not provider.ready():
        raise RuntimeError(provider.metadata()["error"])
    project_dir = settings.data_dir / "projects" / project.id
    crop_dir, embed_dir = project_dir / "faces", project_dir / "embeddings"
    crop_dir.mkdir(parents=True, exist_ok=True)
    embed_dir.mkdir(parents=True, exist_ok=True)
    photos = list(db.scalars(select(Photo).where(Photo.project_id == project.id).order_by(Photo.created_at)))
    project.status = ProjectStatus.PROCESSING.value
    db.commit()
    total = max(len(photos), 1)
    for index, photo in enumerate(photos):
        if cancelled():
            return
        if photo.status == "processed":
            progress((index + 1) / total * 0.75, f"Checked {index + 1} of {len(photos)} photos")
            continue
        try:
            image = cv2.imread(photo.file_path)
            if image is None:
                raise ValueError("Image cannot be read")
            first_pass = provider.detect_and_embed(image, det_size=640)
            detections = first_pass
            if needs_adaptive_pass(image, first_pass):
                detections = deduplicate_detections([*first_pass, *provider.detect_and_embed(image, det_size=1024)])
            for detected in detections:
                x1, y1, x2, y2 = detected.bbox
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(image.shape[1], x2), min(image.shape[0], y2)
                face_id = __import__("uuid").uuid4().hex
                crop_path = crop_dir / f"{face_id}.jpg"
                context_crop_path = crop_dir / f"{face_id}_context.jpg"
                embedding_path = embed_dir / f"{face_id}.npy"
                cv2.imwrite(str(crop_path), aligned_face_crop(image, detected.landmarks, (x1, y1, x2, y2)))
                cv2.imwrite(str(context_crop_path), _padded_crop(image, (x1, y1, x2, y2)))
                np.save(embedding_path, detected.embedding)
                blur, brightness, score, quality_status = _quality_role(image, (x1, y1, x2, y2), detected.confidence, detected.yaw)
                landmarks_json = json.dumps(np.asarray(detected.landmarks).tolist()) if detected.landmarks is not None else None
                db.add(Face(id=face_id, project_id=project.id, photo_id=photo.id, crop_path=str(crop_path), context_crop_path=str(context_crop_path), embedding_path=str(embedding_path), landmarks_json=landmarks_json, yaw=detected.yaw, bbox_x1=x1, bbox_y1=y1, bbox_x2=x2, bbox_y2=y2, detection_confidence=detected.confidence, blur_score=blur, brightness=brightness, quality_score=score, quality_status=quality_status))
            photo.status, photo.error, photo.processing_version = "processed", None, PROCESSING_VERSION
        except Exception as exc:
            photo.status, photo.error = "failed", str(exc)
        db.commit()
        progress((index + 1) / total * 0.75, f"Processed {index + 1} of {len(photos)} photos")
    cluster_faces(db, project, progress)
    project.status = ProjectStatus.REVIEW_PENDING.value
    db.commit()


def cluster_faces(db: Session, project: Project, progress=lambda *_: None) -> None:
    candidates = list(db.scalars(select(Face).where(Face.project_id == project.id, Face.quality_status == "valid", Face.embedding_path.is_not(None))))
    valid = []
    for face in candidates:
        if face.embedding_path and Path(face.embedding_path).exists():
            valid.append(face)
        else:
            face.quality_status = "low_confidence"
            face.cluster_id = None
    db.flush()
    low = list(db.scalars(select(Face).where(Face.project_id == project.id, Face.quality_status == "low_confidence")))
    auxiliary = list(db.scalars(select(Face).where(Face.project_id == project.id, Face.quality_status == "auxiliary", Face.embedding_path.is_not(None))))
    progress(0.77, f"Preparing {len(valid):,} clear faces and {len(auxiliary):,} recoverable faces; ignoring {len(low):,} unusable detections")
    existing = list(db.scalars(select(Cluster).where(Cluster.project_id == project.id)))
    locked = [cluster for cluster in existing if cluster.status == "named"]
    rebuild = [cluster for cluster in existing if cluster.status != "named"]
    locked_ids = {cluster.id for cluster in locked}
    for face in valid:
        if face.cluster_id not in locked_ids:
            face.cluster_id = None
    for face in low:
        face.cluster_id = None
        face.auxiliary_match_confidence = None
    for face in auxiliary:
        face.cluster_id = None
        face.auxiliary_match_confidence = None
    for cluster in rebuild:
        db.delete(cluster)
    db.flush()

    # Safely attach clear orphan faces to confirmed people only when the best
    # centroid is both strong and clearly better than the runner-up.
    locked_centroids: list[tuple[Cluster, np.ndarray]] = []
    for cluster in locked:
        members = list(db.scalars(select(Face).where(Face.cluster_id == cluster.id)))
        centroid, *_ = _cluster_metrics(members)
        if centroid is not None:
            locked_centroids.append((cluster, centroid))
    remaining: list[Face] = []
    for face in valid:
        if face.cluster_id in locked_ids:
            continue
        vector = np.load(face.embedding_path)
        scores = sorted(
            ((float(np.dot(vector, centroid)), cluster) for cluster, centroid in locked_centroids),
            key=lambda item: item[0],
            reverse=True,
        )
        best = scores[0][0] if scores else -1.0
        second = scores[1][0] if len(scores) > 1 else -1.0
        if scores and best >= 0.68 and best - second >= 0.08:
            face.cluster_id = scores[0][1].id
        else:
            remaining.append(face)
    db.flush()

    used_codes = {cluster.code for cluster in locked}
    counters = {"Person": 1, "Unknown": 1}

    def next_code(prefix: str) -> str:
        while f"{prefix}_{counters[prefix]:03d}" in used_codes:
            counters[prefix] += 1
        code = f"{prefix}_{counters[prefix]:03d}"
        used_codes.add(code)
        counters[prefix] += 1
        return code

    if remaining:
        matrix = np.stack([np.load(face.embedding_path) for face in remaining])
        progress(0.80, f"Comparing {len(remaining):,} unreviewed faces to find the same people")
        labels = cosine_dbscan_min2(
            matrix,
            settings.cluster_eps,
            lambda fraction: progress(
                0.80 + fraction * 0.10,
                f"Grouping people · {round(fraction * 100)}% compared",
            ),
        )
        progress(0.90, "Building reviewable people groups")
        label_groups: dict[int, list[Face]] = {}
        for face, label in zip(remaining, labels, strict=True):
            label_groups.setdefault(int(label), []).append(face)
        for label, members in sorted(label_groups.items()):
            if label == -1:
                for face in members:
                    cluster = Cluster(project_id=project.id, code=next_code("Unknown"), status="unknown", representative_face_id=face.id, ambiguity_reason="Only one clear face")
                    db.add(cluster); db.flush(); face.cluster_id = cluster.id
            else:
                representative = max(members, key=lambda f: f.quality_score)
                cluster = Cluster(project_id=project.id, code=next_code("Person"), representative_face_id=representative.id)
                db.add(cluster); db.flush()
                for face in members: face.cluster_id = cluster.id
    db.flush()
    # Auxiliary detections can add photos to a reliable identity, but never
    # create or merge identity groups themselves.
    all_clusters = list(db.scalars(select(Cluster).where(Cluster.project_id == project.id)))
    core_centroids: list[tuple[Cluster, np.ndarray]] = []
    for cluster in all_clusters:
        core_members = list(db.scalars(select(Face).where(Face.cluster_id == cluster.id, Face.quality_status == "valid")))
        centroid, *_ = _cluster_metrics(core_members)
        if centroid is not None:
            core_centroids.append((cluster, centroid))
    for face in auxiliary:
        if not face.embedding_path or not Path(face.embedding_path).exists():
            face.quality_status = "low_confidence"
            continue
        vector = np.load(face.embedding_path)
        scores = sorted(
            ((float(np.dot(vector, centroid)), cluster) for cluster, centroid in core_centroids),
            key=lambda item: item[0], reverse=True,
        )
        best = scores[0][0] if scores else -1.0
        second = scores[1][0] if len(scores) > 1 else -1.0
        if scores and best >= AUXILIARY_MATCH_THRESHOLD and best - second >= AUXILIARY_MATCH_MARGIN:
            face.cluster_id = scores[0][1].id
            face.auxiliary_match_confidence = best
    for cluster in all_clusters:
        _save_cluster_metrics(db, project, cluster)
    db.commit()
    progress(0.96, "Checking groups against known people")
    match_known_people(db, project)
    progress(1, "People groups are ready for review")


def match_known_people(db: Session, project: Project) -> None:
    known = list(db.scalars(select(KnownPerson)))
    references = {person.id: [np.load(e.embedding_path) for e in person.embeddings if Path(e.embedding_path).exists()] for person in known}
    clusters = list(db.scalars(select(Cluster).where(Cluster.project_id == project.id, Cluster.status != "low_confidence")))
    for cluster in clusters:
        vectors = [np.load(f.embedding_path) for f in cluster.faces if f.quality_status == "valid" and f.embedding_path and Path(f.embedding_path).exists()]
        if not vectors: continue
        centroid = np.mean(vectors, axis=0); centroid /= max(np.linalg.norm(centroid), 1e-12)
        best_id, best_score = None, 0.0
        for person in known:
            scores = [float(np.dot(centroid, vector)) for vector in references[person.id]]
            if scores and max(scores) > best_score: best_id, best_score = person.id, max(scores)
        if best_score >= 0.70:
            cluster.suggested_known_person_id, cluster.suggestion_confidence = best_id, best_score
    db.commit()


def create_export(db: Session, project: Project, include_face_crops: bool, progress=None) -> ExportRun:
    def update_progress(value: float, message: str) -> None:
        if progress:
            progress(value, message)

    update_progress(0.02, "Preparing export")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    root = Path(project.output_folder).expanduser().resolve() / safe_slug(project.name) / f"export_{stamp}"
    run = ExportRun(project_id=project.id, export_path=str(root), include_face_crops=include_face_crops)
    db.add(run); db.flush()
    root.mkdir(parents=True, exist_ok=False)
    db.commit()
    update_progress(0.08, "Created export folder")
    manifest = {"project": project.name, "created_at": datetime.now(timezone.utc).isoformat(), "people": [], "skipped": []}
    clusters = list(db.scalars(
        select(Cluster)
        .options(selectinload(Cluster.faces).selectinload(Face.photo))
        .where(Cluster.project_id == project.id)
        .where(Cluster.status != "low_confidence")
        .order_by(Cluster.category, Cluster.display_name, Cluster.code)
    ))
    used_names: dict[tuple[str, str], int] = {}
    total_clusters = max(len(clusters), 1)
    for index, cluster in enumerate(clusters, start=1):
        category = cluster.category if cluster.status not in {"unknown", "low_confidence"} else ("Unknown" if cluster.status == "unknown" else "Low_Confidence")
        base = safe_slug(cluster.display_name or cluster.code)
        key = (category, base); used_names[key] = used_names.get(key, 0) + 1
        folder_name = base if used_names[key] == 1 else f"{base}_{used_names[key]}"
        person_root, full_root = root / category / folder_name, root / category / folder_name / "full_photos"
        full_root.mkdir(parents=True, exist_ok=True)
        copied, skipped, seen = [], [], set()
        for face in cluster.faces:
            source = Path(face.photo.file_path)
            if source.exists() and source not in seen:
                destination = full_root / source.name
                if destination.exists(): destination = full_root / f"{source.stem}_{face.photo.file_hash[:8]}{source.suffix}"
                shutil.copy2(source, destination); seen.add(source); copied.append(str(destination.relative_to(root)))
            elif not source.exists():
                item = {
                    "cluster_id": cluster.id,
                    "name": cluster.display_name or cluster.code,
                    "path": str(source),
                    "reason": "missing source",
                }
                skipped.append(item)
                manifest["skipped"].append(item)
            if include_face_crops and Path(face.crop_path).exists():
                crop_root = person_root / "face_crops"; crop_root.mkdir(exist_ok=True); shutil.copy2(face.crop_path, crop_root / Path(face.crop_path).name)
        manifest["people"].append({
            "cluster_id": cluster.id,
            "code": cluster.code,
            "name": cluster.display_name or cluster.code,
            "category": category,
            "status": cluster.status,
            "folder": str(person_root.relative_to(root)),
            "face_count": len(cluster.faces),
            "copied_count": len(copied),
            "skipped_count": len(skipped),
            "photos": copied,
        })
        update_progress(
            0.08 + (index / total_clusters) * 0.82,
            f"Exported {index} of {len(clusters)} people",
        )
    update_progress(0.92, "Writing reports")
    clear_faces = db.scalar(select(func.count(Face.id)).where(Face.project_id == project.id, Face.quality_status == "valid")) or 0
    auxiliary_attached = db.scalar(select(func.count(Face.id)).where(Face.project_id == project.id, Face.quality_status == "auxiliary", Face.cluster_id.is_not(None))) or 0
    unresolved = db.scalar(select(func.count(Face.id)).where(Face.project_id == project.id, Face.cluster_id.is_(None), Face.quality_status.in_(["auxiliary", "low_confidence"]))) or 0
    report = {"project_name": project.name, "event_date": str(project.event_date), "location": project.location, "total_photos": db.scalar(select(func.count(Photo.id)).where(Photo.project_id == project.id)), "total_faces": db.scalar(select(func.count(Face.id)).where(Face.project_id == project.id)), "total_clusters": len(clusters), "named_people": sum(bool(c.display_name) for c in clusters), "unknown_clusters": sum(c.status == "unknown" for c in clusters), "clear_faces": clear_faces, "auxiliary_attached_faces": auxiliary_attached, "unresolved_low_quality_faces": unresolved}
    reports = root / "reports"; reports.mkdir()
    manifest_path = reports / "manifest.json"; manifest_path.write_text(json.dumps({**manifest, "summary": report}, indent=2))
    (reports / "report.json").write_text(json.dumps(report, indent=2))
    with (reports / "report.csv").open("w", newline="") as handle:
        writer = csv.writer(handle); writer.writerow(report.keys()); writer.writerow(report.values())
    with (reports / "people.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["name", "code", "category", "status", "folder", "face_count", "copied_count", "skipped_count"])
        writer.writeheader()
        for person in manifest["people"]:
            writer.writerow({key: person[key] for key in writer.fieldnames})
    run.status, run.manifest_path = "completed", str(manifest_path)
    project.status = ProjectStatus.EXPORTED.value
    db.commit()
    update_progress(1.0, f"Export complete: {root}")
    return run


def project_counts(db: Session, project: Project) -> dict:
    clear_faces = db.scalar(select(func.count(Face.id)).where(Face.project_id == project.id, Face.quality_status == "valid")) or 0
    auxiliary_attached = db.scalar(select(func.count(Face.id)).where(Face.project_id == project.id, Face.quality_status == "auxiliary", Face.cluster_id.is_not(None))) or 0
    unresolved = db.scalar(select(func.count(Face.id)).where(Face.project_id == project.id, Face.cluster_id.is_(None), Face.quality_status.in_(["auxiliary", "low_confidence"]))) or 0
    return {
        "total_photos": db.scalar(select(func.count(Photo.id)).where(Photo.project_id == project.id)) or 0,
        "total_faces": db.scalar(select(func.count(Face.id)).where(Face.project_id == project.id)) or 0,
        "total_clusters": db.scalar(select(func.count(Cluster.id)).where(Cluster.project_id == project.id, Cluster.status.in_(["unreviewed", "named"]))) or 0,
        "named_people": db.scalar(select(func.count(Cluster.id)).where(Cluster.project_id == project.id, Cluster.display_name.is_not(None))) or 0,
        "unknown_people": db.scalar(select(func.count(Cluster.id)).where(Cluster.project_id == project.id, Cluster.status == "unknown")) or 0,
        "ambiguous_people": db.scalar(select(func.count(Cluster.id)).where(Cluster.project_id == project.id, ((Cluster.status == "unreviewed") & (Cluster.review_confidence < 0.72)) | (Cluster.status == "unknown"))) or 0,
        "low_quality_faces": unresolved,
        "clear_faces": clear_faces,
        "auxiliary_attached_faces": auxiliary_attached,
        "unresolved_low_quality_faces": unresolved,
    }
