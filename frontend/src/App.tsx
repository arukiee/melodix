import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { useEffect } from 'react';
import { Layout } from './components/Layout';
import { Login } from './views/Login';
import { Dashboard } from './views/Dashboard';
import { Studio } from './views/Studio';
import { Library } from './views/Library';
import { SongDetails } from './views/SongDetails';
import { NoteEditor } from './views/NoteEditor';
import { PracticeSummary } from './views/PracticeSummary';
import { TeacherDashboard } from './views/TeacherDashboard';
import { AIProcessing } from './views/AIProcessing';
import { Profile } from './views/Profile';
import { Progress } from './views/Progress';
import { Upload } from './views/Upload';
import { Signup } from './views/Signup';
import { UserProvider, useUser, normalizeRole } from './context/UserContext';
import { Onboarding } from './views/Onboarding';

// New V3 Components
import { Classes } from './views/Classes';
import { ClassDetail } from './views/ClassDetail';
import { Students } from './views/Students';
import { StudentDetail } from './views/StudentDetail';
import { Lessons } from './views/Lessons';
import { UploadLesson } from './views/UploadLesson';
import { Assignments } from './views/Assignments';
import { Doubts } from './views/Doubts';
import { CreateAssignment } from './views/CreateAssignment';
import { Friends } from './views/Friends';
import { StudentClassrooms } from './views/StudentClassrooms';
import { StudentClassDetail } from './views/StudentClassDetail';
import { Course } from './views/Course';
import { CourseLesson } from './views/CourseLesson';
import { MyMistakes } from './views/MyMistakes';
import { CourseReview } from './views/CourseReview';
import { CoursePlacement } from './views/CoursePlacement';
import { AdaptivePractice } from './views/AdaptivePractice';
import { courseApi } from './api/course';

