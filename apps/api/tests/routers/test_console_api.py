"""Console space/members/episodes/audit acceptance case (DEVELOPMENT_PLAN.md
E4-T01): unauthorized access is 401 everywhere, audit is read-only (405
on writes), and each resource's basic CRUD does what it claims.
"""

import uuid

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/space"),
        ("patch", "/space"),
        ("get", "/members"),
        ("post", "/members"),
        ("post", "/episodes"),
        ("get", "/audit"),
    ],
)
def test_protected_routes_reject_missing_authorization(
    client: TestClient, method: str, path: str
) -> None:
    response = client.request(method, path, json={})
    assert response.status_code == 401


def test_protected_route_rejects_invalid_token(client: TestClient) -> None:
    response = client.get("/space", headers={"Authorization": "Bearer not-a-real-token"})
    assert response.status_code == 401


def test_audit_write_methods_are_405(client: TestClient, auth_headers: dict[str, str]) -> None:
    for method in ("post", "patch", "delete"):
        response = client.request(method, "/audit", json={}, headers=auth_headers)
        assert response.status_code == 405


def test_get_space_returns_the_authenticated_members_own_space(
    client: TestClient, auth_headers: dict[str, str], seeded_owner: dict[str, object]
) -> None:
    response = client.get("/space", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(seeded_owner["space_id"])
    assert body["canonical_language"] == "zh"
    assert body["language_set"] == ["zh", "en"]


def test_patch_space_updates_canonical_language(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    response = client.patch("/space", json={"canonical_language": "en"}, headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["canonical_language"] == "en"

    refetched = client.get("/space", headers=auth_headers)
    assert refetched.json()["canonical_language"] == "en"


def test_create_member_then_list_includes_it(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    wa_id = f"wa-helper-{uuid.uuid4()}"
    create_response = client.post(
        "/members",
        json={"role": "helper", "preferred_language": "en", "wa_id": wa_id},
        headers=auth_headers,
    )
    assert create_response.status_code == 201
    created = create_response.json()
    assert created["status"] == "invited"
    assert created["wa_id"] == wa_id

    listed = client.get("/members", headers=auth_headers)
    assert any(m["id"] == created["id"] for m in listed.json())


def test_create_member_rejects_invalid_role(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    response = client.post(
        "/members",
        json={"role": "not_a_role", "preferred_language": "en", "wa_id": "wa-x"},
        headers=auth_headers,
    )
    assert response.status_code == 422


def test_bind_member_activates_and_writes_audit_log(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    wa_id = f"wa-helper-{uuid.uuid4()}"
    created = client.post(
        "/members",
        json={"role": "helper", "preferred_language": "en", "wa_id": wa_id},
        headers=auth_headers,
    ).json()

    bind_response = client.post(f"/members/{created['id']}/bind", headers=auth_headers)
    assert bind_response.status_code == 200
    assert bind_response.json()["status"] == "active"

    audit_response = client.get("/audit", headers=auth_headers)
    actions = [row["action"] for row in audit_response.json()]
    assert "member_bound_consent_recorded" in actions


def test_bind_unknown_member_is_404(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.post(f"/members/{uuid.uuid4()}/bind", headers=auth_headers)
    assert response.status_code == 404


def test_create_and_archive_episode(client: TestClient, auth_headers: dict[str, str]) -> None:
    wa_id = f"wa-helper-{uuid.uuid4()}"
    helper = client.post(
        "/members",
        json={"role": "helper", "preferred_language": "en", "wa_id": wa_id},
        headers=auth_headers,
    ).json()

    episode_response = client.post(
        "/episodes",
        json={"helper_member_id": helper["id"], "start_date": "2026-01-01"},
        headers=auth_headers,
    )
    assert episode_response.status_code == 201
    episode = episode_response.json()
    assert episode["status"] == "active"

    archive_response = client.post(f"/episodes/{episode['id']}/archive", headers=auth_headers)
    assert archive_response.status_code == 200
    assert archive_response.json()["status"] == "archived"
    assert archive_response.json()["end_date"] is not None


def test_archive_unknown_episode_is_404(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.post(f"/episodes/{uuid.uuid4()}/archive", headers=auth_headers)
    assert response.status_code == 404
