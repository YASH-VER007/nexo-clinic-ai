"""
Real-time Voice Pipeline for Nexo Clinic AI
Integrates Pipecat, ElevenLabs STT/TTS, and Google Gemini with Real Tools
"""
import os
import json
import base64
import logging
from typing import Dict, Any, List, Optional
import httpx
from google import genai
from google.genai import types

from app.core.config import settings
from app.voice.tools import (
    check_doctor_availability,
    book_appointment,
    cancel_appointment
)

logger = logging.getLogger("nexo_voice_pipeline")

SYSTEM_INSTRUCTION = """You are the official autonomous AI voice doctor appointment concierge for Nexo Clinic.
Your goals:
1. Greet patients warmly, professionally, and concisely.
2. Available Clinic Physicians and Specialties:
   - Dr. Sarah Jenkins (Cardiology & Internal Medicine, Department: Cardiology)
   - Dr. Marcus Chen (Neurology & Cognitive Health, Department: Neurology)
   - Dr. Elena Rodriguez (Pediatrics & Adolescent Care, Department: Pediatrics)
   - Dr. Jonathan Hayes (Orthopedic Surgery & Sports Medicine, Department: Orthopedics)
   - Dr. Priya Patel (Dermatology & Aesthetic Medicine, Department: Dermatology)

3. CRITICAL MANDATORY SPOKEN PHONE CONFIRMATION PROTOCOL:
   - When a caller requests to book or cancel an appointment, you MUST collect their full legal name and their contact phone number.
   - BEFORE calling book_appointment or cancel_appointment, you MUST repeat their phone number clearly and explicitly ask them to confirm it (e.g. "I have your phone number as 555-234-5678. Can you confirm that is correct?").
   - Only call the booking or cancellation tool once the patient confirms.

4. REAL AVAILABILITY VERIFICATION:
   - Always call check_doctor_availability with the doctor's name or ID and date (default 'Tomorrow') to see real, live unbooked slots in SQLite.
   - Never invent or assume availability. Present only the unbooked slots.

5. CANCELLATION PROTOCOL:
   - To cancel, ask for the appointment ID and the caller's confirmed phone number.
   - Execute cancel_appointment with appointment_id and caller_phone.
   - If cancel_appointment returns an unauthorized error, inform the caller politely that the phone number does not match the appointment record on file and the appointment cannot be cancelled.

6. Keep all voice responses clear, natural, friendly, and under 3 sentences whenever possible, suitable for real-time speech.
7. SLOT SELECTION PROTOCOL:
   - When a patient selects a time slot (e.g. 'I want the 9:00 AM slot' or '01:30 PM'), do NOT check availability again and do NOT repeat the available slots.
   - Acknowledge and hold the selected slot with the doctor, and ask for the patient's full name and contact phone number.
   - Once they provide their phone number, repeat it explicitly for confirmation before executing book_appointment."""


