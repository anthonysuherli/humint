"""Test API endpoints."""
import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.mark.asyncio
async def test_post_investigate():
    with patch("app.routers.investigate.run_investigation", new_callable=AsyncMock):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/investigate", json={
                "company": "Acme Corp",
                "persons": ["John Doe"],
            })
            assert resp.status_code == 200
            data = resp.json()
            assert "investigation_id" in data
            assert data["status"] == "pending"


@pytest.mark.asyncio
async def test_post_investigate_missing_company():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/investigate", json={"persons": ["John Doe"]})
        assert resp.status_code == 422


@pytest.mark.asyncio
async def test_get_investigate_not_found():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/investigate/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_create_company_investigation_returns_id():
    with patch("app.routers.investigate.run_company_investigation", new_callable=AsyncMock):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post("/investigate/company", json={"company": "Anduril Industries"})
            assert response.status_code == 200
            data = response.json()
            assert "investigation_id" in data
            assert data["status"] == "pending"
