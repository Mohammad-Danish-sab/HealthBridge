import { useEffect, useState } from "react";
import { FileText, ShieldCheck } from "lucide-react";
import { medicalLockerService } from "../services/medicalLockerService";

const SharedDocument = () => {
  const [documentUrl, setDocumentUrl] = useState("");
  const [contentType, setContentType] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    let objectUrl = "";
    const token = new URLSearchParams(window.location.hash.slice(1)).get(
      "token",
    );
    window.history.replaceState(
      window.history.state,
      "",
      `${window.location.pathname}${window.location.search}`,
    );

    const loadSharedDocument = async () => {
      if (!token) {
        setError("This sharing link is incomplete or invalid.");
        setLoading(false);
        return;
      }
      try {
        const result = await medicalLockerService.accessSharedDocument(token);
        if (!active) return;
        objectUrl = URL.createObjectURL(result.blob);
        setContentType(result.contentType || result.blob.type);
        setDocumentUrl(objectUrl);
      } catch {
        if (active) {
          setError(
            "This document link is unavailable, expired, or has been revoked.",
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    };

    loadSharedDocument();
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, []);

  return (
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col px-4 py-8 sm:px-6">
      <header className="mb-5 flex items-center gap-3">
        <span className="rounded-xl bg-indigo-100 p-2.5 text-indigo-700">
          <ShieldCheck className="h-5 w-5" />
        </span>
        <div>
          <p className="text-xs font-bold uppercase tracking-wider text-indigo-700">
            HealthBridge secure share
          </p>
          <h1 className="text-lg font-black text-slate-950">
            Shared medical document
          </h1>
        </div>
      </header>
      <section className="flex min-h-[65vh] flex-1 items-center justify-center overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        {loading ? (
          <p className="text-sm text-slate-500">Checking secure access…</p>
        ) : error ? (
          <div className="max-w-md px-6 text-center">
            <FileText className="mx-auto h-10 w-10 text-slate-400" />
            <h2 className="mt-3 font-bold text-slate-900">
              Document unavailable
            </h2>
            <p role="alert" className="mt-2 text-sm text-slate-600">
              {error}
            </p>
          </div>
        ) : contentType === "application/pdf" ? (
          <iframe
            src={documentUrl}
            title="Read-only shared medical document"
            className="h-[75vh] w-full"
          />
        ) : contentType?.startsWith("image/") ? (
          <img
            src={documentUrl}
            alt="Read-only shared medical document"
            className="max-h-[75vh] max-w-full object-contain p-4"
          />
        ) : (
          <p className="p-6 text-center text-sm text-slate-600">
            Preview is not available for this document type.
          </p>
        )}
      </section>
      <p className="mt-4 text-center text-xs text-slate-500">
        Read-only access. The owner can revoke access at any time.
      </p>
    </main>
  );
};

export default SharedDocument;
