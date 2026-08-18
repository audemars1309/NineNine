"""Integration tests for knowledge base endpoints and ownership authorization."""

from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient

Headers = dict[str, str]
MakeAuth = Callable[..., Headers]


def _create_kb(client: TestClient, headers: Headers, name: str = "Support KB") -> str:
    resp = client.post(
        "/api/v1/knowledge-bases", json={"name": name}, headers=headers
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def test_create_and_list(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _create_kb(client, headers, "Refund Policies")

    resp = client.get("/api/v1/knowledge-bases", headers=headers)
    assert resp.status_code == 200
    items = resp.json()["data"]
    assert len(items) == 1
    assert items[0]["id"] == kb_id
    assert items[0]["document_count"] == 0


def test_get_update_delete(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _create_kb(client, headers)

    # Rename
    resp = client.patch(
        f"/api/v1/knowledge-bases/{kb_id}",
        json={"name": "Renamed"},
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["name"] == "Renamed"

    # Delete
    assert client.delete(f"/api/v1/knowledge-bases/{kb_id}", headers=headers).status_code == 200
    # Gone
    assert client.get(f"/api/v1/knowledge-bases/{kb_id}", headers=headers).status_code == 404


def test_requires_authentication(client: TestClient) -> None:
    assert client.get("/api/v1/knowledge-bases").status_code == 401
    assert client.post("/api/v1/knowledge-bases", json={"name": "x"}).status_code == 401


def test_user_cannot_access_others_knowledge_base(
    client: TestClient, make_auth: MakeAuth
) -> None:
    owner = make_auth("owner@ninenine.dev")
    intruder = make_auth("intruder@ninenine.dev")
    kb_id = _create_kb(client, owner)

    # Intruder cannot read, update, or delete the owner's KB — all 404.
    assert client.get(f"/api/v1/knowledge-bases/{kb_id}", headers=intruder).status_code == 404
    assert (
        client.patch(
            f"/api/v1/knowledge-bases/{kb_id}", json={"name": "hax"}, headers=intruder
        ).status_code
        == 404
    )
    assert (
        client.delete(f"/api/v1/knowledge-bases/{kb_id}", headers=intruder).status_code == 404
    )
    # And the KB still belongs to the owner, untouched.
    assert client.get(f"/api/v1/knowledge-bases/{kb_id}", headers=owner).status_code == 200
