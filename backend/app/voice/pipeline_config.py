"""
Voice Pipeline Configuration for Nexo Clinic AI
Integrates Pipecat, ElevenLabs (STT/TTS), and Google Gemini (LLM)
"""
from dataclasses import dataclass
from typing import Optional
from app.core.config import settings

@dataclass
class VoiceAgentConfig:
    voice_id: str = settings.ELEVENLABS_VOICE_ID
    model_name: str = settings.GEMINI_MODEL
    system_prompt: str = (
        "You are the Nexo Clinic Voice Assistant, a professional, empathetic, and efficient "
        "medical appointment concierge. Guide patients to select a specialty, choose a doctor, "
        "and confirm an appointment time. Collect their full name, contact number, and any primary symptoms."
    )
    sample_rate: int = 16000
    
def get_voice_pipeline_status():
    return {
        "framework": "Pipecat",
        "stt_tts_provider": "ElevenLabs",
        "llm_provider": "Google Gemini",
        "has_gemini_key": bool(settings.GEMINI_API_KEY),
        "has_elevenlabs_key": bool(settings.ELEVENLABS_API_KEY),
        "configured_voice": settings.ELEVENLABS_VOICE_ID or "Default Medical Concierge"
    }
