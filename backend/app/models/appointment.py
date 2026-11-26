import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from app.core.database import Base

class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=True)
    
    # Cached display fields for fast indexing and voice queries
    patient_name = Column(String(120), nullable=False)
    patient_phone = Column(String(30), nullable=False)
    doctor_name = Column(String(120), nullable=False)
    department = Column(String(80), nullable=False)
    
    appointment_date = Column(String(30), nullable=False, default="Tomorrow")
    appointment_time = Column(String(60), nullable=False)
    status = Column(String(30), nullable=False, default="confirmed")  # confirmed, pending, completed, cancelled
    symptoms = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    doctor = relationship("Doctor", back_populates="appointments")
    patient = relationship("Patient", back_populates="appointments")
