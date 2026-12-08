import React, { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, MessageCircle, RotateCw } from "lucide-react";
import { whatsappService } from "../services/whatsappService";

const preferenceFields = [
  ["appointment_notifications", "Appointment notifications"],
  ["payment_notifications", "Payment notifications"],
  ["prescription_notifications", "Prescription notifications"],
  ["medicine_reminders", "Medicine reminders"],
  ["follow_up_reminders", "Follow-up reminders"],
  ["lab_report_notifications", "Lab report notifications"],
  ["general_notifications", "General healthcare notifications"],
  ["promotional_notifications", "Promotional notifications"],
];

export default function WhatsAppSettings() {
  const [status, setStatus] = useState({ verified: false, phone: null });
  const [preferences, setPreferences] = useState(null);
  const [phone, setPhone] = useState("");
  const [otp, setOtp] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setError("");
    try {
      const [nextStatus, nextPreferences] = await Promise.all([
        whatsappService.getStatus(),
        whatsappService.getPreferences(),
      ]);
      setStatus(nextStatus);
      setPhone(nextStatus.phone || "");
      setPreferences(nextPreferences);
    } catch (requestError) {
      setError(requestError.response?.data?.detail || "Unable to load WhatsApp settings.");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const sendOtp = async (resend = false) => {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = resend
        ? await whatsappService.resendVerification()
        : await whatsappService.startVerification(phone);
      setMessage(result.detail);
    } catch (requestError) {
      setError(requestError.response?.data?.detail || "Unable to send the verification OTP.");
    } finally {
      setBusy(false);
    }
  };

  const verifyOtp = async () => {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await whatsappService.verify(otp);
      setMessage(result.detail);
      setOtp("");
      await load();
    } catch (requestError) {
      setError(requestError.response?.data?.detail || "Unable to verify the OTP.");
    } finally {
      setBusy(false);
    }
  };

  const togglePreference = async (field) => {
    if (!preferences) return;
    const next = { ...preferences, [field]: !preferences[field] };
    setPreferences(next);
    try {
      setPreferences(await whatsappService.updatePreferences({ [field]: next[field] }));
    } catch (requestError) {
      setPreferences(preferences);
      setError(requestError.response?.data?.detail || "Unable to update the preference.");
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <div className="flex items-center gap-3">
        <MessageCircle className="h-7 w-7 text-emerald-600" />
        <h1 className="text-3xl font-black text-slate-950">WhatsApp settings</h1>
      </div>

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          {error}
        </div>
      )}
      {message && (
        <div role="status" className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
          {message}
        </div>
      )}

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-bold text-slate-950">Phone verification</h2>
            <p className="mt-1 text-sm text-slate-500">
              Add your international WhatsApp number with country code.
            </p>
          </div>
          {status.verified && (
            <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-700">
              Verified
            </span>
          )}
        </div>
        <div className="grid gap-3 sm:grid-cols-[1fr_auto]">
          <input
            type="tel"
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
            placeholder="+1 555 123 4567"
            className="rounded-xl border border-slate-300 px-4 py-3 text-sm outline-none focus:border-indigo-500"
          />
          <button type="button" onClick={() => sendOtp(false)} disabled={busy || !phone.trim()} className="rounded-xl bg-emerald-600 px-4 py-3 text-sm font-bold text-white disabled:opacity-60">
            Send OTP
          </button>
        </div>
        <div className="mt-3 grid gap-3 sm:grid-cols-[1fr_auto_auto]">
          <input
            inputMode="numeric"
            value={otp}
            onChange={(event) => setOtp(event.target.value.replace(/\D/g, "").slice(0, 10))}
            placeholder="Enter OTP"
            className="rounded-xl border border-slate-300 px-4 py-3 text-sm outline-none focus:border-indigo-500"
          />
          <button type="button" onClick={verifyOtp} disabled={busy || otp.length < 4} className="rounded-xl border border-indigo-200 px-4 py-3 text-sm font-bold text-indigo-700 disabled:opacity-60">
            Verify
          </button>
          <button type="button" onClick={() => sendOtp(true)} disabled={busy} className="inline-flex items-center justify-center gap-2 rounded-xl px-4 py-3 text-sm font-bold text-slate-600 disabled:opacity-60">
            <RotateCw className="h-4 w-4" /> Resend
          </button>
        </div>
      </section>

      {preferences && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="mb-4 font-bold text-slate-950">Notification preferences</h2>
          <div className="divide-y divide-slate-100">
            {preferenceFields.map(([field, label]) => (
              <label key={field} className="flex cursor-pointer items-center justify-between gap-4 py-3 text-sm text-slate-700">
                <span>{label}</span>
                <input
                  type="checkbox"
                  checked={Boolean(preferences[field])}
                  onChange={() => togglePreference(field)}
                  className="h-4 w-4 accent-indigo-600"
                />
              </label>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
