import logging
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import declarative_base
from sqlalchemy.future import select
from sqlalchemy import func
from app.core.config import settings

logger = logging.getLogger("nexo_clinic")

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    connect_args={"check_same_thread": False} if "sqlite" in settings.DATABASE_URL else {}
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False
)

Base = declarative_base()

async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()

SAMPLE_DOCTORS = [
    {
        "name": "Dr. Sarah Jenkins",
        "specialty": "Cardiology & Internal Medicine",
        "department": "Cardiology",
        "experience_years": 14,
        "consultation_fee": 150.0,
        "email": "sarah.jenkins@nexoclinic.com",
        "bio": "Board-certified cardiologist specializing in preventive cardiology, heart rhythm disorders, and hypertension management.",
        "availability_slots": ["09:00 AM", "10:30 AM", "01:30 PM", "03:45 PM"]
    },
    {
        "name": "Dr. Marcus Chen",
        "specialty": "Neurology & Cognitive Health",
        "department": "Neurology",
        "experience_years": 16,
        "consultation_fee": 175.0,
        "email": "marcus.chen@nexoclinic.com",
        "bio": "Senior neurologist with extensive expertise in stroke management, migraines, neuro-rehabilitation, and neurological diagnostic scans.",
        "availability_slots": ["10:00 AM", "11:30 AM", "02:15 PM", "04:30 PM"]
    },
    {
        "name": "Dr. Elena Rodriguez",
        "specialty": "Pediatrics & Adolescent Care",
        "department": "Pediatrics",
        "experience_years": 10,
        "consultation_fee": 110.0,
        "email": "elena.rodriguez@nexoclinic.com",
        "bio": "Dedicated pediatrician focusing on developmental milestones, newborn evaluations, pediatric immunizations, and preventive child wellness.",
        "availability_slots": ["09:30 AM", "11:00 AM", "02:00 PM", "03:30 PM"]
    },
    {
        "name": "Dr. Jonathan Hayes",
        "specialty": "Orthopedic Surgery & Sports Medicine",
        "department": "Orthopedics",
        "experience_years": 12,
        "consultation_fee": 160.0,
        "email": "jonathan.hayes@nexoclinic.com",
        "bio": "Orthopedic specialist focusing on joint preservation, sports injury rehabilitation, arthroscopic procedures, and musculoskeletal therapy.",
        "availability_slots": ["08:45 AM", "11:15 AM", "01:45 PM", "04:00 PM"]
    },
    {
        "name": "Dr. Priya Patel",
        "specialty": "Dermatology & Aesthetic Medicine",
        "department": "Dermatology",
        "experience_years": 9,
        "consultation_fee": 130.0,
        "email": "priya.patel@nexoclinic.com",
        "bio": "Clinical dermatologist specializing in eczema, acne therapeutics, dermatoscopy, psoriasis treatment, and comprehensive skin health.",
        "availability_slots": ["10:15 AM", "01:00 PM", "03:15 PM", "05:00 PM"]
    }
]

async def seed_initial_data(session: AsyncSession):
    from app.models.doctor import Doctor
    result = await session.execute(select(func.count(Doctor.id)))
    count = result.scalar_one()
    if count == 0:
        for doc_data in SAMPLE_DOCTORS:
            doctor = Doctor(**doc_data)
            session.add(doctor)
        await session.commit()
        logger.info("Successfully seeded 5 initial sample doctors into SQLite.")

async def init_db():
    # Import all models so metadata knows all tables
    import app.models  # noqa: F401
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async with AsyncSessionLocal() as session:
        await seed_initial_data(session)
