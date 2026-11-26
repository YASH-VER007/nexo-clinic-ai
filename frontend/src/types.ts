export interface Appointment {
  id: number;
  doctor_id: number;
  patient_id?: number;
  patient_name: string;
  patient_phone: string;
  doctor_name: string;
  department: string;
  appointment_date?: string;
  appointment_time: string;
  status: string;
  symptoms?: string;
  notes?: string;
  created_at?: string;
}

export interface Doctor {
  id: number;
  name: string;
  specialty: string;
  department: string;
  experience_years: number;
  consultation_fee: number;
  email?: string;
  bio?: string;
  availability_slots: string[];
}

export interface DoctorAvailability {
  doctor_id: number;
  doctor_name: string;
  specialty: string;
  department: string;
  total_slots: string[];
  available_slots: string[];
  booked_slots: string[];
  next_available_slot?: string;
}

export interface SystemHealth {
  status: string;
  service: string;
  version: string;
  database: {
    type: string;
    status: string;
    doctors_count: number;
    appointments_count: number;
    patients_count: number;
  };
  voice_pipeline?: Record<string, unknown>;
}
