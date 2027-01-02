"""V10 tests for trends velocity UI, saved export buttons, and manual article ingest API."""

from __future__ import annotations


def test_v10_trends_velocity_ui_saved_export_and_manual_ingest(client):
    # 1. Manual article ingest (missing fields -> 400)
    bad = client.post("/api/articles/ingest", json={"title": "Only title"})
    assert bad.status_code == 400

    # 2. Valid manual ingest -> 201
    payload = {
        "title": "New post-quantum lattice signature standard",
        "url": "https://example.org/pqc-lattice?utm_source=test",
        "description": "NIST announces post-quantum cryptography lattice signature update.",
        "source_name": "Manual Research",
    }
    ok = client.post("/api/articles/ingest", json=payload)
    assert ok.status_code == 201
    data = ok.get_json()
    assert data["status"] == "ingested"
    assert data["event_id"] >= 1

    # 3. Duplicate URL -> 200 duplicate
    dup = client.post("/api/articles/ingest", json=payload)
    assert dup.status_code == 200
    assert dup.get_json()["status"] == "duplicate"

    # 4. Trends page renders velocity cards
    trends_resp = client.get("/trends")
    assert trends_resp.status_code == 200
    assert b"CYBERSECURITY" in trends_resp.data

    # 5. Saved page renders Export JSON / Export CSV buttons
    saved_resp = client.get("/saved")
    assert saved_resp.status_code == 200
    assert b"/api/saved/export?format=csv" in saved_resp.data