function AppRoutes() {
  const { profile, isAuthenticated, isLoading } = useUser();
  const activeRole = normalizeRole(profile.activeRole);

  useEffect(() => {
    if (isAuthenticated && activeRole === 'student' && !profile.coursePreview) void courseApi.getGamification().catch(() => undefined);
  }, [activeRole, isAuthenticated, profile.coursePreview]);

  // Show nothing while restoring session
  if (isLoading) {
    return (
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        height: '100vh', background: 'var(--bg-primary, #0a0a0a)',
        color: 'var(--text-secondary, #888)', fontSize: '16px'
      }}>
        Loading...
      </div>
    );
  }

  // Route guard for authenticated users with role check
  const ProtectedRoute = ({
    children,
    requiredRole,
  }: {
    children: React.ReactNode;
    requiredRole?: 'student' | 'teacher';
  }) => {
    if (!isAuthenticated) {
      return <Navigate to="/login" />;
    }
    if (
      requiredRole &&
      activeRole &&
      activeRole !== requiredRole &&
      !(requiredRole === 'teacher' && activeRole === 'admin')
    ) {
      // If student tries to access teacher routes or vice versa, redirect them cleanly
      return <Navigate to={activeRole === 'teacher' || activeRole === 'admin' ? '/teacher' : '/dashboard'} />;
    }
    return <>{children}</>;
  };

  return (
    <>
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" />} />
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />
        <Route path="/onboarding" element={isAuthenticated ? <Onboarding /> : <Navigate to="/login" />} />

        {/* Student Routes */}
        <Route path="/dashboard" element={<ProtectedRoute requiredRole="student"><Layout role="student"><Dashboard /></Layout></ProtectedRoute>} />
        <Route path="/classes" element={<ProtectedRoute requiredRole="student"><Layout role="student"><StudentClassrooms /></Layout></ProtectedRoute>} />
        <Route path="/classes/:id" element={<ProtectedRoute requiredRole="student"><Layout role="student"><StudentClassDetail /></Layout></ProtectedRoute>} />
        <Route path="/library" element={<ProtectedRoute requiredRole="student"><Layout role="student"><Library /></Layout></ProtectedRoute>} />
        <Route path="/practice" element={<Navigate to="/course" />} />
        <Route path="/course" element={<ProtectedRoute requiredRole="student"><Layout role="student"><Course /></Layout></ProtectedRoute>} />
        <Route path="/mistakes" element={<ProtectedRoute requiredRole="student"><Layout role="student"><MyMistakes /></Layout></ProtectedRoute>} />
        <Route path="/adaptive-practice" element={<ProtectedRoute requiredRole="student"><Layout role="student">{profile.coursePreview ? <Navigate replace to={profile.coursePreview} /> : <AdaptivePractice />}</Layout></ProtectedRoute>} />
        <Route path="/course/placement" element={<ProtectedRoute requiredRole="student"><Layout role="student">{profile.coursePreview ? <Navigate replace to="/course" /> : <CoursePlacement />}</Layout></ProtectedRoute>} />
        <Route path="/course/review" element={<ProtectedRoute requiredRole="student"><Layout role="student">{profile.coursePreview ? <Navigate replace to={profile.coursePreview} /> : <CourseReview />}</Layout></ProtectedRoute>} />
        <Route path="/course/lessons/:lessonSlug" element={<ProtectedRoute requiredRole="student"><CourseLesson /></ProtectedRoute>} />
        <Route path="/practice-session" element={<ProtectedRoute requiredRole="student"><Layout role="student">{profile.coursePreview ? <Navigate replace to={profile.coursePreview} /> : <CourseLesson practiceSession />}</Layout></ProtectedRoute>} />
        <Route path="/progress" element={<ProtectedRoute requiredRole="student"><Layout role="student"><Progress /></Layout></ProtectedRoute>} />
        <Route path="/friends" element={<ProtectedRoute requiredRole="student"><Layout role="student"><Friends /></Layout></ProtectedRoute>} />
        <Route path="/profile" element={<ProtectedRoute><Layout role={activeRole === 'teacher' || activeRole === 'admin' ? 'teacher' : 'student'}><Profile /></Layout></ProtectedRoute>} />
        <Route path="/song/:songId" element={<ProtectedRoute requiredRole="student"><Layout role="student"><SongDetails /></Layout></ProtectedRoute>} />
        <Route path="/upload" element={<ProtectedRoute requiredRole="student"><Layout role="student"><Upload /></Layout></ProtectedRoute>} />

        {/* Teacher Routes */}
        <Route path="/teacher" element={<ProtectedRoute requiredRole="teacher"><Layout role="teacher"><TeacherDashboard /></Layout></ProtectedRoute>} />
        <Route path="/teacher/students" element={<ProtectedRoute requiredRole="teacher"><Layout role="teacher"><Students /></Layout></ProtectedRoute>} />
        <Route path="/teacher/students/:id" element={<ProtectedRoute requiredRole="teacher"><Layout role="teacher"><StudentDetail /></Layout></ProtectedRoute>} />
        <Route path="/teacher/classes" element={<ProtectedRoute requiredRole="teacher"><Layout role="teacher"><Classes /></Layout></ProtectedRoute>} />
        <Route path="/teacher/classes/:id" element={<ProtectedRoute requiredRole="teacher"><Layout role="teacher"><ClassDetail /></Layout></ProtectedRoute>} />
        <Route path="/teacher/lessons" element={<ProtectedRoute requiredRole="teacher"><Layout role="teacher"><Lessons /></Layout></ProtectedRoute>} />
        <Route path="/teacher/lessons/upload" element={<ProtectedRoute requiredRole="teacher"><Layout role="teacher"><UploadLesson /></Layout></ProtectedRoute>} />
        <Route path="/teacher/assignments" element={<ProtectedRoute requiredRole="teacher"><Layout role="teacher"><Assignments /></Layout></ProtectedRoute>} />
        <Route path="/teacher/doubts" element={<ProtectedRoute requiredRole="teacher"><Layout role="teacher"><Doubts /></Layout></ProtectedRoute>} />
        <Route path="/teacher/assignments/create" element={<ProtectedRoute requiredRole="teacher"><Layout role="teacher"><CreateAssignment /></Layout></ProtectedRoute>} />
        <Route path="/teacher/analytics" element={<ProtectedRoute requiredRole="teacher"><Layout role="teacher"><TeacherDashboard /></Layout></ProtectedRoute>} />

        {/* Full Screen Routes */}
        <Route path="/studio/:songId" element={<ProtectedRoute><Studio /></ProtectedRoute>} />
        <Route path="/song/:songId/edit" element={<ProtectedRoute><NoteEditor /></ProtectedRoute>} />
        <Route path="/summary/:songId" element={<ProtectedRoute><PracticeSummary /></ProtectedRoute>} />
        <Route path="/processing/:jobId" element={<ProtectedRoute><AIProcessing /></ProtectedRoute>} />

        <Route path="*" element={<Navigate to="/" />} />
      </Routes>
    </>
  );
}

function App() {
  return (
    <UserProvider>
      <Router>
        <AppRoutes />
      </Router>
    </UserProvider>
  );
}

export default App;
