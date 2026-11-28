import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, HeartPulse, Mail } from "lucide-react";
import { authService } from "../services/authService";

export default function AccountEmailRequest({ verification = false }) {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setError("");
    setMessage("");
    setSubmitting(true);
    try {
      const response = verification
        ? await authService.resendVerification(email)
        : await authService.requestPasswordReset(email);
      setMessage(response.message);
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "The request could not be completed. Please try again.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen px-4 py-8 sm:grid sm:place-items-center">
      <form onSubmit={submit} className="w-full max-w-md rounded-3xl border border-slate-200 bg-white p-6 shadow-xl sm:p-9">
        <div className="grid h-11 w-11 place-items-center rounded-2xl bg-indigo-600 text-white">
          <HeartPulse className="h-6 w-6" />
        </div>
        <h1 className="mt-6 text-2xl font-black text-slate-950">
          {verification ? "Resend verification email" : "Reset your password"}
        </h1>
        <p className="mt-2 text-sm leading-6 text-slate-500">
          {verification
            ? "Enter the email address used for your account. If it needs verification, we’ll send a new link."
            : "Enter your account email. If an active account exists, we’ll send a password reset link."}
        </p>
        {message && <div role="status" className="mt-5 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{message}</div>}
        {error && <div role="alert" className="mt-5 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800">{error}</div>}
        <label className="mt-6 block text-sm font-bold text-slate-700">
          Email address
          <div className="relative mt-2">
            <Mail className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <input
              required
              type="email"
              autoComplete="email"
              maxLength={320}
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="w-full rounded-xl border border-slate-200 py-2.5 pr-3 pl-10 outline-none focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100"
            />
          </div>
        </label>
        <button disabled={submitting} className="mt-6 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 py-3 text-sm font-bold text-white disabled:opacity-60">
          {submitting ? "Sending…" : "Send email"} {!submitting && <ArrowRight className="h-4 w-4" />}
        </button>
        <p className="mt-5 text-center text-sm text-slate-600">
          <Link to="/login" className="font-bold text-indigo-600">Back to sign in</Link>
        </p>
      </form>
    </div>
  );
}
