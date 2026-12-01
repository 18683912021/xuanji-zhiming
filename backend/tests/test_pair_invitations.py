from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import update
from test_api import API, BIRTH, execute_in_test_db, register_user, session_headers

from app.core.db import utc_now
from app.social import pairing
from app.social.pairing_models import PairAcceptance, PairInvitation, PairSnapshot, PairSummary

pytest_plugins = ("test_api",)

ROUTE = API + "/pair-invitations"


def profile(client, headers, date=BIRTH):
    response = client.post(
        API + "/me/profiles", headers=headers, json={"name": "私人出生档案", "birth": date}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def parties(client):
    sender = register_user(client)
    receiver = register_user(client)
    sender_auth = session_headers(sender)
    receiver_auth = session_headers(receiver)
    payload = {
        "username": receiver.json()["account"]["username"].upper(),
        "profile_id": profile(client, sender_auth),
        "purpose": "共同查看八字关系",
        "scope": "details",
        "public_link": True,
    }
    choice = {
        "profile_id": profile(client, receiver_auth, {**BIRTH, "day": 29, "birth_time": None}),
        "revision": 1,
        "scope": "details",
        "public_link": True,
    }
    return sender_auth, receiver_auth, payload, choice


def invite(client, sender, payload, key=None):
    headers = {**sender, "Idempotency-Key": key or str(uuid4())}
    response = client.post(ROUTE, headers=headers, json=payload)
    assert response.status_code == 200, response.text
    invitation = response.json()
    return ROUTE + "/" + invitation["id"], invitation


def test_pair_concurrent_acceptance_access_and_revocation(client, monkeypatch):
    sender, receiver, payload, choice = parties(client)
    outsider = session_headers(register_user(client))
    key = str(uuid4())
    url, invitation = invite(client, sender, payload, key)
    assert (
        invitation["status"] == "pending"
        and invitation["sender_profile_id"] == payload["profile_id"]
    )
    assert invite(client, sender, payload, key)[1] == invitation
    stats = client.get(API + "/social/inbox", headers=receiver)
    assert stats.status_code == 200 and stats.json()["unread"]["invitation"] == 1
    assert (
        client.post(
            ROUTE,
            headers={**sender, "Idempotency-Key": key},
            json={**payload, "purpose": "变更目的"},
        ).status_code
        == 409
    )
    assert client.get(ROUTE, headers=outsider).json() == []
    for endpoint in (url, url + "/result"):
        assert client.get(endpoint, headers=outsider).status_code == 404
    assert client.post(url + "/accept", headers=outsider, json=choice).status_code == 404
    assert client.post(url + "/accept", headers=sender, json=choice).status_code == 403
    assert (
        client.post(
            url + "/accept", headers=receiver, json={**choice, "profile_id": payload["profile_id"]}
        ).status_code
        == 404
    )
    assert client.get(url, headers=receiver).json()["sender_profile_id"] is None

    runs = 0
    original = pairing.calculate

    def count_calculation(*args):
        nonlocal runs
        runs += 1
        return original(*args)

    monkeypatch.setattr(pairing, "calculate", count_calculation)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(
            pool.map(
                lambda _: client.post(url + "/accept", headers=receiver, json=choice), range(2)
            )
        )
    assert [item.status_code for item in responses] == [200, 200], [item.text for item in responses]
    assert [item.json()["status"] for item in responses] == ["accepted", "accepted"]
    assert runs == 1
    assert (
        client.post(
            url + "/accept", headers=receiver, json={**choice, "scope": "summary"}
        ).status_code
        == 409
    )

    view = client.get(url + "/result", headers=sender)
    assert view.status_code == 200, view.text
    result = view.json()
    assert result["details"]
    assert result["coverage"]["recipient"] == ["年柱", "月柱", "日柱"]
    assert result["observation"]["rule"] in {item["type"] for item in result["details"]}
    assert result["observation"]["question"].endswith("？")
    assert all(item["right"] != "时柱" for item in result["details"])
    assert "私人出生档案" not in view.text and choice["profile_id"] not in view.text
    assert result["share_token"]
    share = ROUTE + "/shared/" + result["share_token"]
    public = client.get(share)
    assert public.status_code == 200 and public.headers["Cache-Control"] == "no-store"
    assert public.json() == {"version": result["version"], "counts": result["counts"]}
    assert client.get(url + "/result", headers=receiver).status_code == 200
    assert (
        client.delete(API + "/me/profiles/" + choice["profile_id"], headers=receiver).status_code
        == 204
    )
    assert client.get(url + "/result", headers=sender).json() == result

    inbox = API + "/social/notices?category=invitation"
    card = client.get(inbox, headers=receiver).json()["items"][0]
    assert card["target_kind"] == "pair-invitation" and card["target_id"] == invitation["id"]
    assert client.post(url + "/revoke", headers=outsider).status_code == 404
    assert client.post(url + "/revoke", headers=receiver).json()["status"] == "revoked"
    assert client.post(url + "/revoke", headers=sender).json()["status"] == "revoked"
    for actor in (sender, receiver):
        assert client.get(url + "/result", headers=actor).status_code == 410
        assert client.get(ROUTE, headers=actor).json()[0]["status"] == "revoked"
        assert (
            client.get(inbox, headers=actor).json()["items"][0]["summary"]
            == "共享已撤销，合盘结果已关闭。"
        )
    assert client.get(share).status_code == 404

    async def records():
        key = UUID(invitation["id"])
        async with client.app.state.sessions() as db:
            event = await db.get(PairAcceptance, key)
            assert event.revoked_at is not None
            return await db.get(PairSnapshot, key), await db.get(PairSummary, key)

    assert client.portal.call(records) == (None, None)


def test_pair_change_profile_decline_expire_and_restrict_scope(client):
    sender, receiver, payload, choice = parties(client)
    url, _ = invite(client, sender, {**payload, "public_link": False, "scope": "summary"})
    assert client.post(url + "/accept", headers=receiver, json=choice).status_code == 422
    edited = client.put(
        API + "/me/profiles/" + payload["profile_id"],
        headers=sender,
        json={
            "name": "调整出生时间",
            "birth": {**BIRTH, "birth_time": "08:30"},
        },
    )
    assert edited.status_code == 200, edited.text
    summary = {**choice, "scope": "summary", "public_link": False}
    stale = client.post(url + "/accept", headers=receiver, json=summary)
    assert stale.json()["error"]["code"] == "pair_sender_profile_changed"
    replacement = profile(client, sender, {**BIRTH, "day": 30})
    assert (
        client.put(
            url + "/profile",
            headers=receiver,
            json={"profile_id": choice["profile_id"], "revision": 1},
        ).status_code
        == 403
    )
    updated = client.put(
        url + "/profile", headers=sender, json={"profile_id": replacement, "revision": 1}
    )
    assert updated.status_code == 200 and updated.json()["revision"] == 2
    assert (
        client.post(url + "/accept", headers=receiver, json=summary).json()["error"]["code"]
        == "pair_invitation_changed"
    )
    assert (
        client.post(url + "/accept", headers=receiver, json={**summary, "revision": 2}).status_code
        == 200
    )
    result = client.get(url + "/result", headers=receiver).json()
    assert (
        result["scope"] == "summary" and result["details"] is None and result["share_token"] is None
    )

    declined, _ = invite(client, sender, payload)
    assert client.post(declined + "/decline", headers=sender).status_code == 403
    assert client.post(declined + "/decline", headers=receiver).json()["status"] == "declined"
    assert client.post(declined + "/accept", headers=receiver, json=choice).status_code == 409
    assert client.get(declined + "/result", headers=sender).status_code == 409

    expired, expired_item = invite(client, sender, payload)
    execute_in_test_db(
        client,
        update(PairInvitation)
        .where(
            PairInvitation.id == UUID(expired_item["id"]),
        )
        .values(expires_at=utc_now() - timedelta(seconds=1)),
    )
    assert client.get(expired, headers=receiver).json()["status"] == "expired"
    assert client.get(ROUTE + "?direction=received&status=expired", headers=receiver).json()[0]["id"] == expired_item["id"]
    assert all(row["status"] == "pending" for row in client.get(ROUTE + "?status=pending", headers=receiver).json())
    for path, body in (("/accept", choice), ("/decline", None)):
        response = client.post(expired + path, headers=receiver, json=body)
        assert response.json()["error"]["code"] == "pair_invitation_expired"


def test_pair_block_hides_pending_and_accepted_invitations(client):
    sender, receiver, payload, choice = parties(client)
    account = client.get(API + "/auth/session", headers=sender).json()
    pending, _ = invite(client, sender, payload)
    accepted, _ = invite(client, sender, payload)
    assert client.post(accepted + "/accept", headers=receiver, json=choice).status_code == 200
    token = client.get(accepted + "/result", headers=receiver).json()["share_token"]

    block = API + "/social/blocks/" + account["id"]
    assert client.put(block, headers=receiver).status_code == 200
    assert client.get(ROUTE, headers=receiver).json() == []
    assert client.get(accepted + "/result", headers=sender).status_code == 404
    assert client.get(ROUTE + "/shared/" + token).status_code == 404
    blocked = client.post(pending + "/accept", headers=receiver, json=choice)
    assert blocked.status_code in (403, 404)
    assert client.post(accepted + "/revoke", headers=receiver).json()["status"] == "revoked"
    assert client.delete(block, headers=receiver).status_code == 204
    assert client.get(accepted + "/result", headers=sender).status_code == 410
    assert client.get(ROUTE + "/shared/" + token).status_code == 404
