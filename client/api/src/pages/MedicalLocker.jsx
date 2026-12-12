import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CalendarDays,
  Download,
  Eye,
  FileText,
  FlaskConical,
  FolderOpen,
  Pencil,
  Pill,
  Search,
  Share2,
  Copy,
  Clock3,
  ShieldCheck,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { BrowserQRCodeSvgWriter } from "@zxing/browser";
import { healthProfileService } from "../services/healthProfileService";
import {
  clearLockerToken,
  medicalLockerService,
  setLockerToken,
} from "../services/medicalLockerService";

const categories = [
  "Lab report",
  "Prescription",
  "Imaging",
  "Discharge summary",
  "Vaccination",
  "Insurance",
  "Other",
];

const emptyForm = {
  name: "",
  category: "Other",
  folder: "",
  description: "",
  tags: "",
  doctor: "",
  facility: "",
  document_date: "",
};

const displayDate = (value) =>
  value
    ? new Date(`${value.slice(0, 10)}T00:00:00`).toLocaleDateString()
    : "Date not added";

const profileFields = [
  "phone",
  "date_of_birth",
  "gender",
  "blood_group",
  "emergency_contact_name",
  "emergency_contact_phone",
  "allergies",
  "conditions",
  "medications",
  "medical_history",
  "family_history",
];

const emptyProfile = Object.fromEntries(profileFields.map((field) => [field, ""]));

const HealthIdQr = ({ healthId }) => {
  const image = useMemo(() => {
    const svg = new BrowserQRCodeSvgWriter().write(healthId, 192, 192);
    const markup = new XMLSerializer().serializeToString(svg);
    return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(markup)}`;
  }, [healthId]);

  return <img src={image} alt={`QR code for Health ID ${healthId}`} className="h-36 w-36" />;
};

const ShareQr = ({ value }) => {
  const image = useMemo(() => {
    const svg = new BrowserQRCodeSvgWriter().write(value, 192, 192);
    const markup = new XMLSerializer().serializeToString(svg);
    return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(markup)}`;
  }, [value]);

  return <img src={image} alt="QR code for secure document link" className="h-36 w-36" />;
};

