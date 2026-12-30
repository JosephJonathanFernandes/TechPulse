"""Tests for TechPulse V7: OPML 2.0 export/import and notification delivery logs API."""

from __future__ import annotations

from app.models import Source
from app.services.opml_service import export_sources_opml, import_sources_opml


def test_opml_export_and_import_roundtrip(client):
    r_exp = client.get("/api/sources/export.opml")
    assert r_exp.status_code == 200
    assert "techpulse_sources.opml" in r_exp.headers.get("Content-Disposition", "")
    xml_text = r_exp.data.decode("utf-8")
    assert "<opml version=\"2.0\">" in xml_text
    assert "OpenAI News" in xml_text

    # Importing existing OPML skips all duplicates idempotently
    r_dup = client.post("/api/sources/import.opml", json={"opml": xml_text})
    assert r_dup.status_code == 200
    assert r_dup.get_json()["created"] == 0
    assert r_dup.get_json()["skipped"] >= 20

    # Importing a new OPML feed creates it cleanly under its category
    new_opml = """<?xml version="1.0" encoding="UTF-8"?>
    <opml version="2.0">
      <body>
        <outline text="QUANTUM" title="QUANTUM">
          <outline type="rss" text="QuEra Quantum Blog" xmlUrl="https://www.quera.com/blog/rss.xml" htmlUrl="https://www.quera.com/blog"/>
        </outline>
      </body>
    </opml>"""
    r_new = client.post("/api/sources/import.opml", json={"opml": new_opml})
    assert r_new.status_code == 200
    assert r_new.get_json()["created"] == 1
    src = Source.query.filter_by(name="QuEra Quantum Blog").first()
    assert src is not None
    assert src.category == "QUANTUM"


def test_notification_logs_api(client):
    client.post("/api/notifications/test", json={"kind": "digest"})
    resp = client.get("/api/notifications/logs")
    assert resp.status_code == 200
    data = resp.get_json()
    assert len(data["notifications"]) >= 1
    assert len(data["delivery_logs"]) >= 1
