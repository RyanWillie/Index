from fastapi.testclient import TestClient

from database.connection import db
from main import app


client = TestClient(app)


def test_mcp_status_route_returns_expected_shape():
    db.initialize_schema()

    response = client.get('/api/mcp/status')
    assert response.status_code == 200

    payload = response.json()
    assert 'fastmcp_available' in payload
    assert 'server_initialized' in payload
    assert 'asgi_app_ready' in payload
    assert 'mcp_endpoint' in payload
    assert payload['mcp_endpoint'].endswith('/mcp')
