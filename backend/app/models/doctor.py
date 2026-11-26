from sqlalchemy import Column, Integer, String, Float, Text, JSON
from sqlalchemy.orm import relationship
from app.core.database import Base

class Doctor(Base):
    __tablename__ = "doctors"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    specialty = Column(String(120), nullable=False)
    department = Column(String(100), nullable=False)
    experience_years = Column(Integer, default=5)
    consultation_fee = Column(Float, default=120.0)
    email = Column(String(120), unique=True, nullable=True)
    bio = Column(Text, nullable=True)
    availability_slots = Column(JSON, nullable=False, default=list)

    # Relationships
    appointments = relationship("Appointment", back_populates="doctor", cascade="all, delete-orphan")
