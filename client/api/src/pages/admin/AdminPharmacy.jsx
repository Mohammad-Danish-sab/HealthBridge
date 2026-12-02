import React, { useCallback, useEffect, useRef, useState } from "react";
import { BrowserCodeReader, BrowserMultiFormatReader } from "@zxing/browser";
import { BarcodeFormat, DecodeHintType } from "@zxing/library";
import {
  Camera,
  Check,
  ChevronDown,
  ChevronUp,
  Flashlight,
  PackagePlus,
  Plus,
  Search,
  ShoppingBag,
  Upload,
  X,
} from "lucide-react";
import { pharmacyService } from "../../services/pharmacyService";

const CURRENT_DATE = new Date().toISOString().slice(0, 10);

const emptyMedicineForm = () => ({
  name: "",
  barcode: "",
  manufacturer: "",
  composition: "",
  description: "",
  unit_price: "",
  requires_prescription: false,
  initial_batch: {
    batch_number: "",
    manufacturing_date: "",
    expiry_date: "",
    quantity: "",
  },
});

const emptyBatchForm = () => ({
  batch_number: "",
  manufacturing_date: "",
  expiry_date: "",
  quantity: "",
});

const errorMessage = (error, fallback) =>
  error.response?.data?.detail || fallback;

const dayAfter = (value) => {
  if (!value) return undefined;
  const date = new Date(`${value}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + 1);
  return date.toISOString().slice(0, 10);
};

const createBarcodeReader = () =>
  new BrowserMultiFormatReader(
    new Map([
      [DecodeHintType.TRY_HARDER, true],
      [
        DecodeHintType.POSSIBLE_FORMATS,
        [
          BarcodeFormat.DATA_MATRIX,
          BarcodeFormat.EAN_13,
          BarcodeFormat.EAN_8,
          BarcodeFormat.UPC_A,
          BarcodeFormat.UPC_E,
          BarcodeFormat.CODE_128,
          BarcodeFormat.CODE_39,
          BarcodeFormat.CODE_93,
          BarcodeFormat.ITF,
          BarcodeFormat.QR_CODE,
        ],
      ],
    ]),
  );

const AdminPharmacy = () => {
  const [medicines, setMedicines] = useState([]);
  const [form, setForm] = useState(emptyMedicineForm);
  const [search, setSearch] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [savingMedicine, setSavingMedicine] = useState(false);
  const [scannerOpen, setScannerOpen] = useState(false);
  const [scannerError, setScannerError] = useState("");
  const [cameraDevices, setCameraDevices] = useState([]);
  const [selectedCameraId, setSelectedCameraId] = useState("");
  const [torchSupported, setTorchSupported] = useState(false);
  const [torchOn, setTorchOn] = useState(false);
  const [imageScanning, setImageScanning] = useState(false);
  const [matchedBarcodeMedicine, setMatchedBarcodeMedicine] = useState(null);
  const [selectedMedicineId, setSelectedMedicineId] = useState(null);
  const [batches, setBatches] = useState([]);
  const [batchesLoading, setBatchesLoading] = useState(false);
  const [batchForm, setBatchForm] = useState(emptyBatchForm);
  const [savingBatch, setSavingBatch] = useState(false);
  const [editingBatch, setEditingBatch] = useState(null);
  const videoRef = useRef(null);
  const scannerControlsRef = useRef(null);
  const barcodeImageInputRef = useRef(null);

  const fetchMedicines = async (query = "") => {
    setLoading(true);
    setError("");
    try {
      setMedicines(await pharmacyService.getMedicines(query));
    } catch (requestError) {
      setError(errorMessage(requestError, "Unable to load medicines."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    pharmacyService
      .getMedicines()
      .then((data) => {
        if (active) setMedicines(data);
      })
      .catch((requestError) => {
        if (active) {
          setError(errorMessage(requestError, "Unable to load medicines."));
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const lookupBarcode = useCallback(async (value) => {
    const barcode = value.trim();
    setMatchedBarcodeMedicine(null);
    if (!barcode) return;

    try {
      const results = await pharmacyService.getMedicines(barcode);
      setMatchedBarcodeMedicine(
        results.find((medicine) => medicine.barcode === barcode) || null,
      );
    } catch (requestError) {
      setError(errorMessage(requestError, "Unable to check this barcode."));
    }
  }, []);

  const acceptScannedBarcode = useCallback((barcode) => {
    setForm((current) => ({ ...current, barcode }));
    setScannerOpen(false);
    setScannerError("");
    void lookupBarcode(barcode);
  }, [lookupBarcode]);

  useEffect(() => {
    if (!scannerOpen) return undefined;

    let active = true;
    let controls;
    const reader = createBarcodeReader();
    const video = {
      ...(selectedCameraId
        ? { deviceId: { exact: selectedCameraId } }
        : { facingMode: { ideal: "environment" } }),
      width: { ideal: 1280 },
      height: { ideal: 720 },
    };

    reader
      .decodeFromConstraints(
        { video },
        videoRef.current,
        (result) => {
          if (!result || !active) return;
          acceptScannedBarcode(result.getText());
        },
      )
      .then(async (scannerControls) => {
        if (!active) {
          scannerControls.stop();
          return;
        }

        controls = scannerControls;
        scannerControlsRef.current = scannerControls;
        setTorchSupported(Boolean(scannerControls.switchTorch));

        try {
          const devices = await BrowserCodeReader.listVideoInputDevices();
          if (active) setCameraDevices(devices);
        } catch {
          if (active) {
            setScannerError(
              "The camera is working, but the available camera list could not be loaded.",
            );
          }
        }
      })
      .catch(() => {
        if (active) {
          setScannerError(
            "The camera could not start. Check camera permission and use HTTPS or localhost, or enter the barcode manually.",
          );
        }
      });

    return () => {
      active = false;
      scannerControlsRef.current = null;
      controls?.stop();
    };
  }, [scannerOpen, selectedCameraId, acceptScannedBarcode]);

  const handleBarcodeImage = async (event) => {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = "";
    if (!file) return;

    if (!file.type.startsWith("image/")) {
      setScannerError("Choose an image file containing a clear barcode.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setScannerError("Choose an image smaller than 10 MB.");
      return;
    }

    const imageUrl = URL.createObjectURL(file);
    setImageScanning(true);
    setScannerError("");
    try {
      const result = await createBarcodeReader().decodeFromImageUrl(imageUrl);
      acceptScannedBarcode(result.getText());
    } catch {
      setScannerError(
        "No readable barcode was found in that image. Try a sharper, well-lit close-up or scan with the webcam.",
      );
    } finally {
      URL.revokeObjectURL(imageUrl);
      setImageScanning(false);
    }
  };

  const toggleTorch = async () => {
    const switchTorch = scannerControlsRef.current?.switchTorch;
    if (!switchTorch) {
      setScannerError("The selected camera does not support a flashlight.");
      return;
    }

    try {
      await switchTorch(!torchOn);
      setTorchOn((current) => !current);
      setScannerError("");
    } catch {
      setScannerError(
        "The camera could not change its flashlight. Try using room lighting.",
      );
    }
  };

  const handleMedicineSubmit = async (event) => {
    event.preventDefault();
    setMessage("");
    setError("");
    setSavingMedicine(true);
    try {
      await pharmacyService.addMedicine({
        ...form,
        barcode: form.barcode.trim() || null,
        unit_price: Number(form.unit_price),
        initial_batch: {
          ...form.initial_batch,
          batch_number: form.initial_batch.batch_number.trim() || null,
          quantity: Number(form.initial_batch.quantity),
        },
      });
      setMessage("Medicine and its dated stock batch were added.");
      setForm(emptyMedicineForm());
      setMatchedBarcodeMedicine(null);
      await fetchMedicines(search);
    } catch (requestError) {
      setError(errorMessage(requestError, "Unable to add this medicine."));
    } finally {
      setSavingMedicine(false);
    }
  };

  const showBatches = async (medicineId) => {
    if (selectedMedicineId === medicineId) {
      setSelectedMedicineId(null);
      setEditingBatch(null);
      return;
    }

    setSelectedMedicineId(medicineId);
    setEditingBatch(null);
    setBatches([]);
    setBatchesLoading(true);
    setError("");
    try {
      setBatches(await pharmacyService.getMedicineBatches(medicineId));
    } catch (requestError) {
      setError(errorMessage(requestError, "Unable to load this medicine's batches."));
    } finally {
      setBatchesLoading(false);
    }
  };

  const refreshSelectedBatches = async () => {
    if (selectedMedicineId === null) return;
    setBatches(await pharmacyService.getMedicineBatches(selectedMedicineId));
    await fetchMedicines(search);
  };

  const handleBatchSubmit = async (event) => {
    event.preventDefault();
    setSavingBatch(true);
    setError("");
    setMessage("");
    try {
      await pharmacyService.addMedicineBatch(selectedMedicineId, {
        ...batchForm,
        batch_number: batchForm.batch_number.trim() || null,
        quantity: Number(batchForm.quantity),
      });
      setBatchForm(emptyBatchForm());
      setMessage("Stock batch added.");
      await refreshSelectedBatches();
    } catch (requestError) {
      setError(errorMessage(requestError, "Unable to add this stock batch."));
    } finally {
      setSavingBatch(false);
    }
  };

  const handleLegacyBatchSubmit = async (event) => {
    event.preventDefault();
    setSavingBatch(true);
    setError("");
    setMessage("");
    try {
      await pharmacyService.updateMedicineBatch(
        selectedMedicineId,
        editingBatch.id,
        {
          batch_number: editingBatch.batch_number.trim() || null,
          manufacturing_date: editingBatch.manufacturing_date,
          expiry_date: editingBatch.expiry_date,
        },
      );
      setEditingBatch(null);
      setMessage("Legacy batch dates were saved. Eligible stock is now available for orders.");
      await refreshSelectedBatches();
    } catch (requestError) {
      setError(errorMessage(requestError, "Unable to update this batch."));
    } finally {
      setSavingBatch(false);
    }
  };

  const selectedMedicine = medicines.find(
    (medicine) => medicine.id === selectedMedicineId,
  );

  return (
    <div className="mx-auto max-w-7xl space-y-8 px-4 py-8 sm:px-6 lg:px-8">
      <div className="flex items-center gap-3">
        <ShoppingBag className="h-8 w-8 text-purple-600" />
        <div>
          <h1 className="text-3xl font-black text-gray-900">
            Pharmacy &amp; Inventory Management
          </h1>
          <p className="mt-1 text-sm text-gray-500">
            Track barcode, composition, and dated stock batches.
          </p>
        </div>
      </div>

      <form
        onSubmit={handleMedicineSubmit}
        className="space-y-5 rounded-2xl border border-gray-100 bg-white p-6 shadow-sm sm:p-8"
      >
        <div>
          <h2 className="text-lg font-bold text-gray-900">Add new medicine</h2>
          <p className="mt-1 text-sm text-gray-500">
            Scan or enter a barcode, then record the product and its first stock batch.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          <label className="text-sm font-semibold text-gray-700">
            Medicine name
            <input
              required
              maxLength={200}
              value={form.name}
              onChange={(event) =>
                setForm((current) => ({ ...current, name: event.target.value }))
              }
              className="mt-1 w-full rounded-xl border border-gray-300 px-4 py-2.5 font-normal"
            />
          </label>
          <label className="text-sm font-semibold text-gray-700">
            Barcode
            <span className="mt-1 flex gap-2">
              <input
                value={form.barcode}
                maxLength={128}
                onChange={(event) => {
                  setMatchedBarcodeMedicine(null);
                  setForm((current) => ({
                    ...current,
                    barcode: event.target.value,
                  }));
                }}
                onBlur={(event) => void lookupBarcode(event.target.value)}
                className="min-w-0 flex-1 rounded-xl border border-gray-300 px-4 py-2.5 font-normal"
              />
              <button
                type="button"
                onClick={() => {
                  setScannerError("");
                  setTorchOn(false);
                  setTorchSupported(false);
                  setScannerOpen(true);
                }}
                className="inline-flex shrink-0 items-center gap-2 rounded-xl border border-purple-200 px-3 py-2 text-sm font-bold text-purple-700 hover:bg-purple-50"
                aria-label="Scan medicine barcode with camera"
              >
                <Camera className="h-4 w-4" />
                Scan
              </button>
            </span>
          </label>
          <label className="text-sm font-semibold text-gray-700">
            Manufacturer
            <input
              required
              maxLength={200}
              value={form.manufacturer}
              onChange={(event) =>
                setForm((current) => ({
                  ...current,
                  manufacturer: event.target.value,
                }))
              }
              className="mt-1 w-full rounded-xl border border-gray-300 px-4 py-2.5 font-normal"
            />
          </label>
          <label className="text-sm font-semibold text-gray-700 md:col-span-2 lg:col-span-3">
            Composition
            <textarea
              required
              maxLength={2000}
              rows={2}
              value={form.composition}
              onChange={(event) =>
                setForm((current) => ({
                  ...current,
                  composition: event.target.value,
                }))
              }
              className="mt-1 w-full rounded-xl border border-gray-300 px-4 py-2.5 font-normal"
            />
          </label>
          <label className="text-sm font-semibold text-gray-700 md:col-span-2 lg:col-span-3">
            Description
            <textarea
              rows={2}
              value={form.description}
              onChange={(event) =>
                setForm((current) => ({
                  ...current,
                  description: event.target.value,
                }))
              }
              className="mt-1 w-full rounded-xl border border-gray-300 px-4 py-2.5 font-normal"
            />
          </label>
          <label className="text-sm font-semibold text-gray-700">
            Unit price
            <input
              required
              type="number"
              min="0.01"
              step="0.01"
              value={form.unit_price}
              onChange={(event) =>
                setForm((current) => ({
                  ...current,
                  unit_price: event.target.value,
                }))
              }
              className="mt-1 w-full rounded-xl border border-gray-300 px-4 py-2.5 font-normal"
            />
          </label>
          <label className="flex items-center gap-2 self-end pb-3 text-sm font-medium text-gray-700">
            <input
              type="checkbox"
              checked={form.requires_prescription}
              onChange={(event) =>
                setForm((current) => ({
                  ...current,
                  requires_prescription: event.target.checked,
                }))
              }
              className="h-4 w-4 rounded text-purple-600 focus:ring-purple-500"
            />
            Requires prescription
          </label>
        </div>

        {matchedBarcodeMedicine && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            <span>
              Barcode already belongs to <strong>{matchedBarcodeMedicine.name}</strong>.
              Add stock to that medicine instead of creating a duplicate.
            </span>
            <button
              type="button"
              onClick={() => void showBatches(matchedBarcodeMedicine.id)}
              className="font-bold underline"
            >
              Manage existing batches
            </button>
          </div>
        )}

        <fieldset className="space-y-3 rounded-xl border border-gray-200 p-4">
          <legend className="px-2 text-sm font-bold text-gray-800">
            First stock batch
          </legend>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
            <label className="text-sm font-semibold text-gray-700">
              Batch number
              <input
                maxLength={100}
                value={form.initial_batch.batch_number}
                onChange={(event) =>
                  setForm((current) => ({
                    ...current,
                    initial_batch: {
                      ...current.initial_batch,
                      batch_number: event.target.value,
                    },
                  }))
                }
                className="mt-1 w-full rounded-xl border border-gray-300 px-4 py-2.5 font-normal"
              />
            </label>
            <label className="text-sm font-semibold text-gray-700">
              Manufacturing date
              <input
                required
                type="date"
                max={CURRENT_DATE}
                value={form.initial_batch.manufacturing_date}
                onChange={(event) =>
                  setForm((current) => ({
                    ...current,
                    initial_batch: {
                      ...current.initial_batch,
                      manufacturing_date: event.target.value,
                    },
                  }))
                }
                className="mt-1 w-full rounded-xl border border-gray-300 px-4 py-2.5 font-normal"
              />
            </label>
            <label className="text-sm font-semibold text-gray-700">
              Expiry date
              <input
                required
                type="date"
                min={
                  dayAfter(form.initial_batch.manufacturing_date)
                }
                value={form.initial_batch.expiry_date}
                onChange={(event) =>
                  setForm((current) => ({
                    ...current,
                    initial_batch: {
                      ...current.initial_batch,
                      expiry_date: event.target.value,
                    },
                  }))
                }
                className="mt-1 w-full rounded-xl border border-gray-300 px-4 py-2.5 font-normal"
              />
            </label>
            <label className="text-sm font-semibold text-gray-700">
              Quantity
              <input
                required
                type="number"
                min="1"
                step="1"
                value={form.initial_batch.quantity}
                onChange={(event) =>
                  setForm((current) => ({
                    ...current,
                    initial_batch: {
                      ...current.initial_batch,
                      quantity: event.target.value,
                    },
                  }))
                }
                className="mt-1 w-full rounded-xl border border-gray-300 px-4 py-2.5 font-normal"
              />
            </label>
          </div>
        </fieldset>

        <button
          type="submit"
          disabled={savingMedicine}
          className="inline-flex items-center gap-2 rounded-xl bg-purple-600 px-6 py-2.5 text-sm font-bold text-white transition hover:bg-purple-700 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <Plus className="h-4 w-4" />
          {savingMedicine ? "Saving..." : "Add medicine"}
        </button>
      </form>

      {message && (
        <div
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-800"
        >
          {message}
        </div>
      )}
      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-semibold text-rose-800"
        >
          {error}
        </div>
      )}

      <section className="overflow-hidden rounded-2xl border border-gray-100 bg-white shadow-sm">
        <div className="flex flex-col gap-3 border-b border-gray-100 p-5 sm:flex-row sm:items-center sm:justify-between">
          <h2 className="text-lg font-bold text-gray-900">Medicine inventory</h2>
          <form
            className="flex gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              void fetchMedicines(search);
            }}
          >
            <label className="flex items-center gap-2 rounded-xl border border-gray-300 px-3">
              <Search className="h-4 w-4 text-gray-400" />
              <span className="sr-only">Search medicine name or barcode</span>
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Name or barcode"
                className="min-w-0 py-2 text-sm outline-none"
              />
            </label>
            <button className="rounded-xl bg-gray-900 px-4 py-2 text-sm font-bold text-white hover:bg-gray-700">
              Search
            </button>
          </form>
        </div>

        {loading ? (
          <p className="p-8 text-center text-sm text-gray-500">
            Loading medicines...
          </p>
        ) : medicines.length === 0 ? (
          <p className="p-8 text-center text-sm text-gray-500">
            No medicines found.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-200">
              <thead className="bg-gray-50">
                <tr>
                  {["Medicine", "Manufacturer", "Price", "Stock", "Prescription", ""].map(
                    (heading) => (
                      <th
                        key={heading || "actions"}
                        className="px-5 py-3 text-left text-xs font-bold uppercase text-gray-500"
                      >
                        {heading}
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200 text-sm">
                {medicines.map((medicine) => (
                  <React.Fragment key={medicine.id}>
                    <tr>
                      <td className="px-5 py-4">
                        <p className="font-bold text-gray-900">{medicine.name}</p>
                        <p className="mt-1 text-xs text-gray-500">
                          Barcode: {medicine.barcode || "Not recorded"}
                        </p>
                        <p className="mt-1 max-w-xs text-xs text-gray-500">
                          {medicine.composition}
                        </p>
                      </td>
                      <td className="px-5 py-4 text-gray-600">
                        {medicine.manufacturer}
                      </td>
                      <td className="px-5 py-4 font-semibold text-gray-900">
                        ${Number(medicine.unit_price).toFixed(2)}
                      </td>
                      <td className="px-5 py-4 text-gray-600">
                        <span className="block">{medicine.stock_quantity} physical</span>
                        <span className="text-xs text-emerald-700">
                          {medicine.available_quantity} available
                        </span>
                      </td>
                      <td className="px-5 py-4">
                        {medicine.requires_prescription ? "Required" : "OTC"}
                      </td>
                      <td className="px-5 py-4">
                        <button
                          type="button"
                          onClick={() => void showBatches(medicine.id)}
                          className="inline-flex items-center gap-1 whitespace-nowrap font-bold text-purple-700 hover:text-purple-900"
                        >
                          {selectedMedicineId === medicine.id ? (
                            <ChevronUp className="h-4 w-4" />
                          ) : (
                            <ChevronDown className="h-4 w-4" />
                          )}
                          Manage batches
                        </button>
                      </td>
                    </tr>
                    {selectedMedicineId === medicine.id && (
                      <tr>
                        <td colSpan={6} className="bg-gray-50 px-5 py-5">
                          <div className="space-y-5">
                            <h3 className="font-bold text-gray-900">
                              Stock batches — {selectedMedicine?.name}
                            </h3>
                            {batchesLoading ? (
                              <p className="text-sm text-gray-500">Loading batches...</p>
                            ) : batches.length === 0 ? (
                              <p className="text-sm text-gray-500">
                                No stock batches recorded.
                              </p>
                            ) : (
                              <div className="space-y-2">
                                {batches.map((batch) => {
                                  const datesMissing =
                                    !batch.manufacturing_date || !batch.expiry_date;
                                  return (
                                    <div
                                      key={batch.id}
                                      className="flex flex-col justify-between gap-3 rounded-xl border border-gray-200 bg-white p-4 sm:flex-row sm:items-center"
                                    >
                                      <div className="grid flex-1 gap-2 text-sm sm:grid-cols-4">
                                        <span>
                                          <strong>Batch:</strong>{" "}
                                          {batch.batch_number || "Not recorded"}
                                        </span>
                                        <span>
                                          <strong>Manufactured:</strong>{" "}
                                          {batch.manufacturing_date || "Unknown"}
                                        </span>
                                        <span>
                                          <strong>Expires:</strong>{" "}
                                          {batch.expiry_date || "Unknown"}
                                        </span>
                                        <span>
                                          <strong>Quantity:</strong> {batch.quantity}
                                        </span>
                                      </div>
                                      {datesMissing && (
                                        <button
                                          type="button"
                                          onClick={() =>
                                            setEditingBatch({
                                              id: batch.id,
                                              batch_number: batch.batch_number || "",
                                              manufacturing_date:
                                                batch.manufacturing_date || "",
                                              expiry_date: batch.expiry_date || "",
                                            })
                                          }
                                          className="text-left text-sm font-bold text-amber-700 underline"
                                        >
                                          Record dates
                                        </button>
                                      )}
                                    </div>
                                  );
                                })}
                              </div>
                            )}

                            {editingBatch && (
                              <form
                                onSubmit={handleLegacyBatchSubmit}
                                className="grid gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 sm:grid-cols-2 lg:grid-cols-4"
                              >
                                <label className="text-sm font-semibold text-gray-700">
                                  Batch number
                                  <input
                                    maxLength={100}
                                    value={editingBatch.batch_number}
                                    onChange={(event) =>
                                      setEditingBatch((current) => ({
                                        ...current,
                                        batch_number: event.target.value,
                                      }))
                                    }
                                    className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2 font-normal"
                                  />
                                </label>
                                <label className="text-sm font-semibold text-gray-700">
                                  Manufacturing date
                                  <input
                                    required
                                    type="date"
                                    max={CURRENT_DATE}
                                    value={editingBatch.manufacturing_date}
                                    onChange={(event) =>
                                      setEditingBatch((current) => ({
                                        ...current,
                                        manufacturing_date: event.target.value,
                                      }))
                                    }
                                    className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2 font-normal"
                                  />
                                </label>
                                <label className="text-sm font-semibold text-gray-700">
                                  Expiry date
                                  <input
                                    required
                                    type="date"
                                    min={dayAfter(
                                      editingBatch.manufacturing_date,
                                    )}
                                    value={editingBatch.expiry_date}
                                    onChange={(event) =>
                                      setEditingBatch((current) => ({
                                        ...current,
                                        expiry_date: event.target.value,
                                      }))
                                    }
                                    className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2 font-normal"
                                  />
                                </label>
                                <div className="flex items-end gap-2">
                                  <button
                                    disabled={savingBatch}
                                    className="inline-flex items-center gap-2 rounded-lg bg-amber-700 px-4 py-2 text-sm font-bold text-white disabled:opacity-60"
                                  >
                                    <Check className="h-4 w-4" />
                                    Save dates
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => setEditingBatch(null)}
                                    className="rounded-lg border border-gray-300 p-2 text-gray-600"
                                    aria-label="Cancel batch date edit"
                                  >
                                    <X className="h-4 w-4" />
                                  </button>
                                </div>
                              </form>
                            )}

                            <form
                              onSubmit={handleBatchSubmit}
                              className="grid gap-3 rounded-xl border border-purple-100 bg-purple-50 p-4 sm:grid-cols-2 lg:grid-cols-5"
                            >
                              <label className="text-sm font-semibold text-gray-700">
                                New batch number
                                <input
                                  maxLength={100}
                                  value={batchForm.batch_number}
                                  onChange={(event) =>
                                    setBatchForm((current) => ({
                                      ...current,
                                      batch_number: event.target.value,
                                    }))
                                  }
                                  className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-3 py-2 font-normal"
                                />
                              </label>
                              <label className="text-sm font-semibold text-gray-700">
                                Manufactured
                                <input
                                  required
                                  type="date"
                                  max={CURRENT_DATE}
                                  value={batchForm.manufacturing_date}
                                  onChange={(event) =>
                                    setBatchForm((current) => ({
                                      ...current,
                                      manufacturing_date: event.target.value,
                                    }))
                                  }
                                  className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-3 py-2 font-normal"
                                />
                              </label>
                              <label className="text-sm font-semibold text-gray-700">
                                Expires
                                <input
                                  required
                                  type="date"
                                  min={dayAfter(batchForm.manufacturing_date)}
                                  value={batchForm.expiry_date}
                                  onChange={(event) =>
                                    setBatchForm((current) => ({
                                      ...current,
                                      expiry_date: event.target.value,
                                    }))
                                  }
                                  className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-3 py-2 font-normal"
                                />
                              </label>
                              <label className="text-sm font-semibold text-gray-700">
                                Quantity
                                <input
                                  required
                                  type="number"
                                  min="1"
                                  step="1"
                                  value={batchForm.quantity}
                                  onChange={(event) =>
                                    setBatchForm((current) => ({
                                      ...current,
                                      quantity: event.target.value,
                                    }))
                                  }
                                  className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-3 py-2 font-normal"
                                />
                              </label>
                              <button
                                disabled={savingBatch}
                                className="inline-flex items-center justify-center gap-2 self-end rounded-lg bg-purple-700 px-4 py-2 text-sm font-bold text-white disabled:opacity-60"
                              >
                                <PackagePlus className="h-4 w-4" />
                                {savingBatch ? "Saving..." : "Add stock"}
                              </button>
                            </form>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {scannerOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="barcode-scanner-heading"
        >
          <div className="w-full max-w-xl rounded-2xl bg-white p-5 shadow-2xl sm:p-6">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2
                  id="barcode-scanner-heading"
                  className="text-lg font-black text-gray-900"
                >
                  Scan medicine barcode
                </h2>
                <p className="mt-1 text-sm text-gray-500">
                  Hold the barcode steady in front of the camera.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setScannerOpen(false)}
                className="rounded-lg p-2 text-gray-500 hover:bg-gray-100"
                aria-label="Close barcode scanner"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {cameraDevices.length > 1 && (
              <label className="mt-4 block text-sm font-semibold text-gray-700">
                Camera
                <select
                  value={selectedCameraId}
                  onChange={(event) => {
                    setSelectedCameraId(event.target.value);
                    setTorchSupported(false);
                    setTorchOn(false);
                    setScannerError("");
                  }}
                  className="mt-1 w-full rounded-xl border border-gray-300 bg-white px-3 py-2.5"
                >
                  <option value="">Default camera</option>
                  {cameraDevices.map((device, index) => (
                    <option key={device.deviceId} value={device.deviceId}>
                      {device.label || `Camera ${index + 1}`}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <video
              ref={videoRef}
              className="mt-4 max-h-[60vh] w-full rounded-xl bg-black object-contain"
              muted
              autoPlay
              playsInline
            />
            <div className="mt-4 flex flex-wrap gap-2">
              <input
                ref={barcodeImageInputRef}
                type="file"
                accept="image/*"
                onChange={handleBarcodeImage}
                className="sr-only"
                aria-label="Upload an image containing a barcode"
              />
              <button
                type="button"
                onClick={() => barcodeImageInputRef.current?.click()}
                disabled={imageScanning}
                className="inline-flex items-center gap-2 rounded-xl border border-purple-200 px-4 py-2 text-sm font-bold text-purple-700 hover:bg-purple-50 disabled:opacity-60"
              >
                <Upload className="h-4 w-4" />
                {imageScanning ? "Reading image..." : "Upload barcode image"}
              </button>
              {torchSupported && (
                <button
                  type="button"
                  onClick={toggleTorch}
                  aria-pressed={torchOn}
                  className="inline-flex items-center gap-2 rounded-xl border border-gray-300 px-4 py-2 text-sm font-bold text-gray-700 hover:bg-gray-50"
                >
                  <Flashlight className="h-4 w-4" />
                  {torchOn ? "Turn flashlight off" : "Turn flashlight on"}
                </button>
              )}
            </div>
            {cameraDevices.length === 1 && (
              <p className="mt-2 text-xs text-gray-500">
                Camera: {cameraDevices[0].label || "Default camera"}
              </p>
            )}
            <p className="mt-3 text-xs text-gray-500">
              Keep the barcode centered, steady, and free from glare. You can choose a
              different webcam or upload a clear barcode image. The flashlight appears
              only when supported by the camera.
            </p>
            {scannerError && (
              <p role="alert" className="mt-3 text-sm font-semibold text-rose-700">
                {scannerError}
              </p>
            )}
            <button
              type="button"
              onClick={() => setScannerOpen(false)}
              className="mt-4 w-full rounded-xl border border-gray-300 px-4 py-2.5 text-sm font-bold text-gray-700 hover:bg-gray-50"
            >
              Close scanner
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export default AdminPharmacy;
