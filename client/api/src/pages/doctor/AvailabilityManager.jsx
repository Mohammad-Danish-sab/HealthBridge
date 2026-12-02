import React, { useCallback, useEffect, useState } from "react";
import { doctorService } from "../../services/doctorService";
import { CalendarDays, CheckCircle, Clock3, Plus, Trash2 } from "lucide-react";

const DAYS = [
  { value: "MONDAY", label: "Monday" },
  { value: "TUESDAY", label: "Tuesday" },
  { value: "WEDNESDAY", label: "Wednesday" },
  { value: "THURSDAY", label: "Thursday" },
  { value: "FRIDAY", label: "Friday" },
  { value: "SATURDAY", label: "Saturday" },
  { value: "SUNDAY", label: "Sunday" },
];

const createWindow = (day) => ({
  day_of_week: day,
  start_time: "09:00",
  end_time: "17:00",
  slot_duration_minutes: 30,
});

const normalizeWindow = (window) => ({
  ...window,
  start_time: window.start_time.slice(0, 5),
  end_time: window.end_time.slice(0, 5),
});

const AvailabilityManager = () => {
  const [windows, setWindows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadAvailability = useCallback(async () => {
    setLoading(true);
    setLoadFailed(false);
    setError("");
    try {
      const saved = await doctorService.getMyAvailability();
      setWindows(saved.map(normalizeWindow));
    } catch (requestError) {
      setLoadFailed(true);
      setError(
        requestError.response?.data?.detail ||
          "Unable to load your saved availability.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAvailability();
  }, [loadAvailability]);

  const toggleDay = (day) => {
    setNotice("");
    setWindows((current) =>
      current.some((window) => window.day_of_week === day)
        ? current.filter((window) => window.day_of_week !== day)
        : [...current, createWindow(day)],
    );
  };

  const updateWindow = (index, field, value) => {
    setNotice("");
    setWindows((current) =>
      current.map((window, currentIndex) =>
        currentIndex === index
          ? { ...window, [field]: value }
          : window,
      ),
    );
  };

  const addWindow = (day) => {
    setNotice("");
    setWindows((current) => [
      ...current,
      {
        ...createWindow(day),
        start_time: "17:00",
        end_time: "18:00",
      },
    ]);
  };

  const removeWindow = (index) => {
    setNotice("");
    setWindows((current) => current.filter((_, currentIndex) => currentIndex !== index));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setNotice("");

    const sortedWindows = [...windows].sort(
      (left, right) =>
        left.day_of_week.localeCompare(right.day_of_week) ||
        left.start_time.localeCompare(right.start_time),
    );
    for (let index = 1; index < sortedWindows.length; index += 1) {
      const previous = sortedWindows[index - 1];
      const current = sortedWindows[index];
      if (
        previous.day_of_week === current.day_of_week &&
        current.start_time < previous.end_time
      ) {
        setError("Time windows on the same day cannot overlap.");
        return;
      }
    }

    setSubmitting(true);
    try {
      const saved = await doctorService.setAvailability(windows);
      setWindows(saved.map(normalizeWindow));
      setNotice("Your weekly availability has been saved.");
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "Unable to save your availability. Please retry.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  const selectedDays = new Set(windows.map((window) => window.day_of_week));

  return (
    <div className="mx-auto max-w-5xl space-y-7 px-4 py-8 sm:px-6 lg:px-8">
      <header className="flex items-center gap-3">
        <span className="grid h-12 w-12 place-items-center rounded-2xl bg-indigo-50 text-indigo-600">
          <CalendarDays className="h-6 w-6" />
        </span>
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-950 sm:text-3xl">
            Weekly availability
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Mark the days you accept appointments and set your available hours.
          </p>
        </div>
      </header>

      {error && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
          <button type="button" onClick={loadAvailability} className="ml-3 font-bold underline">
            Retry
          </button>
        </div>
      )}
      {notice && (
        <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800">
          {notice}
        </div>
      )}

      {loading || loadFailed ? (
        <div className="rounded-2xl border border-slate-200 bg-white py-14 text-center text-sm text-slate-500">
          {loading
            ? "Loading your saved schedule…"
            : "Your schedule is unavailable until it can be loaded."}
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-6">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            <h2 className="font-bold text-slate-900">Mark available days</h2>
            <p className="mt-1 text-sm text-slate-500">
              Selected days repeat every week. Clear all days to close your schedule.
            </p>
            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
              {DAYS.map((day) => {
                const selected = selectedDays.has(day.value);
                return (
                  <button
                    key={day.value}
                    type="button"
                    aria-pressed={selected}
                    onClick={() => toggleDay(day.value)}
                    className={`rounded-xl border px-3 py-3 text-sm font-bold transition ${
                      selected
                        ? "border-indigo-600 bg-indigo-600 text-white shadow-sm"
                        : "border-slate-200 bg-white text-slate-600 hover:border-indigo-300 hover:bg-indigo-50"
                    }`}
                  >
                    {day.label}
                  </button>
                );
              })}
            </div>
          </section>

          <section className="space-y-4">
            {DAYS.filter((day) => selectedDays.has(day.value)).map((day) => {
              const dayWindows = windows
                .map((window, index) => ({ ...window, index }))
                .filter((window) => window.day_of_week === day.value);

              return (
                <article key={day.value} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
                  <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                    <h2 className="font-bold text-slate-900">{day.label}</h2>
                    <button
                      type="button"
                      onClick={() => addWindow(day.value)}
                      className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-bold text-indigo-700 hover:bg-indigo-50"
                    >
                      <Plus className="h-4 w-4" /> Add time window
                    </button>
                  </div>
                  <div className="space-y-3">
                    {dayWindows.map((window, windowIndex) => (
                      <div key={`${day.value}-${window.index}`} className="grid gap-3 rounded-xl bg-slate-50 p-4 sm:grid-cols-[1fr_1fr_1fr_auto] sm:items-end">
                        <label className="text-xs font-bold text-slate-600">
                          Start time
                          <input
                            type="time"
                            required
                            value={window.start_time}
                            onChange={(event) => updateWindow(window.index, "start_time", event.target.value)}
                            className="mt-1.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm font-normal text-slate-900"
                          />
                        </label>
                        <label className="text-xs font-bold text-slate-600">
                          End time
                          <input
                            type="time"
                            required
                            value={window.end_time}
                            onChange={(event) => updateWindow(window.index, "end_time", event.target.value)}
                            className="mt-1.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm font-normal text-slate-900"
                          />
                        </label>
                        <label className="text-xs font-bold text-slate-600">
                          Appointment length
                          <select
                            value={window.slot_duration_minutes}
                            onChange={(event) => updateWindow(window.index, "slot_duration_minutes", Number(event.target.value))}
                            className="mt-1.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm font-normal text-slate-900"
                          >
                            {[15, 30, 45, 60].map((minutes) => (
                              <option key={minutes} value={minutes}>{minutes} minutes</option>
                            ))}
                          </select>
                        </label>
                        <button
                          type="button"
                          aria-label={`Remove ${day.label} time window ${windowIndex + 1}`}
                          onClick={() => removeWindow(window.index)}
                          className="inline-flex h-10 items-center justify-center rounded-lg px-3 text-rose-600 hover:bg-rose-50"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    ))}
                  </div>
                </article>
              );
            })}
            {windows.length === 0 && (
              <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
                <Clock3 className="mx-auto mb-2 h-5 w-5" />
                No days marked yet. Select at least one day to publish bookable hours.
              </div>
            )}
          </section>

          <button
            type="submit"
            disabled={submitting || loading}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 py-3 text-sm font-bold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <CheckCircle className="h-5 w-5" />
            {submitting ? "Saving schedule…" : "Save weekly availability"}
          </button>
        </form>
      )}
    </div>
  );
};

export default AvailabilityManager;
