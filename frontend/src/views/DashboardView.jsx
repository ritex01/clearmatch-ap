import React, { useMemo, useState } from "react";
import {
  ArrowUpDown,
  Clock,
  DollarSign,
  Download,
  Eye,
  FileCheck2,
  Search,
  ShieldAlert,
  TrendingUp,
  X,
} from "lucide-react";
import { formatCurrency, formatPct } from "../api";
import { DecisionInspector } from "../components/DecisionInspector";
import { StatusBadge } from "../components/StatusBadge";

export function DashboardView({ runs, metrics, onRunUpdated, onJumpToRun }) {
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [search, setSearch] = useState("");
  const [sortField, setSortField] = useState("created_at");
  const [sortAsc, setSortAsc] = useState(false);
  const [drawerRun, setDrawerRun] = useState(null);

  const filteredRuns = useMemo(() => {
    const q = search.trim().toLowerCase();
    let list = runs.filter((r) => {
      if (statusFilter !== "ALL" && r.status !== statusFilter) return false;
      if (!q) return true;
      return (
        (r.id || "").toLowerCase().includes(q) ||
        (r.filename || "").toLowerCase().includes(q) ||
        (r.matched_vendor_name || r.vendor_name_extracted || "").toLowerCase().includes(q) ||
        (r.invoice_number || "").toLowerCase().includes(q) ||
        (r.matched_po_number || r.po_number_extracted || "").toLowerCase().includes(q)
      );
    });

    list = [...list].sort((a, b) => {
      let va = a[sortField];
      let vb = b[sortField];
      if (sortField === "total_amount" || sortField === "variance_pct" || sortField === "processing_time_ms") {
        va = Number(va || 0);
        vb = Number(vb || 0);
      } else {
        va = String(va || "");
        vb = String(vb || "");
      }
      if (va < vb) return sortAsc ? -1 : 1;
      if (va > vb) return sortAsc ? 1 : -1;
      return 0;
    });
    return list;
  }, [runs, statusFilter, search, sortField, sortAsc]);

  const toggleSort = (field) => {
    if (sortField === field) setSortAsc(!sortAsc);
    else {
      setSortField(field);
      setSortAsc(false);
    }
  };

  const handleExportCsv = () => {
    const headers = [
      "Run ID",
      "Filename",
      "PDF Type",
      "Vendor",
      "Invoice #",
      "PO #",
      "Total Amount",
      "Variance %",
      "Status",
      "Defect Code",
      "Latency ms",
      "Created At",
    ];
    const escapeCsv = (val) => `"${String(val ?? "").replace(/"/g, '""')}"`;
    const rows = filteredRuns.map((r) =>
      [
        r.id,
        r.filename,
        r.pdf_type,
        r.matched_vendor_name || r.vendor_name_extracted || "",
        r.invoice_number || "",
        r.matched_po_number || r.suggested_po_number || r.po_number_extracted || "",
        r.total_amount,
        r.variance_pct,
        r.status,
        r.primary_defect_code || "",
        r.processing_time_ms,
        r.created_at,
      ]
        .map(escapeCsv)
        .join(",")
    );
    const csv = [headers.join(","), ...rows].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "clearmatch_ap_runs.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const kpis = [
    {
      label: "Total Invoice Runs",
      value: String(metrics?.total_runs ?? runs.length),
      sub: `${metrics?.rejected_count ?? 0} rejected · ${metrics?.approved_count ?? 0} approved`,
      icon: FileCheck2,
      accent: "text-zinc-100",
    },
    {
      label: "Auto-Approval Rate",
      value: `${(metrics?.auto_approval_rate_pct ?? 0).toFixed(1)}%`,
      sub: `FPY: ${(metrics?.fpy_pct ?? 0).toFixed(1)}%`,
      icon: TrendingUp,
      accent: "text-emerald-400",
    },
    {
      label: "Pending HITL Review",
      value: String(metrics?.needs_review_count ?? 0),
      sub: "Awaiting controller disposition",
      icon: Clock,
      accent: "text-[#E5C76B]",
    },
    {
      label: "Leakage Prevented (COPQ)",
      value: formatCurrency(metrics?.copq_prevented ?? 0),
      sub: "Blocked duplicates, fraud & overcharges",
      icon: ShieldAlert,
      accent: "text-[#D4AF37]",
    },
    {
      label: "Total Value Processed",
      value: formatCurrency(metrics?.total_value_processed ?? 0),
      sub: "Cumulative invoice face value",
      icon: DollarSign,
      accent: "text-zinc-100",
    },
    {
      label: "Avg Processing Time",
      value: `${(metrics?.avg_processing_sec ?? 0).toFixed(2)}s`,
      sub: `${(metrics?.cycle_time_reduction_pct ?? 0).toFixed(1)}% faster vs 12m manual`,
      icon: Clock,
      accent: "text-emerald-400",
    },
  ];

  const counts = {
    ALL: runs.length,
    APPROVED: runs.filter((r) => r.status === "APPROVED").length,
    NEEDS_REVIEW: runs.filter((r) => r.status === "NEEDS_REVIEW").length,
    REJECTED: runs.filter((r) => r.status === "REJECTED").length,
  };

  return (
    <div className="space-y-5">
      {/* 6 Glassmorphic KPI Cards */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <div key={k.label} className="glass-card precision-corners rounded-lg p-4">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
                  {k.label}
                </span>
                <Icon className="h-4 w-4 text-[#D4AF37]" />
              </div>
              <div className={`mt-2 font-mono text-2xl font-bold tabular-nums ${k.accent}`}>
                {k.value}
              </div>
              <div className="mt-1 text-[11px] text-zinc-400">{k.sub}</div>
            </div>
          );
        })}
      </div>

      {/* Filter Pills + Search */}
      <div className="glass-card rounded-lg p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            {[
              { id: "ALL", label: "All Runs" },
              { id: "APPROVED", label: "Approved" },
              { id: "NEEDS_REVIEW", label: "Needs Review" },
              { id: "REJECTED", label: "Rejected" },
            ].map((pill) => {
              const active = statusFilter === pill.id;
              return (
                <button
                  key={pill.id}
                  onClick={() => setStatusFilter(pill.id)}
                  className={`rounded border px-3 py-1.5 font-mono text-xs transition-all ${
                    active
                      ? "border-[#D4AF37]/50 bg-[#D4AF37]/15 text-[#E5C76B]"
                      : "border-white/10 bg-[#09090B]/70 text-zinc-400 hover:text-zinc-100"
                  }`}
                >
                  {pill.label} ({counts[pill.id]})
                </button>
              );
            })}
          </div>

          <div className="flex w-full items-center gap-2 sm:w-auto">
            <div className="relative flex-1 sm:w-72">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-zinc-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search Run ID, Vendor, Invoice #, PO #..."
                className="w-full rounded border border-white/15 bg-[#09090B]/90 py-2 pl-9 pr-3 text-xs text-zinc-100 placeholder:text-zinc-500 focus:border-[#D4AF37] focus:outline-none"
              />
            </div>
            <button
              type="button"
              onClick={handleExportCsv}
              disabled={filteredRuns.length === 0}
              className="btn-obsidian flex shrink-0 items-center gap-1.5 rounded px-3 py-2 text-xs disabled:opacity-40"
            >
              <Download className="h-3.5 w-3.5 text-[#D4AF37]" />
              Export CSV
            </button>
          </div>
        </div>

        {/* Run Ledger Table */}
        <div className="overflow-x-auto rounded border border-white/10">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#09090B] font-mono text-[10px] uppercase tracking-wider text-zinc-400">
              <tr>
                <th className="px-3 py-2.5">Run ID</th>
                <th className="px-3 py-2.5">Vendor</th>
                <th className="px-3 py-2.5">Invoice #</th>
                <th className="px-3 py-2.5">PO #</th>
                <th
                  className="cursor-pointer px-3 py-2.5 text-right hover:text-[#E5C76B]"
                  onClick={() => toggleSort("total_amount")}
                >
                  <span className="inline-flex items-center gap-1">
                    Amount <ArrowUpDown className="h-3 w-3" />
                  </span>
                </th>
                <th
                  className="cursor-pointer px-3 py-2.5 text-right hover:text-[#E5C76B]"
                  onClick={() => toggleSort("variance_pct")}
                >
                  <span className="inline-flex items-center gap-1">
                    Variance <ArrowUpDown className="h-3 w-3" />
                  </span>
                </th>
                <th className="px-3 py-2.5">Decision Status</th>
                <th
                  className="cursor-pointer px-3 py-2.5 text-right hover:text-[#E5C76B]"
                  onClick={() => toggleSort("processing_time_ms")}
                >
                  <span className="inline-flex items-center gap-1">
                    Latency <ArrowUpDown className="h-3 w-3" />
                  </span>
                </th>
                <th className="px-3 py-2.5 text-right">Inspect</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {filteredRuns.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-10 text-center text-zinc-400">
                    No invoice runs match your filter. Execute scenarios from the Live Run Workspace to populate the ledger.
                  </td>
                </tr>
              ) : (
                filteredRuns.map((r) => (
                  <tr
                    key={r.id}
                    onClick={() => setDrawerRun(r)}
                    className="cursor-pointer transition-colors hover:bg-[#D4AF37]/[0.06]"
                  >
                    <td className="px-3 py-2.5 font-mono text-[11px] text-[#E5C76B]">{r.id}</td>
                    <td className="px-3 py-2.5 font-medium text-zinc-100">
                      {r.matched_vendor_name || r.vendor_name_extracted || "Unknown"}
                    </td>
                    <td className="px-3 py-2.5 font-mono text-zinc-300">
                      {r.invoice_number || "MISSING"}
                    </td>
                    <td className="px-3 py-2.5 font-mono text-zinc-300">
                      {r.matched_po_number ||
                        (r.suggested_po_number ? `Suggested: ${r.suggested_po_number}` : r.po_number_extracted || "MISSING")}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono tabular-nums font-semibold text-zinc-100">
                      {formatCurrency(r.total_amount)}
                    </td>
                    <td
                      className={`px-3 py-2.5 text-right font-mono tabular-nums ${
                        Math.abs(r.variance_pct || 0) > 2
                          ? "text-rose-400"
                          : r.variance_pct !== 0
                          ? "text-[#E5C76B]"
                          : "text-emerald-400"
                      }`}
                    >
                      {formatPct(r.variance_pct, true)}
                    </td>
                    <td className="px-3 py-2.5">
                      <StatusBadge status={r.status} label={r.decision_badge} />
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono tabular-nums text-zinc-400">
                      {r.processing_time_ms} ms
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          setDrawerRun(r);
                        }}
                        className="btn-obsidian inline-flex items-center gap-1 rounded px-2.5 py-1 text-[11px]"
                      >
                        <Eye className="h-3 w-3 text-[#D4AF37]" />
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Full Drill-Down Modal / Drawer */}
      {drawerRun && (
        <div className="fixed inset-0 z-50 overflow-y-auto bg-black/85 p-4 backdrop-blur-sm">
          <div className="mx-auto max-w-[1440px] rounded-lg border border-[#D4AF37]/40 bg-[#09090B] p-5 shadow-2xl">
            <div className="mb-4 flex items-center justify-between border-b border-white/10 pb-3">
              <div>
                <h3 className="font-display text-base font-bold text-zinc-100">
                  Run Drill-Down Inspector · <span className="font-mono text-[#E5C76B]">{drawerRun.id}</span>
                </h3>
                <p className="text-xs text-zinc-400">
                  Full PDF artifact, automated control checklist, and HITL disposition controls
                </p>
              </div>
              <button
                onClick={() => setDrawerRun(null)}
                className="btn-obsidian flex items-center gap-1 rounded px-3 py-1.5 text-xs"
              >
                <X className="h-4 w-4" />
                Close Inspector
              </button>
            </div>
            <DecisionInspector
              run={drawerRun}
              onRunUpdated={(updated) => {
                setDrawerRun(updated);
                if (onRunUpdated) onRunUpdated(updated);
              }}
              onJumpToRun={(targetId) => {
                const target = runs.find((x) => x.id === targetId);
                if (target) setDrawerRun(target);
                else if (onJumpToRun) {
                  setDrawerRun(null);
                  onJumpToRun(targetId);
                }
              }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
