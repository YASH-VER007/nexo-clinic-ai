# Nexo Clinic AI — 3-Minute Video Demo Script

**Project**: Nexo Clinic AI — Autonomous Healthcare Voice Appointment Concierge  
**Target Duration**: ~2 minutes 45 seconds  
**Presenter**: Engineering Intern / Project Author  
**Theme**: Healthcare SaaS (Dark Navy `#070b14` + Teal `#14b8a6`)

---

## Scene 1: Introduction & Dashboard Overview (0:00 – 0:30)

### Visual:
- Full screen capture of the Nexo Clinic AI web application on `http://localhost:5173`.
- Highlight the dark navy aesthetic, teal glowing accents, and left sidebar navigation.
- Cursor hovers over the 4 stats cards: **Active Doctors (5)**, **Total Appointments**, **Confirmed Status**, and **Voice Pipeline (Pipecat + ElevenLabs + Gemini)**.

### Narration:
> *"Hello everyone! Welcome to Nexo Clinic AI, an autonomous, full-stack voice appointment assistant designed for modern healthcare practices.*
> 
> *Our tech stack combines a high-performance React and Vite frontend with TypeScript, a modular Python FastAPI backend, asynchronous SQLite persistence, and a real-time voice pipeline integrating ElevenLabs STT/TTS and Google Gemini for clinical tool execution.*
> 
> *Here on the operations dashboard, you can see our real-time clinic telemetry, physician schedules, and live appointments, all synchronized dynamically with our backend database."*

---

## Scene 2: Voice AI Setup & Availability Check (0:30 – 1:05)

### Visual:
- Click the **Voice AI** tab in the sidebar.
- Show the visual pulsing sphere, call controls, and empty transcript window.
- Click **"Connect Call"** (or click the glowing sphere). The status pill switches to *"In Call"*, timer begins ticking `00:01, 00:02...`.
- Click **"Speak Now"** (sphere pulses red in recording mode), say into the microphone:  
  *"What are the available slots for Dr. Sarah Jenkins tomorrow?"*
- Click **"Send Voice"** (or click sphere to finish utterance).
- Show waveform activating, status transitioning: `listening` → `transcribing` → `thinking` → `speaking`.
- Assistant responds:  
  *"Dr. Sarah Jenkins (Cardiology) has 4 open slot(s) Tomorrow: 09:00 AM, 10:30 AM, 01:30 PM, 03:45 PM. Which time slot works best for you?"*
- Point to the **Tool Execution Banner** showing `check_doctor_availability` executed live against SQLite.

### Narration:
> *"Let's test the voice assistant. I'll connect the call and ask for Dr. Sarah Jenkins' availability.*
> 
> *The browser captures audio via MediaRecorder, streams it over WebSocket to our FastAPI backend, where ElevenLabs transcribes it, and Gemini invokes our real SQLite availability tool.*
> 
> *Notice that Dr. Jenkins' real unbooked slots are returned instantly and voiced back to us."*

---

## Scene 3: Slot Selection & Mandatory Phone Confirmation Protocol (1:05 – 1:45)

### Visual:
- Click **"Speak Now"**, say:  
  *"I want the 10:30 AM slot."*
- Click **"Send Voice"**.
- Assistant responds:  
  *"I have selected the 10:30 AM slot Tomorrow with Dr. Sarah Jenkins. May I have your full name and contact phone number to proceed with booking?"*
  *(Highlight that it does NOT repeat the availability list; it preserves doctor & slot in session state).*
- Click **"Speak Now"**, say:  
  *"My name is Claire Bennett and my phone number is 555-345-6789."*
- Assistant responds:  
  *"Thank you Claire Bennett. I have your phone number as 555-345-6789 for your 10:30 AM appointment with Dr. Sarah Jenkins Tomorrow. Can you confirm that is correct?"*
- Click **"Speak Now"**, say:  
  *"Yes, that is correct."*
- Assistant confirms:  
  *"Appointment #16 confirmed for Claire Bennett with Dr. Sarah Jenkins at 10:30 AM Tomorrow. We look forward to seeing you!"*
- Tool banner highlights `book_appointment` executed with status `confirmed`.

### Narration:
> *"Now observe our multi-turn booking state machine. When I select 10:30 AM, the assistant locks in the slot and asks for my details.*
> 
> *When I provide my name and phone, our mandatory clinical confirmation protocol kicks in: the assistant repeats my phone number explicitly before booking.*
> 
> *Only when I say 'Yes, that is correct' does it execute `book_appointment` against SQLite."*

---

## Scene 4: Real-Time Dashboard Sync & Double-Booking Prevention (1:45 – 2:15)

### Visual:
- Navigate back to the **Appointments** tab.
- Show Appointment #16 for **Claire Bennett** with **Dr. Sarah Jenkins** at **10:30 AM** displayed at the top of the table with a green *"Confirmed"* badge.
- Open the **Doctors** tab: Dr. Sarah Jenkins' available slots now show `10:30 AM` is booked and no longer available.
- Attempt a quick manual booking on the Dashboard for Dr. Sarah Jenkins at `10:30 AM`.
- An error banner immediately appears:  
  `Slot '10:30 AM' on 'Tomorrow' with Dr. Sarah Jenkins is already booked (HTTP 409 Conflict)`.

### Narration:
> *"Switching to the Appointments view, Claire's booking appears immediately—no page reload required.*
> 
> *In the Doctors directory, 10:30 AM has been removed from available slots. If another patient or staff member attempts to double-book this same slot, our system prevents the collision with an HTTP 409 Conflict error."*

---

## Scene 5: Caller-Phone Verified Cancellation & Slot Recovery (2:15 – 2:45)

### Visual:
- In the Appointments table, locate Claire Bennett's appointment.
- Click the red **"Cancel"** button. The phone verification modal pops up.
- Enter a wrong phone: `555-000-1111` and click *"Confirm Cancellation"*.  
  Red alert displays: `Unauthorized: Caller phone number does not match appointment record (HTTP 403 Forbidden)`.
- Correct the phone number to `555-345-6789` and click *"Confirm Cancellation"*.
- Green alert displays: `Appointment successfully cancelled`.
- The status badge updates to gray *"Cancelled"*.
- Re-check Dr. Jenkins' availability: `10:30 AM` is immediately restored to available slots.

### Narration:
> *"Security is essential in healthcare. When cancelling an appointment, the system requires the caller's confirmed phone number on file. A mismatched number returns a 403 Forbidden, protecting patient records from unauthorized tampering.*
> 
> *Once verified with the correct phone, the appointment is marked cancelled in SQLite, and the 10:30 AM slot is instantly freed and returned to the doctor's schedule for other patients."*

---

## Scene 6: Conclusion (2:45 – 2:55)

### Visual:
- Return to the high-level Dashboard overview showing updated metrics.
- Show developer tools or terminal with clean passing tests and active WebSocket session.

### Narration:
> *"In summary, Nexo Clinic AI delivers an enterprise-grade, voice-first appointment solution with conversational state preservation, verified security protocols, and zero simulation.*
> 
> *Thank you for watching, and thank you to the review team for this opportunity!"*
