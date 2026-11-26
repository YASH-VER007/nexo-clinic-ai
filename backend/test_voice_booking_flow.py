"""
Focused Multi-Turn Voice Booking Flow Verification
Tests:
Turn 1: Inquire availability for Dr. Sarah Jenkins
Turn 2: Select a specific slot ("I want the 01:30 PM slot")
        -> Must NOT repeat availability
        -> Must preserve doctor & slot
        -> Must prompt for name and phone
Turn 3: Provide name and phone ("My name is Claire Bennett and my phone is 555-345-6789")
        -> Must NOT book prematurely
        -> Must repeat phone explicitly for confirmation
Turn 4: Confirm phone ("Yes, that is correct")
        -> Must execute book_appointment tool
        -> Must verify booking confirmed in SQLite
"""
import asyncio
import os
import sys

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from fastapi.testclient import TestClient
from main import app
from app.core.database import init_db, AsyncSessionLocal
from app.models.appointment import Appointment
from sqlalchemy.future import select

async def run_focused_test():
    await init_db()
    client = TestClient(app)
    conv_id = "test_booking_conv_42"

    print("======================================================================")
    print("FOCUSED MULTI-TURN VOICE BOOKING FLOW TEST")
    print("======================================================================")

    # ------------------------------------------------------------------
    # TURN 1: Check Availability
    # ------------------------------------------------------------------
    print("\n[TURN 1] User: 'What are the available slots for Dr. Sarah Jenkins?'")
    r1 = client.post("/api/voice/chat", json={
        "message": "What are the available slots for Dr. Sarah Jenkins?",
        "conversation_id": conv_id
    })
    assert r1.status_code == 200
    t1 = r1.json()["response"]
    print(f"Assistant: \"{t1}\"")
    assert "Dr. Sarah Jenkins" in t1
    assert "open slot" in t1 or "available" in t1
    assert len(r1.json()["tool_events"]) > 0, "Expected check_doctor_availability tool call"
    print("✓ Turn 1 PASSED: Availability queried and presented.")

    # ------------------------------------------------------------------
    # TURN 2: Select Slot
    # ------------------------------------------------------------------
    # Find an open slot for Sarah Jenkins
    avail_resp = client.get("/api/doctors/1/availability?date=Tomorrow").json()
    open_slots = avail_resp["available_slots"]
    if not open_slots:
        # Re-open a slot if all were booked in prior runs
        all_appts = client.get("/api/appointments?doctor_id=1&status_filter=confirmed").json()
        if all_appts:
            client.post(f"/api/appointments/{all_appts[0]['id']}/cancel", json={
                "caller_phone": all_appts[0]["patient_phone"]
            })
        avail_resp = client.get("/api/doctors/1/availability?date=Tomorrow").json()
        open_slots = avail_resp["available_slots"]

    assert len(open_slots) > 0, "No open slots left for Dr. Sarah Jenkins"
    chosen_slot = open_slots[0]

    turn2_input = f"I want the {chosen_slot} slot"
    print(f"\n[TURN 2] User: '{turn2_input}'")
    r2 = client.post("/api/voice/chat", json={
        "message": turn2_input,
        "conversation_id": conv_id
    })
    assert r2.status_code == 200
    t2 = r2.json()["response"]
    print(f"Assistant: \"{t2}\"")

    # BUG VERIFICATION CHECK:
    # Must NOT repeat full availability list or ask "Which time slot works best for you?"
    assert "Which time slot works best for you?" not in t2, "FAILED: Assistant repeated availability question!"
    assert "open slot(s) Tomorrow:" not in t2, "FAILED: Assistant repeated availability list instead of proceeding!"
    assert chosen_slot in t2, f"FAILED: Assistant did not acknowledge chosen slot {chosen_slot}"
    assert "name" in t2.lower() and "phone" in t2.lower(), "FAILED: Assistant did not ask for name and phone"
    assert len(r2.json()["tool_events"]) == 0, "FAILED: Booking or availability should not execute tool yet"
    print("✓ Turn 2 PASSED: Slot preserved, availability NOT repeated, name & phone requested.")

    # ------------------------------------------------------------------
    # TURN 3: Provide Name & Phone
    # ------------------------------------------------------------------
    turn3_input = "My name is Claire Bennett and my phone is 555-345-6789"
    print(f"\n[TURN 3] User: '{turn3_input}'")
    r3 = client.post("/api/voice/chat", json={
        "message": turn3_input,
        "conversation_id": conv_id
    })
    assert r3.status_code == 200
    t3 = r3.json()["response"]
    print(f"Assistant: \"{t3}\"")

    # Must NOT execute booking yet before confirmation
    assert len(r3.json()["tool_events"]) == 0, "FAILED: Booking executed prematurely before confirmation!"
    # Must repeat phone number for explicit confirmation
    assert "555-345-6789" in t3 or "5553456789" in t3, "FAILED: Assistant did not repeat phone number!"
    assert "confirm" in t3.lower(), "FAILED: Assistant did not ask to confirm phone number"
    assert "Claire Bennett" in t3, "FAILED: Assistant did not acknowledge patient name"
    print("✓ Turn 3 PASSED: Phone repeated explicitly for confirmation, booking not yet executed.")

    # ------------------------------------------------------------------
    # TURN 4: Explicit Confirmation
    # ------------------------------------------------------------------
    turn4_input = "Yes, that is correct"
    print(f"\n[TURN 4] User: '{turn4_input}'")
    r4 = client.post("/api/voice/chat", json={
        "message": turn4_input,
        "conversation_id": conv_id
    })
    assert r4.status_code == 200
    t4 = r4.json()["response"]
    events4 = r4.json()["tool_events"]
    print(f"Assistant: \"{t4}\"")
    print(f"Tool Events: {events4}")

    assert len(events4) == 1, "FAILED: book_appointment tool was not executed upon confirmation!"
    assert events4[0]["tool"] == "book_appointment"
    booking_result = events4[0]["result"]
    assert booking_result["success"] is True, f"Booking tool failed: {booking_result}"
    new_appt_id = booking_result["appointment_id"]
    print(f"✓ Turn 4 PASSED: book_appointment executed with ID #{new_appt_id}.")

    # ------------------------------------------------------------------
    # VERIFY IN SQLITE
    # ------------------------------------------------------------------
    print("\n[SQLITE VERIFICATION] Checking SQLite database...")
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(Appointment).where(Appointment.id == new_appt_id))
        appt_row = res.scalars().first()
        assert appt_row is not None
        assert appt_row.patient_name == "Claire Bennett"
        assert appt_row.patient_phone == "555-345-6789"
        assert appt_row.appointment_time == chosen_slot
        assert appt_row.status == "confirmed"
        print(f"✓ SQLite row verified: Appointment #{appt_row.id} for {appt_row.patient_name} with {appt_row.doctor_name} at {appt_row.appointment_time} is CONFIRMED.")

    # Clean up test appointment so subsequent test runs start fresh
    client.post(f"/api/appointments/{new_appt_id}/cancel", json={
        "caller_phone": "555-345-6789"
    })

    print("\n======================================================================")
    print("ALL MULTI-TURN CONVERSATION CHECKS PASSED WITH 100% SUCCESS!")
    print("======================================================================")

if __name__ == "__main__":
    asyncio.run(run_focused_test())
