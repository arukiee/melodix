import { apiClient } from './client';

// Types
export interface ClassroomItem {
  id: string;
  name: string;
  description?: string;
  level?: string;
  join_code?: string;
  join_code_enabled: boolean;
  students: number;
  avgAccuracy: string;
  avgPractice: string;
  pendingAssignments: number;
  status: string;
}

export interface StudentSummary {
  id: string;
  name: string;
  email: string;
  avatar: string;
  lastActive: string;
  lesson: string;
  time: string;
  accuracy: string;
  status: string;
  statusColor: string;
}

export interface TeacherDashboardData {
  teacher_name: string;
  total_students: number;
  need_review_count: number;
  avg_accuracy: string;
  to_grade_count: number;
  open_doubts_count: number;
  students: StudentSummary[];
}

export interface ClassMember {
  id: string;
  name: string;
  email: string;
  avatar: string;
  accuracy?: string;
  lastActive?: string;
  status?: string;
  statusColor?: string;
  struggling?: boolean;
  weakNotes?: string[];
}

export interface ClassDetailAssignment {
  id: string;
  title: string;
  target_phase: number;
  due_date?: string;
  is_overdue?: boolean;
  created_at: string;
  submissions_count: number;
  graded_count: number;
}

export interface ClassDetail {
  id: string;
  name: string;
  description: string;
  level?: string;
  join_code?: string;
  join_code_enabled: boolean;
  students: number;
  schedule: string;
  members: ClassMember[];
  assignments: ClassDetailAssignment[];
}

export interface TeacherAssignment {
  id: string;
  title: string;
  description?: string;
  category?: string;
  difficulty?: string;
  estimated_duration?: number;
  class_name?: string;
  class_id?: string;
  song_id?: string;
  target_phase?: number;
  target_accuracy?: number;
  due_date?: string;
  created_at: string;
  status?: string;
  submissions_count: number;
  graded_count: number;
}

export interface SubmissionItem {
  student_question?: string;
  teacher_reply?: string;
  id: string;
  assignment_id: string;
  student_id: string;
  student_name: string;
  status: string;
  best_accuracy?: number;
  best_phase?: number;
  teacher_grade?: string;
  teacher_feedback?: string;
  has_audio?: boolean;
  submitted_at?: string;
  graded_at?: string;
  coach_review?: string | null;
}

// Student Classroom Types
export interface StudentClassroomSummary {
  id: string;
  name: string;
  description?: string;
  level?: string;
  teacher_name: string;
  student_count: number;
  pending_assignments_count: number;
  joined_at?: string;
}

export interface Classmate {
  id: string;
  name: string;
  avatar_url?: string;
}

export interface StudentAssignment {
  student_question?: string;
  teacher_reply?: string;
  id: string;
  class_id: string;
  class_name: string;
  song_id: string;
  song_title: string;
  artist?: string;
  cover_image_url?: string;
  title: string;
  instructions?: string;
  target_phase: number;
  target_accuracy?: number;
  due_date?: string;
  status: string;
  best_accuracy?: number;
  best_phase?: number;
  teacher_grade?: string;
  teacher_feedback?: string;
  submitted_at?: string;
}

export interface PracticeSessionInput {
  song_id: string;
  phase: number;
  accuracy: number;
  duration_seconds?: number;
}

export interface StudentClassroomDetail {
  id: string;
  name: string;
  description?: string;
  level?: string;
  teacher: {
    id: string;
    name: string;
    email?: string;
    avatar?: string;
  };
  classmates: Classmate[];
  assignments: StudentAssignment[];
}

