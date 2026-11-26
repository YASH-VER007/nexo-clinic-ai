from fastapi import APIRouter, Depends, HTTPException, status, Path, Query, Body
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func, text
from typing import List, Optional

from app.core.database import get_db
from app.models.doctor import Doctor
from app.models.patient import Patient
from app.models.appointment import Appointment
from app.schemas.doctor import DoctorResponse, DoctorAvailabilityResponse
from app.schemas.appointment import (
    AppointmentCreate, 
    AppointmentResponse, 
    AppointmentCancelRequest, 
    AppointmentCancelResponse
)
from app.core.config import settings
from app.voice.pipeline_config import get_voice_pipeline_status
from app.voice.tools import (
    check_doctor_availability,
    book_appointment,
    cancel_appointment
)

router = APIRouter()

# -------------------------------------------------------------------------
# Health Check Endpoint
# -------------------------------------------------------------------------
@router.get("/health", tags=["System"])
async def health_check(db: AsyncSession = Depends(get_db)):
    """
    Check system health, verify SQLite connectivity, and report active records.
    """
    try:
        await db.execute(text("SELECT 1"))
        doc_count = (await db.execute(select(func.count(Doctor.id)))).scalar_one()
        appt_count = (await db.execute(select(func.count(Appointment.id)))).scalar_one()
        patient_count = (await db.execute(select(func.count(Patient.id)))).scalar_one()
        db_status = "connected"
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connection error: {str(e)}"
        )

    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database": {
            "type": "SQLite (persistent)",
            "status": db_status,
            "doctors_count": doc_count,
            "appointments_count": appt_count,
            "patients_count": patient_count
        },
        "voice_pipeline": get_voice_pipeline_status()
    }


# -------------------------------------------------------------------------
# Doctor Endpoints
# -------------------------------------------------------------------------
@router.get("/doctors", response_model=List[DoctorResponse], tags=["Doctors"])
async def list_doctors(
    department: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """
    Retrieve all registered physicians, optionally filtered by department.
    """
    query = select(Doctor).order_by(Doctor.id.asc())
    if department:
        query = query.where(Doctor.department.ilike(f"%{department}%"))
    
    result = await db.execute(query)
    doctors = result.scalars().all()
    return doctors


@router.get("/doctors/{id}", response_model=DoctorResponse, tags=["Doctors"])
async def get_doctor_by_id(
    id: int = Path(..., description="Unique Doctor ID", ge=1),
    db: AsyncSession = Depends(get_db)
):
    """
    Retrieve specific doctor details by ID.
    """
    doctor = await db.get(Doctor, id)
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Doctor with ID {id} not found."
        )
    return doctor


@router.get("/doctors/{id}/availability", response_model=DoctorAvailabilityResponse, tags=["Doctors"])
async def get_doctor_availability_endpoint(
    id: int = Path(..., description="Unique Doctor ID", ge=1),
    date: Optional[str] = Query("Tomorrow", description="Appointment date, e.g. 'Tomorrow' or '2026-11-27'"),
    db: AsyncSession = Depends(get_db)
):
    """
    Get live availability slots for a doctor, factoring in confirmed bookings in SQLite.
    Uses the core check_doctor_availability tool.
    """
    result = await check_doctor_availability(doctor_name_or_id=id, date=date, session=db)
    if not result.get("success"):
        status_code = result.get("status_code", status.HTTP_404_NOT_FOUND)
        raise HTTPException(status_code=status_code, detail=result.get("error", "Doctor not found"))

    return DoctorAvailabilityResponse(
        doctor_id=result["doctor_id"],
        doctor_name=result["doctor_name"],
        specialty=result["specialty"],
        department=result["department"],
        total_slots=result["total_slots"],
        available_slots=result["available_slots"],
        booked_slots=result["booked_slots"],
        next_available_slot=result["next_available_slot"]
    )


