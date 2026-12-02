import React, { useEffect, useState } from "react";
import {
  Building2,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileSpreadsheet,
  KeyRound,
  Plus,
  Save,
  ShieldCheck,
  Sliders,
  X,
} from "lucide-react";
import { api, formatCurrency } from "../api";
import { StatusBadge } from "../components/StatusBadge";

export function ProcurementPolicyView({
  purchaseOrders,
  vendors,
  policy,
  health,
  onDataChanged,
}) {
  const [policyForm, setPolicyForm] = useState(policy || {});
  const [savingPolicy, setSavingPolicy] = useState(false);
  const [policyMsg, setPolicyMsg] = useState("");

  const [apiKeyInput, setApiKeyInput] = useState("");
  const [testingKey, setTestingKey] = useState(false);
  const [keyResult, setKeyResult] = useState(null);
  const [showApiSettings, setShowApiSettings] = useState(false);

  const [showPoModal, setShowPoModal] = useState(false);
  const [poForm, setPoForm] = useState({
    po_number: "",
    vendor_id: vendors?.[0]?.id || "VEND-001",
    description: "",
    po_total: "",
    expected_items_text: "",
  });
  const [poErr, setPoErr] = useState("");

  const [showVendorModal, setShowVendorModal] = useState(false);
  const [vendorForm, setVendorForm] = useState({
    name: "",
    tax_id: "",
    email: "",
    category: "Operations",
    payment_terms: "Net 30",
    status: "ACTIVE",
  });
  const [vendorErr, setVendorErr] = useState("");

  useEffect(() => {
    if (policy) setPolicyForm(policy);
  }, [policy]);

  useEffect(() => {
    if (vendors?.length && !poForm.vendor_id) {
      setPoForm((prev) => ({ ...prev, vendor_id: vendors[0].id }));
    }
  }, [vendors]);

  const handleSavePolicy = async (e) => {
    e.preventDefault();
    setSavingPolicy(true);
    setPolicyMsg("");
    try {
      await api.updatePolicy({
        tolerance_pct: Number(policyForm.tolerance_pct),
        auto_approve_cap: Number(policyForm.auto_approve_cap),
        duplicate_window_days: Number(policyForm.duplicate_window_days),
        math_tolerance_dollars: Number(policyForm.math_tolerance_dollars),
        require_explicit_po: Boolean(policyForm.require_explicit_po),
        min_confidence_threshold: Number(policyForm.min_confidence_threshold),
        manual_baseline_seconds: Number(policyForm.manual_baseline_seconds),
      });
      setPolicyMsg("Policy guardrails saved and active immediately.");
      if (onDataChanged) await onDataChanged();
    } catch (err) {
      setPolicyMsg(`Error: ${err.message}`);
    } finally {
      setSavingPolicy(false);
    }
  };

  const handleTestKey = async (save) => {
    setTestingKey(true);
    setKeyResult(null);
    try {
      const res = await api.testOrUpdateApiKey({
        api_key: apiKeyInput.trim() || null,
        save_to_env: save,
      });
      setKeyResult(res);
      if (res.connected && save && apiKeyInput.trim()) {
        setApiKeyInput("");
        if (onDataChanged) await onDataChanged();
      }
    } catch (err) {
      setKeyResult({ connected: false, error: err.message });
    } finally {
      setTestingKey(false);
    }
  };

  const handleCreatePo = async (e) => {
    e.preventDefault();
    setPoErr("");
    try {
      const items = poForm.expected_items_text
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      await api.createPurchaseOrder({
        po_number: poForm.po_number,
        vendor_id: poForm.vendor_id,
        description: poForm.description,
        po_total: Number(poForm.po_total),
        expected_items: items,
      });
      setShowPoModal(false);
      setPoForm({
        po_number: "",
        vendor_id: vendors?.[0]?.id || "VEND-001",
        description: "",
        po_total: "",
        expected_items_text: "",
      });
      if (onDataChanged) await onDataChanged();
    } catch (err) {
      setPoErr(err.message);
    }
  };

  const handleCreateVendor = async (e) => {
    e.preventDefault();
    setVendorErr("");
    try {
      await api.createVendor(vendorForm);
      setShowVendorModal(false);
      setVendorForm({
        name: "",
        tax_id: "",
        email: "",
        category: "Operations",
        payment_terms: "Net 30",
        status: "ACTIVE",
      });
      if (onDataChanged) await onDataChanged();
    } catch (err) {
      setVendorErr(err.message);
    }
  };

  const handleToggleVendorStatus = async (v) => {
    const next = v.status === "ACTIVE" ? "SUSPENDED" : "ACTIVE";
    await api.updateVendorStatus(v.id, next);
    if (onDataChanged) await onDataChanged();
  };

  return (
    <div className="space-y-5">
      {/* Live Purchase Order Ledger */}
      <div className="glass-card rounded-lg p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="h-4 w-4 text-[#D4AF37]" />
            <h2 className="font-display text-xs font-bold uppercase tracking-wider text-[#E5C76B]">
              Live Purchase Order (PO) Ledger &amp; Split-PO Utilization
            </h2>
          </div>
          <button
            onClick={() => setShowPoModal(true)}
            className="btn-gold flex items-center gap-1.5 rounded px-3 py-1.5 text-xs"
          >
            <Plus className="h-3.5 w-3.5" />
            Create Purchase Order
          </button>
        </div>

        <div className="overflow-x-auto rounded border border-white/10">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#09090B] font-mono text-[10px] uppercase tracking-wider text-zinc-400">
              <tr>
                <th className="px-3 py-2.5">PO Number</th>
                <th className="px-3 py-2.5">Vendor</th>
                <th className="px-3 py-2.5">Scope Description</th>
                <th className="px-3 py-2.5 text-right">Authorized Total</th>
                <th className="px-3 py-2.5 text-right">Billed</th>
                <th className="px-3 py-2.5 text-right">Remaining</th>
                <th className="px-3 py-2.5 w-44">Utilization</th>
                <th className="px-3 py-2.5">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {purchaseOrders.map((po) => {
                const pct = Math.min(100, Number(po.utilization_pct || 0));
                return (
                  <tr key={po.po_number} className="hover:bg-white/[0.02]">
                    <td className="px-3 py-2.5 font-mono font-semibold text-[#E5C76B]">
                      {po.po_number}
                    </td>
                    <td className="px-3 py-2.5 text-zinc-100">{po.vendor_name}</td>
                    <td className="px-3 py-2.5 text-zinc-400">{po.description}</td>
                    <td className="px-3 py-2.5 text-right font-mono tabular-nums text-zinc-100">
                      {formatCurrency(po.po_total)}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono tabular-nums text-zinc-200">
                      {formatCurrency(po.billed_amount)}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono tabular-nums text-emerald-400">
                      {formatCurrency(po.remaining_balance)}
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="flex items-center gap-2">
                        <div className="h-2 flex-1 overflow-hidden rounded-full bg-zinc-800">
                          <div
                            className="h-full bg-gradient-to-r from-[#C5A059] to-[#E5C76B] transition-all"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <span className="font-mono text-[10px] tabular-nums text-zinc-300">
                          {pct.toFixed(0)}%
                        </span>
                      </div>
                    </td>
                    <td className="px-3 py-2.5">
                      <StatusBadge status={po.status} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Approved Vendors Registry */}
      <div className="glass-card rounded-lg p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-[#D4AF37]" />
            <h2 className="font-display text-xs font-bold uppercase tracking-wider text-[#E5C76B]">
              Approved Vendor Registry
            </h2>
          </div>
          <button
            onClick={() => setShowVendorModal(true)}
            className="btn-obsidian flex items-center gap-1.5 rounded px-3 py-1.5 text-xs"
          >
            <Plus className="h-3.5 w-3.5 text-[#D4AF37]" />
            Register Vendor
          </button>
        </div>

        <div className="overflow-x-auto rounded border border-white/10">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#09090B] font-mono text-[10px] uppercase tracking-wider text-zinc-400">
              <tr>
                <th className="px-3 py-2.5">Vendor ID</th>
                <th className="px-3 py-2.5">Legal Name</th>
                <th className="px-3 py-2.5">Tax ID</th>
                <th className="px-3 py-2.5">Category</th>
                <th className="px-3 py-2.5">Terms</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3 py-2.5 text-right">Governance Toggle</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {vendors.map((v) => (
                <tr key={v.id} className="hover:bg-white/[0.02]">
                  <td className="px-3 py-2.5 font-mono text-[#E5C76B]">{v.id}</td>
                  <td className="px-3 py-2.5 font-medium text-zinc-100">{v.name}</td>
                  <td className="px-3 py-2.5 font-mono text-zinc-400">{v.tax_id}</td>
                  <td className="px-3 py-2.5 text-zinc-300">{v.category}</td>
                  <td className="px-3 py-2.5 font-mono text-zinc-400">{v.payment_terms}</td>
                  <td className="px-3 py-2.5">
                    <StatusBadge status={v.status} />
                  </td>
                  <td className="px-3 py-2.5 text-right">
                    <button
                      onClick={() => handleToggleVendorStatus(v)}
                      className="btn-obsidian rounded px-2.5 py-1 text-[11px]"
                    >
                      {v.status === "ACTIVE" ? "Suspend Vendor" : "Activate Vendor"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Policy & Control Guardrails (Full Width) */}
      <form onSubmit={handleSavePolicy} className="glass-card rounded-lg p-5 space-y-4">
        <div className="flex items-center justify-between border-b border-white/10 pb-2.5">
          <div className="flex items-center gap-2">
            <Sliders className="h-4 w-4 text-[#D4AF37]" />
            <h3 className="font-display text-xs font-bold uppercase tracking-wider text-[#E5C76B]">
              Policy &amp; Control Guardrails
            </h3>
          </div>
          <ShieldCheck className="h-4 w-4 text-emerald-400" />
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 text-xs">
          <label className="space-y-1">
            <span className="font-mono text-[10px] uppercase text-zinc-400">
              Price Tolerance Limit (±%)
            </span>
            <input
              type="number"
              step="0.1"
              value={policyForm.tolerance_pct ?? 2.0}
              onChange={(e) => setPolicyForm({ ...policyForm, tolerance_pct: e.target.value })}
              className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 font-mono text-zinc-100 focus:border-[#D4AF37] focus:outline-none"
            />
          </label>

          <label className="space-y-1">
            <span className="font-mono text-[10px] uppercase text-zinc-400">
              Auto-Approve Dollar Cap ($)
            </span>
            <input
              type="number"
              step="100"
              value={policyForm.auto_approve_cap ?? 25000}
              onChange={(e) => setPolicyForm({ ...policyForm, auto_approve_cap: e.target.value })}
              className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 font-mono text-zinc-100 focus:border-[#D4AF37] focus:outline-none"
            />
          </label>

          <label className="space-y-1">
            <span className="font-mono text-[10px] uppercase text-zinc-400">
              Duplicate Date Window (±Days)
            </span>
            <input
              type="number"
              step="1"
              value={policyForm.duplicate_window_days ?? 3}
              onChange={(e) =>
                setPolicyForm({ ...policyForm, duplicate_window_days: e.target.value })
              }
              className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 font-mono text-zinc-100 focus:border-[#D4AF37] focus:outline-none"
            />
          </label>

          <label className="space-y-1">
            <span className="font-mono text-[10px] uppercase text-zinc-400">
              Math Rounding Allowance ($)
            </span>
            <input
              type="number"
              step="0.01"
              value={policyForm.math_tolerance_dollars ?? 0.02}
              onChange={(e) =>
                setPolicyForm({ ...policyForm, math_tolerance_dollars: e.target.value })
              }
              className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 font-mono text-zinc-100 focus:border-[#D4AF37] focus:outline-none"
            />
          </label>

          <label className="space-y-1">
            <span className="font-mono text-[10px] uppercase text-zinc-400">
              Minimum Read Confidence (0.1–1.0)
            </span>
            <input
              type="number"
              step="0.05"
              min="0.1"
              max="1.0"
              value={policyForm.min_confidence_threshold ?? 0.8}
              onChange={(e) =>
                setPolicyForm({ ...policyForm, min_confidence_threshold: e.target.value })
              }
              className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 font-mono text-zinc-100 focus:border-[#D4AF37] focus:outline-none"
            />
          </label>

          <label className="flex items-center justify-between rounded border border-white/10 bg-[#09090B] px-3 py-2 self-end">
            <span className="font-mono text-[10px] uppercase text-zinc-300">
              Require Explicit PO Number
            </span>
            <input
              type="checkbox"
              checked={Boolean(policyForm.require_explicit_po)}
              onChange={(e) =>
                setPolicyForm({ ...policyForm, require_explicit_po: e.target.checked })
              }
              className="h-4 w-4 accent-[#D4AF37]"
            />
          </label>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <button
            type="submit"
            disabled={savingPolicy}
            className="btn-gold flex items-center gap-1.5 rounded px-4 py-2 text-xs"
          >
            <Save className="h-3.5 w-3.5" />
            {savingPolicy ? "Saving..." : "Save Policy Guardrails"}
          </button>
          {policyMsg && <span className="text-xs text-emerald-400">{policyMsg}</span>}
        </div>
      </form>

      {/* Collapsible System & API Settings Bar */}
      <div className="glass-card rounded-lg">
        <button
          type="button"
          onClick={() => setShowApiSettings((v) => !v)}
          className="flex w-full items-center justify-between px-5 py-3 text-left transition-colors hover:bg-white/[0.02]"
        >
          <div className="flex items-center gap-2.5">
            <KeyRound className="h-4 w-4 text-[#D4AF37]" />
            <div>
              <span className="font-display text-xs font-semibold uppercase tracking-wider text-zinc-200">
                System &amp; API Settings
              </span>
              <span className="ml-3 font-mono text-[11px] text-zinc-500">
                {health?.primary_model || "gemini-3.5-flash-lite"} · Key {health?.masked_key || "Not configured"}
              </span>
            </div>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded border border-white/10 bg-[#09090B]/70 px-3 py-1 text-xs text-zinc-300">
            {showApiSettings ? "Hide" : "Configure"}
            {showApiSettings ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </span>
        </button>

        {showApiSettings && (
          <div className="space-y-4 border-t border-white/10 p-5">
            <div className="grid grid-cols-1 gap-3 rounded border border-white/10 bg-[#09090B]/80 p-3 text-xs sm:grid-cols-2">
              <div className="flex justify-between sm:justify-start sm:gap-3">
                <span className="text-zinc-400">Active Key (Masked):</span>
                <span className="font-mono text-zinc-100">{health?.masked_key || "Not configured"}</span>
              </div>
              <div className="flex justify-between sm:justify-end sm:gap-3">
                <span className="text-zinc-400">Primary / Fallback Models:</span>
                <span className="font-mono text-[#E5C76B]">
                  {health?.primary_model} → {health?.fallback_model}
                </span>
              </div>
            </div>

            <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <label className="flex-1 space-y-1 text-xs">
                <span className="font-mono text-[10px] uppercase text-zinc-400">
                  Optional New Gemini API Key (leave blank to test current key)
                </span>
                <input
                  type="password"
                  value={apiKeyInput}
                  onChange={(e) => setApiKeyInput(e.target.value)}
                  placeholder="Enter API key to test & save"
                  className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 font-mono text-zinc-100 focus:border-[#D4AF37] focus:outline-none"
                />
              </label>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={testingKey}
                  onClick={() => handleTestKey(false)}
                  className="btn-obsidian flex items-center gap-1.5 rounded px-3.5 py-2 text-xs"
                >
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#D4AF37]" />
                  {testingKey ? "Testing..." : "Test API Connection"}
                </button>
                <button
                  type="button"
                  disabled={testingKey || !apiKeyInput.trim()}
                  onClick={() => handleTestKey(true)}
                  className="btn-gold flex items-center gap-1.5 rounded px-3.5 py-2 text-xs"
                >
                  <KeyRound className="h-3.5 w-3.5" />
                  Verify &amp; Update Key
                </button>
              </div>
            </div>

            {keyResult && (
              <div
                className={`rounded border p-3 text-xs ${
                  keyResult.connected
                    ? "border-emerald-500/35 bg-emerald-950/25 text-emerald-200"
                    : "border-rose-500/40 bg-rose-950/25 text-rose-200"
                }`}
              >
                {keyResult.connected ? (
                  <span>
                    Connected cleanly via <strong className="font-mono">{keyResult.model_used}</strong>{" "}
                    ({keyResult.masked_key}){keyResult.saved ? " — key saved to backend/.env." : "."}
                  </span>
                ) : (
                  <span>Connection failed: {keyResult.error}</span>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Create PO Modal */}
      {showPoModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm">
          <form
            onSubmit={handleCreatePo}
            className="glass-card-gold w-full max-w-md rounded-lg p-5 space-y-3 text-xs"
          >
            <div className="flex items-center justify-between border-b border-white/10 pb-2">
              <h4 className="font-display text-sm font-bold text-zinc-100">Create Purchase Order</h4>
              <button type="button" onClick={() => setShowPoModal(false)}>
                <X className="h-4 w-4 text-zinc-400" />
              </button>
            </div>
            <input
              required
              placeholder="PO Number (e.g. PO-2026-106)"
              value={poForm.po_number}
              onChange={(e) => setPoForm({ ...poForm, po_number: e.target.value })}
              className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 font-mono text-zinc-100"
            />
            <select
              value={poForm.vendor_id}
              onChange={(e) => setPoForm({ ...poForm, vendor_id: e.target.value })}
              className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 text-zinc-100"
            >
              {vendors.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name} ({v.id})
                </option>
              ))}
            </select>
            <input
              required
              placeholder="Scope Description"
              value={poForm.description}
              onChange={(e) => setPoForm({ ...poForm, description: e.target.value })}
              className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 text-zinc-100"
            />
            <input
              required
              type="number"
              step="0.01"
              placeholder="Authorized Total USD"
              value={poForm.po_total}
              onChange={(e) => setPoForm({ ...poForm, po_total: e.target.value })}
              className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 font-mono text-zinc-100"
            />
            <input
              placeholder="Expected line items (comma-separated)"
              value={poForm.expected_items_text}
              onChange={(e) => setPoForm({ ...poForm, expected_items_text: e.target.value })}
              className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 text-zinc-100"
            />
            {poErr && <p className="text-rose-400">{poErr}</p>}
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setShowPoModal(false)} className="btn-obsidian rounded px-3 py-1.5">
                Cancel
              </button>
              <button type="submit" className="btn-gold rounded px-4 py-1.5">
                Create PO
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Register Vendor Modal */}
      {showVendorModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm">
          <form
            onSubmit={handleCreateVendor}
            className="glass-card-gold w-full max-w-md rounded-lg p-5 space-y-3 text-xs"
          >
            <div className="flex items-center justify-between border-b border-white/10 pb-2">
              <h4 className="font-display text-sm font-bold text-zinc-100">Register Approved Vendor</h4>
              <button type="button" onClick={() => setShowVendorModal(false)}>
                <X className="h-4 w-4 text-zinc-400" />
              </button>
            </div>
            <input
              required
              placeholder="Legal Company Name"
              value={vendorForm.name}
              onChange={(e) => setVendorForm({ ...vendorForm, name: e.target.value })}
              className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 text-zinc-100"
            />
            <input
              required
              placeholder="Tax ID (e.g. TAX-US-5512900)"
              value={vendorForm.tax_id}
              onChange={(e) => setVendorForm({ ...vendorForm, tax_id: e.target.value })}
              className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 font-mono text-zinc-100"
            />
            <input
              required
              type="email"
              placeholder="Billing Email"
              value={vendorForm.email}
              onChange={(e) => setVendorForm({ ...vendorForm, email: e.target.value })}
              className="w-full rounded border border-white/15 bg-[#09090B] px-3 py-2 text-zinc-100"
            />
            <div className="grid grid-cols-2 gap-2">
              <input
                placeholder="Category"
                value={vendorForm.category}
                onChange={(e) => setVendorForm({ ...vendorForm, category: e.target.value })}
                className="rounded border border-white/15 bg-[#09090B] px-3 py-2 text-zinc-100"
              />
              <input
                placeholder="Payment Terms"
                value={vendorForm.payment_terms}
                onChange={(e) => setVendorForm({ ...vendorForm, payment_terms: e.target.value })}
                className="rounded border border-white/15 bg-[#09090B] px-3 py-2 text-zinc-100"
              />
            </div>
            {vendorErr && <p className="text-rose-400">{vendorErr}</p>}
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setShowVendorModal(false)} className="btn-obsidian rounded px-3 py-1.5">
                Cancel
              </button>
              <button type="submit" className="btn-gold rounded px-4 py-1.5">
                Register Vendor
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
