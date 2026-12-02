import React, { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Clock3,
  PackageCheck,
  PackagePlus,
  RefreshCw,
  Search,
  ShoppingBag,
  Truck,
  XCircle,
} from "lucide-react";
import { pharmacyService } from "../services/pharmacyService";
import { recordService } from "../services/recordService";
import { useAuth } from "../context/AuthContext";

export default function PharmacyCatalog() {
  const { user } = useAuth();
  const [medicines, setMedicines] = useState([]);
  const [orders, setOrders] = useState([]);
  const [ordersLoading, setOrdersLoading] = useState(true);
  const [ordersError, setOrdersError] = useState("");
  const [prescriptions, setPrescriptions] = useState([]);
  const [prescriptionError, setPrescriptionError] = useState("");
  const [selectedPrescriptionByMedicine, setSelectedPrescriptionByMedicine] =
    useState({});
  const [deliveryAddress, setDeliveryAddress] = useState("");
  const [search, setSearch] = useState("");
  const [message, setMessage] = useState(null);
  const [loading, setLoading] = useState(true);
  const [orderingId, setOrderingId] = useState(null);

  const load = useCallback(async (query = "") => {
    setLoading(true);
    try {
      setMedicines(await pharmacyService.getMedicines(query));
    } catch (err) {
      setMedicines([]);
      setMessage({ type: "error", text: err.response?.data?.detail || "We couldn't load the pharmacy catalog." });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const loadOrders = useCallback(async () => {
    setOrdersLoading(true);
    try {
      setOrders(await pharmacyService.getMyOrders());
      setOrdersError("");
    } catch (error) {
      setOrdersError(
        error.response?.data?.detail || "We couldn't load your order history.",
      );
    } finally {
      setOrdersLoading(false);
    }
  }, []);

  useEffect(() => { loadOrders(); }, [loadOrders]);

  const loadPrescriptions = useCallback(async () => {
    if (!user?.id) return;
    try {
      setPrescriptions(await recordService.getPatientPrescriptions(user.id));
      setPrescriptionError("");
    } catch (error) {
      setPrescriptionError(
        error.response?.data?.detail || "We couldn't load your prescriptions.",
      );
    }
  }, [user]);

  useEffect(() => { loadPrescriptions(); }, [loadPrescriptions]);

  const matchingPrescriptions = (medicine) =>
    prescriptions.filter((prescription) =>
      prescription.items?.some(
        (item) =>
          item.medicine_name.trim().toLowerCase() ===
          medicine.name.trim().toLowerCase(),
      ),
    );

  const order = async (medicine) => {
    setMessage(null);
    if (Number(medicine.available_quantity) <= 0) {
      setMessage({
        type: "error",
        text: "This medicine has no unexpired, dated stock available to order.",
      });
      return;
    }

    if (deliveryAddress.trim().length < 8) {
      setMessage({
        type: "error",
        text: "Enter a delivery address with at least 8 characters before ordering.",
      });
      return;
    }

    const matching = medicine.requires_prescription
      ? matchingPrescriptions(medicine)
      : [];
    const prescription = matching.find(
      (item) =>
        String(item.id) ===
        selectedPrescriptionByMedicine[medicine.id],
    );
    if (medicine.requires_prescription && !prescription) {
      setMessage({
        type: "error",
        text: "Select a prescription that includes this medicine before ordering.",
      });
      return;
    }
    setOrderingId(medicine.id);
    try {
      await pharmacyService.placeOrder({
        items: [{ medicine_id: medicine.id, quantity: 1 }],
        shipping_address: deliveryAddress.trim(),
        ...(prescription && { prescription_id: prescription.id }),
      });
      setMessage({ type: "success", text: `${medicine.name} has been added to your order.` });
      await loadOrders();
    } catch (err) {
      setMessage({ type: "error", text: err.response?.data?.detail || "Unable to place this order." });
    } finally {
      setOrderingId(null);
    }
  };

  const statusDetails = {
    PLACED: { label: "Order placed", icon: Clock3, color: "text-amber-700 bg-amber-50" },
    PROCESSING: { label: "Preparing order", icon: PackageCheck, color: "text-indigo-700 bg-indigo-50" },
    DISPATCHED: { label: "On the way", icon: Truck, color: "text-sky-700 bg-sky-50" },
    DELIVERED: { label: "Delivered", icon: CheckCircle2, color: "text-emerald-700 bg-emerald-50" },
    CANCELLED: { label: "Cancelled", icon: XCircle, color: "text-rose-700 bg-rose-50" },
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 sm:py-12 lg:px-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div><p className="text-xs font-bold tracking-[0.16em] text-indigo-600">HEALTHBRIDGE PHARMACY</p><h1 className="mt-2 text-3xl font-black tracking-tight text-slate-950">Your care, delivered.</h1><p className="mt-2 text-sm text-slate-500">Search available medicines and place an order securely.</p></div>
        <div className="inline-flex items-center gap-2 rounded-xl bg-indigo-50 px-4 py-2 text-sm font-bold text-indigo-700"><ShoppingBag className="h-4 w-4" /> Secure ordering</div>
      </div>

      <div className="mt-8 flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-3 shadow-sm sm:flex-row">
        <label className="flex flex-1 items-center gap-3 px-3"><Search className="h-5 w-5 text-slate-400" /><span className="sr-only">Search medicine</span><input value={search} onChange={(event) => setSearch(event.target.value)} onKeyDown={(event) => event.key === "Enter" && load(search)} placeholder="Search medicine or treatment" className="w-full py-2 text-sm outline-none placeholder:text-slate-400" /></label>
        <button onClick={() => load(search)} className="rounded-xl bg-slate-900 px-5 py-3 text-sm font-bold text-white transition hover:bg-indigo-600">Search catalog</button>
      </div>

      <div className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <label
          htmlFor="delivery-address"
          className="block text-sm font-bold text-slate-800"
        >
          Delivery address
        </label>
        <textarea
          id="delivery-address"
          value={deliveryAddress}
          onChange={(event) => setDeliveryAddress(event.target.value)}
          maxLength={500}
          rows={2}
          placeholder="Enter your complete street address, city, and postal code"
          className="mt-2 w-full resize-y rounded-xl border border-slate-300 px-4 py-3 text-sm outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
          aria-describedby="delivery-address-help"
        />
        <p id="delivery-address-help" className="mt-1 text-xs text-slate-500">
          Required for delivery. Use at least 8 characters.
        </p>
      </div>

      {message && <div role="status" className={`mt-5 rounded-xl border px-4 py-3 text-sm font-semibold ${message.type === "error" ? "border-rose-100 bg-rose-50 text-rose-700" : "border-emerald-100 bg-emerald-50 text-emerald-700"}`}>{message.text}</div>}
      {loading ? (
        <div className="py-16 text-center text-sm font-medium text-slate-500">
          Loading medicines...
        </div>
      ) : medicines.length === 0 ? (
        <div className="mt-8 rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
          No medicines match your search. Try a different term.
        </div>
      ) : (
        <div className="mt-8 grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {medicines.map((medicine) => {
            const matching = medicine.requires_prescription
              ? matchingPrescriptions(medicine)
              : [];
            return (
              <article
                key={medicine.id}
                className="flex flex-col rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:-translate-y-1 hover:shadow-lg hover:shadow-slate-200/70"
              >
                <div className="grid h-11 w-11 place-items-center rounded-2xl bg-emerald-50 text-emerald-600">
                  <PackagePlus className="h-5 w-5" />
                </div>
                <h2 className="mt-5 text-lg font-extrabold text-slate-900">
                  {medicine.name}
                </h2>
                <p className="mt-2 flex-1 text-sm leading-6 text-slate-500">
                  {medicine.description ||
                    "Medicine details are available from the pharmacy."}
                </p>
                {medicine.composition && (
                  <p className="mt-3 text-sm text-slate-700">
                    <span className="font-bold">Composition:</span>{" "}
                    {medicine.composition}
                  </p>
                )}
                <p className="mt-2 text-sm font-semibold text-emerald-700">
                  {medicine.available_quantity} units available
                </p>
                {medicine.requires_prescription && (
                  <div className="mt-4">
                    <label
                      htmlFor={`prescription-${medicine.id}`}
                      className="mb-1 block text-sm font-semibold text-slate-700"
                    >
                      Select a matching prescription
                    </label>
                    <select
                      id={`prescription-${medicine.id}`}
                      value={selectedPrescriptionByMedicine[medicine.id] || ""}
                      onChange={(event) =>
                        setSelectedPrescriptionByMedicine((current) => ({
                          ...current,
                          [medicine.id]: event.target.value,
                        }))
                      }
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    >
                      <option value="">Choose prescription</option>
                      {matching.map((prescription) => (
                        <option
                          key={prescription.id}
                          value={String(prescription.id)}
                        >
                          {prescription.diagnosis} ·{" "}
                          {new Date(prescription.created_at).toLocaleDateString()}
                        </option>
                      ))}
                    </select>
                    {prescriptionError ? (
                      <p role="alert" className="mt-1 text-xs text-rose-600">
                        {prescriptionError}
                      </p>
                    ) : matching.length === 0 ? (
                      <p className="mt-1 text-xs text-slate-500">
                        No prescription for this medicine was found.
                      </p>
                    ) : null}
                  </div>
                )}
                <div className="mt-6 flex items-center justify-between gap-3">
                  <p className="text-lg font-black text-slate-900">
                    ${Number(medicine.unit_price).toFixed(2)}
                  </p>
                  <button
                    onClick={() => order(medicine)}
                    disabled={
                      orderingId === medicine.id ||
                      Number(medicine.available_quantity) <= 0
                    }
                    className="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-bold text-white transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {orderingId === medicine.id
                      ? "Adding..."
                      : Number(medicine.available_quantity) <= 0
                        ? "Out of stock"
                        : "Order"}
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}

      <section
        aria-labelledby="order-history-heading"
        className="mt-12"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-xs font-bold tracking-[0.16em] text-indigo-600">
              ORDER TRACKING
            </p>
            <h2
              id="order-history-heading"
              className="mt-1 text-2xl font-black text-slate-950"
            >
              Your pharmacy orders
            </h2>
          </div>
          <button
            type="button"
            onClick={loadOrders}
            disabled={ordersLoading}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-bold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            <RefreshCw
              className={`h-4 w-4 ${ordersLoading ? "animate-spin" : ""}`}
            />
            Refresh
          </button>
        </div>

        {ordersError && (
          <div
            role="alert"
            className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            <span>{ordersError}</span>
            <button
              type="button"
              onClick={loadOrders}
              className="font-bold underline"
            >
              Try again
            </button>
          </div>
        )}

        {ordersLoading ? (
          <p className="py-10 text-center text-sm text-slate-500">
            Loading your orders...
          </p>
        ) : orders.length === 0 && !ordersError ? (
          <div className="mt-5 rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
            Your pharmacy orders will appear here.
          </div>
        ) : (
          <div className="mt-5 space-y-4">
            {orders.map((order) => {
              const status = statusDetails[order.status] || statusDetails.PLACED;
              const StatusIcon = status.icon;
              return (
                <article
                  key={order.id}
                  className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"
                >
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <p className="text-xs font-bold uppercase tracking-wide text-slate-500">
                        Order #{order.id}
                      </p>
                      <p className="mt-1 text-sm text-slate-600">
                        Placed{" "}
                        {new Date(order.created_at).toLocaleString()}
                      </p>
                    </div>
                    <span
                      className={`inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-sm font-bold ${status.color}`}
                    >
                      <StatusIcon className="h-4 w-4" />
                      {status.label}
                    </span>
                  </div>
                  <ul className="mt-4 divide-y divide-slate-100 border-y border-slate-100">
                    {order.items.map((item) => (
                      <li
                        key={item.id}
                        className="flex items-center justify-between gap-4 py-3 text-sm"
                      >
                        <span className="text-slate-700">
                          {item.quantity} × {item.medicine.name}
                        </span>
                        <span className="shrink-0 font-semibold text-slate-900">
                          ${(item.unit_price * item.quantity).toFixed(2)}
                        </span>
                      </li>
                    ))}
                  </ul>
                  <div className="mt-4 flex flex-wrap justify-between gap-2 text-sm">
                    <span className="text-slate-500">
                      Delivery to {order.shipping_address}
                    </span>
                    <span className="font-black text-slate-950">
                      Total ${Number(order.total_amount).toFixed(2)}
                    </span>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
