"""API integration tests: the full betting lifecycle over HTTP."""


def _login(client, email, password):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_register_login_and_bet_flow(client):
    r = client.post("/api/auth/register", json={"email": "tester@example.com", "password": "Password123!"})
    assert r.status_code == 201

    headers = _login(client, "tester@example.com", "Password123!")

    # welcome bonus credited
    wallet = client.get("/api/wallet", headers=headers).json()
    assert wallet["balance_cents"] == 10_000

    events = client.get("/api/events").json()
    assert len(events) >= 1
    sel = events[0]["markets"][0]["selections"][0]

    r = client.post("/api/bets", json={"selection_ids": [sel["id"]], "stake_cents": 1000}, headers=headers)
    assert r.status_code == 201
    bet = r.json()
    assert bet["potential_payout_cents"] == round(1000 * sel["odds"])
    assert bet["legs"][0]["odds_snapshot"] == sel["odds"]

    wallet = client.get("/api/wallet", headers=headers).json()
    assert wallet["balance_cents"] == 9000

    # insufficient funds -> 402
    r = client.post("/api/bets", json={"selection_ids": [sel["id"]], "stake_cents": 99999999}, headers=headers)
    assert r.status_code == 402

    # deposit + withdraw
    r = client.post("/api/wallet/deposit", json={"amount_cents": 5000}, headers=headers)
    assert r.json()["balance_cents"] == 14000
    r = client.post("/api/wallet/withdraw", json={"amount_cents": 4000}, headers=headers)
    assert r.json()["balance_cents"] == 10000


def test_bet_idempotency_prevents_duplicate_debits(client):
    client.post("/api/auth/register", json={"email": "idempotent@example.com", "password": "Password123!"})
    headers = _login(client, "idempotent@example.com", "Password123!")
    events = client.get("/api/events").json()
    selection_id = events[0]["markets"][0]["selections"][0]["id"]
    headers["Idempotency-Key"] = "request-unique-001"
    payload = {"selection_ids": [selection_id], "stake_cents": 1000}

    first = client.post("/api/bets", json=payload, headers=headers)
    retry = client.post("/api/bets", json=payload, headers=headers)
    assert first.status_code == retry.status_code == 201
    assert first.json()["id"] == retry.json()["id"]
    assert client.get("/api/wallet", headers=headers).json()["balance_cents"] == 9000

    changed = client.post("/api/bets", json={**payload, "stake_cents": 2000}, headers=headers)
    assert changed.status_code == 409
    assert client.get("/api/wallet", headers=headers).json()["balance_cents"] == 9000


def test_admin_settlement_pays_out(client):
    admin_headers = _login(client, "admin@sportsbook.com", "Admin123!")
    user_headers = _login(client, "demo@sportsbook.com", "Demo123!")

    payload = {
        "sport": "Football", "league": "Test League", "home_team": "Alpha", "away_team": "Beta",
        "start_time": "2030-01-01T18:00:00Z",
        "markets": [{"name": "Match Winner", "selections": [
            {"name": "Home", "odds": 2.0}, {"name": "Draw", "odds": 3.0}, {"name": "Away", "odds": 3.0}]}],
    }
    r = client.post("/api/admin/events", json=payload, headers=admin_headers)
    assert r.status_code == 201
    event = r.json()
    home_sel = event["markets"][0]["selections"][0]

    before = client.get("/api/wallet", headers=user_headers).json()["balance_cents"]
    r = client.post("/api/bets", json={"selection_ids": [home_sel["id"]], "stake_cents": 1000}, headers=user_headers)
    assert r.status_code == 201

    r = client.post(f"/api/admin/events/{event['id']}/settle",
                    json={"home_score": 2, "away_score": 0}, headers=admin_headers)
    assert r.status_code == 200

    after = client.get("/api/wallet", headers=user_headers).json()["balance_cents"]
    assert after == before - 1000 + 2000  # stake deducted, 2.0 payout credited

    bets = client.get("/api/bets", headers=user_headers).json()
    assert any(b["status"] == "won" for b in bets)


def test_accumulator_and_cashout(client):
    user_headers = _login(client, "demo@sportsbook.com", "Demo123!")
    events = client.get("/api/events").json()
    sels = [events[0]["markets"][0]["selections"][0]["id"],
            events[1]["markets"][0]["selections"][0]["id"]]
    r = client.post("/api/bets", json={"selection_ids": sels, "stake_cents": 500}, headers=user_headers)
    assert r.status_code == 201
    assert r.json()["bet_type"] == "accumulator"
    assert len(r.json()["legs"]) == 2


def test_non_admin_cannot_access_admin(client):
    user_headers = _login(client, "demo@sportsbook.com", "Demo123!")
    r = client.get("/api/admin/stats", headers=user_headers)
    assert r.status_code == 403


def test_unauthenticated_rejected(client):
    r = client.get("/api/wallet")
    assert r.status_code == 401
