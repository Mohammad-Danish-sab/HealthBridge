import React, { useState, useEffect, useCallback, useMemo } from "react";
import { Link } from "react-router-dom";
import { recordService } from "../services/recordService";
import { aiService } from "../services/aiService";
import { medicalLockerService } from "../services/medicalLockerService";
import { useAuth } from "../context/AuthContext";
import { FileText, Pill, Activity, Calendar, Download, Bot, ArrowUpRight } from "lucide-react";

const MedicalRecords = ({ initialTab = "timeline" }) => {
  const { user } = useAuth();
  const [prescriptions, setPrescriptions] = useState([]);
  const [labReports, setLabReports] = useState([]);
  const [lockerDocuments, setLockerDocuments] = useState([]);
  const [activeTab, setActiveTab] = useState(initialTab);
  const [loading, setLoading] = useState(true);
  const [recordsError, setRecordsError] = useState("");
  const [explainingId, setExplainingId] = useState(null);
  const [explanation, setExplanation] = useState(null);
  const [summarizingHistory, setSummarizingHistory] = useState(false);
  const [historySummary, setHistorySummary] = useState(null);
  const [aiError, setAiError] = useState("");

  const explainPrescription = async (prescriptionId) => {
    setExplainingId(prescriptionId);
    setAiError("");
    try {
      setExplanation(await aiService.explainPrescription(prescriptionId));
    } catch (error) {
      setAiError(
        error.response?.data?.detail ||
          "Unable to explain this prescription. Please try again.",
      );
    } finally {
      setExplainingId(null);
    }
  };

  const summarizeHistory = async () => {
    setSummarizingHistory(true);
    setAiError("");
    try {
      setHistorySummary(await aiService.summarizeHistory(user.id));
    } catch (error) {
      setAiError(
        error.response?.data?.detail ||
          "Unable to summarize your medical history. Please try again.",
      );
    } finally {
      setSummarizingHistory(false);
    }
  };

  const fetchRecords = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    setRecordsError("");
    try {
      const results = await Promise.allSettled([
        recordService.getPatientPrescriptions(user.id),
        recordService.getPatientLabReports(user.id),
        medicalLockerService.getDocuments(),
      ]);
      setPrescriptions(results[0].status === "fulfilled" ? results[0].value : []);
      setLabReports(results[1].status === "fulfilled" ? results[1].value : []);
      setLockerDocuments(results[2].status === "fulfilled" ? results[2].value : []);
      const failedSections = results.flatMap((result, index) =>
        result.status === "rejected"
          ? [["prescriptions", "lab reports", "locker documents"][index]]
          : [],
      );
      if (failedSections.length > 0) {
        setRecordsError(
          `Some timeline records could not be loaded: ${failedSections.join(", ")}.`,
        );
      }
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    fetchRecords();
  }, [fetchRecords]);

  const timelineEvents = useMemo(
    () =>
      [
        ...prescriptions.map((prescription) => ({
          id: `prescription-${prescription.id}`,
          date: prescription.created_at,
          type: "Prescription",
          title: prescription.diagnosis,
          detail: `Dr. ${prescription.doctor.user.full_name} · ${prescription.items.length} medicines`,
          icon: Pill,
          color: "text-emerald-700 bg-emerald-50",
        })),
        ...labReports.map((report) => ({
          id: `lab-${report.id}`,
          date: report.test_date,
          type: "Lab report",
          title: report.test_name,
          detail: report.summary || "Test report added to your medical history.",
          icon: Activity,
          color: "text-sky-700 bg-sky-50",
        })),
        ...lockerDocuments.map((document) => ({
          id: `document-${document.id}`,
          date: document.document_date || document.created_at,
          type: document.category,
          title: document.name,
          detail:
            [document.facility, document.doctor, document.description]
              .filter(Boolean)
              .join(" · ") || "Uploaded to your medical locker.",
          icon: FileText,
          color: "text-indigo-700 bg-indigo-50",
          documentId: document.id,
        })),
      ].sort((first, second) => new Date(second.date) - new Date(first.date)),
    [labReports, lockerDocuments, prescriptions],
  );

  return (
    <div className="min-h-screen bg-gray-50 py-8 px-4 sm:px-6 lg:px-8">
      <div className="max-w-6xl mx-auto">
        <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <h1 className="text-3xl font-bold text-gray-900">
            Medical History Timeline
          </h1>
          <button
            type="button"
            onClick={summarizeHistory}
            disabled={summarizingHistory}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-violet-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-violet-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Bot className="h-4 w-4" />
            {summarizingHistory ? "Summarizing..." : "Summarize history with AI"}
          </button>
        </div>

        {/* Tab Controls */}
        <div className="flex border-b border-gray-200 mb-8 bg-white rounded-t-xl px-4 pt-2">
          <button
            onClick={() => setActiveTab("timeline")}
            className={`flex items-center gap-2 py-4 px-6 border-b-2 font-medium text-sm transition ${
              activeTab === "timeline"
                ? "border-indigo-600 text-indigo-600"
                : "border-transparent text-gray-500 hover:text-gray-700"
            }`}
          >
            <Calendar className="h-4 w-4" /> All activity (
            {timelineEvents.length})
          </button>
          <button
            onClick={() => setActiveTab("prescriptions")}
            className={`flex items-center gap-2 py-4 px-6 border-b-2 font-medium text-sm transition ${
              activeTab === "prescriptions"
                ? "border-indigo-600 text-indigo-600"
                : "border-transparent text-gray-500 hover:text-gray-700"
            }`}
          >
            <Pill className="h-4 w-4" /> Digital Prescriptions (
            {prescriptions.length})
          </button>
          <button
            onClick={() => setActiveTab("labs")}
            className={`flex items-center gap-2 py-4 px-6 border-b-2 font-medium text-sm transition ${
              activeTab === "labs"
                ? "border-indigo-600 text-indigo-600"
                : "border-transparent text-gray-500 hover:text-gray-700"
            }`}
          >
            <Activity className="h-4 w-4" /> Lab Reports ({labReports.length})
          </button>
        </div>

        {recordsError && (
          <div
            role="alert"
            className="mb-6 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"
          >
            {recordsError}
          </div>
        )}
        {aiError && (
          <div role="alert" className="mb-6 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
            {aiError}
          </div>
        )}
        {historySummary && (
          <div className="mb-6 rounded-2xl border border-indigo-200 bg-indigo-50 p-5 sm:p-6">
            <h2 className="font-bold text-indigo-950">AI medical history summary</h2>
            <p className="mt-2 text-sm leading-relaxed text-indigo-900">
              {historySummary.ai_narrative_summary}
            </p>
            {historySummary.important_timeline_events.length > 0 && (
              <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-indigo-900">
                {historySummary.important_timeline_events.map((event, index) => (
                  <li key={`${event}-${index}`}>{event}</li>
                ))}
              </ul>
            )}
            <p className="mt-4 text-xs text-indigo-700">
              {historySummary.disclaimer}
            </p>
          </div>
        )}
        {explanation && (
          <div className="mb-6 rounded-2xl border border-violet-200 bg-violet-50 p-5 sm:p-6">
            <div className="flex items-start gap-3">
              <Bot className="mt-0.5 h-5 w-5 shrink-0 text-violet-700" />
              <div className="min-w-0">
                <h2 className="font-bold text-violet-950">AI prescription explanation</h2>
                <p className="mt-2 text-sm leading-relaxed text-violet-900">
                  {explanation.plain_language_summary}
                </p>
                {explanation.medicine_breakdowns.length > 0 && (
                  <ul className="mt-3 space-y-2 text-sm text-violet-900">
                    {explanation.medicine_breakdowns.map((item, index) => (
                      <li key={`${item.medicine}-${index}`} className="rounded-lg bg-white/70 p-3">
                        <strong>{item.medicine}:</strong> {item.how_to_take}
                        {item.purpose ? ` ${item.purpose}` : ""}
                      </li>
                    ))}
                  </ul>
                )}
                {explanation.questions_for_doctor.length > 0 && (
                  <div className="mt-4">
                    <p className="text-xs font-bold uppercase tracking-wide text-violet-700">
                      Questions for your doctor
                    </p>
                    <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-violet-900">
                      {explanation.questions_for_doctor.map((question, index) => (
                        <li key={`${question}-${index}`}>{question}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <p className="mt-4 text-xs text-violet-700">{explanation.disclaimer}</p>
              </div>
            </div>
          </div>
        )}

        {loading ? (
          <div className="text-center py-12">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-600 mx-auto"></div>
          </div>
        ) : activeTab === "timeline" ? (
          <div className="space-y-4">
            {timelineEvents.length === 0 ? (
              <div className="rounded-xl bg-white p-8 text-center text-gray-500 shadow-sm">
                Your consultations, lab reports, prescriptions, and locker
                uploads will appear here.
              </div>
            ) : (
              <ol className="relative space-y-4 before:absolute before:bottom-4 before:left-5 before:top-4 before:w-px before:bg-indigo-100">
                {timelineEvents.map((event) => {
                  const EventIcon = event.icon;
                  return (
                    <li key={event.id} className="relative pl-14">
                      <span className={`absolute left-0 top-3 grid h-10 w-10 place-items-center rounded-xl ${event.color}`}>
                        <EventIcon className="h-4 w-4" />
                      </span>
                      <article className="rounded-xl border border-slate-100 bg-white p-4 shadow-sm">
                        <div className="flex flex-col justify-between gap-1 sm:flex-row sm:items-start">
                          <div>
                            <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-600">
                              {event.type}
                            </span>
                            <h3 className="mt-1 font-bold text-slate-900">
                              {event.title}
                            </h3>
                          </div>
                          <time className="shrink-0 text-xs text-slate-500">
                            {new Date(event.date).toLocaleDateString()}
                          </time>
                        </div>
                        <p className="mt-2 text-sm text-slate-600">{event.detail}</p>
                        {event.documentId && (
                          <Link
                            to="/medical-locker"
                            className="mt-3 inline-flex items-center gap-1 text-xs font-bold text-indigo-700 hover:text-indigo-900"
                          >
                            Open in locker <ArrowUpRight className="h-3 w-3" />
                          </Link>
                        )}
                      </article>
                    </li>
                  );
                })}
              </ol>
            )}
          </div>
        ) : activeTab === "prescriptions" ? (
          <div className="space-y-6">
            {prescriptions.length === 0 ? (
              <div className="bg-white p-8 rounded-xl shadow-sm text-center text-gray-500">
                No prescription history found.
              </div>
            ) : (
              prescriptions.map((rx) => (
                <div
                  key={rx.id}
                  className="bg-white p-6 rounded-xl shadow-sm space-y-4"
                >
                  <div className="flex justify-between items-start border-b pb-4">
                    <div>
                      <h3 className="text-lg font-bold text-gray-900">
                        Dr. {rx.doctor.user.full_name}
                      </h3>
                      <p className="text-sm text-indigo-600 font-medium">
                        {rx.doctor.specialization}
                      </p>
                    </div>
                    <span className="flex items-center gap-1 text-sm text-gray-500">
                      <Calendar className="h-4 w-4" />{" "}
                      {new Date(rx.created_at).toLocaleDateString()}
                    </span>
                  </div>

                  <div>
                    <h4 className="text-xs font-semibold text-gray-400 uppercase tracking-wider">
                      Diagnosis
                    </h4>
                    <p className="text-gray-800 font-medium mt-1">
                      {rx.diagnosis}
                    </p>
                  </div>

                  {/* Medicines Table */}
                  <div className="overflow-x-auto">
                    <table className="min-w-full divide-y divide-gray-200">
                      <thead className="bg-gray-50">
                        <tr>
                          <th className="px-4 py-2 text-left text-xs font-semibold text-gray-500">
                            Medicine
                          </th>
                          <th className="px-4 py-2 text-left text-xs font-semibold text-gray-500">
                            Dosage
                          </th>
                          <th className="px-4 py-2 text-left text-xs font-semibold text-gray-500">
                            Frequency
                          </th>
                          <th className="px-4 py-2 text-left text-xs font-semibold text-gray-500">
                            Duration
                          </th>
                          <th className="px-4 py-2 text-left text-xs font-semibold text-gray-500">
                            Instructions
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-200 text-sm">
                        {rx.items.map((item) => (
                          <tr key={item.id}>
                            <td className="px-4 py-2 font-semibold text-gray-900">
                              {item.medicine_name}
                            </td>
                            <td className="px-4 py-2 text-gray-600">
                              {item.dosage}
                            </td>
                            <td className="px-4 py-2 text-gray-600">
                              {item.frequency}
                            </td>
                            <td className="px-4 py-2 text-gray-600">
                              {item.duration}
                            </td>
                            <td className="px-4 py-2 text-gray-500 italic">
                              {item.instructions || "-"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {rx.notes && (
                    <div className="bg-gray-50 p-3 rounded-lg text-xs text-gray-600">
                      <strong>Doctor Notes:</strong> {rx.notes}
                    </div>
                  )}
                  <button
                    type="button"
                    onClick={() => explainPrescription(rx.id)}
                    disabled={explainingId !== null}
                    className="inline-flex items-center gap-2 rounded-lg border border-violet-200 px-4 py-2 text-sm font-bold text-violet-700 hover:bg-violet-50 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    <Bot className="h-4 w-4" />
                    {explainingId === rx.id
                      ? "Explaining..."
                      : "Explain with AI"}
                  </button>
                </div>
              ))
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {labReports.length === 0 ? (
              <div className="col-span-2 bg-white p-8 rounded-xl shadow-sm text-center text-gray-500">
                No lab reports on file.
              </div>
            ) : (
              labReports.map((report) => (
                <div
                  key={report.id}
                  className="bg-white p-6 rounded-xl shadow-sm space-y-3"
                >
                  <div className="flex justify-between items-start">
                    <h3 className="font-bold text-gray-900 text-lg flex items-center gap-2">
                      <FileText className="h-5 w-5 text-indigo-600" />{" "}
                      {report.test_name}
                    </h3>
                    <span className="text-xs text-gray-500">
                      {report.test_date}
                    </span>
                  </div>
                  {report.summary && (
                    <p className="text-sm text-gray-600">{report.summary}</p>
                  )}
                  <a
                    href={report.report_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-2 text-sm font-semibold text-indigo-600 hover:text-indigo-800 transition pt-2"
                  >
                    <Download className="h-4 w-4" /> View Full Report Document
                  </a>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
};

export default MedicalRecords;
