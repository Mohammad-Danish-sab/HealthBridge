import React, { Suspense, lazy, useCallback, useState } from "react";
import {
  BrowserRouter as Router,
  Routes,
  Route,
  Navigate,
} from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { Navbar } from "./components/Navbar";
import { Sidebar } from "./components/Sidebar";
import "./App.css";

// Route-level splitting keeps the login and public shell fast instead of
// downloading every patient, doctor, admin, charting, and scanner module.
const Login = lazy(() => import("./pages/Login"));
const Register = lazy(() => import("./pages/Register"));
const Notifications = lazy(() => import("./pages/Notifications"));
const SharedDocument = lazy(() => import("./pages/SharedDocument"));

const PatientDashboard = lazy(() => import("./pages/PatientDashboard"));
const PatientAppointments = lazy(() => import("./pages/PatientAppointments"));
const DoctorSearch = lazy(() => import("./pages/DoctorSearch"));
const MedicalRecords = lazy(() => import("./pages/MedicalRecords"));
const MedicalLocker = lazy(() => import("./pages/MedicalLocker"));
const PharmacyCatalog = lazy(() => import("./pages/PharmacyCatalog"));
const AIAssistant = lazy(() => import("./pages/AIAssistant"));
const WhatsAppSettings = lazy(() => import("./pages/WhatsAppSettings"));

const DoctorDashboard = lazy(() => import("./pages/doctor/DoctorDashboard"));
const DoctorAppointments = lazy(() => import("./pages/doctor/DoctorAppointments"));
const DoctorPatients = lazy(() => import("./pages/doctor/DoctorPatients"));
const DoctorPatientDetail = lazy(() => import("./pages/doctor/DoctorPatientDetail"));
const PrescriptionWriter = lazy(() => import("./pages/doctor/PrescriptionWriter"));
const AvailabilityManager = lazy(() => import("./pages/doctor/AvailabilityManager"));

const AdminDashboard = lazy(() => import("./pages/admin/AdminDashboard"));
const AdminUsers = lazy(() => import("./pages/admin/AdminUsers"));
const AdminPharmacy = lazy(() => import("./pages/admin/AdminPharmacy"));
const AdminDoctors = lazy(() => import("./pages/admin/AdminDoctors"));
const AdminAuditLogs = lazy(() => import("./pages/admin/AdminAuditLogs"));
const AdminComplaints = lazy(() => import("./pages/admin/AdminComplaints"));
const PatientComplaints = lazy(() => import("./pages/PatientComplaints"));

const RouteLoading = () => (
  <div className="flex min-h-[40vh] items-center justify-center">
    <div className="h-10 w-10 animate-spin rounded-full border-b-2 border-indigo-600" />
  </div>
);

const RootRedirect = () => {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  if (user.role === "DOCTOR")
    return <Navigate to="/doctor/dashboard" replace />;
  if (user.role === "ADMIN") return <Navigate to="/admin/dashboard" replace />;
  return <Navigate to="/dashboard" replace />;
};

const AppFrame = () => {
  const { user } = useAuth();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const closeSidebar = useCallback(() => setSidebarOpen(false), []);

  return (
    <div className="app-shell flex min-h-screen flex-col">
      {user && (
        <Navbar
          onMenuClick={() => setSidebarOpen((open) => !open)}
          menuOpen={sidebarOpen}
        />
      )}
      <div className="mx-auto flex w-full max-w-[1600px] flex-1">
        {user && (
          <Sidebar
            role={user.role}
            open={sidebarOpen}
            onClose={closeSidebar}
          />
        )}
        <main className="min-w-0 flex-1 page-enter">
          <Suspense fallback={<RouteLoading />}>
          <Routes>
              {/* Public Routes */}
              <Route path="/" element={<RootRedirect />} />
              <Route path="/login" element={<Login />} />
              <Route path="/admin/login" element={<Login adminOnly />} />
              <Route path="/register" element={<Register />} />
              <Route path="/shared-document" element={<SharedDocument />} />
              <Route
                path="/unauthorized"
                element={
                  <div className="p-16 text-center space-y-2">
                    <h2 className="text-2xl font-black text-red-600">
                      403 - Unauthorized Access
                    </h2>
                    <p className="text-gray-500">
                      You do not have permission to view this portal.
                    </p>
                  </div>
                }
              />

              {/* Shared Authenticated Routes */}
              <Route
                element={
                  <ProtectedRoute
                    allowedRoles={["PATIENT", "DOCTOR", "ADMIN"]}
                  />
                }
              >
                <Route path="/notifications" element={<Notifications />} />
              </Route>

              {/* Patient Protected Routes */}
              <Route element={<ProtectedRoute allowedRoles={["PATIENT"]} />}>
                <Route path="/dashboard" element={<PatientDashboard />} />
                <Route path="/doctors" element={<DoctorSearch />} />
                <Route path="/appointments" element={<PatientAppointments />} />
                <Route
                  path="/medical-records"
                  element={<MedicalRecords key="timeline" />}
                />
                <Route path="/medical-locker" element={<MedicalLocker />} />
                <Route
                  path="/prescriptions"
                  element={
                    <MedicalRecords key="prescriptions" initialTab="prescriptions" />
                  }
                />
                <Route path="/pharmacy" element={<PharmacyCatalog />} />
                <Route path="/ai-assistant" element={<AIAssistant />} />
                <Route path="/whatsapp" element={<WhatsAppSettings />} />
                <Route path="/support" element={<PatientComplaints />} />
              </Route>

              {/* Doctor Protected Routes */}
              <Route element={<ProtectedRoute allowedRoles={["DOCTOR"]} />}>
                <Route path="/doctor/dashboard" element={<DoctorDashboard />} />
                <Route
                  path="/doctor/appointments"
                  element={<DoctorAppointments />}
                />
                <Route path="/doctor/patients" element={<DoctorPatients />} />
                <Route
                  path="/doctor/patients/:patientId"
                  element={<DoctorPatientDetail />}
                />
                <Route
                  path="/doctor/prescribe/:appointmentId"
                  element={<PrescriptionWriter />}
                />
                <Route
                  path="/doctor/availability"
                  element={<AvailabilityManager />}
                />
              </Route>

              {/* Admin Protected Routes */}
              <Route
                element={
                  <ProtectedRoute
                    allowedRoles={["ADMIN"]}
                    unauthenticatedPath="/admin/login"
                  />
                }
              >
                <Route path="/admin/dashboard" element={<AdminDashboard />} />
                <Route path="/admin/users" element={<AdminUsers />} />
                <Route path="/admin/pharmacy" element={<AdminPharmacy />} />
                <Route path="/admin/doctors" element={<AdminDoctors />} />
                <Route path="/admin/audit" element={<AdminAuditLogs />} />
                <Route path="/admin/complaints" element={<AdminComplaints />} />
              </Route>

              <Route path="*" element={<RootRedirect />} />
          </Routes>
          </Suspense>
        </main>
      </div>
    </div>
  );
};

function App() {
  return (
    <AuthProvider>
      <Router>
        <AppFrame />
      </Router>
    </AuthProvider>
  );
}

export default App;
