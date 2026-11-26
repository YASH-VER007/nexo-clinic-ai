"""
Comprehensive Real User Flow Test for Nexo Clinic AI
Tests:
1. System Connectivity & Health
2. Real Doctor Availability (check_doctor_availability)
3. Appointment Booking with Confirmed Phone (book_appointment)
4. Verification in SQLite Database
5. Cancellation with Confirmed Phone and Slot Recovery (cancel_appointment)
6. Negative Cases:
   - Unauthorized cancellation with wrong phone (HTTP 403)
   - Double booking collision on same slot (HTTP 409)
   - Re-cancelling already cancelled appointment (HTTP 400)
7. Voice WebSocket Handshake & Pipeline Status
8. Check Genuine Gemini & ElevenLabs API Key Status
"""
import asyncio
import os
import sys

# Ensure backend root is on path
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from fastapi.testclient import TestClient
from main import app
from app.core.database import init_db, AsyncSessionLocal
from app.models.appointment import Appointment
from app.models.doctor import Doctor
from sqlalchemy.future import select

async def run_flow():
    await init_db()
    client = TestClient(app)

    results = {}

    print("======================================================================")
    print("NEXO CLINIC AI - REAL USER FLOW VERIFICATION")
    print("======================================================================")

    # ------------------------------------------------------------------
    # Step 1: Health & Connectivity
    # ------------------------------------------------------------------
    print("\n[STEP 1] Testing App Startup & Health Endpoint...")
    h_resp = client.get("/api/health")
    assert h_resp.status_code == 200, f"Health check failed: {h_resp.text}"
    h_data = h_resp.json()
    print(f"  ✓ Service: {h_data['service']} v{h_data['version']}")
    print(f"  ✓ Database: {h_data['database']['type']} ({h_data['database']['status']})")
    print(f"  ✓ Doctors in DB: {h_data['database']['doctors_count']}")
    results["step1_health"] = "PASSED"

    # ------------------------------------------------------------------
    # Step 2: Check Genuine Gemini & ElevenLabs Key Status
    # ------------------------------------------------------------------
    print("\n[STEP 2] Verifying Genuine AI Credentials Status...")
    v_resp = client.get("/api/voice/status")
    v_data = v_resp.json()
    has_gemini = v_data.get("has_gemini_key", False)
    has_elevenlabs = v_data.get("has_elevenlabs_key", False)
    print(f"  • Gemini Key Configured: {has_gemini}")
    print(f"  • ElevenLabs Key Configured: {has_elevenlabs}")
    print(f"  • Voice Provider: {v_data.get('stt_tts_provider')} (Voice ID: {v_data.get('configured_voice')})")
    print(f"  • LLM Provider: {v_data.get('llm_provider')}")
    
    # Test POST /api/voice/chat
    chat_resp = client.post("/api/voice/chat", json={"message": "Hello Nexo Clinic"})
    chat_data = chat_resp.json()
    print(f"  • Agent Response: \"{chat_data['response'][:100]}...\"")
    print(f"  • Audio Synthesized: {chat_data['has_audio']}")
    results["step2_voice_keys"] = {
        "has_gemini": has_gemini,
        "has_elevenlabs": has_elevenlabs,
        "note": "Genuine keys required in backend/.env for live external cloud API calls" if not (has_gemini and has_elevenlabs) else "Active"
    }

    # ------------------------------------------------------------------
    # Step 3: Check Doctor Availability (Real unbooked slots)
    # ------------------------------------------------------------------
    print("\n[STEP 3] Checking Doctor Availability...")
    docs = client.get("/api/doctors").json()
    assert len(docs) >= 5, "Expected at least 5 seeded doctors"
    
    # Pick a doctor with open slots
    target_doc = None
    avail_data = None
    for d in docs:
        av = client.get(f"/api/doctors/{d['id']}/availability?date=Tomorrow").json()
        if av.get("available_slots"):
            target_doc = d
            avail_data = av
            break
    
    if not target_doc:
        target_doc = docs[0]
        avail_data = client.get(f"/api/doctors/{target_doc['id']}/availability?date=Tomorrow").json()

    doc_id = target_doc["id"]
    doc_name = target_doc["name"]
    available_slots = avail_data["available_slots"]
    print(f"  ✓ Doctor: {doc_name} ({target_doc['specialty']})")
    print(f"  ✓ Total Slots: {avail_data['total_slots']}")
    print(f"  ✓ Currently Available Slots: {available_slots}")
    assert len(available_slots) > 0, "No available slots found for target doctor"
    target_slot = available_slots[0]
    results["step3_availability"] = "PASSED"

    # ------------------------------------------------------------------
    # Step 4: Book an Appointment using Confirmed Phone Number
    # ------------------------------------------------------------------
    print("\n[STEP 4] Booking Appointment with Confirmed Phone Number...")
    patient_name = "Claire Bennett"
    patient_phone = "+1 (555) 345-6789"
    booking_payload = {
        "patient_name": patient_name,
        "patient_phone": patient_phone,
        "doctor_id": doc_id,
        "doctor_name": doc_name,
        "department": target_doc["department"],
        "appointment_date": "Tomorrow",
        "appointment_time": target_slot,
        "symptoms": "Follow-up consultation",
        "notes": "Booked via real user flow test"
    }
    b_resp = client.post("/api/appointments", json=booking_payload)
    assert b_resp.status_code == 201, f"Booking failed ({b_resp.status_code}): {b_resp.text}"
    b_data = b_resp.json()
    appt_id = b_data["id"]
    assert b_data["status"] == "confirmed"
    assert b_data["appointment_time"] == target_slot
    print(f"  ✓ Appointment #{appt_id} confirmed for {patient_name} at {target_slot}")
    results["step4_booking"] = "PASSED"

    # ------------------------------------------------------------------
    # Step 5: Verify Booking Appears in Dashboard & SQLite
    # ------------------------------------------------------------------
    print("\n[STEP 5] Verifying Booking in Dashboard REST & Direct SQLite...")
    # Via REST (Dashboard API)
    appts_resp = client.get("/api/appointments")
    all_appts = appts_resp.json()
    matching_rest = [a for a in all_appts if a["id"] == appt_id]
    assert len(matching_rest) == 1, "Appointment not found in REST appointments list"
    assert matching_rest[0]["status"] == "confirmed"
    print(f"  ✓ Verified via REST Dashboard API: Appointment #{appt_id} status is confirmed")

    # Via Direct SQLite Query
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(Appointment).where(Appointment.id == appt_id))
        sqlite_appt = res.scalars().first()
        assert sqlite_appt is not None, "Appointment not found directly in SQLite"
        assert sqlite_appt.patient_phone == patient_phone
        assert sqlite_appt.appointment_time == target_slot
        assert sqlite_appt.status == "confirmed"
        print(f"  ✓ Verified in SQLite nexo_clinic.db: row {sqlite_appt.id} confirmed for {sqlite_appt.patient_name}")
    results["step5_sqlite_verification"] = "PASSED"

    # Verify slot is no longer in available_slots
    avail_after = client.get(f"/api/doctors/{doc_id}/availability?date=Tomorrow").json()
    assert target_slot not in avail_after["available_slots"], f"Slot {target_slot} should be marked booked"
    print(f"  ✓ Verified slot '{target_slot}' is now marked booked in doctor schedule")

    # ------------------------------------------------------------------
    # Step 6: Negative Cases: Duplicate Booking & Invalid Phone
    # ------------------------------------------------------------------
    print("\n[STEP 6] Testing Negative Scenarios...")

    # 6a. Duplicate booking collision (HTTP 409)
    print("  [6a] Testing Double Booking Collision on reserved slot...")
    dup_resp = client.post("/api/appointments", json=booking_payload)
    assert dup_resp.status_code == 409, f"Expected 409 Conflict, got {dup_resp.status_code}"
    print(f"    ✓ 409 Conflict correctly returned: {dup_resp.json()['detail']}")

    # 6b. Unauthorized cancellation with mismatched phone (HTTP 403)
    print("  [6b] Testing Cancellation with Wrong Phone Number...")
    wrong_phone_resp = client.post(f"/api/appointments/{appt_id}/cancel", json={
        "caller_phone": "+1 (555) 000-1111",
        "reason": "Unauthorized cancellation attempt"
    })
    assert wrong_phone_resp.status_code == 403, f"Expected 403 Forbidden, got {wrong_phone_resp.status_code}"
    print(f"    ✓ 403 Forbidden correctly returned: {wrong_phone_resp.json()['detail']}")

    # Verify appointment is STILL confirmed in SQLite
    async with AsyncSessionLocal() as db:
        sqlite_check = await db.get(Appointment, appt_id)
        assert sqlite_check.status == "confirmed", "Unauthorized cancellation incorrectly altered appointment status!"
    print("    ✓ Verified appointment status remains 'confirmed' in SQLite")
    results["step6_negative_cases"] = "PASSED"

    # ------------------------------------------------------------------
    # Step 7: Authorized Cancellation & Verify Slot is Freed
    # ------------------------------------------------------------------
    print("\n[STEP 7] Testing Authorized Cancellation & Slot Recovery...")
    auth_cancel_resp = client.post(f"/api/appointments/{appt_id}/cancel", json={
        "caller_phone": patient_phone,
        "reason": "Patient requested rescheduling"
    })
    assert auth_cancel_resp.status_code == 200, f"Cancellation failed: {auth_cancel_resp.text}"
    cancel_json = auth_cancel_resp.json()
    assert cancel_json["status"] == "cancelled"
    print(f"  ✓ Cancellation succeeded: {cancel_json['message']}")

    # Verify status in SQLite
    async with AsyncSessionLocal() as db:
        cancelled_appt = await db.get(Appointment, appt_id)
        assert cancelled_appt.status == "cancelled"
        print(f"  ✓ Verified in SQLite: Appointment #{appt_id} status is now '{cancelled_appt.status}'")

    # Verify slot is freed and returned to available_slots
    avail_freed = client.get(f"/api/doctors/{doc_id}/availability?date=Tomorrow").json()
    assert target_slot in avail_freed["available_slots"], f"Slot {target_slot} was not freed in availability!"
    print(f"  ✓ Verified slot '{target_slot}' is now freed and available again for other patients")

    # Re-cancellation check (HTTP 400)
    print("  [7b] Testing Re-cancellation of already cancelled appointment...")
    recancel_resp = client.post(f"/api/appointments/{appt_id}/cancel", json={
        "caller_phone": patient_phone
    })
    assert recancel_resp.status_code == 400, f"Expected 400 Bad Request, got {recancel_resp.status_code}"
    print(f"    ✓ 400 Bad Request correctly returned: {recancel_resp.json()['detail']}")
    results["step7_cancellation_and_recovery"] = "PASSED"

    # ------------------------------------------------------------------
    # Step 8: WebSocket Voice Stream Test
    # ------------------------------------------------------------------
    print("\n[STEP 8] Testing WebSocket Voice Stream Handshake & Tool Invocation...")
    with client.websocket_connect("/api/voice/ws") as ws:
        init_evt = ws.receive_json()
        assert init_evt["type"] == "connected"
        print(f"  ✓ WS Handshake connected: {init_evt['message']}")

        # Send inquiry
        ws.send_json({"type": "text", "text": "Check availability for Dr. Sarah Jenkins"})
        received_events = []
        for _ in range(4):
            try:
                e = ws.receive_json()
                received_events.append(e["type"])
                if e["type"] == "tool_executed":
                    print(f"  ✓ Tool executed over WS: {e['tool']} -> doctor: {e['result'].get('doctor_name')}")
                elif e["type"] == "transcript" and e.get("role") == "assistant":
                    print(f"  ✓ Assistant transcript: \"{e['text']}\"")
                    break
            except Exception:
                break
        assert "transcript" in received_events
    results["step8_ws_voice"] = "PASSED"

    print("\n======================================================================")
    print("ALL REAL USER FLOW TESTS COMPLETED WITH 100% PASS RATE")
    print("======================================================================")
    return results

if __name__ == "__main__":
    asyncio.run(run_flow())
