"""
Core Voice Agent & Assistant Tools for Nexo Clinic AI
Directly callable by LLM / Pipecat Voice Pipeline and REST endpoints:
1. check_doctor_availability
2. book_appointment
3. cancel_appointment (with caller phone verification)
"""
import re
from typing import Optional, Union, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import or_

from app.core.database import AsyncSessionLocal
from app.models.doctor import Doctor
from app.models.patient import Patient
from app.models.appointment import Appointment


def normalize_phone(phone: str) -> str:
    """Extract digits only for canonical phone matching."""
    if not phone:
        return ""
    digits = re.sub(r"\D", "", phone)
    # If 11 digits starting with 1 (US country code), strip leading 1 for 10-digit match
    if len(digits) == 11 and digits.startswith("1"):
        return digits[1:]
    return digits


def phones_match(phone1: str, phone2: str) -> bool:
    """Compare two phone numbers ignoring formatting differences."""
    p1 = normalize_phone(phone1)
    p2 = normalize_phone(phone2)
    if not p1 or not p2:
        return False
    # Exact match or suffix match if international prefixes differ
    return p1 == p2 or (len(p1) >= 7 and len(p2) >= 7 and (p1.endswith(p2) or p2.endswith(p1)))


async def check_doctor_availability(
    doctor_name_or_id: Union[str, int],
    date: str = "Tomorrow",
    session: Optional[AsyncSession] = None
) -> Dict[str, Any]:
    """
    Check availability slots for a doctor on a given date.
    Subtracts any confirmed bookings from the doctor's configured availability slots.
    """
    async def _execute(db: AsyncSession) -> Dict[str, Any]:
        doctor: Optional[Doctor] = None
        if isinstance(doctor_name_or_id, int) or (isinstance(doctor_name_or_id, str) and doctor_name_or_id.isdigit()):
            doctor = await db.get(Doctor, int(doctor_name_or_id))
        else:
            search_str = str(doctor_name_or_id).strip()
            res = await db.execute(
                select(Doctor).where(Doctor.name.ilike(f"%{search_str}%"))
            )
            doctor = res.scalars().first()

        if not doctor:
            return {
                "success": False,
                "error": f"Doctor '{doctor_name_or_id}' not found.",
                "status_code": 404
            }

        # Query active appointments for this doctor on the date
        appts_query = select(Appointment.appointment_time).where(
            Appointment.doctor_id == doctor.id,
            Appointment.status != "cancelled"
        )
        if date:
            appts_query = appts_query.where(
                or_(Appointment.appointment_date == date, Appointment.appointment_date.ilike(f"%{date}%"))
            )

        appts_res = await db.execute(appts_query)
        booked_slots = [row[0] for row in appts_res.fetchall()]

        all_slots: List[str] = doctor.availability_slots or []
        available_slots = [s for s in all_slots if s not in booked_slots]

        return {
            "success": True,
            "doctor_id": doctor.id,
            "doctor_name": doctor.name,
            "specialty": doctor.specialty,
            "department": doctor.department,
            "date": date,
            "total_slots": all_slots,
            "available_slots": available_slots,
            "booked_slots": booked_slots,
            "next_available_slot": available_slots[0] if available_slots else None
        }

    if session:
        return await _execute(session)
    async with AsyncSessionLocal() as db:
        return await _execute(db)