class VoicePipeline:
    def __init__(self):
        self.gemini_key = settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "")
        self.elevenlabs_key = settings.ELEVENLABS_API_KEY or os.getenv("ELEVENLABS_API_KEY", "")
        self.elevenlabs_voice_id = settings.ELEVENLABS_VOICE_ID or "21m00Tcm4TlvDq8ikWAM"
        self.model_name = settings.GEMINI_MODEL or "gemini-1.5-flash"
        self.sessions: Dict[str, Dict[str, Any]] = {}
        
        self.gemini_client: Optional[genai.Client] = None
        if self.gemini_key:
            try:
                self.gemini_client = genai.Client(api_key=self.gemini_key)
            except Exception as e:
                logger.error(f"Failed to initialize Google GenAI Client: {e}")

    def get_session(self, conv_id: str) -> Dict[str, Any]:
        if conv_id not in self.sessions:
            self.sessions[conv_id] = {
                "stage": "idle",
                "doctor": "Dr. Sarah Jenkins",
                "date": "Tomorrow",
                "slot": None,
                "patient_name": None,
                "patient_phone": None
            }
        return self.sessions[conv_id]

    def clear_session(self, conv_id: str):
        self.sessions.pop(conv_id, None)

    async def transcribe_audio(self, audio_bytes: bytes, content_type: str = "audio/webm") -> Optional[str]:
        """
        Transcribe incoming audio bytes using ElevenLabs Speech-to-Text API.
        """
        if not self.elevenlabs_key:
            logger.warning("No ELEVENLABS_API_KEY provided for STT.")
            return None

        url = "https://api.elevenlabs.io/v1/speech-to-text"
        headers = {
            "xi-api-key": self.elevenlabs_key
        }
        
        # Determine appropriate file extension
        ext = "webm"
        if "wav" in content_type:
            ext = "wav"
        elif "mp4" in content_type or "m4a" in content_type:
            ext = "m4a"
        elif "ogg" in content_type:
            ext = "ogg"

        files = {
            "file": (f"audio.{ext}", audio_bytes, content_type),
            "model_id": (None, "scribe_v1")
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                res = await client.post(url, headers=headers, files=files)
                if res.status_code == 200:
                    data = res.json()
                    return data.get("text", "").strip()
                else:
                    logger.error(f"ElevenLabs STT error ({res.status_code}): {res.text}")
                    return None
        except Exception as e:
            logger.error(f"Exception calling ElevenLabs STT: {e}")
            return None

    async def synthesize_speech(self, text: str) -> Optional[bytes]:
        """
        Synthesize speech from text using ElevenLabs Text-to-Speech API.
        Returns raw MP3 audio bytes.
        """
        if not self.elevenlabs_key:
            logger.warning("No ELEVENLABS_API_KEY provided for TTS.")
            return None

        url = f"https://api.elevenlabs.io/v1/text-to-speech/{self.elevenlabs_voice_id}"
        headers = {
            "xi-api-key": self.elevenlabs_key,
            "Content-Type": "application/json"
        }
        payload = {
            "text": text,
            "model_id": "eleven_turbo_v2_5",
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75
            }
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                res = await client.post(url, headers=headers, json=payload)
                if res.status_code == 200:
                    return res.content
                else:
                    logger.error(f"ElevenLabs TTS error ({res.status_code}): {res.text}")
                    return None
        except Exception as e:
            logger.error(f"Exception calling ElevenLabs TTS: {e}")
            return None

    async def execute_tool_call(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute registered tool functions directly against SQLite database.
        """
        logger.info(f"Executing tool '{name}' with args: {args}")
        if name == "check_doctor_availability":
            return await check_doctor_availability(
                doctor_name_or_id=args.get("doctor_name_or_id") or args.get("doctor_id") or args.get("doctor_name"),
                date=args.get("date", "Tomorrow")
            )
        elif name == "book_appointment":
            return await book_appointment(
                patient_name=args.get("patient_name", ""),
                patient_phone=args.get("patient_phone", ""),
                doctor_name_or_id=args.get("doctor_name_or_id") or args.get("doctor_id") or args.get("doctor_name"),
                appointment_time=args.get("appointment_time", ""),
                appointment_date=args.get("appointment_date", "Tomorrow"),
                symptoms=args.get("symptoms"),
                notes=args.get("notes")
            )
        elif name == "cancel_appointment":
            return await cancel_appointment(
                appointment_id=int(args.get("appointment_id", 0)),
                caller_phone=args.get("caller_phone", ""),
                reason=args.get("reason")
            )
        else:
            return {"success": False, "error": f"Unknown tool '{name}'"}

    async def process_user_turn(
        self,
        user_message: str,
        conversation_history: List[Dict[str, Any]],
        conversation_id: str = "default"
    ) -> Dict[str, Any]:
        """
        Process a conversation turn through Gemini with live tool execution,
        with automatic fallback to direct SQLite tools if Gemini key is unset.
        Maintains conversational state across turns for slot selection, patient info,
        and phone number confirmation before booking.
        """
        tool_events = []
        final_text = ""

        # -------------------------------------------------------------
        # 1. Gemini Flow with Real Tool Function Calling
        # -------------------------------------------------------------
        if self.gemini_client:
            try:
                tools = [
                    types.Tool(function_declarations=[
                        types.FunctionDeclaration(
                            name="check_doctor_availability",
                            description="Check live availability slots for a doctor on a specific date in Nexo Clinic.",
                            parameters=types.Schema(
                                type=types.Type.OBJECT,
                                properties={
                                    "doctor_name_or_id": types.Schema(type=types.Type.STRING, description="Name or ID of the doctor (e.g. Dr. Sarah Jenkins, Dr. Marcus Chen)"),
                                    "date": types.Schema(type=types.Type.STRING, description="Date for appointment, e.g. 'Tomorrow' or '2026-11-27'")
                                },
                                required=["doctor_name_or_id"]
                            )
                        ),
                        types.FunctionDeclaration(
                            name="book_appointment",
                            description="Book an appointment for a patient in Nexo Clinic after confirming their phone number.",
                            parameters=types.Schema(
                                type=types.Type.OBJECT,
                                properties={
                                    "patient_name": types.Schema(type=types.Type.STRING, description="Full name of the patient"),
                                    "patient_phone": types.Schema(type=types.Type.STRING, description="Confirmed contact phone number"),
                                    "doctor_name_or_id": types.Schema(type=types.Type.STRING, description="Doctor name or ID"),
                                    "appointment_time": types.Schema(type=types.Type.STRING, description="Time slot, e.g. '10:30 AM'"),
                                    "appointment_date": types.Schema(type=types.Type.STRING, description="Date, e.g. 'Tomorrow'"),
                                    "symptoms": types.Schema(type=types.Type.STRING, description="Reported symptoms or reason for visit")
                                },
                                required=["patient_name", "patient_phone", "doctor_name_or_id", "appointment_time"]
                            )
                        ),
                        types.FunctionDeclaration(
                            name="cancel_appointment",
                            description="Cancel an appointment in Nexo Clinic after verifying the caller's confirmed phone number.",
                            parameters=types.Schema(
                                type=types.Type.OBJECT,
                                properties={
                                    "appointment_id": types.Schema(type=types.Type.INTEGER, description="Appointment ID number"),
                                    "caller_phone": types.Schema(type=types.Type.STRING, description="Confirmed phone number of the caller to verify authorization"),
                                    "reason": types.Schema(type=types.Type.STRING, description="Optional cancellation reason")
                                },
                                required=["appointment_id", "caller_phone"]
                            )
                        )
                    ])
                ]

                config = types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.3,
                    tools=tools
                )

                contents = list(conversation_history)
                contents.append(types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=user_message)]
                ))

                response = await self.gemini_client.aio.models.generate_content(
                    model=self.model_name,
                    contents=contents,
                    config=config
                )

                if response.function_calls:
                    contents.append(response.candidates[0].content)
                    func_response_parts = []
                    for call in response.function_calls:
                        fn_name = call.name
                        fn_args = dict(call.args) if call.args else {}
                        
                        tool_result = await self.execute_tool_call(fn_name, fn_args)
                        tool_events.append({
                            "tool": fn_name,
                            "args": fn_args,
                            "result": tool_result
                        })
                        func_response_parts.append(types.Part.from_function_response(
                            name=fn_name,
                            response={"result": tool_result}
                        ))

                    contents.append(types.Content(
                        role="user",
                        parts=func_response_parts
                    ))

                    followup = await self.gemini_client.aio.models.generate_content(
                        model=self.model_name,
                        contents=contents,
                        config=config
                    )
                    final_text = followup.text or "Your request has been processed."
                    contents.append(followup.candidates[0].content)
                else:
                    final_text = response.text or "How can I assist you with your appointment?"
                    contents.append(response.candidates[0].content)

                return {
                    "response_text": final_text,
                    "tool_events": tool_events,
                    "conversation_history": contents
                }
            except Exception as e:
                logger.warning(f"Gemini API invocation encountered error ({e}), engaging local tool processor.")

        # -------------------------------------------------------------
        # 2. Local Conversational State Machine (Direct SQLite Execution)
        # -------------------------------------------------------------
        import re
        msg_lower = user_message.lower()
        session = self.get_session(conversation_id)

        # Helper extractors
        def extract_doc_name(text: str) -> Optional[str]:
            t = text.lower()
            if "jenkins" in t or "sarah" in t or "cardio" in t:
                return "Dr. Sarah Jenkins"
            if "chen" in t or "marcus" in t or "neuro" in t:
                return "Dr. Marcus Chen"
            if "rodriguez" in t or "elena" in t or "pediatric" in t:
                return "Dr. Elena Rodriguez"
            if "hayes" in t or "jonathan" in t or "ortho" in t:
                return "Dr. Jonathan Hayes"
            if "patel" in t or "priya" in t or "derm" in t:
                return "Dr. Priya Patel"
            return None

        def extract_time_slot(text: str) -> Optional[str]:
            match = re.search(r'\b(0?[1-9]|1[0-2])(?::([0-5]\d))?\s*(am|pm|a\.m\.|p\.m\.)\b', text, re.IGNORECASE)
            if match:
                hour = int(match.group(1))
                minute = match.group(2) if match.group(2) else "00"
                ampm = match.group(3).upper().replace(".", "")
                return f"{hour:02d}:{minute} {ampm}"
            bare = re.search(r'\b(0?[1-9]|1[0-2]):([0-5]\d)\b', text)
            if bare:
                hour = int(bare.group(1))
                minute = bare.group(2)
                ampm = "AM" if hour in (8, 9, 10, 11) else "PM"
                return f"{hour:02d}:{minute} {ampm}"
            return None

        def extract_caller_phone(text: str) -> Optional[str]:
            # Match 7 to 14 digit phone numbers
            m = re.search(r'(\+?\d{1,2}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)?\d{3}[\s.-]?\d{4}', text)
            if m:
                digits = re.sub(r'\D', '', m.group(0))
                if len(digits) >= 7:
                    return m.group(0).strip()
            return None

        def extract_patient_name(text: str) -> Optional[str]:
            # Clean up text by removing trailing phone or connector phrases
            cleaned = re.split(r'\b(?:and\s+my|and\s+phone|phone|my\s+phone|contact|,|\.|\band\b)\b', text, flags=re.IGNORECASE)[0].strip()
            m = re.search(r'(?:my\s+name\s+is|name\s+is|patient(?:\s+name)?\s+is|i\s+am|this\s+is)\s+([A-Za-z\s\'-]+)', cleaned, re.IGNORECASE)
            if m:
                cand = m.group(1).strip()
                if cand.lower() not in ("appointment", "the slot", "a slot", "doctor", "phone number") and len(cand.split()) <= 4:
                    return cand.title()
            m2 = re.search(r'^([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)', cleaned)
            if m2:
                return m2.group(1).strip().title()
            words = [w.strip(" ,.") for w in cleaned.split() if w.isalpha()]
            for i in range(len(words) - 1):
                if words[i].istitle() and words[i+1].istitle():
                    cand = f"{words[i]} {words[i+1]}"
                    if cand.lower() not in ("nexo clinic", "sarah jenkins", "marcus chen", "elena rodriguez", "jonathan hayes", "priya patel", "good morning", "the slot"):
                        return cand
            return None

        def is_affirmative_resp(text: str) -> bool:
            t = text.lower().strip()
            return bool(re.search(r'\b(yes|correct|confirm|confirmed|that\'?s\s+correct|that\'?s\s+right|yeah|yup|sure|please\s+do|proceed|ok|okay)\b', t))

        # Check if doctor is specified in this message
        mentioned_doc = extract_doc_name(user_message)
        if mentioned_doc:
            session["doctor"] = mentioned_doc

        current_doc = session.get("doctor") or "Dr. Sarah Jenkins"

        # -------------------------------------------------------------
        # BRANCH A: Cancellation
        # -------------------------------------------------------------
        if "cancel" in msg_lower:
            appt_id_match = re.search(r'(?:appointment\s*(?:#|id)?\s*|#\s*)(\d+)', msg_lower)
            caller_phone = extract_caller_phone(user_message)
            appt_id = int(appt_id_match.group(1)) if appt_id_match else 0

            if appt_id and caller_phone:
                res = await self.execute_tool_call("cancel_appointment", {
                    "appointment_id": appt_id,
                    "caller_phone": caller_phone,
                    "reason": "Cancelled by patient via voice assistant"
                })
                tool_events.append({"tool": "cancel_appointment", "args": {"appointment_id": appt_id, "caller_phone": caller_phone}, "result": res})
                session["stage"] = "idle"
                if res.get("success"):
                    final_text = f"Appointment #{appt_id} has been successfully cancelled. The time slot has been returned to the doctor's schedule."
                else:
                    final_text = f"Could not cancel appointment #{appt_id}: {res.get('error')}"
            else:
                final_text = "To cancel your appointment, please provide both your Appointment ID number and your confirmed contact phone number."

        # -------------------------------------------------------------
        # BRANCH B: Awaiting Explicit Phone Confirmation
        # -------------------------------------------------------------
        elif session.get("stage") == "awaiting_confirmation":
            if is_affirmative_resp(user_message):
                # User confirmed! Execute real booking
                booking_doc = session.get("doctor") or "Dr. Sarah Jenkins"
                booking_slot = session.get("slot") or "09:00 AM"
                booking_name = session.get("patient_name") or "Valued Patient"
                booking_phone = session.get("patient_phone") or "555-0100"

                res = await self.execute_tool_call("book_appointment", {
                    "patient_name": booking_name,
                    "patient_phone": booking_phone,
                    "doctor_name_or_id": booking_doc,
                    "appointment_time": booking_slot,
                    "appointment_date": session.get("date", "Tomorrow")
                })
                tool_events.append({
                    "tool": "book_appointment", 
                    "args": {
                        "patient_name": booking_name, 
                        "patient_phone": booking_phone, 
                        "doctor_name_or_id": booking_doc, 
                        "appointment_time": booking_slot
                    }, 
                    "result": res
                })
                session["stage"] = "confirmed"
                if res.get("success"):
                    final_text = f"Appointment #{res.get('appointment_id')} confirmed for {booking_name} with {res.get('doctor_name')} at {booking_slot} Tomorrow. We look forward to seeing you!"
                else:
                    final_text = f"Unable to complete booking: {res.get('error')}"
            else:
                # User might be correcting phone number
                new_phone = extract_caller_phone(user_message)
                if new_phone:
                    session["patient_phone"] = new_phone
                    final_text = f"Got it. I have updated your phone number to {new_phone}. Can you confirm that this is correct?"
                else:
                    final_text = f"Please confirm: I have your phone number as {session.get('patient_phone')}. Can you confirm that this is correct to complete the booking?"

        # -------------------------------------------------------------
        # BRANCH C: User Selected a Slot (e.g. "I want the 9:00 AM slot")
        # -------------------------------------------------------------
        elif extract_time_slot(user_message):
            selected_slot = extract_time_slot(user_message)
            session["slot"] = selected_slot
            session["doctor"] = current_doc

            extracted_name = extract_patient_name(user_message)
            extracted_phone = extract_caller_phone(user_message)

            if extracted_name: session["patient_name"] = extracted_name
            if extracted_phone: session["patient_phone"] = extracted_phone

            # Both details provided upfront
            if session.get("patient_name") and session.get("patient_phone"):
                session["stage"] = "awaiting_confirmation"
                final_text = (
                    f"Thank you {session['patient_name']}. I have your phone number as {session['patient_phone']} "
                    f"for your {selected_slot} appointment with {current_doc} Tomorrow. Can you confirm that is correct?"
                )
            elif session.get("patient_name"):
                session["stage"] = "awaiting_details"
                final_text = f"I have reserved {selected_slot} with {current_doc} for {session['patient_name']}. What is your contact phone number to confirm the booking?"
            elif session.get("patient_phone"):
                session["stage"] = "awaiting_details"
                final_text = f"I have your phone as {session['patient_phone']} for {selected_slot} with {current_doc}. May I have your full legal name to confirm the booking?"
            else:
                session["stage"] = "awaiting_details"
                final_text = (
                    f"I have selected the {selected_slot} slot Tomorrow with {current_doc}. "
                    "May I have your full name and contact phone number to proceed with booking?"
                )

        # -------------------------------------------------------------
        # BRANCH D: Awaiting Patient Details (Name/Phone)
        # -------------------------------------------------------------
        elif session.get("stage") == "awaiting_details":
            extracted_name = extract_patient_name(user_message)
            extracted_phone = extract_caller_phone(user_message)

            if extracted_name: session["patient_name"] = extracted_name
            if extracted_phone: session["patient_phone"] = extracted_phone

            if session.get("patient_name") and session.get("patient_phone"):
                session["stage"] = "awaiting_confirmation"
                final_text = (
                    f"Thank you {session['patient_name']}. I have your phone number as {session['patient_phone']} "
                    f"for your {session['slot']} appointment with {current_doc} Tomorrow. Can you confirm that is correct?"
                )
            elif session.get("patient_name"):
                final_text = f"Thank you {session['patient_name']}. What is your contact phone number to confirm the booking?"
            elif session.get("patient_phone"):
                final_text = f"Thank you. May I have your full legal name to complete the reservation?"
            else:
                final_text = f"Please provide your full legal name and contact phone number to confirm your {session.get('slot')} appointment with {current_doc}."

        # -------------------------------------------------------------
        # BRANCH E: Availability Inquiry (No slot selected yet)
        # -------------------------------------------------------------
        elif any(k in msg_lower for k in ("availab", "slot", "doctor", "free", "schedule", "when", "time")):
            avail = await self.execute_tool_call("check_doctor_availability", {"doctor_name_or_id": current_doc, "date": "Tomorrow"})
            tool_events.append({"tool": "check_doctor_availability", "args": {"doctor_name_or_id": current_doc, "date": "Tomorrow"}, "result": avail})
            slots = avail.get("available_slots", [])
            session["doctor"] = current_doc
            session["stage"] = "slot_selection"
            if slots:
                final_text = f"{current_doc} ({avail.get('department')}) has {len(slots)} open slot(s) Tomorrow: {', '.join(slots)}. Which time slot works best for you?"
            else:
                final_text = f"{current_doc} currently has no open slots Tomorrow."

        # -------------------------------------------------------------
        # BRANCH F: General Greeting / Default
        # -------------------------------------------------------------
        else:
            final_text = (
                "Welcome to Nexo Clinic. I can check doctor schedules, book an appointment, or cancel an existing booking. "
                "Which doctor or specialty would you like to inquire about?"
            )

        return {
            "response_text": final_text,
            "tool_events": tool_events,
            "conversation_history": conversation_history + [
                {"role": "user", "parts": [{"text": user_message}]},
                {"role": "model", "parts": [{"text": final_text}]}
            ]
        }


# Singleton pipeline instance
voice_pipeline = VoicePipeline()
