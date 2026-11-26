import asyncio
import base64
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from starlette.testclient import TestClient

from main import app
from app.core.database import init_db
from app.voice.pipeline import voice_pipeline

async def run_e2e():
    await init_db()
    client = TestClient(app)

    print("--- [E2E-1] Checking Frontend <-> Backend Connectivity ---")
    health_resp = client.get("/api/health")
    assert health_resp.status_code == 200, f"Health check failed: {health_resp.text}"
    health_data = health_resp.json()
    assert health_data["status"] in ("healthy", "ok")
    assert health_data["database"]["status"] == "connected"
    print(f"✓ Health: {health_data['service']} {health_data['version']} connected to {health_data['database']['type']}")

    print("\n--- [E2E-2] Checking Doctors & Availability Endpoints ---")
    docs_resp = client.get("/api/doctors")
    assert docs_resp.status_code == 200
    doctors = docs_resp.json()
    assert len(doctors) == 5, f"Expected 5 doctors, found {len(doctors)}"
    print(f"✓ Loaded {len(doctors)} seeded doctors from SQLite")

    avail_resp = client.get(f"/api/doctors/{doctors[0]['id']}/availability?date=Tomorrow")
    assert avail_resp.status_code == 200
    avail_data = avail_resp.json()
    print(f"✓ Doctor {doctors[0]['name']} has {len(avail_data['available_slots'])} open slots")

    print("\n--- [E2E-3] Testing Double Booking Collision Prevention ---")
    test_slot = avail_data["available_slots"][0]
    book_payload = {
        "patient_name": "E2E Test Patient",
        "patient_phone": "+1 (555) 019-2834",
        "doctor_id": doctors[0]["id"],
        "doctor_name": doctors[0]["name"],
        "department": doctors[0]["department"],
        "appointment_date": "Tomorrow",
        "appointment_time": test_slot,
        "symptoms": "Integration test check"
    }
    b1_resp = client.post("/api/appointments", json=book_payload)
    assert b1_resp.status_code == 201, f"Booking failed: {b1_resp.text}"
    b1_data = b1_resp.json()
    appt_id = b1_data["id"]
    print(f"✓ Appointment #{appt_id} successfully booked for {test_slot}")

    # Attempt collision
    collision_resp = client.post("/api/appointments", json=book_payload)
    assert collision_resp.status_code == 409, f"Expected 409 Conflict, got {collision_resp.status_code}"
    print(f"✓ Collision prevented (HTTP 409): {collision_resp.json()['detail']}")

    print("\n--- [E2E-4] Testing Unauthorized Cancellation Prevention ---")
    unauth_resp = client.post(f"/api/appointments/{appt_id}/cancel", json={
        "caller_phone": "+1 (555) 999-9999",
        "reason": "Unauthorized attempt"
    })
    assert unauth_resp.status_code == 403, f"Expected 403 Forbidden, got {unauth_resp.status_code}"
    print(f"✓ Unauthorized cancellation prevented (HTTP 403): {unauth_resp.json()['detail']}")

    print("\n--- [E2E-5] Testing Authorized Cancellation & Slot Recovery ---")
    auth_resp = client.post(f"/api/appointments/{appt_id}/cancel", json={
        "caller_phone": "+1 (555) 019-2834",
        "reason": "Authorized patient request"
    })
    assert auth_resp.status_code == 200, f"Expected 200 OK, got {auth_resp.text}"
    print(f"✓ Authorized cancellation succeeded: {auth_resp.json()['message']}")

    # Verify slot is freed in SQLite
    recheck_avail = client.get(f"/api/doctors/{doctors[0]['id']}/availability?date=Tomorrow").json()
    assert test_slot in recheck_avail["available_slots"], "Cancelled slot was not returned to available slots"
    print(f"✓ Slot '{test_slot}' successfully freed and restored to availability")

    print("\n--- [E2E-6] Testing WebSocket Voice Connection & Tool Flow ---")
    with client.websocket_connect("/api/voice/ws") as ws:
        connected_evt = ws.receive_json()
        assert connected_evt["type"] == "connected"
        print(f"✓ WS Handshake: {connected_evt['message']}")

        # Send inquiry for Dr. Marcus Chen availability
        ws.send_json({
            "type": "text",
            "text": "What are the available slots for Dr. Marcus Chen Tomorrow?"
        })

        events_received = []
        for _ in range(4):
            try:
                evt = ws.receive_json()
                events_received.append(evt["type"])
                if evt["type"] == "tool_executed":
                    print(f"✓ Tool executed over WS: {evt['tool']} -> {evt['result'].get('doctor_name')}")
                elif evt["type"] == "transcript" and evt.get("role") == "assistant":
                    print(f"✓ Assistant transcript: {evt['text']}")
                    break
            except Exception:
                break
        
        assert "transcript" in events_received, "Assistant transcript not received"

    print("\n============================================================")
    print("ALL END-TO-END INTEGRATION CHECKS PASSED WITH 100% SUCCESS!")
    print("============================================================")

if __name__ == "__main__":
    asyncio.run(run_e2e())
