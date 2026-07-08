import importlib
from types import SimpleNamespace
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy import select


def make_client(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BROSNAP_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("BROSNAP_MODEL_DIR", str(tmp_path / "models"))
    monkeypatch.setenv("BROSNAP_MODEL_DOWNLOAD_URL", "")
    import brosnap.config
    import brosnap.db
    import brosnap.api
    importlib.reload(brosnap.config)
    importlib.reload(brosnap.db)
    importlib.reload(brosnap.api)
    return TestClient(brosnap.api.app)


def test_project_lifecycle(tmp_path, monkeypatch):
    photos, exports = tmp_path / "photos", tmp_path / "exports"
    photos.mkdir()
    client = make_client(tmp_path, monkeypatch)
    with client:
        response = client.post("/api/projects", json={"name":"Test Event","event_date":"2026-07-06","input_folder":str(photos),"output_folder":str(exports),"location":"Kochi","recursive":True})
        assert response.status_code == 201, response.text
        project = response.json()
        assert project["status"] == "Draft"
        assert client.get("/api/projects").json()[0]["id"] == project["id"]
        archived = client.post(f"/api/projects/{project['id']}/archive")
        assert archived.status_code == 200
        assert client.get("/api/projects").json() == []
        assert client.post(f"/api/projects/{project['id']}/restore").status_code == 200


def test_processing_failure_is_recorded_after_transaction_rollback(tmp_path, monkeypatch):
    make_client(tmp_path, monkeypatch)
    import brosnap.api
    from brosnap.models import Job, Project
    brosnap.api.init_db()

    with brosnap.api.SessionLocal() as db:
        project = Project(
            name="Failure Event",
            slug="failure-event",
            event_date=__import__("datetime").date(2026, 7, 6),
            input_folder=str(tmp_path),
            output_folder=str(tmp_path / "exports"),
        )
        db.add(project)
        db.flush()
        job = Job(project_id=project.id, kind="processing")
        db.add(job)
        db.commit()
        job_id = job.id

    original = brosnap.api.process_project
    def fail_with_rolled_back_transaction(db, *_args, **_kwargs):
        db.execute(select(Project))
        db.rollback()
        raise RuntimeError("simulated processing failure")

    brosnap.api.process_project = fail_with_rolled_back_transaction
    try:
        brosnap.api._run_processing(job_id)
    finally:
        brosnap.api.process_project = original

    with brosnap.api.SessionLocal() as db:
        saved = db.get(Job, job_id)
        assert saved.status == "failed"
        assert saved.message == "simulated processing failure"


def test_export_retries_temporary_sqlite_lock(tmp_path, monkeypatch):
    make_client(tmp_path, monkeypatch)
    calls = {"count": 0}
    import brosnap.api
    from brosnap.models import Job, Project
    from datetime import date

    brosnap.api.init_db()
    with brosnap.api.SessionLocal() as db:
        project = Project(
            name="Retry Export",
            slug="retry-export",
            event_date=date(2026, 7, 6),
            input_folder=str(tmp_path),
            output_folder=str(tmp_path / "exports"),
        )
        db.add(project)
        db.flush()
        job = Job(project_id=project.id, kind="export", message="Waiting")
        db.add(job)
        db.commit()
        job_id = job.id

    original = brosnap.api.create_export
    monkeypatch.setattr(brosnap.api.time, "sleep", lambda _seconds: None)

    def locked_once(_db, _project, _include_face_crops, _progress):
        calls["count"] += 1
        if calls["count"] == 1:
            raise OperationalError("insert", {}, Exception("database is locked"))
        return SimpleNamespace(
            id="export-id",
            status="completed",
            export_path=str(tmp_path / "exports"),
            manifest_path=str(tmp_path / "exports" / "manifest.json"),
        )

    brosnap.api.create_export = locked_once
    try:
        brosnap.api._run_export(job_id, False)
    finally:
        brosnap.api.create_export = original

    assert calls["count"] == 2

    with brosnap.api.SessionLocal() as db:
        saved = db.get(Job, job_id)
        assert saved.status == "completed"


def test_native_macos_folder_picker_returns_external_path(tmp_path, monkeypatch):
    make_client(tmp_path, monkeypatch)
    import brosnap.api

    selected = tmp_path / "External Drive"
    selected.mkdir()
    captured = {}

    def fake_run(command, **_kwargs):
        captured["command"] = command
        return SimpleNamespace(returncode=0, stdout=f"{selected}\n", stderr="")

    monkeypatch.setattr(brosnap.api.sys, "platform", "darwin")
    monkeypatch.setattr(brosnap.api.subprocess, "run", fake_run)
    result = brosnap.api.pick_native_folder("input")

    assert result == {"path": str(selected), "cancelled": False}
    assert captured["command"][0] == "osascript"


def test_version_schema_and_packaged_session_token(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    import brosnap.api
    with client:
        version = client.get("/api/version")
        assert version.status_code == 200
        assert version.json()["app_version"] == "0.1.0"
        assert version.json()["schema_revision"] == "0001_current_schema"

        brosnap.api.settings.api_token = "local-secret"
        try:
            assert client.get("/api/version").status_code == 401
            authenticated = client.get("/api/version", headers={"X-BroSnap-Token": "local-secret"})
            assert authenticated.status_code == 200
            assert client.get("/api/version?token=local-secret").status_code == 200
        finally:
            brosnap.api.settings.api_token = None


def test_legacy_database_is_stamped_backed_up_and_preserved(tmp_path, monkeypatch):
    monkeypatch.setenv("BROSNAP_DATA_DIR", str(tmp_path / "legacy-data"))
    import brosnap.config
    import brosnap.db
    importlib.reload(brosnap.config)
    importlib.reload(brosnap.db)
    from brosnap.models import Base, Project
    from datetime import date

    Base.metadata.create_all(brosnap.db.engine)
    with brosnap.db.SessionLocal() as session:
        project = Project(name="Legacy Event", slug="legacy-event", event_date=date(2026, 1, 1), input_folder=str(tmp_path), output_folder=str(tmp_path))
        session.add(project)
        session.commit()
        project_id = project.id

    brosnap.db.init_db()
    assert brosnap.db.schema_revision() == "0001_current_schema"
    with brosnap.db.SessionLocal() as session:
        assert session.get(Project, project_id).name == "Legacy Event"
    backups = list((tmp_path / "legacy-data" / "backups").glob("brosnap_pre_migration_*.db"))
    assert len(backups) == 1
