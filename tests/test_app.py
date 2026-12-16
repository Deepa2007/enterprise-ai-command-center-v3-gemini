from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)

def token():
    r = client.post("/api/auth/login", data={"username": "admin", "password": "Test-Password-123!"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]

def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["version"] == "3.0.0"

def test_login_and_me():
    t = token()
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {t}"})
    assert r.status_code == 200
    assert r.json()["role"] == "admin"

def test_chat_creates_conversation():
    t = token()
    r = client.post("/api/chat", headers={"Authorization": f"Bearer {t}"}, json={"message": "Explain our business policy"})
    assert r.status_code == 200, r.text
    assert r.json()["conversation_id"]
    assert r.json()["agent"] in {"business", "engineering"}

def test_approval_gate_records_without_execution():
    t = token()
    r = client.post("/api/chat", headers={"Authorization": f"Bearer {t}"}, json={"message": "Please send an email to all staff"})
    assert r.status_code == 200, r.text
    assert r.json()["approval_required"] is True
    aid = r.json()["approval_id"]
    d = client.post(f"/api/approvals/{aid}/decision", headers={"Authorization": f"Bearer {t}"}, json={"decision":"approved","comment":"Reviewed"})
    assert d.status_code == 200
    assert d.json()["execution"] == "not_performed"

def test_action_request_requires_admin_approval_and_rejection_does_not_execute():
    t = token()
    r = client.post("/api/actions/request", headers={"Authorization": f"Bearer {t}"}, json={
        "action_type": "email.send",
        "payload": {"to": "team@example.com", "subject": "Hello", "body": "Test message"}
    })
    assert r.status_code == 200, r.text
    aid = r.json()["approval_id"]
    d = client.post(f"/api/approvals/{aid}/decision", headers={"Authorization": f"Bearer {t}"},
                    json={"decision": "rejected", "comment": "Do not send"})
    assert d.status_code == 200
    assert d.json()["execution"] == "not_performed"


def test_integrations_status():
    t = token()
    r = client.get("/api/integrations/status", headers={"Authorization": f"Bearer {t}"})
    assert r.status_code == 200
    assert "github" in r.json()
