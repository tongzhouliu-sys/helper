"""Cold-start FKB import API acceptance case (DEVELOPMENT_PLAN.md
E4-T04): upload enqueues a worker job and creates a processing record;
status is queryable; review batch-publishes approved entries through
the normal E4-T02 publish path.
"""

import json

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize(
    ("method", "path"), [("post", "/fkb/import"), ("get", "/fkb/import/some-job")]
)
def test_import_routes_reject_missing_authorization(
    client: TestClient, method: str, path: str
) -> None:
    response = client.request(method, path)
    assert response.status_code == 401


def test_upload_unsupported_file_type_is_422(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    response = client.post(
        "/fkb/import",
        files={"file": ("notes.txt", b"plain text", "text/plain")},
        headers=auth_headers,
    )
    assert response.status_code == 422


def test_upload_docx_enqueues_job_and_creates_processing_record(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    file_bytes = b"fake docx bytes for upload test"
    response = client.post(
        "/fkb/import",
        files={
            "file": (
                "house_rules.docx",
                file_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers=auth_headers,
    )
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "processing"
    assert body["filename"] == "house_rules.docx"

    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    stored = client.portal.call(redis.get, f"fkb_import_job:{body['job_id']}")
    assert stored is not None
    assert json.loads(stored)["status"] == "processing"


def test_upload_markdown_enqueues_job_and_creates_processing_record(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    # The household's real documents are plain markdown; the router accepts
    # .md the same way it does docx/pdf (worker extractor decodes it, E4-T04
    # follow-up).
    md_bytes = "🟢 第一章\n1. 使用炉灶时不得离开".encode()
    response = client.post(
        "/fkb/import",
        files={"file": ("house_rules.md", md_bytes, "text/markdown")},
        headers=auth_headers,
    )
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "processing"
    assert body["filename"] == "house_rules.md"

    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    stored = client.portal.call(redis.get, f"fkb_import_job:{body['job_id']}")
    assert stored is not None
    assert json.loads(stored)["status"] == "processing"


def test_get_unknown_job_is_404(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.get("/fkb/import/unknown-job-id", headers=auth_headers)
    assert response.status_code == 404


def test_get_job_returns_worker_written_results(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    job_id = "job-already-parsed"
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    client.portal.call(
        redis.set,
        f"fkb_import_job:{job_id}",
        json.dumps(
            {
                "status": "completed",
                "filename": "house_rules.docx",
                "entries": [
                    {
                        "layer": "l2_standard",
                        "level": "hard_standard",
                        "canonical_text": "厨房台面清洁需使用中性清洁剂",
                        "reason": "避免刮伤台面镀层",
                    }
                ],
            }
        ),
    )

    response = client.get(f"/fkb/import/{job_id}", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert len(body["entries"]) == 1


def test_review_publishes_approved_entries_and_marks_job_reviewed(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    job_id = "job-to-review"
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    client.portal.call(
        redis.set,
        f"fkb_import_job:{job_id}",
        json.dumps({"status": "completed", "filename": "x.docx", "entries": []}),
    )

    response = client.post(
        f"/fkb/import/{job_id}/review",
        json={
            "approved_entries": [
                {
                    "layer": "l2_standard",
                    "level": "hard_standard",
                    "canonical_text": "厨房台面清洁需使用中性清洁剂",
                    "reason": "避免刮伤台面镀层",
                },
                {
                    "layer": "l1_fact",
                    "level": "preference",
                    "canonical_text": "家中有成员对香精过敏",
                    "reason": "文档明确说明",
                },
            ]
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    published_ids = response.json()["published_entry_ids"]
    assert len(published_ids) == 2

    entries = client.get("/fkb/entries", headers=auth_headers).json()
    published_entries = [e for e in entries if e["id"] in published_ids]
    assert len(published_entries) == 2
    assert all(e["status"] == "published" for e in published_entries)
    assert all(e["source"] == "document_import" for e in published_entries)

    job_after = client.get(f"/fkb/import/{job_id}", headers=auth_headers).json()
    assert job_after["status"] == "reviewed"


def test_review_unknown_job_is_404(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.post(
        "/fkb/import/unknown-job/review",
        json={"approved_entries": []},
        headers=auth_headers,
    )
    assert response.status_code == 404
