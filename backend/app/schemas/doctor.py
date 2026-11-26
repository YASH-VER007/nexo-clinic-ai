from pydantic import BaseModel, ConfigDict
from typing import List, Optional

class DoctorBase(BaseModel):
    name: str
    specialty: str
    department: str
    experience_years: int = 5
    consultation_fee: float = 120.0
    email: Optional[str] = None
    bio: Optional[str] = None
    availability_slots: List[str] = []

class DoctorCreate(DoctorBase):
    pass

class DoctorResponse(DoctorBase):
    id: int

    model_config = ConfigDict(from_attributes=True)

class DoctorAvailabilityResponse(BaseModel):
    doctor_id: int
    doctor_name: str
    specialty: str
    department: str
    total_slots: List[str]
    available_slots: List[str]
    booked_slots: List[str]
    next_available_slot: Optional[str] = None
