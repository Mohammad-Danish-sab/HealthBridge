import React, { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { appointmentService } from "../../services/appointmentService";
import {
  Calendar,
  Users,
  Clock,
  ArrowRight,
} from "lucide-react";

const DoctorDashboard = () => {
  const { user } = useAuth();
  const [appointments, setAppointments] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchAppointments = async () => {
      try {
        const data = await appointmentService.getMyAppointments();
        setAppointments(data);
      } catch (err) {
        console.error("Failed to load appointments:", err);
      } finally {
        setLoading(false);
      }
    };
    if (user) fetchAppointments();
  }, [user]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-600"></div>
      </div>
    );
  }

  const today = new Date();
  const todayStr = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  const todaysAppointments = appointments.filter(
    (a) => a.appointment_date === todayStr,
  );
  const pendingAppointments = appointments.filter(
    (a) => a.status === "PENDING",
  );
  const uniquePatients = [...new Set(appointments.map((a) => a.patient_id))];

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:space-y-8 sm:px-6 sm:py-8 lg:px-8">
      {/* Welcome Banner */}
      <div className="flex flex-col gap-5 rounded-2xl bg-gradient-to-r from-emerald-600 to-teal-600 p-5 text-white shadow-lg sm:p-8 md:flex-row md:items-center md:justify-between">
        <div className="min-w-0">
          <h1 className="text-2xl font-black leading-tight sm:text-3xl">Dr. {user.full_name}'s Portal</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-emerald-100 sm:text-base">
            Manage your schedule, consult patients, and issue digital
            prescriptions securely.
          </p>
        </div>
        <Link
          to="/doctor/availability"
          className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-bold text-emerald-600 shadow transition hover:bg-emerald-50 md:w-auto md:shrink-0"
        >
          <Clock className="h-5 w-5" /> Manage Availability
        </Link>
      </div>

      {/* Metrics Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-6 lg:grid-cols-3">
        <div className="flex items-center justify-between gap-4 rounded-2xl border border-gray-100 bg-white p-5 shadow-sm sm:p-6">
          <div className="min-w-0">
            <p className="text-sm font-medium text-gray-500">Today's Visits</p>
            <h3 className="text-2xl font-bold text-gray-900 mt-1">
              {todaysAppointments.length}
            </h3>
          </div>
          <Calendar className="h-10 w-10 shrink-0 text-emerald-500 p-2 bg-emerald-50 rounded-xl" />
        </div>

        <div className="flex items-center justify-between gap-4 rounded-2xl border border-gray-100 bg-white p-5 shadow-sm sm:p-6">
          <div className="min-w-0">
            <p className="text-sm font-medium text-gray-500">
              Pending Requests
            </p>
            <h3 className="text-2xl font-bold text-gray-900 mt-1">
              {pendingAppointments.length}
            </h3>
          </div>
          <Clock className="h-10 w-10 shrink-0 text-yellow-500 p-2 bg-yellow-50 rounded-xl" />
        </div>

        <div className="flex items-center justify-between gap-4 rounded-2xl border border-gray-100 bg-white p-5 shadow-sm sm:p-6 sm:col-span-2 lg:col-span-1">
          <div className="min-w-0">
            <p className="text-sm font-medium text-gray-500">Total Patients</p>
            <h3 className="text-2xl font-bold text-gray-900 mt-1">
              {uniquePatients.length}
            </h3>
          </div>
          <Users className="h-10 w-10 shrink-0 text-indigo-500 p-2 bg-indigo-50 rounded-xl" />
        </div>
      </div>

      {/* Recent Appointments & Actions */}
      <div className="space-y-4 rounded-2xl border border-gray-100 bg-white p-5 shadow-sm sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="min-w-0 font-bold text-gray-900">
            Pending & Upcoming Consultation Requests
          </h3>
          <Link
            to="/doctor/appointments"
            className="flex shrink-0 items-center gap-1 text-xs font-semibold text-indigo-600 hover:underline"
          >
            View All <ArrowRight className="h-3 w-3" />
          </Link>
        </div>
        {pendingAppointments.length === 0 ? (
          <p className="text-sm text-gray-500 py-6 text-center">
            No pending consultation requests.
          </p>
        ) : (
          <div className="space-y-3">
            {pendingAppointments.map((appt) => (
              <div
                key={appt.id}
                className="flex flex-col gap-4 rounded-xl bg-gray-50 p-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0">
                  <div className="font-semibold text-gray-900">
                    {appt.patient.full_name}
                  </div>
                  <div className="text-xs text-gray-500">
                    {appt.appointment_date} at {appt.start_time}
                  </div>
                  {appt.reason && (
                    <div className="text-xs text-indigo-600 mt-1">
                      "{appt.reason}"
                    </div>
                  )}
                </div>
                <Link
                  to="/doctor/appointments"
                  className="inline-flex w-full items-center justify-center rounded-lg bg-emerald-600 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-emerald-700 sm:w-auto"
                >
                  Review Request
                </Link>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export default DoctorDashboard;
