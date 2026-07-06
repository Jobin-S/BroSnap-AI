from pathlib import Path

from brosnap.utils import hash_file, safe_slug
from brosnap.services import cosine_dbscan_min2
from brosnap.services import aligned_face_crop, bbox_iou, deduplicate_detections, needs_adaptive_pass
import numpy as np
from types import SimpleNamespace
import json
import zipfile

from brosnap.runtime import EXPECTED_MODEL_FILES, provision_model, windows_app_data
import brosnap.sidecar as sidecar
from brosnap.sidecar import bind_loopback, readiness_message


def test_safe_slug_normalizes_names():
    assert safe_slug("  Jobin / Selvanose  ") == "Jobin_Selvanose"
    assert safe_slug("കേരളം") == "untitled"


def test_hash_file_is_stable(tmp_path: Path):
    photo = tmp_path / "photo.jpg"
    photo.write_bytes(b"same original bytes")
    first = hash_file(photo)
    assert first == hash_file(photo)
    photo.write_bytes(b"different")
    assert first != hash_file(photo)


def test_cosine_clustering_groups_neighbors_and_keeps_noise():
    vectors = np.array([
        [1.0, 0.0, 0.0],
        [0.99, 0.1, 0.0],
        [0.0, 1.0, 0.0],
        [0.0, 0.99, 0.1],
        [0.0, 0.0, -1.0],
    ], dtype=np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    labels = cosine_dbscan_min2(vectors, eps=0.2)
    assert labels[0] == labels[1]
    assert labels[2] == labels[3]
    assert labels[0] != labels[2]
    assert labels[4] == -1


def test_adaptive_detection_helpers_recover_group_photos_without_duplicates():
    image = np.zeros((3200, 4800, 3), dtype=np.uint8)
    first = SimpleNamespace(bbox=(10, 10, 90, 90), confidence=.78, yaw=38)
    duplicate = SimpleNamespace(bbox=(12, 12, 91, 91), confidence=.91, yaw=37)
    other = SimpleNamespace(bbox=(300, 100, 380, 180), confidence=.90, yaw=0)
    assert needs_adaptive_pass(image, [first])
    assert bbox_iou(first.bbox, duplicate.bbox) > .45
    kept = deduplicate_detections([first, duplicate, other])
    assert kept == [duplicate, other]


def test_aligned_crop_is_square_and_edge_fallback_is_not_empty():
    image = np.full((100, 100, 3), 127, dtype=np.uint8)
    landmarks = np.array([[30, 35], [60, 35], [45, 50], [33, 68], [58, 68]], dtype=np.float32)
    assert aligned_face_crop(image, landmarks, (20, 20, 70, 80)).shape == (112, 112, 3)
    fallback = aligned_face_crop(image, None, (-10, -10, 30, 30))
    assert fallback.size > 0


def test_windows_appdata_and_atomic_model_provisioning(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    assert windows_app_data() == tmp_path / "Local" / "BroSnap"
    bundled = tmp_path / "bundle" / "buffalo_l"
    runtime = tmp_path / "Local" / "BroSnap" / "models" / "buffalo_l"
    bundled.mkdir(parents=True)
    for name in EXPECTED_MODEL_FILES:
        (bundled / name).write_bytes(name.encode())
    result = provision_model(runtime, bundled)
    assert result == {"ready": True, "copied": True, "downloaded": False, "missing": [], "source": "bundled"}
    assert all((runtime / name).is_file() for name in EXPECTED_MODEL_FILES)
    assert provision_model(runtime, None)["copied"] is False


def test_model_provisioning_downloads_and_validates_official_zip_shape(tmp_path):
    archive = tmp_path / "buffalo_l.zip"
    with zipfile.ZipFile(archive, "w") as zip_file:
        for name in EXPECTED_MODEL_FILES:
            zip_file.writestr(f"buffalo_l/{name}", name)

    runtime = tmp_path / "runtime" / "models" / "buffalo_l"
    result = provision_model(runtime, None, archive.as_uri())

    assert result["ready"] is True
    assert result["downloaded"] is True
    assert result["source"] == "download"
    assert all((runtime / name).is_file() for name in EXPECTED_MODEL_FILES)


def test_sidecar_uses_dynamic_loopback_port_and_machine_readable_ready_line(monkeypatch):
    calls = []
    class FakeSocket:
        def setsockopt(self, *args): calls.append(("setsockopt", args))
        def bind(self, address): calls.append(("bind", address))
        def listen(self, backlog): calls.append(("listen", backlog))
        def getsockname(self): return ("127.0.0.1", 49152)
        def close(self): pass
    monkeypatch.setattr(sidecar.socket, "socket", lambda *_: FakeSocket())
    listener = bind_loopback(0)
    try:
        host, port = listener.getsockname()
        assert host == "127.0.0.1"
        assert port > 0
        assert ("bind", ("127.0.0.1", 0)) in calls
        prefix, payload = readiness_message(port, "0.1.0").split(" ", 1)
        assert prefix == "BROSNAP_READY"
        assert json.loads(payload) == {"port": port, "version": "0.1.0"}
    finally:
        listener.close()
