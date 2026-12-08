import React, { useCallback, useState } from "react";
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

// Auth & Shared Pages
import Login from "./pages/Login";
import Register from "./pages/Register";
import Notifications from "./pages/Notifications";
import SharedDocument from "./pages/SharedDocument";

// Patient Pages
import PatientDashboard from "./pages/PatientDashboard";
import PatientAppointments from "./pages/PatientAppointments";
import DoctorSearch from "./pages/DoctorSearch";
import MedicalRecords from "./pages/MedicalRecords";
import MedicalLocker from "./pages/MedicalLocker";
import PharmacyCatalog from "./pages/PharmacyCatalog";
import AIAssistant from "./pages/AIAssistant";
import WhatsAppSettings from "./pages/WhatsAppSettings";

// Doctor Pages
import DoctorDashboard from "./pages/doctor/DoctorDashboard";
import DoctorAppointments from "./pages/doctor/DoctorAppointments";
import DoctorPatients from "./pages/doctor/DoctorPatients";
import DoctorPatientDetail from "./pages/doctor/DoctorPatientDetail";
import PrescriptionWriter from "./pages/doctor/PrescriptionWriter";
import AvailabilityManager from "./pages/doctor/AvailabilityManager";

// Admin Pages
import AdminDashboard from "./pages/admin/AdminDashboard";
import AdminUsers from "./pages/admin/AdminUsers";
import AdminPharmacy from "./pages/admin/AdminPharmacy";
import AdminDoctors from "./pages/admin/AdminDoctors";
import AdminAuditLogs from "./pages/admin/AdminAuditLogs";
import AdminComplaints from "./pages/admin/AdminComplaints";
import PatientComplaints from "./pages/PatientComplaints";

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