// Teacher API Calls
export const teacherApi = {
  getDashboard: async (): Promise<TeacherDashboardData> => {
    const res = await apiClient.get<TeacherDashboardData>('/teacher/dashboard');
    return res.data;
  },

  getStudents: async (search?: string): Promise<StudentSummary[]> => {
    const res = await apiClient.get<StudentSummary[]>('/teacher/students', {
      params: search ? { search } : undefined,
    });
    return res.data;
  },

  getStudentDetail: async (studentId: string) => {
    const res = await apiClient.get(`/teacher/students/${studentId}`);
    return res.data;
  },

  getClasses: async (): Promise<ClassroomItem[]> => {
    const res = await apiClient.get<ClassroomItem[]>('/teacher/classes');
    return res.data;
  },

  createClass: async (data: { name: string; description?: string; level?: string }): Promise<ClassroomItem> => {
    const res = await apiClient.post<ClassroomItem>('/teacher/classes', data);
    return res.data;
  },

  getClassDetail: async (classId: string): Promise<ClassDetail> => {
    const res = await apiClient.get<ClassDetail>(`/teacher/classes/${classId}`);
    return res.data;
  },

  updateClass: async (classId: string, data: { name?: string; description?: string; level?: string }): Promise<ClassroomItem> => {
    const res = await apiClient.patch<ClassroomItem>(`/teacher/classes/${classId}`, data);
    return res.data;
  },

  deleteClass: async (classId: string): Promise<void> => {
    await apiClient.delete(`/teacher/classes/${classId}`);
  },

  regenerateJoinCode: async (classId: string): Promise<{ ok: boolean; join_code: string }> => {
    const res = await apiClient.post<{ ok: boolean; join_code: string }>(`/teacher/classes/${classId}/regenerate-code`);
    return res.data;
  },

  toggleJoinCode: async (classId: string, enabled: boolean): Promise<{ ok: boolean; join_code_enabled: boolean }> => {
    const res = await apiClient.patch<{ ok: boolean; join_code_enabled: boolean }>(`/teacher/classes/${classId}/join-code`, { enabled });
    return res.data;
  },

  addStudentToClass: async (classId: string, data: { student_id?: string; email_or_username?: string }) => {
    const res = await apiClient.post(`/teacher/classes/${classId}/students`, data);
    return res.data;
  },

  removeStudentFromClass: async (classId: string, studentId: string): Promise<void> => {
    await apiClient.delete(`/teacher/classes/${classId}/students/${studentId}`);
  },

  getAssignments: async (): Promise<TeacherAssignment[]> => {
    const res = await apiClient.get<TeacherAssignment[]>('/teacher/assignments');
    return res.data;
  },

  createAssignment: async (payload: {
    target_class_id: string;
    target_student_id?: string;
    song_id: string;
    title?: string;
    instructions?: string;
    due_date?: string;
    target_phase?: number;
    target_accuracy?: number;
  }): Promise<TeacherAssignment> => {
    const res = await apiClient.post<TeacherAssignment>('/teacher/assignments', payload);
    return res.data;
  },

  deleteAssignment: async (assignmentId: string): Promise<void> => {
    await apiClient.delete(`/teacher/assignments/${assignmentId}`);
  },

  getSubmissions: async (assignmentId: string): Promise<SubmissionItem[]> => {
    const res = await apiClient.get<SubmissionItem[]>(`/teacher/assignments/${assignmentId}/submissions`);
    return res.data;
  },

  getSubmissionAudio: async (submissionId: string): Promise<Blob> => {
    const res = await apiClient.get<Blob>(`/teacher/submissions/${submissionId}/audio`, { responseType: 'blob' });
    return res.data;
  },

  gradeSubmission: async (submissionId: string, data: { teacher_reply?: string; teacher_grade?: string; teacher_feedback?: string }): Promise<SubmissionItem> => {
    const res = await apiClient.patch<SubmissionItem>(`/teacher/submissions/${submissionId}`, data);
    return res.data;
  },
};

// Student Classroom API Calls
export const studentClassroomApi = {
  joinClass: async (joinCode: string): Promise<StudentClassroomSummary> => {
    const res = await apiClient.post<StudentClassroomSummary>('/students/me/classes/join', { join_code: joinCode });
    return res.data;
  },

  getClasses: async (): Promise<StudentClassroomSummary[]> => {
    const res = await apiClient.get<StudentClassroomSummary[]>('/students/me/classes');
    return res.data;
  },

  getClassDetail: async (classId: string): Promise<StudentClassroomDetail> => {
    const res = await apiClient.get<StudentClassroomDetail>(`/students/me/classes/${classId}`);
    return res.data;
  },

  getAssignments: async (): Promise<StudentAssignment[]> => {
    const res = await apiClient.get<StudentAssignment[]>('/students/me/assignments');
    return res.data;
  },

  submitAssignment: async (assignmentId: string, data: { practice_session_id: string }): Promise<StudentAssignment> => {
    const res = await apiClient.post<StudentAssignment>(`/students/me/assignments/${assignmentId}/submit`, data);
    return res.data;
  },

  submitAssignmentWithAudio: async (assignmentId: string, data: { practice_session_id: string; audio: Blob }): Promise<StudentAssignment> => {
    const form = new FormData();
    form.append('practice_session_id', data.practice_session_id);
    const extension = data.audio.type.split(';', 1)[0].split('/')[1] || 'webm';
    form.append('audio', data.audio, `performance.${extension}`);
    const res = await apiClient.post<StudentAssignment>(`/students/me/assignments/${assignmentId}/submit-audio`, form, { headers: { 'Content-Type': 'multipart/form-data' } });
    return res.data;
  },
};

export async function recordPracticeSession(input: PracticeSessionInput): Promise<{ id: string }> {
  const res = await apiClient.post<{ id: string }>('/students/me/sessions', input);
  return res.data;
}

export interface Doubt {
  id: string;
  class_id: string;
  class_name: string;
  student_id: string;
  student_name: string;
  assignment_id?: string | null;
  assignment_title?: string | null;
  song_id?: string | null;
  bar?: number | null;
  status: 'open' | 'answered';
  updated_at: string;
  messages: { author: string; from_teacher: boolean; body: string; created_at: string }[];
}

export const doubtsApi = {
  mine: async (classId?: string): Promise<Doubt[]> =>
    (await apiClient.get<Doubt[]>('/students/me/doubts', { params: classId ? { class_id: classId } : {} })).data,
  ask: async (data: { class_id: string; body: string; assignment_id?: string }): Promise<Doubt> =>
    (await apiClient.post<Doubt>('/students/me/doubts', data)).data,
  followUp: async (doubtId: string, body: string): Promise<Doubt> =>
    (await apiClient.post<Doubt>(`/students/me/doubts/${doubtId}/messages`, { body })).data,
  inbox: async (status?: 'open' | 'answered'): Promise<Doubt[]> =>
    (await apiClient.get<Doubt[]>('/teacher/doubts', { params: status ? { status } : {} })).data,
  reply: async (doubtId: string, body: string): Promise<Doubt> =>
    (await apiClient.post<Doubt>(`/teacher/doubts/${doubtId}/messages`, { body })).data,
};
