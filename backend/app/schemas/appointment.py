from pydantic import BaseModel, ConfigDict, Field
from typing import Optional
from datetime import datetime

class AppointmentBase(BaseModel):
    patient_name: str = Field(..., min_length=2, description="Patient's full legal name")
    patient_phone: str = Field(..., min_length=7, description="Contact phone number")
    doctor_id: Optional[int] = Field(None, description="ID of the doctor")
    doctor_name: Optional[str] = Field(None, description="Doctor name if selected by name")
    department: Optional[str] = Field("General Medicine", description="Department / Specialty")
    appointment_date: Optional[str] = Field("Tomorrow", description="Date of appointment (e.g. YYYY-MM-DD or Tomorrow)")
    appointment_time: str = Field(..., description="Confirmed slot time, e.g. 10:30 AM")
    symptoms: Optional[str] = Field(None, description="Reported patient symptoms")
    notes: Optional[str] = Field(None, description="Assistant notes or context")

class AppointmentCreate(AppointmentBase):
    pass

class AppointmentCancelRequest(BaseModel):
    caller_phone: str = Field(..., min_length=5, description="Caller's confirmed phone number to verify authorization")
    reason: Optional[str] = Field(None, description="Optional cancellation reason")

class AppointmentCancelResponse(BaseModel):
    success: bool
    message: str
    appointment_id: int
    status: str

class AppointmentResponse(BaseModel):
    id: int
    doctor_id: int
    patient_id: Optional[int] = None
    patient_name: str
    patient_phone: str
    doctor_name: str
    department: str
    appointment_date: str
    appointment_time: str
    status: str
    symptoms: Optional[str] = None
    notes: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
