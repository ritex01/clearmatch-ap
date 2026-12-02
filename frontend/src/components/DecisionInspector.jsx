import React, { useState } from "react";
import {
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  ExternalLink,
  FileText,
  History,
  Link2,
  Mail,
  ScanLine,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import { api, formatCurrency, formatPct } from "../api";
import { StatusBadge } from "./StatusBadge";

const CONFIDENCE_FIELDS = [
  { key: "vendor_name", label: "Vendor Name" },
  { key: "invoice_number", label: "Invoice #" },
  { key: "invoice_date", label: "Invoice Date" },
  { key: "po_number", label: "PO Number" },
  { key: "total_amount", label: "Total Amount" },
  { key: "line_items", label: "Line Items" },
];

const CLEAN_GATE_TITLES = {
  "Approved Vendor Check": "Step 3 · Approved Vendor Check",
  "Duplicate Invoice Check": "Step 4 · Duplicate Invoice Check",
  "Invoice Math Check": "Step 5a · Invoice Math Check",
  "PO & Required Details Check": "Step 5b · PO & Required Details Check",
  "Purchase Order Balance Check": "Step 5c · Purchase Order Balance Check",
  "Price Tolerance & Approval Limit": "Step 5d · Price Tolerance & Approval Limit",
  "Gate 1: Approved Vendor Registry": "Step 3 · Approved Vendor Check",
  "Gate 2: Duplicate Invoice Guard": "Step 4 · Duplicate Invoice Check",
  "Gate 3: Decimal Arithmetic Verification": "Step 5a · Invoice Math Check",
  "Gate 4: Explicit PO & Critical Fields": "Step 5b · PO & Required Details Check",
  "Gate 5: Split-PO Cumulative Cap": "Step 5c · Purchase Order Balance Check",
  "Gate 6: Policy Tolerance & Approval Cap": "Step 5d · Price Tolerance & Approval Limit",
};

export function DecisionInspector({ run, onRunUpdated, onJumpToRun }) {
  const [reviewer, setReviewer] = useState("Finance Controller");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [hitlError, setHitlError] = useState("");
  const [showEmailModal, setShowEmailModal] = useState(false);
  const [showAuditDetails, setShowAuditDetails] = useState(false);
  const [copiedEmail, setCopiedEmail] = useState(false);
  const [copiedHash, setCopiedHash] = useState(false);

  if (!run) return null;

  const pdfUrl = api.getRunPdfUrl(run.id);
  const isScanned = run.pdf_type === "SCANNED_IMAGE_PDF";
  const conf = run.field_confidence || {};
  const lineItems = run.line_items || [];
  const checks = run.poka_yoke_checks || [];
  const auditTrail = run.audit_trail || [];

  const confEntries = CONFIDENCE_FIELDS.map((f) => ({
    ...f,
    score: Number(conf[f.key] ?? 0),
    pct: Math.round(Number(conf[f.key] ?? 0) * 100),
  }));
  const allHighConf = confEntries.every((c) => c.pct >= 85);
  const lowConfItems = confEntries.filter((c) => c.pct < 85);
  const avgConfPct = confEntries.length
    ? Math.round(confEntries.reduce((acc, c) => acc + c.pct, 0) / confEntries.length)
    : 0;

  const handleHitl = async (action) => {
    setSubmitting(true);
    setHitlError("");
    try {
      const updated = await api.submitHitl(run.id, {
        action,
        reviewer: reviewer.trim() || "Finance Controller",
        note: note.trim(),
      });
      setNote("");
      if (onRunUpdated) onRunUpdated(updated);
    } catch (err) {
      setHitlError(err.message || "Failed to submit review decision.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCopyEmail = async () => {
    const full = `Subject: ${run.vendor_email_subject || ""}\n\n${run.vendor_email_body || ""}`;
    try {
      await navigator.clipboard.writeText(full);
      setCopiedEmail(true);
      setTimeout(() => setCopiedEmail(false), 2000);
    } catch {
      // ignore
    }
  };

  const handleCopyHash = async () => {
    try {
      await navigator.clipboard.writeText(run.file_hash || "");
      setCopiedHash(true);
      setTimeout(() => setCopiedHash(false), 1800);
    } catch {
      // ignore
    }
  };

  const bannerStyles =
    run.status === "APPROVED"
      ? "border-emerald-500/35 bg-emerald-950/25"
      : run.status === "NEEDS_REVIEW"
      ? "border-[#D4AF37]/45 bg-[#D4AF37]/10"
      : "border-rose-500/40 bg-rose-950/25";

  const vendorMismatch = !run.matched_vendor_name || run.vendor_status !== "ACTIVE";
  const poMissing = !run.matched_po_number;
  const varianceHighlight = Math.abs(run.variance_pct || 0) > 2;

  const comparisonRows = [
    {
      field: "Vendor",
      invoice: run.vendor_name_extracted || "Missing",
      po: run.matched_vendor_name
        ? `${run.matched_vendor_name} (${run.vendor_status})`
        : "Not in Approved Vendor List",
      mismatch: vendorMismatch,
    },
    {
      field: "Invoice Number",
      invoice: run.invoice_number || "Missing",
      po: run.duplicate_of_run_id ? `Duplicate of ${run.duplicate_of_run_id}` : "Unique in history",
      mismatch: !run.invoice_number || Boolean(run.duplicate_of_run_id),
    },
    {
      field: "Invoice Date",
      invoice: run.invoice_date || "Missing",
      po: run.due_date ? `Due ${run.due_date}` : "—",
      mismatch: !run.invoice_date,
    },
    {
      field: "Purchase Order",
      invoice: run.po_number_extracted || "Missing",
      po:
        run.matched_po_number ||
        (run.suggested_po_number ? `Suggested: ${run.suggested_po_number}` : "No matching PO"),
      mismatch: poMissing,
    },
    {
      field: "Subtotal / Tax / Other",
      invoice: `${formatCurrency(run.subtotal)} / ${formatCurrency(run.tax_amount)} (${run.tax_mode || "none"}) / ${formatCurrency(run.shipping_or_other)}`,
      po:
        run.po_expected_amount != null
          ? `Authorized PO: ${formatCurrency(run.po_expected_amount)}`
          : "—",
      mismatch: false,
    },
    {
      field: "Total & PO Balance",
      invoice: formatCurrency(run.total_amount),
      po:
        run.po_expected_amount != null
          ? `Previously billed ${formatCurrency(run.previously_billed)} · Cumulative ${formatCurrency(run.cumulative_billed)} · Remaining ${formatCurrency(run.remaining_po_balance)}`
          : "—",
      mismatch: run.primary_defect_code === "SPLIT_PO_OVERCAP",
      bold: true,
    },
    {
      field: "Price Variance vs. PO",
      invoice: formatCurrency(run.variance_amount),
      po: formatPct(run.variance_pct, true),
      mismatch: varianceHighlight,
      bold: true,
    },
  ];

  const latestAudit = auditTrail[auditTrail.length - 1];

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* LEFT PANE: Sticky Live PDF Preview & Document Metadata */}
      <div className="glass-card flex flex-col overflow-hidden rounded-lg lg:col-span-5 lg:sticky lg:top-20 lg:self-start">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 bg-[#111113]/90 px-4 py-3">
          <div className="flex min-w-0 items-center gap-2">
            <FileText className="h-4 w-4 shrink-0 text-[#D4AF37]" />
            <span className="truncate font-mono text-xs font-medium text-zinc-100">
              {run.filename}
            </span>
          </div>
          <div className="flex items-center gap-2">
            {run.extracted?.extraction_mode === "Local Fallback (API Quota Limit)" && (
              <span className="inline-flex items-center gap-1 rounded border border-[#D4AF37]/45 bg-[#D4AF37]/15 px-2 py-0.5 font-mono text-[10px] font-semibold text-[#E5C76B]">
                Local Fallback (API Quota Limit)
              </span>
            )}
            {isScanned ? (
              <span className="inline-flex items-center gap-1 rounded border border-[#D4AF37]/45 bg-[#D4AF37]/15 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-[#E5C76B]">
                <ScanLine className="h-3 w-3" />
                Scanned PDF
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded border border-white/15 bg-white/5 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-zinc-300">
                Digital PDF
              </span>
            )}
            <a
              href={pdfUrl}
              target="_blank"
              rel="noreferrer"
              className="rounded border border-white/10 p-1 text-zinc-400 hover:border-[#D4AF37]/50 hover:text-[#E5C76B]"
              title="Open PDF in new tab"
            >
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 bg-[#09090B]/70 px-4 py-2 text-[11px] text-zinc-400">
          <div className="flex items-center gap-2">
            <span className="font-mono">Doc ID:</span>
            <span className="font-mono text-zinc-300">
              {run.file_hash?.slice(0, 12)}...{run.file_hash?.slice(-6)}
            </span>
            <button
              onClick={handleCopyHash}
              className="text-zinc-400 hover:text-[#E5C76B]"
              title="Copy full file fingerprint"
            >
              {copiedHash ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
            </button>
          </div>
          <span className="font-mono tabular-nums">
            {run.page_count} pg · {(run.file_size_bytes / 1024).toFixed(1)} KB
          </span>
        </div>

        <div className="relative h-[calc(100vh-13rem)] min-h-[540px] max-h-[760px] w-full bg-[#18181B]">
          <iframe
            key={run.id}
            src={`${pdfUrl}#toolbar=1&navpanes=0`}
            title={`PDF Preview ${run.filename}`}
            className="h-full w-full border-0"
          />
        </div>
      </div>

      {/* RIGHT PANE: Decision Banner, Unified Comparison Table, Control Checks, Review/Audit */}
      <div className="flex flex-col gap-4 lg:col-span-7">
        {/* Editorial Decision Banner */}
        <div className={`glass-card rounded-lg border p-4 ${bannerStyles}`}>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge status={run.status} label={run.decision_badge} size="lg" />
                <span className="font-mono text-[11px] text-zinc-400">{run.id}</span>
                <span className="font-mono text-[11px] tabular-nums text-zinc-400">
                  · {(run.processing_time_ms / 1000).toFixed(2)}s
                </span>
              </div>
              <p className="text-sm leading-relaxed text-zinc-100">{run.executive_summary}</p>
            </div>
          </div>

          {run.duplicate_of_run_id && (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded border border-rose-500/35 bg-rose-950/40 px-3 py-2">
              <div className="flex items-center gap-2 text-xs text-rose-200">
                <Link2 className="h-4 w-4 text-rose-400" />
                <span>
                  Matches earlier payment record{" "}
                  <strong className="font-mono">{run.duplicate_of_run_id}</strong>
                </span>
              </div>
              {onJumpToRun && (
                <button
                  onClick={() => onJumpToRun(run.duplicate_of_run_id)}
                  className="rounded border border-rose-400/40 bg-rose-500/15 px-2.5 py-1 font-mono text-[11px] font-semibold text-rose-200 hover:bg-rose-500/25"
                >
                  Inspect Original Run →
                </button>
              )}
            </div>
          )}

          {run.suggested_po_number && !run.matched_po_number && (
            <div className="mt-3 rounded border border-[#D4AF37]/40 bg-[#D4AF37]/10 px-3 py-2 text-xs text-[#E5C76B]">
              <strong>Suggested Matching PO:</strong>{" "}
              <span className="font-mono">{run.suggested_po_number}</span> found via vendor &amp; line-item match (held for confirmation because PO number was missing on the invoice).
            </div>
          )}
        </div>

        {/* Unified Side-by-Side Comparison Table + Compact Confidence Badges */}
        <div className="glass-card rounded-lg p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-display text-xs font-bold uppercase tracking-wider text-[#E5C76B]">
              Invoice vs. Purchase Order Comparison
            </h3>
            <span
              className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-0.5 font-mono text-[11px] font-semibold ${
                allHighConf
                  ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-400"
                  : "border-[#D4AF37]/40 bg-[#D4AF37]/10 text-[#E5C76B]"
              }`}
            >
              AI Read Confidence: {allHighConf ? `${avgConfPct}%` : `${avgConfPct}% (Low-clarity fields flagged)`}
            </span>
          </div>

          {!allHighConf && (
            <div className="flex flex-wrap items-center gap-1.5 rounded border border-[#D4AF37]/30 bg-[#09090B]/70 px-3 py-2">
              <span className="mr-1 text-[11px] text-zinc-400">Fields below 85%:</span>
              {lowConfItems.map((c) => (
                <span
                  key={c.key}
                  className={`rounded border px-2 py-0.5 font-mono text-[10px] font-semibold ${
                    c.pct < 50
                      ? "border-rose-500/40 bg-rose-500/10 text-rose-300"
                      : "border-[#D4AF37]/40 bg-[#D4AF37]/10 text-[#E5C76B]"
                  }`}
                >
                  {c.label}: {c.pct}%
                </span>
              ))}
            </div>
          )}

          <div className="overflow-x-auto rounded border border-white/10">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#09090B] font-mono text-[10px] uppercase tracking-wider text-zinc-400">
                <tr>
                  <th className="w-44 px-3 py-2">Field</th>
                  <th className="px-3 py-2">Invoice</th>
                  <th className="px-3 py-2">Purchase Order</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {comparisonRows.map((row) => (
                  <tr
                    key={row.field}
                    className={row.mismatch ? "bg-rose-950/20" : "hover:bg-white/[0.02]"}
                  >
                    <td className="px-3 py-2 font-medium text-zinc-400">{row.field}</td>
                    <td
                      className={`px-3 py-2 font-mono tabular-nums ${
                        row.mismatch
                          ? "font-semibold text-rose-300"
                          : row.bold
                          ? "font-semibold text-[#E5C76B]"
                          : "text-zinc-100"
                      }`}
                    >
                      {row.invoice}
                    </td>
                    <td
                      className={`px-3 py-2 font-mono tabular-nums ${
                        row.mismatch
                          ? "font-semibold text-rose-300"
                          : row.bold
                          ? "font-semibold text-zinc-100"
                          : "text-zinc-300"
                      }`}
                    >
                      {row.po}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Extracted Line Items */}
          {lineItems.length > 0 && (
            <div className="overflow-x-auto rounded border border-white/10">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#09090B] font-mono text-[10px] uppercase tracking-wider text-zinc-400">
                  <tr>
                    <th className="px-3 py-2">Line Item Description</th>
                    <th className="px-3 py-2 text-right">Qty</th>
                    <th className="px-3 py-2 text-right">Unit</th>
                    <th className="px-3 py-2 text-right">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5">
                  {lineItems.map((li, idx) => (
                    <tr key={idx} className="hover:bg-white/[0.02]">
                      <td className="px-3 py-2 text-zinc-200">
                        {li.description}
                        {li.is_bundled && (
                          <span className="ml-2 rounded border border-[#D4AF37]/40 bg-[#D4AF37]/10 px-1.5 py-0.5 font-mono text-[9px] uppercase text-[#E5C76B]">
                            Bundled
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-2 text-right font-mono tabular-nums text-zinc-300">
                        {li.qty}
                      </td>
                      <td className="px-3 py-2 text-right font-mono tabular-nums text-zinc-300">
                        {formatCurrency(li.unit_price)}
                      </td>
                      <td className="px-3 py-2 text-right font-mono tabular-nums font-medium text-zinc-100">
                        {formatCurrency(li.line_total)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Automated Control Checks */}
        <div className="glass-card rounded-lg p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="font-display text-xs font-bold uppercase tracking-wider text-[#E5C76B]">
              Automated Control Checks
            </h3>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {checks.map((c, idx) => (
              <div
                key={idx}
                className={`rounded border p-2.5 text-xs ${
                  c.status === "FAIL"
                    ? "border-rose-500/35 bg-rose-950/20"
                    : c.status === "WARN"
                    ? "border-[#D4AF37]/35 bg-[#D4AF37]/10"
                    : "border-white/10 bg-[#09090B]/60"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-zinc-100">
                    {CLEAN_GATE_TITLES[c.gate] || c.gate}
                  </span>
                  <StatusBadge status={c.status} />
                </div>
                <p className="mt-1 text-[11px] leading-snug text-zinc-400">{c.detail}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Manager Review Required (ONLY when NEEDS_REVIEW) OR Compact 1-Line Audit Log Footer */}
        {run.status === "NEEDS_REVIEW" ? (
          <div className="glass-card-gold rounded-lg p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-[#D4AF37]" />
                <h3 className="font-display text-xs font-bold uppercase tracking-wider text-[#E5C76B]">
                  Manager Review Required
                </h3>
              </div>
              {run.vendor_email_body && (
                <button
                  onClick={() => setShowEmailModal(true)}
                  className="btn-obsidian flex items-center gap-1.5 rounded px-2.5 py-1 text-xs"
                >
                  <Mail className="h-3.5 w-3.5 text-[#D4AF37]" />
                  View Vendor Clarification Email
                </button>
              )}
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <input
                type="text"
                value={reviewer}
                onChange={(e) => setReviewer(e.target.value)}
                placeholder="Reviewer Name / Title"
                className="rounded border border-white/15 bg-[#09090B]/90 px-3 py-1.5 text-xs text-zinc-100 focus:border-[#D4AF37] focus:outline-none"
              />
              <input
                type="text"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Approval or rejection note (e.g. Approved freight addendum)..."
                className="rounded border border-white/15 bg-[#09090B]/90 px-3 py-1.5 text-xs text-zinc-100 focus:border-[#D4AF37] focus:outline-none sm:col-span-2"
              />
            </div>
            {hitlError && <p className="text-xs text-rose-400">{hitlError}</p>}
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={() => handleHitl("APPROVE_OVERRIDE")}
                disabled={submitting}
                className="btn-gold flex items-center gap-1.5 rounded px-3.5 py-1.5 text-xs"
              >
                <Check className="h-3.5 w-3.5" />
                {submitting ? "Saving..." : "Approve with Override"}
              </button>
              <button
                onClick={() => handleHitl("REJECT")}
                disabled={submitting}
                className="flex items-center gap-1.5 rounded border border-rose-500/40 bg-rose-500/15 px-3.5 py-1.5 text-xs font-semibold text-rose-300 hover:bg-rose-500/25 disabled:opacity-50"
              >
                <ShieldAlert className="h-3.5 w-3.5" />
                Reject Invoice
              </button>
            </div>
          </div>
        ) : (
          <div className="glass-card rounded-lg px-4 py-2.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <button
                type="button"
                onClick={() => setShowAuditDetails((v) => !v)}
                className="flex items-center gap-2 text-left text-zinc-300 hover:text-zinc-100"
              >
                <History className="h-3.5 w-3.5 text-[#D4AF37]" />
                <span className="font-medium text-zinc-200">Audit Log</span>
                <span className="text-zinc-500">·</span>
                <span className="text-zinc-400">
                  {run.hitl_action
                    ? `${run.hitl_action === "APPROVE_OVERRIDE" ? "Approved" : "Rejected"} by ${run.hitl_reviewer}${run.hitl_note ? ` — "${run.hitl_note}"` : ""}`
                    : `${run.decision_badge} (${latestAudit?.timestamp ? new Date(latestAudit.timestamp).toLocaleString() : run.created_at})`}
                </span>
                {showAuditDetails ? (
                  <ChevronUp className="h-3.5 w-3.5 text-zinc-500" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5 text-zinc-500" />
                )}
              </button>

              {run.vendor_email_body && (
                <button
                  onClick={() => setShowEmailModal(true)}
                  className="btn-obsidian flex items-center gap-1.5 rounded px-2.5 py-1 text-[11px]"
                >
                  <Mail className="h-3 w-3 text-[#D4AF37]" />
                  Vendor Notice Email
                </button>
              )}
            </div>

            {showAuditDetails && (
              <div className="mt-2.5 space-y-1 border-t border-white/10 pt-2">
                {auditTrail.map((ev, idx) => (
                  <div
                    key={idx}
                    className="flex flex-wrap items-center justify-between gap-2 rounded bg-[#09090B]/60 px-2.5 py-1.5 text-[11px]"
                  >
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[#E5C76B]">{ev.event}</span>
                      <span className="text-zinc-300">{ev.actor}</span>
                      <span className="text-zinc-500">· {ev.note}</span>
                    </div>
                    <span className="font-mono text-[10px] text-zinc-500">{ev.timestamp}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Vendor Clarification Email Modal */}
      {showEmailModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm">
          <div className="glass-card-gold w-full max-w-xl rounded-lg p-5 shadow-2xl">
            <div className="mb-3 flex items-center justify-between border-b border-white/10 pb-3">
              <div className="flex items-center gap-2">
                <Mail className="h-4 w-4 text-[#D4AF37]" />
                <h4 className="font-display text-sm font-bold text-zinc-100">
                  Drafted Vendor Clarification Email
                </h4>
              </div>
              <button
                onClick={() => setShowEmailModal(false)}
                className="rounded p-1 text-zinc-400 hover:bg-white/10 hover:text-zinc-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-3 text-xs">
              <div>
                <div className="font-mono text-[10px] uppercase text-zinc-400">Subject</div>
                <div className="mt-1 rounded border border-white/10 bg-[#09090B] px-3 py-2 font-medium text-zinc-100">
                  {run.vendor_email_subject || `Invoice ${run.invoice_number || run.filename} — Review Notice`}
                </div>
              </div>
              <div>
                <div className="font-mono text-[10px] uppercase text-zinc-400">Body</div>
                <pre className="mt-1 whitespace-pre-wrap rounded border border-white/10 bg-[#09090B] p-3 font-sans text-xs leading-relaxed text-zinc-200">
                  {run.vendor_email_body || "No clarification body generated."}
                </pre>
              </div>
              <div className="flex justify-end gap-2 pt-1">
                <button
                  onClick={handleCopyEmail}
                  className="btn-gold flex items-center gap-1.5 rounded px-3.5 py-1.5 text-xs"
                >
                  {copiedEmail ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                  {copiedEmail ? "Copied to Clipboard" : "Copy Email Draft"}
                </button>
                <button
                  onClick={() => setShowEmailModal(false)}
                  className="btn-obsidian rounded px-3.5 py-1.5 text-xs"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
