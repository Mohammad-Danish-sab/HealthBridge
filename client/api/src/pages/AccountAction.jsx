import React, { useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { ArrowRight, HeartPulse, LockKeyhole } from "lucide-react";
import { authService } from "../services/authService";

export default function AccountAction() {
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const verification = location.pathname === "/verify-email";
  const token = searchParams.get("token") || "";
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [status, setStatus] = useState("ready");
  const [message, setMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setMessage("");
    if (!token) {
      setStatus("error");
      setMessage(
        verification
          ? "This verification link is missing its token."
          : "This password reset link is missing its token.",
      );
      return;
    }
    if (!verification && password !== confirmation) {
      setStatus("error");
      setMessage("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      const response = verification
        ? await authService.verifyEmail(token)
        : await authService.resetPassword(token, password);
      setStatus("success");
      setMessage(response.message);
    } catch (requestError) {
      setStatus("error");
      setMessage(
        requestError.response?.data?.detail ||
          `This ${verification ? "verification" : "password reset"} link could not be used.`,
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen px-4 py-8 sm:grid sm:place-items-center">
      <div className="w-full max-w-md rounded-3xl border border-slate-200 bg-white p-6 shadow-xl sm:p-9">
        <div className="grid h-11 w-11 place-items-center rounded-2xl bg-indigo-600 text-white">
          <HeartPulse className="h-6 w-6" />
        </div>
        <h1 className="mt-6 text-2xl font-black text-slate-950">
          {verification ? "Verify your email" : "Choose a new password"}
        </h1>
        {status === "success" ? (
          <div role="status" className="mt-5 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{message}</div>
        ) : (
          <form onSubmit={submit} className="mt-5 space-y-4">
            {message && <div role="alert" className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800">{message}</div>}
            {verification ? (
              <p className="text-sm leading-6 text-slate-600">Confirm your email address to activate sign-in.</p>
            ) : (
              <>
                <label className="block text-sm font-bold text-slate-700">
                  New password
                  <span className="relative mt-2 block">
                    <LockKeyhole className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
                    <input required minLength={8} maxLength={128} type="password" autoComplete="new-password" value={password} onChange={(event) => setPassword(event.target.value)} className="w-full rounded-xl border border-slate-200 py-2.5 pr-3 pl-10 outline-none focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100" />
                  </span>
                </label>
                <label className="block text-sm font-bold text-slate-700">
                  Confirm password
                  <input required minLength={8} maxLength={128} type="password" autoComplete="new-password" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal outline-none focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100" />
                </label>
              </>
            )}
            <button disabled={submitting} className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 py-3 text-sm font-bold text-white disabled:opacity-60">
              {submitting ? "Please wait…" : verification ? "Verify email" : "Update password"} {!submitting && <ArrowRight className="h-4 w-4" />}
            </button>
          </form>
        )}
        {status === "success" && (
          <p className="mt-5 text-center text-sm text-slate-600">
            <Link to="/login" className="font-bold text-indigo-600">Continue to sign in</Link>
          </p>
        )}
      </div>
    </div>
  );
}
