"""Tests for the scheduled recomputation routine (Epic E10).

The routine is exercised through its trigger endpoint (the same entry point a
scheduler calls in deployment) and its audit-trail integration is verified (H3).
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.integration


def test_recompute_requires_authentication(client):
    resp = client.post("/api/v1/jobs/recompute")
    assert resp.status_code == 401


def test_recompute_creates_one_run_per_portfolio(client, auth_headers):
    portfolios = client.get("/api/v1/portfolios", headers=auth_headers).json()
    assert len(portfolios) >= 1

    resp = client.post("/api/v1/jobs/recompute", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["runs_created"] == len(portfolios)
    assert data["portfolios"] == len(portfolios)


def test_recompute_records_scheduled_runs_in_audit_trail(client, auth_headers):
    client.post("/api/v1/jobs/recompute", headers=auth_headers)
    runs = client.get("/api/v1/dashboard/runs", headers=auth_headers).json()
    scheduled = [r for r in runs if r["kind"] == "scheduled_recompute"]
    assert scheduled, "expected at least one scheduled_recompute run"
    assert all(r["assumption_version"] is not None for r in scheduled)
