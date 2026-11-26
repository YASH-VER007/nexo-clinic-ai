import { useState, useEffect, useRef } from 'react';
import { 
  LayoutDashboard,
  Stethoscope,
  Calendar,
  Mic,
  MicOff,
  Volume2,
  VolumeX,
  PhoneOff,
  Clock,
  Sparkles,
  CheckCircle2,
  RefreshCw,
  Plus,
  AlertCircle,
  Send,
  Wrench,
  Search,
  X,
  PhoneCall,
  DollarSign,
  Award
} from 'lucide-react';
import { Appointment, Doctor, DoctorAvailability, SystemHealth } from './types';
import { 
  fetchHealth, 
  fetchAppointments, 
  fetchDoctors, 
  fetchDoctorAvailability, 
  createAppointment,
  cancelAppointmentApi
} from './services/api';

type TabType = 'dashboard' | 'doctors' | 'appointments' | 'voice';

export default function App() {
  const [activeTab, setActiveTab] = useState<TabType>('dashboard');
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [backendConnected, setBackendConnected] = useState<boolean>(false);
  const [loadingHealth, setLoadingHealth] = useState<boolean>(true);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  
  // Doctor & Booking state
  const [selectedDoctorId, setSelectedDoctorId] = useState<number>(1);
  const [doctorAvailability, setDoctorAvailability] = useState<DoctorAvailability | null>(null);
  const [bookingLoading, setBookingLoading] = useState<boolean>(false);
  const [bookingSuccessMsg, setBookingSuccessMsg] = useState<string | null>(null);
  const [bookingError, setBookingError] = useState<string | null>(null);
  const [newPatientName, setNewPatientName] = useState<string>('Alex Johnson');
  const [newPatientPhone, setNewPatientPhone] = useState<string>('+1 (555) 234-5678');
  const [selectedSlot, setSelectedSlot] = useState<string>('09:00 AM');

  // Appointment table search & filtering
  const [appointmentSearch, setAppointmentSearch] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('all');

  // Cancel Appointment Modal state
  const [cancelModalOpen, setCancelModalOpen] = useState<boolean>(false);
  const [cancellingAppt, setCancellingAppt] = useState<Appointment | null>(null);
  const [callerPhoneInput, setCallerPhoneInput] = useState<string>('');
  const [cancelReasonInput, setCancelReasonInput] = useState<string>('Patient requested rescheduling');
  const [cancelLoading, setCancelLoading] = useState<boolean>(false);
  const [cancelFeedback, setCancelFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Voice AI Call State
  const [isVoiceActive, setIsVoiceActive] = useState<boolean>(false);
  const [voiceStatus, setVoiceStatus] = useState<'idle' | 'listening' | 'transcribing' | 'thinking' | 'synthesizing' | 'speaking'>('idle');
  const [isMuted, setIsMuted] = useState<boolean>(false);
  const [isSpeakerMuted, setIsSpeakerMuted] = useState<boolean>(false);
  const [isRecording, setIsRecording] = useState<boolean>(false);
  const [callDuration, setCallDuration] = useState<number>(0);
  const [textInput, setTextInput] = useState<string>('');
  const [lastExecutedTool, setLastExecutedTool] = useState<{ tool: string; result: any } | null>(null);
  const [transcript, setTranscript] = useState<Array<{ sender: 'patient' | 'assistant'; text: string }>>([
    {
      sender: 'assistant',
      text: "Hello! Welcome to Nexo Clinic. I am your autonomous AI voice concierge powered by Gemini and ElevenLabs. How can I assist you with your appointment today?"
    }
  ]);

  // Audio & WebSocket Refs
  const wsRef = useRef<WebSocket | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const currentAudioRef = useRef<HTMLAudioElement | null>(null);
  const hasReceivedAudioRef = useRef<boolean>(false);
  const timerIntervalRef = useRef<number | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  // Load backend data
  const loadData = async () => {
    setLoadingHealth(true);
    try {
      const healthData = await fetchHealth();
      setHealth(healthData);
      setBackendConnected(true);
      
      const [appts, docs] = await Promise.all([
        fetchAppointments().catch(() => []),
        fetchDoctors().catch(() => [])
      ]);
      setAppointments(appts);
      setDoctors(docs);

      if (docs.length > 0) {
        const initialDocId = docs[0].id;
        setSelectedDoctorId(initialDocId);
        loadAvailability(initialDocId);
      }
    } catch {
      setBackendConnected(false);
    } finally {
      setLoadingHealth(false);
    }
  };

  const loadAvailability = async (docId: number) => {
    try {
      const avail = await fetchDoctorAvailability(docId, "Tomorrow");
      setDoctorAvailability(avail);
      if (avail.available_slots.length > 0) {
        setSelectedSlot(avail.available_slots[0]);
      }
    } catch (err) {
      console.error("Failed to load doctor availability", err);
    }
  };

  useEffect(() => {
    loadData();
    return () => {
      disconnectVoiceCall();
    };
  }, []);

  // Call timer logic
  useEffect(() => {
    if (isVoiceActive) {
      timerIntervalRef.current = window.setInterval(() => {
        setCallDuration(prev => prev + 1);
      }, 1000);
    } else {
      if (timerIntervalRef.current) {
        clearInterval(timerIntervalRef.current);
        timerIntervalRef.current = null;
      }
      setCallDuration(0);
    }
    return () => {
      if (timerIntervalRef.current) clearInterval(timerIntervalRef.current);
    };
  }, [isVoiceActive]);

  const formatTimer = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  };

  const handleDoctorChange = (docId: number) => {
    setSelectedDoctorId(docId);
    loadAvailability(docId);
  };

  // -------------------------------------------------------------
  // Voice AI WebSocket & Audio Controller
  // -------------------------------------------------------------
  const connectVoiceCall = () => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) return;

    const apiBase = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';
    const wsProto = apiBase.startsWith('https') ? 'wss:' : 'ws:';
    const host = apiBase.replace(/^https?:\/\//, '');
    const wsUrl = `${wsProto}//${host}/api/voice/ws`;

    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      setIsVoiceActive(true);
      setVoiceStatus('idle');
      startRecordingUtterance();
    };

    ws.onmessage = async (event) => {
      try {
        const data = JSON.parse(event.data);

        if (data.type === "transcript") {
          setTranscript(prev => [
            ...prev,
            { sender: data.role === 'user' ? 'patient' : 'assistant', text: data.text }
          ]);

          // Speaker Web Speech fallback if no ElevenLabs binary audio is streamed
          if (data.role === 'assistant' && !isSpeakerMuted) {
            hasReceivedAudioRef.current = false;
            setTimeout(() => {
              if (!hasReceivedAudioRef.current && 'speechSynthesis' in window) {
                window.speechSynthesis.cancel();
                const utter = new SpeechSynthesisUtterance(data.text);
                utter.rate = 1.0;
                utter.onstart = () => setVoiceStatus('speaking');
                utter.onend = () => {
                  setVoiceStatus('idle');
                };
                window.speechSynthesis.speak(utter);
              }
            }, 300);
          }
        } else if (data.type === "tool_executed") {
          setLastExecutedTool({ tool: data.tool, result: data.result });
          loadData();
        } else if (data.type === "audio") {
          hasReceivedAudioRef.current = true;
          if ('speechSynthesis' in window) {
            window.speechSynthesis.cancel();
          }
          setVoiceStatus('speaking');
          if (currentAudioRef.current) {
            currentAudioRef.current.pause();
          }
          if (!isSpeakerMuted) {
            const audio = new Audio(`data:${data.format || 'audio/mpeg'};base64,${data.audio}`);
            currentAudioRef.current = audio;
            audio.onended = () => {
              setVoiceStatus('idle');
            };
            audio.play().catch(err => console.warn("Audio playback prevented by browser:", err));
          }
        } else if (data.type === "status") {
          setVoiceStatus(data.state);
        }
      } catch (e) {
        console.error("Error parsing WebSocket event:", e);
      }
    };

    ws.onclose = () => {
      disconnectVoiceCall();
    };

    ws.onerror = (err) => {
      console.error("WebSocket connection error:", err);
      disconnectVoiceCall();
    };
  };

  const startRecordingUtterance = async () => {
    try {
      if (!streamRef.current || !streamRef.current.active) {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        streamRef.current = stream;
      }
      audioChunksRef.current = [];
      const options = typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported('audio/webm') 
        ? { mimeType: 'audio/webm' } 
        : undefined;

      const recorder = new MediaRecorder(streamRef.current, options);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      recorder.onstop = async () => {
        setIsRecording(false);
        if (audioChunksRef.current.length > 0 && !isMuted) {
          const audioBlob = new Blob(audioChunksRef.current, { type: options?.mimeType || 'audio/webm' });
          audioChunksRef.current = [];
          
          const reader = new FileReader();
          reader.readAsDataURL(audioBlob);
          reader.onloadend = () => {
            const base64Data = (reader.result as string).split(',')[1];
            if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
              setVoiceStatus('transcribing');
              wsRef.current.send(JSON.stringify({
                type: "audio",
                audio: base64Data,
                content_type: options?.mimeType || "audio/webm"
              }));
            }
          };
        }
      };

      recorder.start();
      setIsRecording(true);
      setVoiceStatus('listening');
    } catch (err) {
      console.warn("Microphone access could not be acquired:", err);
    }
  };

  const stopAndSendRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state === 'recording') {
      mediaRecorderRef.current.stop();
    }
  };

  const toggleMute = () => {
    if (streamRef.current) {
      streamRef.current.getAudioTracks().forEach(track => {
        track.enabled = !track.enabled;
      });
      setIsMuted(prev => !prev);
    }
  };

  const toggleSpeakerMute = () => {
    setIsSpeakerMuted(prev => {
      const next = !prev;
      if (next) {
        if ('speechSynthesis' in window) window.speechSynthesis.cancel();
        if (currentAudioRef.current) currentAudioRef.current.pause();
      }
      return next;
    });
  };

  const disconnectVoiceCall = () => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop();
      mediaRecorderRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(track => track.stop());
      streamRef.current = null;
    }
    if (currentAudioRef.current) {
      currentAudioRef.current.pause();
      currentAudioRef.current = null;
    }
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    setIsVoiceActive(false);
    setIsRecording(false);
    setIsMuted(false);
    setVoiceStatus('idle');
  };

  const handleSendTextMessage = () => {
    if (!textInput.trim()) return;
    const msg = textInput.trim();
    setTextInput('');

    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
      connectVoiceCall();
    }

    setTranscript(prev => [...prev, { sender: 'patient', text: msg }]);

    setTimeout(() => {
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: "text", text: msg }));
      }
    }, 200);
  };

  // -------------------------------------------------------------
  // Quick Appointment Booking
  // -------------------------------------------------------------
  const handleQuickBook = async () => {
    setBookingLoading(true);
    setBookingError(null);
    setBookingSuccessMsg(null);
    try {
      const selectedDoc = doctors.find(d => d.id === selectedDoctorId);
      const created = await createAppointment({
        patient_name: newPatientName,
        patient_phone: newPatientPhone,
        doctor_id: selectedDoctorId,
        doctor_name: selectedDoc?.name,
        department: selectedDoc?.department,
        appointment_date: "Tomorrow",
        appointment_time: selectedSlot,
        symptoms: "Patient consult booked via Nexo Clinic interface",
        notes: "Confirmed through Nexo Clinic Dashboard"
      });
      
      setBookingSuccessMsg(`Appointment #${created.id} confirmed for ${created.patient_name} with ${created.doctor_name} at ${created.appointment_time}!`);
      const updated = await fetchAppointments();
      setAppointments(updated);
      await loadAvailability(selectedDoctorId);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Error booking appointment.";
      setBookingError(msg);
    } finally {
      setBookingLoading(false);
    }
  };

  // -------------------------------------------------------------
  // Cancel Appointment Modal Action
  // -------------------------------------------------------------
  const openCancelModal = (appt: Appointment) => {
    setCancellingAppt(appt);
    setCallerPhoneInput(appt.patient_phone || '');
    setCancelFeedback(null);
    setCancelModalOpen(true);
  };

  const handleConfirmCancel = async () => {
    if (!cancellingAppt) return;
    setCancelLoading(true);
    setCancelFeedback(null);
    try {
      const res = await cancelAppointmentApi(cancellingAppt.id, callerPhoneInput.trim(), cancelReasonInput.trim());
      setCancelFeedback({ type: 'success', message: res.message });
      // Refresh real appointments in SQLite
      loadData();
      setTimeout(() => {
        setCancelModalOpen(false);
        setCancellingAppt(null);
      }, 1500);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to cancel appointment.";
      setCancelFeedback({ type: 'error', message: msg });
    } finally {
      setCancelLoading(false);
    }
  };

  // Filtered Appointments
  const filteredAppointments = appointments.filter(appt => {
    const matchesSearch = 
      appt.patient_name.toLowerCase().includes(appointmentSearch.toLowerCase()) ||
      appt.doctor_name.toLowerCase().includes(appointmentSearch.toLowerCase()) ||
      appt.department.toLowerCase().includes(appointmentSearch.toLowerCase()) ||
      appt.patient_phone.includes(appointmentSearch);
    const matchesStatus = statusFilter === 'all' || appt.status.toLowerCase() === statusFilter.toLowerCase();
    return matchesSearch && matchesStatus;
  });

  const confirmedCount = appointments.filter(a => a.status === 'confirmed').length;
  const cancelledCount = appointments.filter(a => a.status === 'cancelled').length;

  return (
    <div style={{ display: 'flex', minHeight: '100vh', backgroundColor: 'var(--bg-deep)' }}>
      
      {/* ========================================================= */}
      {/* LEFT SIDEBAR NAVIGATION */}
      {/* ========================================================= */}
      <aside style={{ 
        width: '260px', 
        background: 'var(--bg-sidebar)', 
        borderRight: '1px solid var(--border-subtle)',
        display: 'flex',
        flexDirection: 'column',
        padding: '24px 16px',
        flexShrink: 0
      }}>
        {/* Brand */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', padding: '0 8px', marginBottom: '32px' }}>
          <div style={{ 
            width: '40px', 
            height: '40px', 
            borderRadius: '12px', 
            background: 'linear-gradient(135deg, #14b8a6, #0284c7)', 
            display: 'flex', 
            alignItems: 'center', 
            justifyContent: 'center',
            boxShadow: '0 0 20px rgba(20, 184, 166, 0.4)'
          }}>
            <Stethoscope size={22} color="#ffffff" />
          </div>
          <div>
            <div style={{ fontSize: '1.15rem', fontWeight: 700, letterSpacing: '-0.02em', color: '#ffffff' }}>
              Nexo Clinic <span style={{ color: 'var(--teal-primary)' }}>AI</span>
            </div>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>
              Autonomous Healthcare SaaS
            </div>
          </div>
        </div>

        {/* Navigation Items */}
        <nav style={{ display: 'flex', flexDirection: 'column', gap: '6px', flex: 1 }}>
          <button 
            onClick={() => setActiveTab('dashboard')}
            className={`nav-btn ${activeTab === 'dashboard' ? 'active' : ''}`}
          >
            <LayoutDashboard size={18} />
            <span>Dashboard</span>
          </button>

          <button 
            onClick={() => setActiveTab('doctors')}
            className={`nav-btn ${activeTab === 'doctors' ? 'active' : ''}`}
          >
            <Stethoscope size={18} />
            <span>Doctors</span>
            <span style={{ 
              marginLeft: 'auto', 
              fontSize: '0.7rem', 
              padding: '1px 6px', 
              borderRadius: '9999px', 
              background: 'rgba(255, 255, 255, 0.08)' 
            }}>
              {doctors.length}
            </span>
          </button>

          <button 
            onClick={() => setActiveTab('appointments')}
            className={`nav-btn ${activeTab === 'appointments' ? 'active' : ''}`}
          >
            <Calendar size={18} />
            <span>Appointments</span>
            <span style={{ 
              marginLeft: 'auto', 
              fontSize: '0.7rem', 
              padding: '1px 6px', 
              borderRadius: '9999px', 
              background: 'rgba(20, 184, 166, 0.15)',
              color: 'var(--teal-light)'
            }}>
              {appointments.length}
            </span>
          </button>

          <button 
            onClick={() => setActiveTab('voice')}
            className={`nav-btn ${activeTab === 'voice' ? 'active' : ''}`}
          >
            <Mic size={18} />
            <span>Voice AI</span>
            {isVoiceActive && (
              <span style={{
                marginLeft: 'auto',
                width: '8px',
                height: '8px',
                borderRadius: '50%',
                background: '#10b981',
                boxShadow: '0 0 10px #10b981'
              }} />
            )}
          </button>
        </nav>

        {/* Backend & Voice Status in Sidebar Footer */}
        <div style={{ 
          background: 'rgba(14, 23, 38, 0.7)', 
          border: '1px solid var(--border-subtle)', 
          borderRadius: '12px', 
          padding: '14px',
          marginTop: 'auto'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '8px' }}>
            <span style={{ fontSize: '0.72rem', textTransform: 'uppercase', color: 'var(--text-dim)', fontWeight: 600 }}>System State</span>
            <span style={{ 
              fontSize: '0.68rem', 
              color: backendConnected ? '#34d399' : '#f87171',
              display: 'flex',
              alignItems: 'center',
              gap: '4px'
            }}>
              <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: backendConnected ? '#10b981' : '#ef4444' }} />
              {backendConnected ? 'FastAPI Online' : 'Offline'}
            </span>
          </div>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
            Pipecat &bull; ElevenLabs &bull; Gemini
          </div>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim)', marginTop: '2px' }}>
            SQLite: <code>{health?.database ? `${health.database.type} (${health.database.status})` : 'nexo_clinic.db'}</code>
          </div>
        </div>
      </aside>

      {/* ========================================================= */}
      {/* MAIN CONTENT AREA */}
      {/* ========================================================= */}
      <main style={{ flex: 1, overflowY: 'auto', padding: '28px 36px 60px' }}>
        
        {/* Header Bar */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '28px' }}>
          <div>
            <h2 style={{ fontSize: '1.6rem', fontWeight: 700, letterSpacing: '-0.02em', color: '#ffffff' }}>
              {activeTab === 'dashboard' && 'Healthcare Operations Dashboard'}
              {activeTab === 'doctors' && 'Physicians & Specialties Directory'}
              {activeTab === 'appointments' && 'Patient Appointments Manager'}
              {activeTab === 'voice' && 'Autonomous AI Voice Concierge'}
            </h2>
            <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: '2px' }}>
              {activeTab === 'dashboard' && 'Real-time overview of clinic appointments, doctors, and voice AI scheduler'}
              {activeTab === 'doctors' && '5 active specialists with persistent slot availability'}
              {activeTab === 'appointments' && 'Live records stored in SQLite with caller phone-verified cancellation'}
              {activeTab === 'voice' && 'Bidirectional voice session via WebSocket with real tool execution'}
            </p>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <button 
              onClick={loadData}
              className="btn-secondary"
              title="Refresh SQLite Data"
            >
              <RefreshCw size={14} className={loadingHealth ? 'animate-spin' : ''} />
              <span>Refresh</span>
            </button>
            <button 
              onClick={() => {
                setActiveTab('voice');
                if (!isVoiceActive) connectVoiceCall();
              }}
              className="btn-primary"
            >
              <PhoneCall size={15} />
              <span>{isVoiceActive ? 'In Voice Call' : 'Start Voice Call'}</span>
            </button>
          </div>
        </div>

        {/* Global Notifications: Last Executed Tool or Booking Success */}
        {lastExecutedTool && (
          <div style={{
            background: 'linear-gradient(135deg, rgba(20, 184, 166, 0.15) 0%, rgba(6, 182, 212, 0.08) 100%)',
            border: '1px solid var(--border-active)',
            borderRadius: '12px',
            padding: '12px 18px',
            marginBottom: '24px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between'
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <div style={{ padding: '6px', borderRadius: '8px', background: 'rgba(20, 184, 166, 0.2)' }}>
                <Wrench size={16} color="var(--teal-light)" />
              </div>
              <div>
                <span style={{ fontSize: '0.84rem', fontWeight: 600, color: '#fff' }}>
                  Voice AI Executed Tool: <code style={{ color: 'var(--teal-light)' }}>{lastExecutedTool.tool}</code>
                </span>
                <p style={{ fontSize: '0.76rem', color: 'var(--text-muted)', marginTop: '1px' }}>
                  {JSON.stringify(lastExecutedTool.result)}
                </p>
              </div>
            </div>
            <button 
              onClick={() => setLastExecutedTool(null)}
              style={{ background: 'transparent', border: 'none', color: 'var(--text-dim)', cursor: 'pointer' }}
            >
              <X size={16} />
            </button>
          </div>
        )}

        {bookingSuccessMsg && (
          <div style={{
            background: 'rgba(16, 185, 129, 0.12)',
            border: '1px solid rgba(16, 185, 129, 0.3)',
            borderRadius: '12px',
            padding: '12px 18px',
            marginBottom: '24px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            color: '#34d399'
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <CheckCircle2 size={18} />
              <span style={{ fontSize: '0.85rem', fontWeight: 500 }}>{bookingSuccessMsg}</span>
            </div>
            <button 
              onClick={() => setBookingSuccessMsg(null)}
              style={{ background: 'transparent', border: 'none', color: 'inherit', cursor: 'pointer' }}
            >
              <X size={16} />
            </button>
          </div>
        )}

        {/* ========================================================= */}
        {/* TAB 1: DASHBOARD OVERVIEW */}
        {/* ========================================================= */}
        {activeTab === 'dashboard' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '28px' }}>
            {/* Stats Cards Grid */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '18px' }}>
              
              <div className="glass-panel" style={{ padding: '20px' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <span style={{ fontSize: '0.76rem', color: 'var(--text-dim)', fontWeight: 600, textTransform: 'uppercase' }}>Active Doctors</span>
                  <div style={{ padding: '8px', borderRadius: '10px', background: 'rgba(20, 184, 166, 0.12)', color: 'var(--teal-light)' }}>
                    <Stethoscope size={18} />
                  </div>
                </div>
                <div style={{ fontSize: '1.8rem', fontWeight: 700, color: '#fff', marginTop: '10px' }}>
                  {doctors.length}
                </div>
                <div style={{ fontSize: '0.74rem', color: 'var(--text-dim)', marginTop: '4px' }}>
                  5 specialties seeded in SQLite
                </div>
              </div>

              <div className="glass-panel" style={{ padding: '20px' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <span style={{ fontSize: '0.76rem', color: 'var(--text-dim)', fontWeight: 600, textTransform: 'uppercase' }}>Total Appointments</span>
                  <div style={{ padding: '8px', borderRadius: '10px', background: 'rgba(6, 182, 212, 0.12)', color: '#38bdf8' }}>
                    <Calendar size={18} />
                  </div>
                </div>
                <div style={{ fontSize: '1.8rem', fontWeight: 700, color: '#fff', marginTop: '10px' }}>
                  {appointments.length}
                </div>
                <div style={{ fontSize: '0.74rem', color: 'var(--text-dim)', marginTop: '4px' }}>
                  Retained persistently in <code>nexo_clinic.db</code>
                </div>
              </div>

              <div className="glass-panel" style={{ padding: '20px' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <span style={{ fontSize: '0.76rem', color: 'var(--text-dim)', fontWeight: 600, textTransform: 'uppercase' }}>Confirmed</span>
                  <div style={{ padding: '8px', borderRadius: '10px', background: 'rgba(16, 185, 129, 0.12)', color: '#34d399' }}>
                    <CheckCircle2 size={18} />
                  </div>
                </div>
                <div style={{ fontSize: '1.8rem', fontWeight: 700, color: '#34d399', marginTop: '10px' }}>
                  {confirmedCount}
                </div>
                <div style={{ fontSize: '0.74rem', color: 'var(--text-dim)', marginTop: '4px' }}>
                  {cancelledCount} cancelled appointments
                </div>
              </div>

              <div className="glass-panel" style={{ padding: '20px' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <span style={{ fontSize: '0.76rem', color: 'var(--text-dim)', fontWeight: 600, textTransform: 'uppercase' }}>Voice Pipeline</span>
                  <div style={{ padding: '8px', borderRadius: '10px', background: 'rgba(168, 85, 247, 0.12)', color: '#c084fc' }}>
                    <Mic size={18} />
                  </div>
                </div>
                <div style={{ fontSize: '1.25rem', fontWeight: 700, color: '#fff', marginTop: '14px' }}>
                  Pipecat + Gemini
                </div>
                <div style={{ fontSize: '0.74rem', color: 'var(--text-dim)', marginTop: '4px' }}>
                  ElevenLabs Scribe & Turbo TTS
                </div>
              </div>

            </div>

            {/* Quick Consultation Booking Panel & Overview */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: '24px' }}>
              
              {/* Manual Booking Card */}
              <div className="glass-panel" style={{ padding: '24px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '14px' }}>
                  <Calendar size={18} color="var(--teal-primary)" />
                  <h3 style={{ fontSize: '1.05rem', fontWeight: 600 }}>Quick Schedule Appointment</h3>
                </div>

                {bookingError && (
                  <div style={{
                    background: 'rgba(239, 68, 68, 0.12)',
                    border: '1px solid rgba(239, 68, 68, 0.3)',
                    borderRadius: '8px',
                    padding: '8px 12px',
                    marginBottom: '14px',
                    fontSize: '0.78rem',
                    color: '#f87171',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '6px'
                  }}>
                    <AlertCircle size={14} />
                    {bookingError}
                  </div>
                )}

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '12px' }}>
                  <div>
                    <label style={{ fontSize: '0.72rem', color: 'var(--text-dim)', textTransform: 'uppercase' }}>Select Doctor</label>
                    <select 
                      value={selectedDoctorId}
                      onChange={(e) => handleDoctorChange(Number(e.target.value))}
                      style={{
                        width: '100%',
                        padding: '9px 10px',
                        borderRadius: '8px',
                        background: '#070b14',
                        border: '1px solid var(--border-subtle)',
                        color: '#fff',
                        fontSize: '0.82rem',
                        marginTop: '4px',
                        outline: 'none'
                      }}
                    >
                      {doctors.map(d => (
                        <option key={d.id} value={d.id}>{d.name} ({d.department})</option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label style={{ fontSize: '0.72rem', color: 'var(--text-dim)', textTransform: 'uppercase' }}>Available Slot (Tomorrow)</label>
                    <select 
                      value={selectedSlot}
                      onChange={(e) => setSelectedSlot(e.target.value)}
                      style={{
                        width: '100%',
                        padding: '9px 10px',
                        borderRadius: '8px',
                        background: '#070b14',
                        border: '1px solid var(--border-subtle)',
                        color: '#fff',
                        fontSize: '0.82rem',
                        marginTop: '4px',
                        outline: 'none'
                      }}
                    >
                      {doctorAvailability?.available_slots && doctorAvailability.available_slots.length > 0 ? (
                        doctorAvailability.available_slots.map(s => <option key={s} value={s}>{s}</option>)
                      ) : (
                        <option value="" disabled>No slots available</option>
                      )}
                    </select>
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '16px' }}>
                  <div>
                    <label style={{ fontSize: '0.72rem', color: 'var(--text-dim)', textTransform: 'uppercase' }}>Patient Name</label>
                    <input 
                      type="text" 
                      value={newPatientName}
                      onChange={(e) => setNewPatientName(e.target.value)}
                      style={{
                        width: '100%',
                        padding: '9px 12px',
                        borderRadius: '8px',
                        background: 'rgba(7, 11, 20, 0.8)',
                        border: '1px solid var(--border-subtle)',
                        color: '#fff',
                        fontSize: '0.82rem',
                        marginTop: '4px',
                        outline: 'none'
                      }}
                    />
                  </div>

                  <div>
                    <label style={{ fontSize: '0.72rem', color: 'var(--text-dim)', textTransform: 'uppercase' }}>Patient Phone</label>
                    <input 
                      type="text" 
                      value={newPatientPhone}
                      onChange={(e) => setNewPatientPhone(e.target.value)}
                      style={{
                        width: '100%',
                        padding: '9px 12px',
                        borderRadius: '8px',
                        background: 'rgba(7, 11, 20, 0.8)',
                        border: '1px solid var(--border-subtle)',
                        color: '#fff',
                        fontSize: '0.82rem',
                        marginTop: '4px',
                        outline: 'none'
                      }}
                    />
                  </div>
                </div>

                <button 
                  onClick={handleQuickBook}
                  disabled={bookingLoading || !selectedSlot}
                  className="btn-primary" 
                  style={{ width: '100%', justifyContent: 'center' }}
                >
                  <Plus size={16} />
                  {bookingLoading ? 'Saving to SQLite...' : 'Confirm Appointment in SQLite'}
                </button>
              </div>

              {/* Real-time Voice Concierge Preview Card */}
              <div className="glass-panel" style={{ padding: '24px', display: 'flex', flexDirection: 'column' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '14px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <Sparkles size={18} color="var(--teal-primary)" />
                    <h3 style={{ fontSize: '1.05rem', fontWeight: 600 }}>Nexo Voice Agent Interface</h3>
                  </div>
                  <span className="badge-teal">
                    {isVoiceActive ? 'Active Call' : 'Ready'}
                  </span>
                </div>

                <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginBottom: '18px' }}>
                  Our AI voice concierge interacts conversationally to check availability, verify caller phone numbers, and manage bookings.
                </p>

                <div style={{ 
                  background: 'rgba(7, 11, 20, 0.6)', 
                  border: '1px solid var(--border-subtle)', 
                  borderRadius: '12px', 
                  padding: '16px',
                  flex: 1,
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'center',
                  alignItems: 'center',
                  gap: '12px',
                  minHeight: '130px'
                }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <span className="wave-bar" />
                    <span className="wave-bar" />
                    <span className="wave-bar" />
                    <span className="wave-bar" />
                    <span className="wave-bar" />
                    <span style={{ fontSize: '0.84rem', color: 'var(--teal-light)', fontWeight: 500, marginLeft: '6px' }}>
                      {isVoiceActive ? `In Call (${formatTimer(callDuration)})` : 'Microphone & Playback Ready'}
                    </span>
                  </div>

                  <p style={{ fontSize: '0.78rem', color: 'var(--text-dim)', textAlign: 'center' }}>
                    {isVoiceActive 
                      ? 'Say: "I want to schedule an appointment with Dr. Sarah Jenkins tomorrow"'
                      : 'Launch the voice agent to speak or test appointments hands-free'}
                  </p>
                </div>

                <div style={{ marginTop: '16px' }}>
                  <button 
                    onClick={() => {
                      setActiveTab('voice');
                      if (!isVoiceActive) connectVoiceCall();
                    }}
                    className="btn-primary"
                    style={{ width: '100%', justifyContent: 'center' }}
                  >
                    <Mic size={16} />
                    <span>Open Voice AI Console</span>
                  </button>
                </div>
              </div>

            </div>

            {/* Recent Appointments Preview */}
            <div className="glass-panel" style={{ padding: '24px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
                <h3 style={{ fontSize: '1.05rem', fontWeight: 600 }}>Recent SQLite Appointments</h3>
                <button 
                  onClick={() => setActiveTab('appointments')}
                  className="btn-secondary"
                  style={{ padding: '6px 12px', fontSize: '0.78rem' }}
                >
                  View All ({appointments.length})
                </button>
              </div>

              {appointments.length === 0 ? (
                <div style={{ textAlign: 'center', padding: '30px', color: 'var(--text-dim)', fontSize: '0.85rem' }}>
                  No appointments registered yet.
                </div>
              ) : (
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: '14px' }}>
                  {appointments.slice(0, 4).map(appt => (
                    <div key={appt.id} style={{ 
                      background: 'rgba(14, 23, 38, 0.7)', 
                      border: '1px solid var(--border-subtle)', 
                      borderRadius: '12px', 
                      padding: '14px' 
                    }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                        <span style={{ fontWeight: 600, fontSize: '0.88rem' }}>{appt.patient_name}</span>
                        <span style={{
                          fontSize: '0.68rem',
                          padding: '2px 8px',
                          borderRadius: '9999px',
                          background: appt.status === 'confirmed' ? 'rgba(16, 185, 129, 0.15)' : 'rgba(239, 68, 68, 0.15)',
                          color: appt.status === 'confirmed' ? '#34d399' : '#f87171'
                        }}>
                          {appt.status}
                        </span>
                      </div>
                      <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                        {appt.doctor_name} &bull; {appt.department}
                      </div>
                      <div style={{ fontSize: '0.74rem', color: 'var(--text-dim)', marginTop: '4px' }}>
                        {appt.appointment_date || 'Tomorrow'} at {appt.appointment_time}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* ========================================================= */}
        {/* TAB 2: DOCTORS DIRECTORY */}
        {/* ========================================================= */}
        {activeTab === 'doctors' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))', gap: '20px' }}>
              {doctors.map(doc => (
                <div key={doc.id} className="glass-panel" style={{ padding: '24px', display: 'flex', flexDirection: 'column' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '8px' }}>
                    <div>
                      <h3 style={{ fontSize: '1.1rem', fontWeight: 700, color: '#fff' }}>{doc.name}</h3>
                      <div style={{ fontSize: '0.8rem', color: 'var(--teal-light)', fontWeight: 500, marginTop: '2px' }}>
                        {doc.specialty}
                      </div>
                    </div>
                    <span style={{ 
                      fontSize: '0.72rem', 
                      padding: '3px 8px', 
                      borderRadius: '6px', 
                      background: 'rgba(255, 255, 255, 0.05)', 
                      color: 'var(--text-muted)' 
                    }}>
                      {doc.department}
                    </span>
                  </div>

                  {doc.bio && (
                    <p style={{ fontSize: '0.78rem', color: 'var(--text-dim)', margin: '10px 0 14px', lineHeight: 1.4 }}>
                      {doc.bio}
                    </p>
                  )}

                  <div style={{ display: 'flex', gap: '16px', fontSize: '0.78rem', color: 'var(--text-muted)', marginBottom: '14px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                      <Award size={14} color="var(--text-dim)" />
                      <span>{doc.experience_years} yrs exp</span>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                      <DollarSign size={14} color="var(--text-dim)" />
                      <span>${doc.consultation_fee} fee</span>
                    </div>
                  </div>

                  <div style={{ marginTop: 'auto', paddingTop: '12px', borderTop: '1px solid rgba(255, 255, 255, 0.05)' }}>
                    <div style={{ fontSize: '0.72rem', color: 'var(--text-dim)', textTransform: 'uppercase', marginBottom: '8px' }}>
                      Configured Slots
                    </div>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginBottom: '16px' }}>
                      {doc.availability_slots.map(slot => (
                        <span key={slot} style={{
                          fontSize: '0.72rem',
                          padding: '3px 8px',
                          borderRadius: '6px',
                          background: 'rgba(20, 184, 166, 0.08)',
                          color: 'var(--teal-light)',
                          border: '1px solid rgba(20, 184, 166, 0.2)'
                        }}>
                          {slot}
                        </span>
                      ))}
                    </div>

                    <button 
                      onClick={() => {
                        setSelectedDoctorId(doc.id);
                        loadAvailability(doc.id);
                        setActiveTab('dashboard');
                      }}
                      className="btn-secondary" 
                      style={{ width: '100%', justifyContent: 'center', fontSize: '0.8rem' }}
                    >
                      Book with {doc.name.split(' ')[1]}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* ========================================================= */}
        {/* TAB 3: APPOINTMENTS TABLE WITH REAL DATA */}
        {/* ========================================================= */}
        {activeTab === 'appointments' && (
          <div className="glass-panel" style={{ padding: '24px' }}>
            {/* Filter Bar */}
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: '14px', marginBottom: '20px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', background: '#070b14', border: '1px solid var(--border-subtle)', borderRadius: '10px', padding: '8px 14px', width: '320px' }}>
                <Search size={16} color="var(--text-dim)" />
                <input 
                  type="text"
                  placeholder="Search patient, doctor, or phone..."
                  value={appointmentSearch}
                  onChange={(e) => setAppointmentSearch(e.target.value)}
                  style={{ background: 'transparent', border: 'none', color: '#fff', fontSize: '0.82rem', width: '100%', outline: 'none' }}
                />
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <span style={{ fontSize: '0.78rem', color: 'var(--text-dim)' }}>Status:</span>
                <select 
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  style={{
                    background: '#070b14',
                    border: '1px solid var(--border-subtle)',
                    borderRadius: '8px',
                    color: '#fff',
                    padding: '8px 12px',
                    fontSize: '0.8rem',
                    outline: 'none'
                  }}
                >
                  <option value="all">All Appointments ({appointments.length})</option>
                  <option value="confirmed">Confirmed ({confirmedCount})</option>
                  <option value="cancelled">Cancelled ({cancelledCount})</option>
                </select>
              </div>
            </div>

            {/* Table */}
            {filteredAppointments.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '40px', color: 'var(--text-dim)' }}>
                No appointments matched your query.
              </div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Patient</th>
                      <th>Contact Phone</th>
                      <th>Physician & Dept</th>
                      <th>Schedule</th>
                      <th>Status</th>
                      <th>Notes</th>
                      <th style={{ textAlign: 'right' }}>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredAppointments.map(appt => (
                      <tr key={appt.id}>
                        <td style={{ fontWeight: 600, color: 'var(--teal-light)' }}>#{appt.id}</td>
                        <td style={{ fontWeight: 600, color: '#fff' }}>{appt.patient_name}</td>
                        <td style={{ fontFamily: 'monospace' }}>{appt.patient_phone}</td>
                        <td>
                          <div>{appt.doctor_name}</div>
                          <span style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>{appt.department}</span>
                        </td>
                        <td>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                            <Clock size={12} color="var(--text-dim)" />
                            <span>{appt.appointment_date || 'Tomorrow'} at {appt.appointment_time}</span>
                          </div>
                        </td>
                        <td>
                          <span style={{
                            fontSize: '0.7rem',
                            padding: '2px 8px',
                            borderRadius: '9999px',
                            background: appt.status === 'confirmed' ? 'rgba(16, 185, 129, 0.15)' : 'rgba(239, 68, 68, 0.15)',
                            color: appt.status === 'confirmed' ? '#34d399' : '#f87171',
                            border: `1px solid ${appt.status === 'confirmed' ? 'rgba(16, 185, 129, 0.3)' : 'rgba(239, 68, 68, 0.3)'}`
                          }}>
                            {appt.status}
                          </span>
                        </td>
                        <td style={{ maxWidth: '180px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontSize: '0.76rem', color: 'var(--text-dim)' }}>
                          {appt.notes || '—'}
                        </td>
                        <td style={{ textAlign: 'right' }}>
                          {appt.status !== 'cancelled' ? (
                            <button 
                              onClick={() => openCancelModal(appt)}
                              className="btn-danger"
                            >
                              Cancel
                            </button>
                          ) : (
                            <span style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>Cancelled</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* ========================================================= */}
        {/* TAB 4: REAL-TIME VOICE AI CONSOLE */}
        {/* ========================================================= */}
        {activeTab === 'voice' && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: '24px' }}>
            
            {/* Live Audio & Control Panel */}
            <div className="glass-panel" style={{ padding: '32px', display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
              <div style={{ width: '100%', display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '24px' }}>
                <div>
                  <span style={{ fontSize: '0.74rem', textTransform: 'uppercase', letterSpacing: '0.08em', color: 'var(--teal-primary)', fontWeight: 600 }}>
                    Real-Time Pipeline
                  </span>
                  <h3 style={{ fontSize: '1.25rem', fontWeight: 700 }}>Pipecat + ElevenLabs</h3>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <span style={{
                    padding: '4px 10px',
                    borderRadius: '8px',
                    background: isVoiceActive ? 'rgba(16, 185, 129, 0.15)' : 'rgba(255, 255, 255, 0.05)',
                    border: `1px solid ${isVoiceActive ? 'rgba(16, 185, 129, 0.3)' : 'var(--border-subtle)'}`,
                    color: isVoiceActive ? '#34d399' : 'var(--text-dim)',
                    fontSize: '0.75rem',
                    fontWeight: 600,
                    display: 'flex',
                    alignItems: 'center',
                    gap: '6px'
                  }}>
                    <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: isVoiceActive ? '#10b981' : '#64748b' }} />
                    {isVoiceActive ? `In Call: ${formatTimer(callDuration)}` : 'Standby'}
                  </span>
                </div>
              </div>

              {/* Pulsing Sphere Indicator */}
              <div style={{ padding: '24px 0', position: 'relative' }}>
                <div 
                  onClick={isVoiceActive ? (isRecording ? stopAndSendRecording : startRecordingUtterance) : connectVoiceCall}
                  className={voiceStatus === 'speaking' || isRecording ? 'pulse-active' : ''}
                  style={{
                    width: '130px',
                    height: '130px',
                    borderRadius: '50%',
                    background: isMuted 
                      ? 'radial-gradient(circle, #f59e0b 0%, #b45309 100%)'
                      : voiceStatus === 'speaking'
                        ? 'radial-gradient(circle, #06b6d4 0%, #0d9488 100%)'
                        : isRecording 
                          ? 'radial-gradient(circle, #ef4444 0%, #b91c1c 100%)'
                          : isVoiceActive 
                            ? 'radial-gradient(circle, #14b8a6 0%, #0f766e 100%)' 
                            : 'radial-gradient(circle, #1e293b 0%, #0f172a 100%)',
                    border: `3px solid ${isMuted ? '#f59e0b' : isRecording ? '#f87171' : isVoiceActive ? 'var(--teal-light)' : 'rgba(30, 58, 95, 0.8)'}`,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    cursor: 'pointer',
                    transition: 'all 0.3s ease',
                    boxShadow: isVoiceActive ? '0 0 35px rgba(20, 184, 166, 0.4)' : 'none'
                  }}
                  title={!isVoiceActive ? 'Click to Connect Call' : isRecording ? 'Click to Finish Speaking & Send' : 'Click to Speak'}
                >
                  {isMuted ? (
                    <MicOff size={48} color="#fff" />
                  ) : isRecording ? (
                    <Mic size={48} color="#fff" />
                  ) : isVoiceActive ? (
                    <Mic size={48} color="#fff" />
                  ) : (
                    <PhoneCall size={44} color="#94a3b8" />
                  )}
                </div>
              </div>

              {/* Audio Waveform & Status */}
              <div style={{ height: '32px', display: 'flex', alignItems: 'center', gap: '6px', margin: '14px 0' }}>
                {voiceStatus === 'speaking' ? (
                  <>
                    <span className="wave-bar" />
                    <span className="wave-bar" />
                    <span className="wave-bar" />
                    <span className="wave-bar" />
                    <span className="wave-bar" />
                    <span style={{ fontSize: '0.86rem', color: 'var(--teal-light)', marginLeft: '8px', fontWeight: 600 }}>
                      Assistant Speaking
                    </span>
                  </>
                ) : voiceStatus === 'transcribing' ? (
                  <span style={{ fontSize: '0.84rem', color: '#38bdf8' }}>Transcribing your speech...</span>
                ) : voiceStatus === 'thinking' ? (
                  <span style={{ fontSize: '0.84rem', color: 'var(--teal-light)' }}>Gemini processing & checking SQLite tools...</span>
                ) : isRecording ? (
                  <span style={{ fontSize: '0.84rem', color: '#f87171', fontWeight: 600 }}>
                    Recording... Click sphere or "Send Voice" when done
                  </span>
                ) : isVoiceActive ? (
                  <span style={{ fontSize: '0.84rem', color: isMuted ? '#f59e0b' : '#34d399' }}>
                    {isMuted ? 'Microphone is Muted' : 'Ready. Click "Speak Now" or sphere to talk'}
                  </span>
                ) : (
                  <span style={{ fontSize: '0.82rem', color: 'var(--text-dim)' }}>
                    Click "Connect Call" below to begin live session
                  </span>
                )}
              </div>

              {/* Call Controls: Connect, Speak/Send, Mute, Hang Up */}
              <div style={{ display: 'flex', gap: '10px', width: '100%', maxWidth: '380px', marginTop: '16px' }}>
                {!isVoiceActive ? (
                  <button 
                    onClick={connectVoiceCall}
                    className="btn-primary" 
                    style={{ flex: 1, justifyContent: 'center', padding: '12px' }}
                  >
                    <PhoneCall size={18} />
                    <span>Connect Call</span>
                  </button>
                ) : (
                  <>
                    {isRecording ? (
                      <button 
                        onClick={stopAndSendRecording}
                        className="btn-primary" 
                        style={{ flex: 1.2, justifyContent: 'center', padding: '12px', background: '#ef4444' }}
                        title="Click to finish speaking and send to assistant"
                      >
                        <Send size={18} />
                        <span>Send Voice</span>
                      </button>
                    ) : (
                      <button 
                        onClick={startRecordingUtterance}
                        className="btn-primary" 
                        style={{ flex: 1.2, justifyContent: 'center', padding: '12px' }}
                        title="Click to speak through microphone"
                      >
                        <Mic size={18} />
                        <span>Speak Now</span>
                      </button>
                    )}

                    <button 
                      onClick={toggleMute}
                      className="btn-secondary" 
                      style={{ padding: '12px 14px', color: isMuted ? '#f59e0b' : '#fff' }}
                      title={isMuted ? 'Unmute Microphone' : 'Mute Microphone'}
                    >
                      {isMuted ? <MicOff size={18} /> : <Mic size={18} />}
                    </button>

                    <button 
                      onClick={toggleSpeakerMute}
                      className="btn-secondary" 
                      style={{ padding: '12px 14px', color: isSpeakerMuted ? '#f59e0b' : '#fff' }}
                      title={isSpeakerMuted ? 'Unmute Audio Speaker' : 'Mute Audio Speaker'}
                    >
                      {isSpeakerMuted ? <VolumeX size={18} /> : <Volume2 size={18} />}
                    </button>

                    <button 
                      onClick={disconnectVoiceCall}
                      className="btn-danger" 
                      style={{ padding: '12px 14px' }}
                      title="End Voice Call"
                    >
                      <PhoneOff size={18} />
                    </button>
                  </>
                )}
              </div>
            </div>

            {/* Live Transcript & Direct Input Box */}
            <div className="glass-panel" style={{ padding: '24px', display: 'flex', flexDirection: 'column' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
                <h3 style={{ fontSize: '1.05rem', fontWeight: 600 }}>Live Call Transcript</h3>
                <span style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>
                  {transcript.length} message(s)
                </span>
              </div>

              {/* Message scroll list */}
              <div style={{
                background: 'rgba(7, 11, 20, 0.75)',
                border: '1px solid var(--border-subtle)',
                borderRadius: '12px',
                padding: '16px',
                flex: 1,
                minHeight: '260px',
                maxHeight: '360px',
                overflowY: 'auto',
                display: 'flex',
                flexDirection: 'column',
                gap: '12px'
              }}>
                {transcript.map((item, idx) => (
                  <div 
                    key={idx} 
                    style={{ 
                      display: 'flex', 
                      flexDirection: 'column',
                      alignItems: item.sender === 'patient' ? 'flex-end' : 'flex-start'
                    }}
                  >
                    <span style={{ fontSize: '0.68rem', color: item.sender === 'patient' ? '#38bdf8' : 'var(--teal-primary)', marginBottom: '3px', fontWeight: 600 }}>
                      {item.sender === 'patient' ? 'You (Caller)' : 'Nexo Voice Assistant'}
                    </span>
                    <div style={{
                      padding: '10px 14px',
                      borderRadius: item.sender === 'patient' ? '14px 14px 3px 14px' : '14px 14px 14px 3px',
                      background: item.sender === 'patient' ? 'rgba(14, 165, 233, 0.16)' : 'rgba(20, 184, 166, 0.12)',
                      border: `1px solid ${item.sender === 'patient' ? 'rgba(14, 165, 233, 0.3)' : 'rgba(20, 184, 166, 0.25)'}`,
                      fontSize: '0.84rem',
                      color: '#f1f5f9',
                      maxWidth: '85%',
                      lineHeight: 1.45
                    }}>
                      {item.text}
                    </div>
                  </div>
                ))}
              </div>

              {/* Text fallback input */}
              <div style={{ display: 'flex', gap: '8px', marginTop: '14px' }}>
                <input 
                  type="text"
                  value={textInput}
                  onChange={(e) => setTextInput(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && handleSendTextMessage()}
                  placeholder="Type a message or spoken command..."
                  style={{
                    flex: 1,
                    padding: '10px 14px',
                    borderRadius: '10px',
                    background: 'rgba(7, 11, 20, 0.8)',
                    border: '1px solid var(--border-subtle)',
                    color: '#fff',
                    fontSize: '0.82rem',
                    outline: 'none'
                  }}
                />
                <button 
                  onClick={handleSendTextMessage}
                  className="btn-primary"
                  style={{ padding: '10px 14px' }}
                >
                  <Send size={15} />
                </button>
              </div>
            </div>

          </div>
        )}

      </main>

      {/* ========================================================= */}
      {/* PHONE-VERIFIED CANCELLATION MODAL */}
      {/* ========================================================= */}
      {cancelModalOpen && cancellingAppt && (
        <div className="modal-overlay" onClick={() => !cancelLoading && setCancelModalOpen(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <AlertCircle size={20} color="#f87171" />
                <h3 style={{ fontSize: '1.15rem', fontWeight: 700, color: '#fff' }}>
                  Cancel Appointment #{cancellingAppt.id}
                </h3>
              </div>
              <button 
                onClick={() => !cancelLoading && setCancelModalOpen(false)}
                style={{ background: 'transparent', border: 'none', color: 'var(--text-dim)', cursor: 'pointer' }}
              >
                <X size={18} />
              </button>
            </div>

            <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginBottom: '18px', lineHeight: 1.4 }}>
              To prevent unauthorized cancellations, our backend verifies the caller's confirmed contact number against the appointment record in SQLite.
            </p>

            <div style={{ background: 'rgba(7, 11, 20, 0.7)', border: '1px solid var(--border-subtle)', borderRadius: '10px', padding: '12px', marginBottom: '16px', fontSize: '0.8rem' }}>
              <div><strong>Patient:</strong> {cancellingAppt.patient_name}</div>
              <div><strong>Doctor:</strong> {cancellingAppt.doctor_name} ({cancellingAppt.department})</div>
              <div><strong>Slot:</strong> {cancellingAppt.appointment_date || 'Tomorrow'} at {cancellingAppt.appointment_time}</div>
            </div>

            {cancelFeedback && (
              <div style={{
                background: cancelFeedback.type === 'success' ? 'rgba(16, 185, 129, 0.15)' : 'rgba(239, 68, 68, 0.15)',
                border: `1px solid ${cancelFeedback.type === 'success' ? 'rgba(16, 185, 129, 0.3)' : 'rgba(239, 68, 68, 0.3)'}`,
                color: cancelFeedback.type === 'success' ? '#34d399' : '#f87171',
                padding: '10px 12px',
                borderRadius: '8px',
                fontSize: '0.8rem',
                marginBottom: '14px'
              }}>
                {cancelFeedback.message}
              </div>
            )}

            <div style={{ marginBottom: '14px' }}>
              <label style={{ fontSize: '0.74rem', color: 'var(--text-dim)', textTransform: 'uppercase' }}>
                Caller's Confirmed Phone Number
              </label>
              <input 
                type="text"
                value={callerPhoneInput}
                onChange={(e) => setCallerPhoneInput(e.target.value)}
                placeholder="e.g. +1 (555) 234-5678"
                style={{
                  width: '100%',
                  padding: '9px 12px',
                  borderRadius: '8px',
                  background: 'rgba(7, 11, 20, 0.9)',
                  border: '1px solid var(--border-subtle)',
                  color: '#fff',
                  fontSize: '0.84rem',
                  marginTop: '4px',
                  outline: 'none'
                }}
              />
            </div>

            <div style={{ marginBottom: '20px' }}>
              <label style={{ fontSize: '0.74rem', color: 'var(--text-dim)', textTransform: 'uppercase' }}>
                Reason for Cancellation
              </label>
              <input 
                type="text"
                value={cancelReasonInput}
                onChange={(e) => setCancelReasonInput(e.target.value)}
                style={{
                  width: '100%',
                  padding: '9px 12px',
                  borderRadius: '8px',
                  background: 'rgba(7, 11, 20, 0.9)',
                  border: '1px solid var(--border-subtle)',
                  color: '#fff',
                  fontSize: '0.84rem',
                  marginTop: '4px',
                  outline: 'none'
                }}
              />
            </div>

            <div style={{ display: 'flex', gap: '10px', justifyContent: 'flex-end' }}>
              <button 
                onClick={() => setCancelModalOpen(false)}
                className="btn-secondary"
                disabled={cancelLoading}
              >
                Close
              </button>
              <button 
                onClick={handleConfirmCancel}
                className="btn-danger"
                disabled={cancelLoading || !callerPhoneInput.trim()}
                style={{ padding: '8px 16px', fontSize: '0.82rem' }}
              >
                {cancelLoading ? 'Verifying & Cancelling...' : 'Confirm Cancellation'}
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
