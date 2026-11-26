import { Appointment, Doctor, DoctorAvailability, SystemHealth } from '../types';

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

export async function fetchHealth(): Promise<SystemHealth> {
  const res = await fetch(`${API_BASE}/api/health`);
  if (!res.ok) throw new Error(`Health check failed: ${res.statusText}`);
  return res.json();
}

export async function fetchDoctors(department?: string): Promise<Doctor[]> {
  const url = department 
    ? `${API_BASE}/api/doctors?department=${encodeURIComponent(department)}`
    : `${API_BASE}/api/doctors`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Failed to load doctors: ${res.statusText}`);
  return res.json();
}

export async function fetchDoctorAvailability(doctorId: number, date?: string): Promise<DoctorAvailability> {
  const url = date 
    ? `${API_BASE}/api/doctors/${doctorId}/availability?date=${encodeURIComponent(date)}`
    : `${API_BASE}/api/doctors/${doctorId}/availability`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Failed to load doctor availability: ${res.statusText}`);
  return res.json();
}

export async function fetchAppointments(statusFilter?: string, doctorId?: number): Promise<Appointment[]> {
  const params = new URLSearchParams();
  if (statusFilter && statusFilter !== 'all') params.append('status_filter', statusFilter);
  if (doctorId) params.append('doctor_id', String(doctorId));
  
  const queryStr = params.toString() ? `?${params.toString()}` : '';
  const res = await fetch(`${API_BASE}/api/appointments${queryStr}`);
  if (!res.ok) throw new Error(`Failed to load appointments: ${res.statusText}`);
  return res.json();
}

export async function createAppointment(data: Partial<Appointment>): Promise<Appointment> {
  const res = await fetch(`${API_BASE}/api/appointments`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const errorBody = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(errorBody.detail || `Booking failed: ${res.statusText}`);
  }
  return res.json();
}

export async function cancelAppointmentApi(id: number, callerPhone: string, reason?: string): Promise<{ success: boolean; message: string; appointment_id: number; status: string }> {
  const res = await fetch(`${API_BASE}/api/appointments/${id}/cancel`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ caller_phone: callerPhone, reason }),
  });
  if (!res.ok) {
    const errorBody = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(errorBody.detail || `Cancellation failed: ${res.statusText}`);
  }
  return res.json();
}