# -------------------------------------------------------------------------
# Appointment Endpoints
# -------------------------------------------------------------------------
@router.get("/appointments", response_model=List[AppointmentResponse], tags=["Appointments"])
async def list_appointments(
    status_filter: Optional[str] = None,
    doctor_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db)
):
    """
    List all booked appointments stored persistently in SQLite.
    """
    query = select(Appointment).order_by(Appointment.id.desc())
    if status_filter:
        query = query.where(Appointment.status == status_filter)
    if doctor_id:
        query = query.where(Appointment.doctor_id == doctor_id)

    result = await db.execute(query)
    appointments = result.scalars().all()
    return appointments


@router.post(
    "/appointments",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Appointments"]
)
async def create_appointment(
    appointment_in: AppointmentCreate,
    db: AsyncSession = Depends(get_db)
):
    """
    Book a patient appointment, persist in SQLite, and link patient and doctor.
    Uses the core book_appointment tool with double-booking prevention.
    """
    doctor_identifier = appointment_in.doctor_id if appointment_in.doctor_id else appointment_in.doctor_name
    result = await book_appointment(
        patient_name=appointment_in.patient_name,
        patient_phone=appointment_in.patient_phone,
        doctor_name_or_id=doctor_identifier,
        appointment_time=appointment_in.appointment_time,
        appointment_date=appointment_in.appointment_date or "Tomorrow",
        symptoms=appointment_in.symptoms,
        notes=appointment_in.notes,
        session=db
    )

    if not result.get("success"):
        status_code = result.get("status_code", status.HTTP_400_BAD_REQUEST)
        raise HTTPException(status_code=status_code, detail=result.get("error", "Failed to book appointment"))

    # Return created appointment instance
    created_id = result["appointment_id"]
    db_appointment = await db.get(Appointment, created_id)
    return db_appointment


@router.get("/appointments/{id}", response_model=AppointmentResponse, tags=["Appointments"])
async def get_appointment(
    id: int = Path(..., description="Unique Appointment ID", ge=1),
    db: AsyncSession = Depends(get_db)
):
    """
    Retrieve single appointment details by ID.
    """
    appointment = await db.get(Appointment, id)
    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Appointment with ID {id} not found."
        )
    return appointment


@router.post(
    "/appointments/{id}/cancel",
    response_model=AppointmentCancelResponse,
    tags=["Appointments"]
)
async def cancel_appointment_post(
    id: int = Path(..., description="Unique Appointment ID", ge=1),
    cancel_in: AppointmentCancelRequest = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """
    Cancel an appointment verifying the caller's confirmed phone number.
    Rejects unauthorized caller cancellations (403 Forbidden).
    """
    result = await cancel_appointment(
        appointment_id=id,
        caller_phone=cancel_in.caller_phone,
        reason=cancel_in.reason,
        session=db
    )

    if not result.get("success"):
        status_code = result.get("status_code", status.HTTP_400_BAD_REQUEST)
        raise HTTPException(status_code=status_code, detail=result.get("error"))

    return AppointmentCancelResponse(
        success=True,
        message=result["message"],
        appointment_id=result["appointment_id"],
        status="cancelled"
    )


@router.delete(
    "/appointments/{id}",
    response_model=AppointmentCancelResponse,
    tags=["Appointments"]
)
async def delete_appointment_endpoint(
    id: int = Path(..., description="Unique Appointment ID", ge=1),
    caller_phone: str = Query(..., description="Confirmed caller phone number required for verification"),
    reason: Optional[str] = Query(None, description="Optional cancellation reason"),
    db: AsyncSession = Depends(get_db)
):
    """
    Cancel an appointment via DELETE with caller_phone query parameter.
    Rejects unauthorized caller cancellations (403 Forbidden).
    """
    result = await cancel_appointment(
        appointment_id=id,
        caller_phone=caller_phone,
        reason=reason,
        session=db
    )

    if not result.get("success"):
        status_code = result.get("status_code", status.HTTP_400_BAD_REQUEST)
        raise HTTPException(status_code=status_code, detail=result.get("error"))

    return AppointmentCancelResponse(
        success=True,
        message=result["message"],
        appointment_id=result["appointment_id"],
        status="cancelled"
    )
