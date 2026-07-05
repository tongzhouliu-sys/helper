"""FKB entries/translations/consensus-matrix acceptance case
(DEVELOPMENT_PLAN.md E4-T03): full CRUD/publish/revise/retire flow, the
frozen-translation new-version rule, and the consensus matrix carrying
only enums/timestamps — no numeric evaluative field (G1/G3).
"""

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


def _propose_payload(**overrides: object) -> dict[str, object]:
    base = {
        "layer": "l2_standard",
        "level": "hard_standard",
        "canonical_text": "台面清洁标准",
        "reason": "卫生要求",
        "source": "manual_entry",
    }
    base.update(overrides)
    return base


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/fkb/entries"),
        ("post", "/fkb/entries"),
        ("get", "/fkb/translations"),
        ("patch", "/fkb/translations"),
        ("get", "/consensus"),
    ],
)
def test_fkb_routes_reject_missing_authorization(
    client: TestClient, method: str, path: str
) -> None:
    response = client.request(method, path, json={})
    assert response.status_code == 401


def test_propose_then_list_includes_it(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.post("/fkb/entries", json=_propose_payload(), headers=auth_headers)
    assert response.status_code == 201
    created = response.json()
    assert created["status"] == "proposed"
    assert created["version"] == 1

    listed = client.get("/fkb/entries", headers=auth_headers)
    assert any(e["id"] == created["id"] for e in listed.json())


def test_propose_rejects_invalid_level(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.post(
        "/fkb/entries", json=_propose_payload(level="not_a_level"), headers=auth_headers
    )
    assert response.status_code == 422


def test_patch_proposed_entry_updates_fields(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    created = client.post("/fkb/entries", json=_propose_payload(), headers=auth_headers).json()

    response = client.patch(
        f"/fkb/entries/{created['id']}",
        json={"canonical_text": "台面清洁标准（已编辑）"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["canonical_text"] == "台面清洁标准（已编辑）"


def test_publish_flips_status(client: TestClient, auth_headers: dict[str, str]) -> None:
    created = client.post("/fkb/entries", json=_propose_payload(), headers=auth_headers).json()

    response = client.post(f"/fkb/entries/{created['id']}/publish", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["status"] == "published"


def test_patch_published_entry_is_409(client: TestClient, auth_headers: dict[str, str]) -> None:
    created = client.post("/fkb/entries", json=_propose_payload(), headers=auth_headers).json()
    client.post(f"/fkb/entries/{created['id']}/publish", headers=auth_headers)

    response = client.patch(
        f"/fkb/entries/{created['id']}",
        json={"canonical_text": "x"},
        headers=auth_headers,
    )
    assert response.status_code == 409


def test_revise_creates_new_version_and_old_is_superseded_but_listed(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    created = client.post("/fkb/entries", json=_propose_payload(), headers=auth_headers).json()
    client.post(f"/fkb/entries/{created['id']}/publish", headers=auth_headers)

    revised_response = client.post(
        f"/fkb/entries/{created['id']}/revise",
        json={"canonical_text": "台面清洁标准（修订版）", "reason": "补充说明"},
        headers=auth_headers,
    )
    assert revised_response.status_code == 201
    revised = revised_response.json()
    assert revised["version"] == 2
    assert revised["parent_id"] == created["id"]
    assert revised["status"] == "published"

    listed = {e["id"]: e for e in client.get("/fkb/entries", headers=auth_headers).json()}
    assert listed[created["id"]]["status"] == "superseded"
    assert listed[revised["id"]]["status"] == "published"


def test_retire_flips_status(client: TestClient, auth_headers: dict[str, str]) -> None:
    created = client.post("/fkb/entries", json=_propose_payload(), headers=auth_headers).json()

    response = client.post(f"/fkb/entries/{created['id']}/retire", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["status"] == "retired"


@pytest.mark.parametrize("action", ["publish", "revise", "retire"])
def test_lifecycle_action_on_unknown_entry_is_404(
    client: TestClient, auth_headers: dict[str, str], action: str
) -> None:
    body = {"canonical_text": "x", "reason": "y"} if action == "revise" else None
    response = client.post(f"/fkb/entries/{uuid.uuid4()}/{action}", json=body, headers=auth_headers)
    assert response.status_code == 404


# --- translations ------------------------------------------------------


@pytest.fixture
async def seeded_translation(
    migrated_engine: AsyncEngine, seeded_owner: dict[str, object]
) -> dict[str, object]:
    entry_id = uuid.uuid4()
    translation_id = uuid.uuid4()
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO fkb_entry "
                "(id, space_id, layer, level, canonical_text, reason, source, version, status) "
                "VALUES (:id, :space_id, 'l2_standard', 'hard_standard', '台面清洁标准', "
                "'卫生要求', 'manual_entry', 1, 'published')"
            ),
            {"id": entry_id, "space_id": seeded_owner["space_id"]},
        )
        await conn.execute(
            text(
                "INSERT INTO fkb_translation "
                "(id, entry_id, space_id, lang, text, state, version, created_at, updated_at) "
                "VALUES (:id, :entry_id, :space_id, 'en', 'kitchen counter cleaning standard "
                "(draft)', 'machine_draft', 1, :now, :now)"
            ),
            {
                "id": translation_id,
                "entry_id": entry_id,
                "space_id": seeded_owner["space_id"],
                "now": datetime.now(UTC),
            },
        )
    return {"entry_id": entry_id, "translation_id": translation_id}


async def test_list_translations_filters_by_entry(
    client: TestClient, auth_headers: dict[str, str], seeded_translation: dict[str, object]
) -> None:
    response = client.get(
        "/fkb/translations",
        params={"entry_id": str(seeded_translation["entry_id"])},
        headers=auth_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["id"] == str(seeded_translation["translation_id"])


async def test_patch_machine_draft_translation_updates_in_place(
    client: TestClient, auth_headers: dict[str, str], seeded_translation: dict[str, object]
) -> None:
    response = client.patch(
        "/fkb/translations",
        json={
            "entry_id": str(seeded_translation["entry_id"]),
            "lang": "en",
            "text": "kitchen counter cleaning standard",
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(seeded_translation["translation_id"])
    assert body["text"] == "kitchen counter cleaning standard"
    assert body["version"] == 1


async def test_patch_frozen_translation_creates_a_new_version_and_keeps_the_old_one(
    client: TestClient,
    auth_headers: dict[str, str],
    seeded_translation: dict[str, object],
    migrated_engine: AsyncEngine,
) -> None:
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text("UPDATE fkb_translation SET state = 'frozen' WHERE id = :id"),
            {"id": seeded_translation["translation_id"]},
        )

    response = client.patch(
        "/fkb/translations",
        json={
            "entry_id": str(seeded_translation["entry_id"]),
            "lang": "en",
            "text": "kitchen counter cleaning standard (revised)",
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["id"] != str(seeded_translation["translation_id"])
    assert body["version"] == 2
    assert body["state"] == "machine_draft"

    listed = client.get(
        "/fkb/translations",
        params={"entry_id": str(seeded_translation["entry_id"])},
        headers=auth_headers,
    ).json()
    assert len(listed) == 2
    old = next(t for t in listed if t["id"] == str(seeded_translation["translation_id"]))
    assert old["state"] == "frozen"
    assert old["text"] == "kitchen counter cleaning standard (draft)"


# --- consensus matrix -----------------------------------------------------


async def test_consensus_matrix_has_only_enum_and_timestamp_fields(
    client: TestClient,
    auth_headers: dict[str, str],
    seeded_owner: dict[str, object],
    migrated_engine: AsyncEngine,
) -> None:
    entry_id = uuid.uuid4()
    helper_id = uuid.uuid4()
    episode_id = uuid.uuid4()
    consensus_id = uuid.uuid4()

    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO fkb_entry "
                "(id, space_id, layer, level, canonical_text, reason, source, version, status) "
                "VALUES (:id, :space_id, 'l2_standard', 'hard_standard', '台面清洁标准', "
                "'卫生要求', 'manual_entry', 1, 'published')"
            ),
            {"id": entry_id, "space_id": seeded_owner["space_id"]},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'helper', 'en', :wa_id, 'active')"
            ),
            {"id": helper_id, "space_id": seeded_owner["space_id"], "wa_id": f"wa-{helper_id}"},
        )
        await conn.execute(
            text(
                "INSERT INTO employment_episode "
                "(id, space_id, helper_member_id, start_date, status) "
                "VALUES (:id, :space_id, :helper_id, '2026-01-01', 'active')"
            ),
            {"id": episode_id, "space_id": seeded_owner["space_id"], "helper_id": helper_id},
        )
        await conn.execute(
            text(
                "INSERT INTO consensus_state "
                "(id, space_id, entry_id, helper_member_id, episode_id, state) "
                "VALUES (:id, :space_id, :entry_id, :helper_id, :episode_id, 'informed')"
            ),
            {
                "id": consensus_id,
                "space_id": seeded_owner["space_id"],
                "entry_id": entry_id,
                "helper_id": helper_id,
                "episode_id": episode_id,
            },
        )

    response = client.get("/consensus", params={"entry": str(entry_id)}, headers=auth_headers)
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 1
    row = rows[0]
    assert set(row.keys()) == {
        "entry_id",
        "helper_member_id",
        "state",
        "confirmed_at",
        "method",
        "evidence_event_id",
    }
    assert row["state"] == "informed"
    # no numeric evaluative field anywhere in the payload (G1/G3).
    assert not any(isinstance(v, int | float) for v in row.values())
