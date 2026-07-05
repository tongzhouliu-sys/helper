"""Console OTP login acceptance case (DEVELOPMENT_PLAN.md E4-T01): the
full request-otp -> verify -> use-the-token flow, and the failure modes
around it.
"""

from fastapi.testclient import TestClient


def test_full_otp_login_flow_issues_a_usable_session_token(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    otp_response = client.post("/auth/otp", json={"wa_id": seeded_owner["owner_wa_id"]})
    assert otp_response.status_code == 200

    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    stored_code = client.portal.call(redis.get, f"console_otp:{seeded_owner['owner_wa_id']}")
    assert stored_code is not None
    code = stored_code.decode()

    verify_response = client.post(
        "/auth/verify", json={"wa_id": seeded_owner["owner_wa_id"], "code": code}
    )
    assert verify_response.status_code == 200
    token = verify_response.json()["access_token"]

    space_response = client.get("/space", headers={"Authorization": f"Bearer {token}"})
    assert space_response.status_code == 200
    assert space_response.json()["canonical_language"] == "zh"

    # the code was consumed: a replay with the same code fails.
    replay = client.post("/auth/verify", json={"wa_id": seeded_owner["owner_wa_id"], "code": code})
    assert replay.status_code == 401


def test_otp_request_for_unknown_wa_id_gives_a_generic_ack(client: TestClient) -> None:
    response = client.post("/auth/otp", json={"wa_id": "unknown-wa-id"})
    assert response.status_code == 200


def test_verify_with_wrong_code_is_401(client: TestClient, seeded_owner: dict[str, object]) -> None:
    client.post("/auth/otp", json={"wa_id": seeded_owner["owner_wa_id"]})
    response = client.post(
        "/auth/verify", json={"wa_id": seeded_owner["owner_wa_id"], "code": "000000"}
    )
    assert response.status_code == 401


def test_verify_for_unknown_wa_id_is_401(client: TestClient) -> None:
    response = client.post("/auth/verify", json={"wa_id": "unknown-wa-id", "code": "123456"})
    assert response.status_code == 401
