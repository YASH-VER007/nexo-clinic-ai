from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.database import init_db
from app.api.routes import router as api_router
from app.voice.router import router as voice_router
from app.voice.pipeline_config import get_voice_pipeline_status

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize SQLite database and seed 5 sample doctors if empty
    await init_db()
    yield

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Backend API for Nexo Clinic AI - Intelligent Voice Doctor Appointment Concierge",
    lifespan=lifespan
)

# Enable CORS for React frontend (supports localhost & 127.0.0.1 on all development ports)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:[0-9]+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API and Voice routes
app.include_router(api_router, prefix="/api")
app.include_router(voice_router, prefix="/api")

@app.get("/", tags=["System"])
async def root():
    return {
        "app": settings.APP_NAME,
        "status": "online",
        "docs": "/docs",
        "voice_status": get_voice_pipeline_status()
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=settings.HOST, port=settings.PORT, reload=True)