async def book_appointment(
    patient_name: str,
    patient_phone: str,
    doctor_name_or_id: Union[str, int],
    appointment_time: str,
    appointment_date: str = "Tomorrow",
    symptoms: Optional[str] = None,
    notes: Optional[str] = None,
    session: Optional[AsyncSession] = None
) -> Dict[str, Any]:
    """
    Book an appointment for a patient with double-booking prevention.
    """
    async def _execute(db: AsyncSession) -> Dict[str, Any]:
        # 1. Resolve doctor
        doctor: Optional[Doctor] = None
        if isinstance(doctor_name_or_id, int) or (isinstance(doctor_name_or_id, str) and str(doctor_name_or_id).isdigit()):
            doctor = await db.get(Doctor, int(doctor_name_or_id))
        else:
            search_str = str(doctor_name_or_id).strip()
            res = await db.execute(
                select(Doctor).where(Doctor.name.ilike(f"%{search_str}%"))
            )
            doctor = res.scalars().first()

        if not doctor:
            # Fallback to first doctor if unspecified
            res = await db.execute(select(Doctor).order_by(Doctor.id.asc()))
            doctor = res.scalars().first()
            if not doctor:
                return {
                    "success": False,
                    "error": "No doctors available in the system.",
                    "status_code": 404
                }

        # 2. Check collision on date & time
        appt_date = appointment_date or "Tomorrow"
        conflict_query = select(Appointment).where(
            Appointment.doctor_id == doctor.id,
            Appointment.appointment_time == appointment_time,
            Appointment.appointment_date == appt_date,
            Appointment.status != "cancelled"
        )
        conflict_res = await db.execute(conflict_query)
        existing = conflict_res.scalars().first()
        if existing:
            return {
                "success": False,
                "error": f"Slot '{appointment_time}' on '{appt_date}' with {doctor.name} is already booked.",
                "status_code": 409
            }

        # 3. Create or find Patient
        patient_res = await db.execute(
            select(Patient).where(Patient.phone == patient_phone)
        )
        patient = patient_res.scalars().first()
        if not patient:
            patient = Patient(full_name=patient_name, phone=patient_phone)
            db.add(patient)
            await db.flush()

        # 4. Create Appointment
        appointment = Appointment(
            doctor_id=doctor.id,
            patient_id=patient.id,
            patient_name=patient_name,
            patient_phone=patient_phone,
            doctor_name=doctor.name,
            department=doctor.department,
            appointment_date=appt_date,
            appointment_time=appointment_time,
            status="confirmed",
            symptoms=symptoms,
            notes=notes or "Booked via Nexo Clinic AI"
        )
        db.add(appointment)
        await db.commit()
        await db.refresh(appointment)

        return {
            "success": True,
            "appointment_id": appointment.id,
            "patient_name": appointment.patient_name,
            "patient_phone": appointment.patient_phone,
            "doctor_name": appointment.doctor_name,
            "department": appointment.department,
            "appointment_date": appointment.appointment_date,
            "appointment_time": appointment.appointment_time,
            "status": appointment.status,
            "notes": appointment.notes
        }

    if session:
        return await _execute(session)
    async with AsyncSessionLocal() as db:
        return await _execute(db)


async def cancel_appointment(
    appointment_id: int,
    caller_phone: str,
    reason: Optional[str] = None,
    session: Optional[AsyncSession] = None
) -> Dict[str, Any]:
    """
    Cancel an appointment after strictly verifying the caller's confirmed phone number.
    Prevents unauthorized cancellations by matching caller_phone against the appointment's patient_phone.
    """
    async def _execute(db: AsyncSession) -> Dict[str, Any]:
        appointment = await db.get(Appointment, appointment_id)
        if not appointment:
            return {
                "success": False,
                "error": f"Appointment with ID {appointment_id} not found.",
                "status_code": 404
            }

        if appointment.status == "cancelled":
            return {
                "success": False,
                "error": f"Appointment #{appointment_id} is already cancelled.",
                "status_code": 400
            }

        # Verify caller phone matches registered patient phone
        if not phones_match(caller_phone, appointment.patient_phone):
            return {
                "success": False,
                "error": "Unauthorized: Caller phone number does not match appointment record.",
                "status_code": 403
            }

        # Authorized cancellation: free up slot
        appointment.status = "cancelled"
        if reason:
            appointment.notes = f"{appointment.notes or ''} [Cancelled: {reason}]".strip()

        await db.commit()
        await db.refresh(appointment)

        return {
            "success": True,
            "message": f"Appointment #{appointment_id} for {appointment.patient_name} with {appointment.doctor_name} has been successfully cancelled.",
            "appointment_id": appointment.id,
            "doctor_id": appointment.doctor_id,
            "doctor_name": appointment.doctor_name,
            "appointment_date": appointment.appointment_date,
            "appointment_time": appointment.appointment_time,
            "status": "cancelled"
        }

    if session:
        return await _execute(session)
    async with AsyncSessionLocal() as db:
        return await _execute(db)