const MedicalLocker = () => {
  const [documents, setDocuments] = useState([]);
  const [activity, setActivity] = useState([]);
  const [healthProfile, setHealthProfile] = useState(null);
  const [profileForm, setProfileForm] = useState(emptyProfile);
  const [profileFormOpen, setProfileFormOpen] = useState(false);
  const [profileError, setProfileError] = useState("");
  const [profileSaving, setProfileSaving] = useState(false);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [folder, setFolder] = useState("");
  const [uploadedAfter, setUploadedAfter] = useState("");
  const [uploadedBefore, setUploadedBefore] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [uploadOpen, setUploadOpen] = useState(
    () => new URLSearchParams(window.location.search).get("upload") === "1",
  );
  const [editingDocument, setEditingDocument] = useState(null);
  const [form, setForm] = useState(emptyForm);
  const [selectedFile, setSelectedFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [shareFor, setShareFor] = useState(null);
  const [shares, setShares] = useState([]);
  const [shareLoading, setShareLoading] = useState(false);
  const [shareSaving, setShareSaving] = useState(false);
  const [shareRecipient, setShareRecipient] = useState("");
  const [shareExpiry, setShareExpiry] = useState("24");
  const [shareUrl, setShareUrl] = useState("");
  const [shareId, setShareId] = useState("");
  const [shareError, setShareError] = useState("");
  const [pinStatusLoading, setPinStatusLoading] = useState(true);
  const [pinConfigured, setPinConfigured] = useState(false);
  const [lockerUnlocked, setLockerUnlocked] = useState(false);
  const [pinMode, setPinMode] = useState("verify");
  const [pin, setPin] = useState("");
  const [confirmPin, setConfirmPin] = useState("");
  const [currentPin, setCurrentPin] = useState("");
  const [resetPassword, setResetPassword] = useState("");
  const [resetOtp, setResetOtp] = useState("");
  const [pinError, setPinError] = useState("");

  const loadDocuments = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const results = await medicalLockerService.getDocuments();
      setDocuments(results);
    } catch (loadError) {
      setError(
        loadError.response?.data?.detail ||
          "Your medical documents could not be loaded. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  const loadActivity = useCallback(async () => {
    try {
      setActivity(await medicalLockerService.getActivity(20));
    } catch (loadError) {
      setError(
        loadError.response?.data?.detail ||
          "Recent medical locker activity could not be loaded.",
      );
    }
  }, []);

  const loadHealthProfile = useCallback(async () => {
    setProfileError("");
    try {
      const profile = await healthProfileService.getMyProfile();
      setHealthProfile(profile);
      setProfileForm(
        Object.fromEntries(
          profileFields.map((field) => [field, profile[field] || ""]),
        ),
      );
    } catch (loadError) {
      setProfileError(
        loadError.response?.data?.detail ||
          "Your digital health profile could not be loaded.",
      );
    }
  }, []);

  useEffect(() => {
    const loadPinStatus = async () => {
      try {
        const status = await medicalLockerService.getPinStatus();
        setPinConfigured(status.configured);
        setPinMode(status.configured ? "verify" : "setup");
      } catch (statusError) {
        setPinError(statusError.response?.data?.detail || "Locker status could not be loaded.");
      } finally {
        setPinStatusLoading(false);
      }
    };
    loadPinStatus();
  }, []);

  useEffect(() => {
    if (!lockerUnlocked) return;
    loadDocuments();
    loadActivity();
    loadHealthProfile();
  }, [lockerUnlocked, loadActivity, loadDocuments, loadHealthProfile]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("upload") === "1") {
      window.history.replaceState(
        window.history.state,
        "",
        window.location.pathname,
      );
    }
  }, []);

  useEffect(
    () => () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    },
    [previewUrl],
  );

  const handleLock = useCallback(async () => {
    try {
      await medicalLockerService.lock();
    } finally {
      clearLockerToken();
      setLockerUnlocked(false);
      setPin("");
      setConfirmPin("");
      setPinMode("verify");
    }
  }, []);

  useEffect(() => {
    if (!lockerUnlocked) return undefined;
    let timer;
    const resetTimer = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => handleLock(), 5 * 60 * 1000);
    };
    ["mousedown", "keydown", "touchstart", "scroll"].forEach((eventName) =>
      window.addEventListener(eventName, resetTimer, { passive: true }),
    );
    resetTimer();
    return () => {
      window.clearTimeout(timer);
      ["mousedown", "keydown", "touchstart", "scroll"].forEach((eventName) =>
        window.removeEventListener(eventName, resetTimer),
      );
    };
  }, [lockerUnlocked, handleLock]);

  const submitPin = async (event) => {
    event.preventDefault();
    setPinError("");
    try {
      if (pinMode === "setup") {
        await medicalLockerService.setupPin(pin, confirmPin);
        setPinConfigured(true);
        setPinMode("verify");
        setPin("");
        setConfirmPin("");
        setNotice("Locker PIN configured. Verify it to unlock.");
      } else if (pinMode === "verify") {
        const result = await medicalLockerService.verifyPin(pin);
        setLockerToken(result.locker_token);
        setPin("");
        setLockerUnlocked(true);
      } else if (pinMode === "change") {
        await medicalLockerService.changePin(currentPin, pin, confirmPin);
        setPinMode("verify");
        setPin("");
        setConfirmPin("");
        setCurrentPin("");
        setNotice("Locker PIN changed.");
      } else if (pinMode === "reset") {
        await medicalLockerService.resetPin(resetPassword, resetOtp, pin, confirmPin);
        setPinMode("verify");
        setPin("");
        setConfirmPin("");
        setResetPassword("");
        setResetOtp("");
        setNotice("Locker PIN reset.");
      }
    } catch (submitError) {
      setPinError(submitError.response?.data?.detail || "PIN verification failed.");
    }
  };

  const folders = useMemo(
    () =>
      [...new Set(documents.map((document) => document.folder).filter(Boolean))]
        .sort((first, second) => first.localeCompare(second)),
    [documents],
  );
  const normalizedSearch = search.trim().toLocaleLowerCase();
  const visibleDocuments = documents.filter((document) => {
    const matchesSearch =
      !normalizedSearch ||
      [
        document.name,
        document.doctor,
        document.facility,
        document.folder,
        ...(document.tags || []),
      ]
        .filter(Boolean)
        .some((value) => value.toLocaleLowerCase().includes(normalizedSearch));
    const uploadedDate = document.created_at?.slice(0, 10) || "";
    return (
      matchesSearch &&
      (!category || document.category === category) &&
      (!folder || document.folder === folder) &&
      (!uploadedAfter || uploadedDate >= uploadedAfter) &&
      (!uploadedBefore || uploadedDate <= uploadedBefore)
    );
  });
  const labCount = documents.filter(
    (document) => document.category === "Lab report",
  ).length;
  const prescriptionCount = documents.filter(
    (document) => document.category === "Prescription",
  ).length;

  const openUpload = () => {
    setEditingDocument(null);
    setSelectedFile(null);
    setForm(emptyForm);
    setError("");
    setUploadOpen(true);
  };

  const openEdit = (document) => {
    setEditingDocument(document);
    setSelectedFile(null);
    setForm({
      name: document.name,
      category: document.category,
      folder: document.folder,
      description: document.description || "",
      tags: (document.tags || []).join(", "),
      doctor: document.doctor || "",
      facility: document.facility || "",
      document_date: document.document_date || "",
    });
    setError("");
    setUploadOpen(true);
  };

  const closeForm = () => {
    setUploadOpen(false);
    setEditingDocument(null);
    setSelectedFile(null);
  };

  const openProfileForm = () => {
    setProfileForm(
      Object.fromEntries(
        profileFields.map((field) => [
          field,
          healthProfile?.[field] || "",
        ]),
      ),
    );
    setProfileError("");
    setProfileFormOpen(true);
  };

  const saveProfile = async (event) => {
    event.preventDefault();
    setProfileSaving(true);
    setProfileError("");
    try {
      const updatedProfile = await healthProfileService.updateMyProfile({
        ...profileForm,
        date_of_birth: profileForm.date_of_birth || null,
        blood_group: profileForm.blood_group || null,
      });
      setHealthProfile(updatedProfile);
      setProfileFormOpen(false);
      setNotice("Your digital health profile was updated.");
    } catch (saveError) {
      setProfileError(
        saveError.response?.data?.detail ||
          "Your health profile could not be saved.",
      );
    } finally {
      setProfileSaving(false);
    }
  };

  const submitForm = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    const updates = {
      name: form.name.trim(),
      category: form.category,
      folder: form.folder.trim(),
      description: form.description.trim() || null,
      tags: form.tags
        .split(",")
        .map((tag) => tag.trim())
        .filter(Boolean),
      doctor: form.doctor.trim() || null,
      facility: form.facility.trim() || null,
      document_date: form.document_date || null,
    };

    try {
      if (editingDocument) {
        await medicalLockerService.updateDocument(editingDocument.id, updates);
        setNotice("Document details updated.");
      } else {
        if (!selectedFile) {
          setError("Choose a PDF, JPG, JPEG, or PNG document to upload.");
          setSaving(false);
          return;
        }
        const formData = new FormData();
        formData.append("file", selectedFile);
        formData.append("category", updates.category);
        formData.append("folder", updates.folder);
        formData.append("description", updates.description || "");
        formData.append("tags", updates.tags.join(", "));
        formData.append("doctor", updates.doctor || "");
        formData.append("facility", updates.facility || "");
        if (updates.document_date) {
          formData.append("document_date", updates.document_date);
        }
        const uploaded = await medicalLockerService.uploadDocument(formData);
        if (updates.name && updates.name !== uploaded.name) {
          await medicalLockerService.updateDocument(uploaded.id, {
            name: updates.name,
          });
        }
        setNotice("Your document was added to the locker.");
      }
      closeForm();
      await Promise.all([loadDocuments(), loadActivity()]);
    } catch (saveError) {
      setError(
        saveError.response?.data?.detail ||
          "The document could not be saved. Please try again.",
      );
    } finally {
      setSaving(false);
    }
  };

  const openPreview = async (document) => {
    setError("");
    setNotice("");
    try {
      const blob = await medicalLockerService.getDocumentContent(document.id);
      setPreviewUrl(URL.createObjectURL(blob));
      setPreview(document);
      loadActivity();
    } catch (previewError) {
      setError(
        previewError.response?.data?.detail ||
          "This document could not be previewed.",
      );
    }
  };

  const closePreview = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl("");
    setPreview(null);
  };

  const downloadDocument = async (document) => {
    setError("");
    try {
      const blob = await medicalLockerService.getDocumentContent(
        document.id,
        true,
      );
      const url = URL.createObjectURL(blob);
      const link = window.document.createElement("a");
      link.href = url;
      link.download = document.original_filename;
      link.click();
      URL.revokeObjectURL(url);
      loadActivity();
    } catch (downloadError) {
      setError(
        downloadError.response?.data?.detail ||
          "This document could not be downloaded.",
      );
    }
  };

  const removeDocument = async (document) => {
    if (!window.confirm(`Delete "${document.name}" from your medical locker?`)) {
      return;
    }
    setError("");
    setNotice("");
    try {
      await medicalLockerService.deleteDocument(document.id);
      setNotice("Document deleted from your locker.");
      await Promise.all([loadDocuments(), loadActivity()]);
    } catch (deleteError) {
      setError(
        deleteError.response?.data?.detail ||
          "This document could not be deleted.",
      );
    }
  };

  const openShareManager = async (document) => {
    setShareFor(document);
    setShares([]);
    setShareUrl("");
    setShareId("");
    setShareRecipient("");
    setShareExpiry("24");
    setShareError("");
    setShareLoading(true);
    try {
      setShares(await medicalLockerService.getShares(document.id));
    } catch (loadError) {
      setShareError(
        loadError.response?.data?.detail ||
          "Share history could not be loaded.",
      );
    } finally {
      setShareLoading(false);
    }
  };

  const closeShareManager = () => {
    setShareFor(null);
    setShareUrl("");
    setShareId("");
    setShareError("");
  };

  const createShareLink = async (event) => {
    event.preventDefault();
    if (!shareFor) return;
    setShareSaving(true);
    setShareError("");
    try {
      const created = await medicalLockerService.createShare(shareFor.id, {
        recipient: shareRecipient.trim() || null,
        expires_in_hours: Number(shareExpiry),
      });
      setShareUrl(
        `${window.location.origin}/shared-document#token=${encodeURIComponent(created.token)}`,
      );
      setShareId(created.id);
      setShares(await medicalLockerService.getShares(shareFor.id));
      loadActivity();
    } catch (createError) {
      setShareError(
        createError.response?.data?.detail ||
          "A secure share link could not be created.",
      );
    } finally {
      setShareSaving(false);
    }
  };

  const revokeShare = async (share) => {
    if (!shareFor) return;
    setShareError("");
    try {
      await medicalLockerService.revokeShare(shareFor.id, share.id);
      setShares(await medicalLockerService.getShares(shareFor.id));
      loadActivity();
      if (share.id === shareId) {
        setShareUrl("");
        setShareId("");
      }
    } catch (revokeError) {
      setShareError(
        revokeError.response?.data?.detail ||
          "This share link could not be revoked.",
      );
    }
  };

  const copyShareLink = async () => {
    try {
      await navigator.clipboard.writeText(shareUrl);
      setNotice("Secure share link copied.");
    } catch {
      setShareError("Clipboard access is unavailable. Select and copy the link.");
    }
  };

  return (
    pinStatusLoading ? (
      <section className="mx-auto max-w-7xl px-4 py-16 text-center text-slate-500">
        Loading locker security...
      </section>
    ) : !lockerUnlocked ? (
      <section className="mx-auto flex min-h-[70vh] max-w-md items-center px-4 py-10">
        <form onSubmit={submitPin} className="w-full rounded-3xl border border-slate-200 bg-white p-8 shadow-xl">
          <div className="mb-6 flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-100 text-indigo-700">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <h1 className="text-2xl font-black text-slate-900">
            {pinMode === "setup" ? "Set up your locker PIN" : pinMode === "change" ? "Change locker PIN" : pinMode === "reset" ? "Reset locker PIN" : "Unlock Medical Locker"}
          </h1>
          <p className="mt-2 text-sm text-slate-500">
            Enter exactly 4 digits. This PIN is never stored in plain text.
          </p>
          {pinMode === "change" && (
            <input type="password" inputMode="numeric" maxLength={4} value={currentPin} onChange={(event) => setCurrentPin(event.target.value.replace(/\D/g, "").slice(0, 4))} className="mt-5 w-full rounded-xl border border-slate-300 px-4 py-3 text-center" placeholder="Current 4-digit PIN" required />
          )}
          {pinMode === "reset" && (
            <>
              <input type="password" value={resetPassword} onChange={(event) => setResetPassword(event.target.value)} className="mt-5 w-full rounded-xl border border-slate-300 px-4 py-3" placeholder="Account password" required />
              <input inputMode="numeric" maxLength={6} value={resetOtp} onChange={(event) => setResetOtp(event.target.value.replace(/\D/g, "").slice(0, 6))} className="mt-3 w-full rounded-xl border border-slate-300 px-4 py-3" placeholder="Verified identity OTP (optional)" />
            </>
          )}
          {pinError && <div role="alert" className="mt-4 rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{pinError}</div>}
          <input
            type="password"
            inputMode="numeric"
            autoComplete="new-password"
            pattern="[0-9]{4}"
            maxLength={4}
            value={pin}
            onChange={(event) => setPin(event.target.value.replace(/\D/g, "").slice(0, 4))}
            className="mt-5 w-full rounded-xl border border-slate-300 px-4 py-3 text-center text-2xl font-bold tracking-[0.4em]"
            placeholder="••••"
            required
          />
          {(pinMode === "setup" || pinMode === "change" || pinMode === "reset") && (
            <input
              type="password"
              inputMode="numeric"
              pattern="[0-9]{4}"
              maxLength={4}
              value={confirmPin}
              onChange={(event) => setConfirmPin(event.target.value.replace(/\D/g, "").slice(0, 4))}
              className="mt-3 w-full rounded-xl border border-slate-300 px-4 py-3 text-center text-2xl font-bold tracking-[0.4em]"
              placeholder="Confirm"
              required
            />
          )}
          {pinConfigured && pinMode === "verify" && (
            <div className="mt-4 flex justify-between text-sm">
              <button type="button" onClick={() => setPinMode("change")} className="font-semibold text-indigo-700">Change PIN</button>
              <button type="button" onClick={async () => { try { await medicalLockerService.requestPinResetOtp(); setPinMode("reset"); } catch (error) { setPinError(error.response?.data?.detail || "Could not request PIN reset verification."); } }} className="font-semibold text-slate-600">Reset PIN</button>
            </div>
          )}
          <button type="submit" className="mt-5 w-full rounded-xl bg-indigo-700 px-4 py-3 font-bold text-white">
            {pinMode === "setup" ? "Set PIN" : pinMode === "change" ? "Change PIN" : pinMode === "reset" ? "Reset PIN" : "Unlock locker"}
          </button>
        </form>
      </section>
    ) :
    <section className="mx-auto max-w-7xl space-y-7 px-4 py-8 sm:px-6 lg:px-8">
      <header className="flex flex-col justify-between gap-5 rounded-3xl bg-gradient-to-br from-slate-950 via-indigo-950 to-indigo-800 p-7 text-white shadow-xl sm:flex-row sm:items-center sm:p-9">
        <div>
          <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-xs font-semibold text-indigo-100">
            <ShieldCheck className="h-4 w-4" />
            Private to you
          </div>
          <h1 className="text-3xl font-black tracking-tight sm:text-4xl">
            Medical locker
          </h1>
          <p className="mt-2 max-w-xl text-sm leading-6 text-indigo-100">
            Keep reports, prescriptions, and important health documents
            together. Your files are private and encrypted at rest.
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap gap-2">
          <button
            type="button"
            onClick={openUpload}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-bold text-indigo-800 shadow transition hover:bg-indigo-50"
          >
            <Upload className="h-4 w-4" />
            Upload document
          </button>
          <button
            type="button"
            onClick={handleLock}
            className="rounded-xl border border-white/20 bg-white/10 px-4 py-3 text-sm font-bold text-white hover:bg-white/15"
          >
            Lock locker
          </button>
        </div>
      </header>

      {profileError && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
        >
          {profileError}
        </div>
      )}
      {healthProfile && (
        <section className="grid gap-5 rounded-2xl border border-indigo-100 bg-white p-5 shadow-sm sm:grid-cols-[1fr_auto] sm:items-center sm:p-6">
          <div className="min-w-0">
            <div className="flex items-center gap-2 text-sm font-bold text-indigo-700">
              <ShieldCheck className="h-4 w-4" />
              Digital health identity
            </div>
            <h2 className="mt-2 text-xl font-black text-slate-950">
              {healthProfile.full_name}
            </h2>
            <p className="mt-1 text-sm text-slate-500">{healthProfile.email}</p>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <span className="rounded-lg bg-indigo-50 px-3 py-2 font-mono text-sm font-bold tracking-wider text-indigo-800">
                {healthProfile.health_id}
              </span>
              <button
                type="button"
                onClick={openProfileForm}
                className="rounded-lg border border-slate-200 px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              >
                Edit health profile
              </button>
            </div>
            <div className="mt-4 grid gap-2 text-sm text-slate-600 sm:grid-cols-2">
              <p>
                <span className="font-semibold text-slate-800">Blood group:</span>{" "}
                {healthProfile.blood_group || "Not added"}
              </p>
              <p>
                <span className="font-semibold text-slate-800">Phone:</span>{" "}
                {healthProfile.phone || "Not added"}
              </p>
              <p className="sm:col-span-2">
                <span className="font-semibold text-slate-800">Emergency contact:</span>{" "}
                {healthProfile.emergency_contact_name || "Not added"}
                {healthProfile.emergency_contact_phone
                  ? ` · ${healthProfile.emergency_contact_phone}`
                  : ""}
              </p>
              <p className="sm:col-span-2">
                <span className="font-semibold text-slate-800">Allergies:</span>{" "}
                {healthProfile.allergies || "None listed"}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-4 rounded-xl bg-slate-50 p-3 sm:flex-col sm:gap-2">
            <HealthIdQr healthId={healthProfile.health_id} />
            <p className="max-w-40 text-center text-[11px] leading-relaxed text-slate-500">
              This QR contains your Health ID only. It does not share your records.
            </p>
          </div>
        </section>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
        >
          {error}
        </div>
      )}
      {notice && (
        <div
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800"
        >
          {notice}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-3">
        {[
          ["All documents", documents.length, FileText, "text-indigo-600"],
          ["Lab reports", labCount, FlaskConical, "text-sky-600"],
          ["Prescriptions", prescriptionCount, Pill, "text-emerald-600"],
        ].map(([label, count, Icon, color]) => (
          <div
            key={label}
            className="flex items-center gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <span className={`rounded-xl bg-slate-50 p-3 ${color}`}>
              <Icon className="h-5 w-5" />
            </span>
            <div>
              <p className="text-sm font-medium text-slate-500">{label}</p>
              <p className="text-2xl font-black text-slate-900">{count}</p>
            </div>
          </div>
        ))}
      </div>

      <div className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="flex flex-col gap-3 lg:flex-row">
          <label className="relative min-w-0 flex-1">
            <span className="sr-only">Search medical documents</span>
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search document, doctor, or hospital"
              className="w-full rounded-xl border border-slate-200 py-3 pl-10 pr-4 text-sm outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
            />
          </label>
          <label>
            <span className="sr-only">Filter by category</span>
            <select
              value={category}
              onChange={(event) => setCategory(event.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-white px-3 py-3 text-sm text-slate-700 sm:min-w-44"
            >
              <option value="">All categories</option>
              {categories.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span className="sr-only">Filter by folder</span>
            <select
              value={folder}
              onChange={(event) => setFolder(event.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-white px-3 py-3 text-sm text-slate-700 sm:min-w-44"
            >
              <option value="">All folders</option>
              {folders.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <span className="text-xs font-semibold text-slate-500">
            Upload date
          </span>
          <label className="flex items-center gap-2 text-xs text-slate-500">
            <span>From</span>
            <input
              type="date"
              value={uploadedAfter}
              onChange={(event) => setUploadedAfter(event.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-2 text-sm text-slate-700"
            />
          </label>
          <label className="flex items-center gap-2 text-xs text-slate-500">
            <span>To</span>
            <input
              type="date"
              value={uploadedBefore}
              onChange={(event) => setUploadedBefore(event.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-2 text-sm text-slate-700"
            />
          </label>
        </div>

        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div>
            <h2 className="font-bold text-slate-900">
              {folder || "Your documents"}
            </h2>
            <p className="mt-1 text-xs text-slate-500">
              Newest uploads appear first
            </p>
          </div>
          <span className="text-xs font-semibold text-slate-500">
            {visibleDocuments.length} {visibleDocuments.length === 1 ? "file" : "files"}
          </span>
        </div>

        {loading ? (
          <div className="py-14 text-center text-sm text-slate-500">
            Loading your documents…
          </div>
        ) : visibleDocuments.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 px-5 py-14 text-center">
            <FolderOpen className="mx-auto h-9 w-9 text-slate-400" />
            <h3 className="mt-3 font-bold text-slate-800">
              {search || category || folder
                ? "No matching documents"
                : "Your locker is ready"}
            </h3>
            <p className="mx-auto mt-1 max-w-md text-sm text-slate-500">
              {search || category || folder
                ? "Try a different search or clear one of the filters."
                : "Upload a health document to start building your personal medical history."}
            </p>
            {!search && !category && !folder && (
              <button
                type="button"
                onClick={openUpload}
                className="mt-5 inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-indigo-700"
              >
                <Upload className="h-4 w-4" />
                Add your first document
              </button>
            )}
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {visibleDocuments.map((document) => (
              <article
                key={document.id}
                className="flex flex-col gap-4 py-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="flex min-w-0 items-start gap-3">
                  <span className="mt-0.5 rounded-xl bg-indigo-50 p-3 text-indigo-600">
                    <FileText className="h-5 w-5" />
                  </span>
                  <div className="min-w-0">
                    <h3 className="truncate font-bold text-slate-900">
                      {document.name}
                    </h3>
                    <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500">
                      <span className="font-semibold text-indigo-700">
                        {document.category}
                      </span>
                      <span>·</span>
                      <span>{displayDate(document.document_date)}</span>
                      {document.facility && (
                        <>
                          <span>·</span>
                          <span>{document.facility}</span>
                        </>
                      )}
                    </div>
                    {(document.folder || document.description) && (
                      <p className="mt-1 truncate text-xs text-slate-500">
                        {document.folder && (
                          <span className="mr-2 inline-flex items-center gap-1">
                            <FolderOpen className="h-3 w-3" />
                            {document.folder}
                          </span>
                        )}
                        {document.description}
                      </p>
                    )}
                    {document.tags?.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {document.tags.map((tag) => (
                          <span
                            key={tag}
                            className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600"
                          >
                            {tag}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-1 sm:pl-4">
                  <button
                    type="button"
                    onClick={() => openPreview(document)}
                    title="Preview document"
                    aria-label={`Preview ${document.name}`}
                    className="rounded-lg p-2 text-slate-500 hover:bg-indigo-50 hover:text-indigo-700"
                  >
                    <Eye className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => downloadDocument(document)}
                    title="Download document"
                    aria-label={`Download ${document.name}`}
                    className="rounded-lg p-2 text-slate-500 hover:bg-indigo-50 hover:text-indigo-700"
                  >
                    <Download className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => openShareManager(document)}
                    title="Share document securely"
                    aria-label={`Share ${document.name}`}
                    className="rounded-lg p-2 text-slate-500 hover:bg-indigo-50 hover:text-indigo-700"
                  >
                    <Share2 className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => openEdit(document)}
                    title="Edit document details"
                    aria-label={`Edit ${document.name}`}
                    className="rounded-lg p-2 text-slate-500 hover:bg-indigo-50 hover:text-indigo-700"
                  >
                    <Pencil className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => removeDocument(document)}
                    title="Delete document"
                    aria-label={`Delete ${document.name}`}
                    className="rounded-lg p-2 text-slate-500 hover:bg-rose-50 hover:text-rose-700"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="mb-4 flex items-center justify-between gap-3">
          <div>
            <h2 className="font-bold text-slate-900">Recent activity</h2>
            <p className="mt-1 text-xs text-slate-500">
              Uploads, document access, and sharing changes
            </p>
          </div>
          <Clock3 className="h-5 w-5 text-slate-400" />
        </div>
        {activity.length === 0 ? (
          <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-500">
            Your locker activity will appear here.
          </p>
        ) : (
          <ol className="divide-y divide-slate-100">
            {activity.slice(0, 6).map((event) => (
              <li
                key={event.id}
                className="flex flex-col justify-between gap-1 py-3 sm:flex-row sm:items-center"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-slate-800">
                    {event.document_name}
                  </p>
                  <p className="text-xs text-slate-500">{event.summary}</p>
                </div>
                <time className="shrink-0 text-xs text-slate-400">
                  {displayDate(event.created_at)}
                </time>
              </li>
            ))}
          </ol>
        )}
      </section>

      {uploadOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/60 p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="locker-form-title"
            className="my-auto w-full max-w-2xl rounded-2xl bg-white shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-slate-100 p-5 sm:px-6">
              <div>
                <h2 id="locker-form-title" className="text-lg font-black text-slate-900">
                  {editingDocument ? "Edit document details" : "Add to your locker"}
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  {editingDocument
                    ? "Update the document name, folder, or health details."
                    : "PDF, JPG, JPEG, or PNG · up to 15 MB"}
                </p>
              </div>
              <button
                type="button"
                onClick={closeForm}
                aria-label="Close"
                className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <form onSubmit={submitForm} className="space-y-4 p-5 sm:px-6 sm:py-6">
              {error && (
                <div role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-800">
                  {error}
                </div>
              )}
              {!editingDocument && (
                <label className="block">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">
                    Document file
                  </span>
                  <input
                    required
                    type="file"
                    accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                    onChange={(event) => setSelectedFile(event.target.files?.[0] || null)}
                    className="block w-full rounded-xl border border-slate-200 p-2.5 text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:text-sm file:font-bold file:text-indigo-700"
                  />
                </label>
              )}
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block sm:col-span-2">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">
                    Document name
                  </span>
                  <input
                    required
                    maxLength={255}
                    value={form.name || selectedFile?.name || ""}
                    onChange={(event) =>
                      setForm((current) => ({ ...current, name: event.target.value }))
                    }
                    className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
                  />
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">
                    Category
                  </span>
                  <select
                    value={form.category}
                    onChange={(event) =>
                      setForm((current) => ({ ...current, category: event.target.value }))
                    }
                    className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm"
                  >
                    {categories.map((item) => (
                      <option key={item}>{item}</option>
                    ))}
                  </select>
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">
                    Folder
                  </span>
                  <input
                    maxLength={500}
                    value={form.folder}
                    onChange={(event) =>
                      setForm((current) => ({ ...current, folder: event.target.value }))
                    }
                    placeholder="e.g. 2026 / Blood work"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
                  />
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">
                    Doctor
                  </span>
                  <input
                    maxLength={200}
                    value={form.doctor}
                    onChange={(event) =>
                      setForm((current) => ({ ...current, doctor: event.target.value }))
                    }
                    className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
                  />
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">
                    Hospital or lab
                  </span>
                  <input
                    maxLength={200}
                    value={form.facility}
                    onChange={(event) =>
                      setForm((current) => ({ ...current, facility: event.target.value }))
                    }
                    className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
                  />
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">
                    Report date
                  </span>
                  <span className="relative block">
                    <CalendarDays className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <input
                      type="date"
                      value={form.document_date}
                      onChange={(event) =>
                        setForm((current) => ({
                          ...current,
                          document_date: event.target.value,
                        }))
                      }
                      className="w-full rounded-xl border border-slate-200 py-2.5 pl-9 pr-3 text-sm"
                    />
                  </span>
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">
                    Tags
                  </span>
                  <input
                    value={form.tags}
                    onChange={(event) =>
                      setForm((current) => ({ ...current, tags: event.target.value }))
                    }
                    placeholder="annual, follow-up"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
                  />
                </label>
                <label className="block sm:col-span-2">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">
                    Notes
                  </span>
                  <textarea
                    rows={2}
                    maxLength={5000}
                    value={form.description}
                    onChange={(event) =>
                      setForm((current) => ({
                        ...current,
                        description: event.target.value,
                      }))
                    }
                    className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
                  />
                </label>
              </div>
              <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
                <button
                  type="button"
                  onClick={closeForm}
                  className="rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-indigo-700 disabled:opacity-60"
                >
                  {saving && <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />}
                  {saving
                    ? "Saving..."
                    : editingDocument
                      ? "Save changes"
                      : "Upload document"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {shareFor && (
        <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/60 p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="share-dialog-title"
            className="my-auto max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-slate-100 p-5 sm:px-6">
              <div className="min-w-0">
                <h2 id="share-dialog-title" className="text-lg font-black text-slate-900">
                  Share a document
                </h2>
                <p className="mt-1 truncate text-xs text-slate-500">
                  {shareFor.name} · read-only access
                </p>
              </div>
              <button
                type="button"
                onClick={closeShareManager}
                aria-label="Close sharing dialog"
                className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="space-y-5 p-5 sm:px-6 sm:py-6">
              <p className="rounded-xl bg-indigo-50 p-3 text-sm leading-relaxed text-indigo-900">
                Create a temporary link for a doctor, hospital, or lab. The
                link can view this document only, expires automatically, and
                can be revoked at any time.
              </p>
              {shareError && (
                <div role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-800">
                  {shareError}
                </div>
              )}
              <form
                onSubmit={createShareLink}
                className="grid gap-3 sm:grid-cols-[1fr_auto_auto]"
              >
                <label className="block">
                  <span className="sr-only">Recipient name</span>
                  <input
                    maxLength={200}
                    value={shareRecipient}
                    onChange={(event) => setShareRecipient(event.target.value)}
                    placeholder="Recipient (optional)"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
                  />
                </label>
                <label className="block">
                  <span className="sr-only">Link expiration</span>
                  <select
                    value={shareExpiry}
                    onChange={(event) => setShareExpiry(event.target.value)}
                    className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm"
                  >
                    <option value="1">Expires in 1 hour</option>
                    <option value="24">Expires in 1 day</option>
                    <option value="168">Expires in 7 days</option>
                    <option value="720">Expires in 30 days</option>
                  </select>
                </label>
                <button
                  type="submit"
                  disabled={shareSaving}
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-indigo-700 disabled:opacity-60"
                >
                  <Share2 className="h-4 w-4" />
                  {shareSaving ? "Creating..." : "Create link"}
                </button>
              </form>

              {shareUrl && (
                <div className="grid gap-4 rounded-xl border border-indigo-100 bg-indigo-50/50 p-4 sm:grid-cols-[1fr_auto] sm:items-center">
                  <div className="min-w-0">
                    <p className="text-sm font-bold text-slate-900">
                      Secure link ready
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      This link contains a private access token. Send it only to
                      the intended recipient.
                    </p>
                    <div className="mt-3 flex gap-2">
                      <input
                        readOnly
                        aria-label="Secure sharing link"
                        value={shareUrl}
                        onFocus={(event) => event.target.select()}
                        className="min-w-0 flex-1 rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs text-slate-700"
                      />
                      <button
                        type="button"
                        onClick={copyShareLink}
                        aria-label="Copy secure link"
                        className="rounded-lg border border-slate-200 bg-white p-2 text-indigo-700 hover:bg-indigo-50"
                      >
                        <Copy className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                  <ShareQr value={shareUrl} />
                </div>
              )}

              <div>
                <div className="mb-3 flex items-center gap-2">
                  <Clock3 className="h-4 w-4 text-slate-500" />
                  <h3 className="text-sm font-bold text-slate-900">
                    Sharing activity
                  </h3>
                </div>
                {shareLoading ? (
                  <p className="py-4 text-center text-sm text-slate-500">
                    Loading share history…
                  </p>
                ) : shares.length === 0 ? (
                  <p className="rounded-lg bg-slate-50 p-4 text-center text-sm text-slate-500">
                    No share links have been created for this document.
                  </p>
                ) : (
                  <div className="divide-y divide-slate-100 rounded-xl border border-slate-200">
                    {shares.map((share) => (
                      <div
                        key={share.id}
                        className="flex flex-col gap-2 p-3 sm:flex-row sm:items-center sm:justify-between"
                      >
                        <div>
                          <p className="text-sm font-semibold text-slate-800">
                            {share.recipient || "Unspecified recipient"}
                            <span
                              className={`ml-2 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                                share.status === "active"
                                  ? "bg-emerald-100 text-emerald-700"
                                  : share.status === "expired"
                                    ? "bg-slate-100 text-slate-600"
                                    : "bg-rose-100 text-rose-700"
                              }`}
                            >
                              {share.status}
                            </span>
                          </p>
                          <p className="mt-1 text-xs text-slate-500">
                            Expires {displayDate(share.expires_at)} · opened{" "}
                            {share.access_count}{" "}
                            {share.access_count === 1 ? "time" : "times"}
                            {share.last_accessed_at
                              ? ` · last opened ${displayDate(share.last_accessed_at)}`
                              : ""}
                          </p>
                        </div>
                        {share.status === "active" && (
                          <button
                            type="button"
                            onClick={() => revokeShare(share)}
                            className="self-start rounded-lg border border-rose-200 px-3 py-1.5 text-xs font-bold text-rose-700 hover:bg-rose-50 sm:self-auto"
                          >
                            Revoke access
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {profileFormOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/60 p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="health-profile-title"
            className="my-auto w-full max-w-3xl rounded-2xl bg-white shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-slate-100 p-5 sm:px-6">
              <div>
                <h2 id="health-profile-title" className="text-lg font-black text-slate-900">
                  Your health profile
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  Only you can view and update these details.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setProfileFormOpen(false)}
                aria-label="Close"
                className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <form onSubmit={saveProfile} className="space-y-4 p-5 sm:px-6 sm:py-6">
              {profileError && (
                <div role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-800">
                  {profileError}
                </div>
              )}
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">Phone</span>
                  <input
                    maxLength={30}
                    value={profileForm.phone}
                    onChange={(event) =>
                      setProfileForm((current) => ({ ...current, phone: event.target.value }))
                    }
                    className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
                  />
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">Date of birth</span>
                  <input
                    type="date"
                    value={profileForm.date_of_birth}
                    onChange={(event) =>
                      setProfileForm((current) => ({
                        ...current,
                        date_of_birth: event.target.value,
                      }))
                    }
                    className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
                  />
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">Gender</span>
                  <input
                    maxLength={40}
                    value={profileForm.gender}
                    onChange={(event) =>
                      setProfileForm((current) => ({ ...current, gender: event.target.value }))
                    }
                    className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
                  />
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">Blood group</span>
                  <select
                    value={profileForm.blood_group}
                    onChange={(event) =>
                      setProfileForm((current) => ({
                        ...current,
                        blood_group: event.target.value,
                      }))
                    }
                    className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm"
                  >
                    <option value="">Not specified</option>
                    {["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].map((group) => (
                      <option key={group}>{group}</option>
                    ))}
                  </select>
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">Emergency contact name</span>
                  <input
                    maxLength={200}
                    value={profileForm.emergency_contact_name}
                    onChange={(event) =>
                      setProfileForm((current) => ({
                        ...current,
                        emergency_contact_name: event.target.value,
                      }))
                    }
                    className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
                  />
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-sm font-semibold text-slate-700">Emergency contact phone</span>
                  <input
                    maxLength={30}
                    value={profileForm.emergency_contact_phone}
                    onChange={(event) =>
                      setProfileForm((current) => ({
                        ...current,
                        emergency_contact_phone: event.target.value,
                      }))
                    }
                    className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
                  />
                </label>
                {[
                  ["allergies", "Allergies"],
                  ["conditions", "Existing conditions"],
                  ["medications", "Current medications"],
                  ["medical_history", "Medical history"],
                  ["family_history", "Family medical history"],
                ].map(([field, label]) => (
                  <label key={field} className="block sm:col-span-2">
                    <span className="mb-1.5 block text-sm font-semibold text-slate-700">{label}</span>
                    <textarea
                      rows={2}
                      maxLength={field === "medical_history" ? 10000 : 5000}
                      value={profileForm[field]}
                      onChange={(event) =>
                        setProfileForm((current) => ({
                          ...current,
                          [field]: event.target.value,
                        }))
                      }
                      className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
                    />
                  </label>
                ))}
              </div>
              <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
                <button
                  type="button"
                  onClick={() => setProfileFormOpen(false)}
                  className="rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={profileSaving}
                  className="rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-indigo-700 disabled:opacity-60"
                >
                  {profileSaving ? "Saving..." : "Save profile"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {preview && previewUrl && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-3 sm:p-6">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="locker-preview-title"
            className="flex h-[min(90vh,900px)] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl"
          >
            <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-3 sm:px-5">
              <h2 id="locker-preview-title" className="truncate font-bold text-slate-900">
                {preview.name}
              </h2>
              <div className="flex shrink-0 items-center gap-1">
                <button
                  type="button"
                  onClick={() => downloadDocument(preview)}
                  aria-label="Download document"
                  className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
                >
                  <Download className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={closePreview}
                  aria-label="Close preview"
                  className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
            </div>
            {preview.content_type === "application/pdf" ? (
              <iframe
                src={previewUrl}
                title={`Preview of ${preview.name}`}
                className="h-full w-full bg-slate-100"
              />
            ) : (
              <div className="flex min-h-0 flex-1 items-center justify-center overflow-auto bg-slate-100 p-4">
                <img
                  src={previewUrl}
                  alt={preview.name}
                  className="max-h-full max-w-full object-contain shadow"
                />
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
};

export default MedicalLocker;
