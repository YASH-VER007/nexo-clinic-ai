import base64
import logging
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, status
from pydantic import BaseModel

from app.voice.pipeline import voice_pipeline
from app.voice.pipeline_config import get_voice_pipeline_status

logger = logging.getLogger("nexo_voice_router")
router = APIRouter(prefix="/voice", tags=["Voice Agent"])


class VoiceChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = "default"


class VoiceChatResponse(BaseModel):
    response: str
    tool_events: List[Dict[str, Any]]
    has_audio: bool
    audio_base64: Optional[str] = None


@router.get("/status")
async def voice_status():
    """Retrieve the current configuration and readiness of the voice pipeline."""
    return get_voice_pipeline_status()


@router.post("/chat", response_model=VoiceChatResponse)
async def voice_chat_endpoint(req: VoiceChatRequest):
    """
    HTTP REST endpoint to test the voice agent's dialogue and tool execution.
    """
    turn_res = await voice_pipeline.process_user_turn(
        user_message=req.message,
        conversation_history=[],
        conversation_id=req.conversation_id or "default"
    )

    response_text = turn_res["response_text"]
    tool_events = turn_res["tool_events"]
    audio_b64 = None

    # Synthesize audio if ElevenLabs is configured
    audio_bytes = await voice_pipeline.synthesize_speech(response_text)
    if audio_bytes:
        audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")

    return VoiceChatResponse(
        response=response_text,
        tool_events=tool_events,
        has_audio=bool(audio_b64),
        audio_base64=audio_b64
    )


@router.websocket("/ws")
async def voice_websocket_endpoint(websocket: WebSocket):
    """
    Real-time bidirectional WebSocket connection for audio streaming, STT, LLM tool execution, and TTS.
    """
    await websocket.accept()
    session_id = f"ws_{id(websocket)}"
    logger.info(f"Voice WebSocket client connected with session {session_id}.")

    conversation_history: List[Any] = []

    # Send initial greeting event
    await websocket.send_json({
        "type": "connected",
        "message": "Nexo Clinic Voice Pipeline connected. Microphone stream ready.",
        "status": get_voice_pipeline_status()
    })

    try:
        while True:
            # Handle incoming message (can be text JSON or binary audio)
            message = await websocket.receive()
            
            user_text: Optional[str] = None

            if "text" in message:
                import json
                try:
                    data = json.loads(message["text"])
                    msg_type = data.get("type", "text")
                    
                    if msg_type == "text":
                        user_text = data.get("text", "").strip()
                    elif msg_type == "audio":
                        # Base64 encoded audio chunk
                        raw_b64 = data.get("audio", "")
                        content_type = data.get("content_type", "audio/webm")
                        if raw_b64:
                            audio_bytes = base64.b64decode(raw_b64)
                            await websocket.send_json({"type": "status", "state": "transcribing"})
                            user_text = await voice_pipeline.transcribe_audio(audio_bytes, content_type)
                            if user_text:
                                await websocket.send_json({
                                    "type": "transcript",
                                    "role": "user",
                                    "text": user_text
                                })
                except Exception as e:
                    logger.error(f"Error parsing incoming JSON: {e}")
                    await websocket.send_json({"type": "error", "message": f"Malformed payload: {str(e)}"})
                    continue

            elif "bytes" in message:
                # Raw binary audio from client MediaRecorder
                audio_bytes = message["bytes"]
                await websocket.send_json({"type": "status", "state": "transcribing"})
                user_text = await voice_pipeline.transcribe_audio(audio_bytes, "audio/webm")
                if user_text:
                    await websocket.send_json({
                        "type": "transcript",
                        "role": "user",
                        "text": user_text
                    })

            if not user_text:
                await websocket.send_json({
                    "type": "status",
                    "state": "idle",
                    "message": "No audible speech detected. Ready for your input."
                })
                continue

            # Notify UI: Agent is thinking
            await websocket.send_json({"type": "status", "state": "thinking"})

            # Process through Gemini with real tool calling
            turn_res = await voice_pipeline.process_user_turn(
                user_message=user_text,
                conversation_history=conversation_history,
                conversation_id=session_id
            )

            conversation_history = turn_res["conversation_history"]
            response_text = turn_res["response_text"]
            tool_events = turn_res["tool_events"]

            # Emit any tool calls executed against SQLite
            for tool_event in tool_events:
                await websocket.send_json({
                    "type": "tool_executed",
                    "tool": tool_event["tool"],
                    "args": tool_event["args"],
                    "result": tool_event["result"]
                })

            # Send text transcript
            await websocket.send_json({
                "type": "transcript",
                "role": "assistant",
                "text": response_text
            })

            # Synthesize speech via ElevenLabs
            await websocket.send_json({"type": "status", "state": "synthesizing"})
            audio_bytes = await voice_pipeline.synthesize_speech(response_text)

            if audio_bytes:
                audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
                await websocket.send_json({
                    "type": "audio",
                    "audio": audio_b64,
                    "format": "audio/mpeg"
                })

            await websocket.send_json({"type": "status", "state": "idle"})

    except WebSocketDisconnect:
        logger.info("Voice WebSocket client disconnected.")
        voice_pipeline.clear_session(session_id)
    except Exception as e:
        logger.error(f"WebSocket session error: {e}")
        voice_pipeline.clear_session(session_id)
        try:
            await websocket.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
