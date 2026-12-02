import React, { useState } from "react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Award,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Gauge,
  Info,
  ShieldCheck,
  Timer,
} from "lucide-react";
import { formatCurrency } from "../api";

const DMAIC_STEPS = [
  {
    key: "D",
    phase: "Define",
    title: "Eliminate Manual AP Leakage & Cycle Delay",
    ctq: "CTQs: Extraction Accuracy, First-Pass Yield (FPY), Cycle Time < 10s, Zero Duplicate/Unapproved Leakage",
    body: "Manual AP averages 12 minutes (720s) per invoice and suffers from duplicate payouts, split-PO overbilling, and unapproved vendor fraud. ClearMatch AP establishes deterministic control gates protecting every disbursement.",
  },
  {
    key: "M",
    phase: "Measure",
    title: "Real-Time Telemetry Across 6 CTQ Checkpoints",
    ctq: "Live SQLite capture of latency (ms), per-field confidence, dollar variance %, and CTQ defects",
    body: "Every PDF run records exact Decimal variance against authorized PO balances, PDF path classification (Digital vs. Scanned Vision OCR), and pass/fail status across all 6 automated control checkpoints.",
  },
  {
    key: "A",
    phase: "Analyze",
    title: "Pareto 80/20 Root-Cause Defect Isolation",
    ctq: "Identifies the 'vital few' defect categories driving AP exceptions & COPQ",
    body: "Non-approved invoices are categorized into root-cause defect codes (Tolerance Breach, Split-PO Overcap, Missing PO/Fields, Duplicate Invoice, Unapproved Vendor, Math Error) and plotted with a cumulative Pareto curve.",
  },
  {
    key: "I",
    phase: "Improve",
    title: "Hybrid Multimodal AI + Deterministic Controls",
    ctq: ">95% cycle-time reduction with automated HITL vendor clarification drafting",
    body: "Multimodal Gemini extraction handles unstructured digital and scanned PDFs natively while Python Decimal rules enforce policy without LLM math drift—auto-approving clean invoices and drafting ready-to-send emails for exceptions.",
  },
  {
    key: "C",
    phase: "Control",
    title: "Statistical Process Control (SPC) & Mistake-Proofing",
    ctq: "±UCL/LCL Variance Control Chart + Immutable Audit Trail + Policy Guardrails",
    body: "Continuous SPC monitoring plots every PO-matched invoice's % price variance against +UCL and -LCL control limits, immediately exposing out-of-control vendor billing before cash leaves the bank.",
  },
];

const SIPOC_COLUMNS = [
  {
    title: "Suppliers",
    items: [
      "Cloud & SaaS Vendors",
      "Freight & Logistics Carriers",
      "Hardware & OEM Distributors",
      "Enterprise Advisory Firms",
      "ERP Procurement Masters",
    ],
  },
  {
    title: "Inputs",
    items: [
      "Digital Vendor PDF Invoices",
      "Scanned / Skewed Raster PDFs",
      "Approved Vendor Registry",
      "Open & Split PO Ledger",
      "Policy Tolerance Guardrails",
    ],
  },
  {
    title: "Process",
    items: [
      "1. SHA-256 & PDF Triage",
      "2. Gemini Multimodal Extract",
      "3. Vendor Registry Gate",
      "4. Hash + Fuzzy Duplicate Lock",
      "5. Split-PO & Tolerance Check",
      "6. Telemetry & Audit Commit",
    ],
  },
  {
    title: "Outputs",
    items: [
      "Auto-Approved Voucher",
      "HITL Exception Queue Item",
      "Rejected Fraud/Dup Block",
      "Updated PO Balance State",
      "Drafted Vendor Email",
    ],
  },
  {
    title: "Customers",
    items: [
      "Finance Director / CFO",
      "Accounts Payable Controllers",
      "Internal & External Auditors",
      "Procurement Category Leads",
      "Approved Vendor Partners",
    ],
  },
];

function CustomChartTooltip({ active, payload, label }) {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="rounded border border-[#D4AF37]/40 bg-[#09090B]/95 px-3 py-2 text-xs shadow-xl">
      <div className="font-mono font-semibold text-[#E5C76B]">{label}</div>
      {payload.map((entry, idx) => (
        <div key={idx} className="mt-1 flex items-center justify-between gap-4 font-mono text-[11px] text-zinc-200">
          <span>{entry.name}:</span>
          <span className="font-semibold">{entry.value}</span>
        </div>
      ))}
    </div>
  );
}

export function SixSigmaView({ metrics }) {
  const [activeDmaic, setActiveDmaic] = useState("D");
  const [showMethodology, setShowMethodology] = useState(false);
  const currentDmaic = DMAIC_STEPS.find((s) => s.key === activeDmaic) || DMAIC_STEPS[0];

  const paretoData = metrics?.pareto || [];
  const spcData = metrics?.spc_series || [];
  const ucl = metrics?.tolerance_pct ?? 2.0;

  return (
    <div className="space-y-6">
      {/* 5 Live CTQ & Capability KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="glass-card rounded-lg p-4">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[10px] uppercase tracking-wider text-zinc-400">
              First-Pass Yield (FPY)
            </span>
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 font-mono text-2xl font-bold tabular-nums text-emerald-400">
            {(metrics?.fpy_pct ?? 0).toFixed(1)}%
          </div>
          <div className="mt-1 text-[11px] text-zinc-400">
            {metrics?.clean_first_pass_count ?? 0} of {metrics?.total_runs ?? 0} clean first-pass
          </div>
        </div>

        <div className="glass-card rounded-lg p-4">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[10px] uppercase tracking-wider text-zinc-400">
              Exception Rate
            </span>
            <Gauge className="h-4 w-4 text-[#D4AF37]" />
          </div>
          <div className="mt-2 font-mono text-2xl font-bold tabular-nums text-[#E5C76B]">
            {(metrics?.defect_rate_pct ?? 0).toFixed(1)}%
          </div>
          <div className="mt-1 text-[11px] text-zinc-400">
            {(metrics?.needs_review_count ?? 0) + (metrics?.rejected_count ?? 0)} exceptions caught
          </div>
        </div>

        <div className="glass-card rounded-lg p-4">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[10px] uppercase tracking-wider text-zinc-400">
              Cycle Time Reduction
            </span>
            <Timer className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 font-mono text-2xl font-bold tabular-nums text-zinc-100">
            {(metrics?.cycle_time_reduction_pct ?? 0).toFixed(1)}%
          </div>
          <div className="mt-1 text-[11px] text-zinc-400">
            {(metrics?.avg_processing_sec ?? 0).toFixed(2)}s vs {metrics?.manual_baseline_sec ?? 720}s ·{" "}
            {metrics?.hours_saved_per_1000 ?? 0} hrs / 1k inv
          </div>
        </div>

        <div className="glass-card rounded-lg p-4">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[10px] uppercase tracking-wider text-zinc-400">
              DPMO &amp; Sigma Level
            </span>
            <Award className="h-4 w-4 text-[#D4AF37]" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="font-mono text-2xl font-bold tabular-nums text-[#E5C76B]">
              {(metrics?.sigma_level ?? 0).toFixed(2)}σ
            </span>
            <span className="font-mono text-xs tabular-nums text-zinc-400">
              ({Math.round(metrics?.dpmo ?? 0).toLocaleString()} DPMO)
            </span>
          </div>
          <div className="mt-1 flex items-center gap-1 text-[11px] text-zinc-400">
            {metrics?.low_sample_size && (
              <span className="inline-flex items-center gap-1 rounded border border-[#D4AF37]/30 bg-[#D4AF37]/10 px-1.5 py-0.5 font-mono text-[9px] text-[#E5C76B]">
                <Info className="h-2.5 w-2.5" /> n &lt; 30 advisory
              </span>
            )}
            <span>6 control gates/inv</span>
          </div>
        </div>

        <div className="glass-card-gold rounded-lg p-4">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[10px] uppercase tracking-wider text-[#E5C76B]">
              Leakage Prevented (COPQ)
            </span>
            <ShieldCheck className="h-4 w-4 text-[#D4AF37]" />
          </div>
          <div className="mt-2 font-mono text-2xl font-bold tabular-nums text-[#E5C76B]">
            {formatCurrency(metrics?.copq_prevented ?? 0)}
          </div>
          <div className="mt-1 text-[11px] text-zinc-300">
            Blocked pre-payout exposure
          </div>
        </div>
      </div>

      {/* Above-the-Fold Live Pareto & SPC Charts */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Pareto 80/20 Defect Chart */}
        <div className="glass-card rounded-lg p-5">
          <div className="mb-3">
            <h3 className="font-display text-xs font-bold uppercase tracking-wider text-[#E5C76B]">
              Pareto Defect Analysis (80/20 Root Causes)
            </h3>
            <p className="text-[11px] text-zinc-400">
              Frequency by exception category (bars) &amp; cumulative % curve (white line)
            </p>
          </div>

          <div className="h-80 w-full">
            {paretoData.length === 0 ? (
              <div className="flex h-full items-center justify-center rounded border border-white/10 bg-[#09090B]/60 text-xs text-zinc-400">
                No defect runs recorded yet. Process sample exception invoices to populate live Pareto analysis.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={paretoData} margin={{ top: 10, right: 16, left: 0, bottom: 15 }}>
                  <CartesianGrid stroke="rgba(255,255,255,0.07)" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="label"
                    tick={{ fill: "#A1A1AA", fontSize: 10 }}
                    interval={0}
                    angle={-12}
                    textAnchor="end"
                    height={50}
                  />
                  <YAxis yAxisId="left" allowDecimals={false} tick={{ fill: "#A1A1AA", fontSize: 11 }} />
                  <YAxis
                    yAxisId="right"
                    orientation="right"
                    domain={[0, 100]}
                    unit="%"
                    tick={{ fill: "#E5C76B", fontSize: 11 }}
                  />
                  <Tooltip content={<CustomChartTooltip />} />
                  <Bar
                    yAxisId="left"
                    dataKey="count"
                    name="Defect Count"
                    fill="#D4AF37"
                    radius={[4, 4, 0, 0]}
                    barSize={36}
                  />
                  <Line
                    yAxisId="right"
                    type="monotone"
                    dataKey="cumulative_pct"
                    name="Cumulative %"
                    stroke="#FAFAFA"
                    strokeWidth={2}
                    dot={{ r: 4, fill: "#FAFAFA", stroke: "#09090B", strokeWidth: 1.5 }}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        {/* SPC Variance Control Chart */}
        <div className="glass-card rounded-lg p-5">
          <div className="mb-3">
            <h3 className="font-display text-xs font-bold uppercase tracking-wider text-[#E5C76B]">
              Statistical Process Control (SPC) Variance Chart
            </h3>
            <p className="text-[11px] text-zinc-400">
              % Variance vs. PO plotted against +UCL (+{ucl}%) and -LCL (-{ucl}%)
            </p>
          </div>

          <div className="h-80 w-full">
            {spcData.length === 0 ? (
              <div className="flex h-full items-center justify-center rounded border border-white/10 bg-[#09090B]/60 text-xs text-zinc-400">
                Process PO-matched invoices to populate the SPC Control Chart.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={spcData} margin={{ top: 18, right: 24, left: 4, bottom: 20 }}>
                  <CartesianGrid stroke="rgba(255,255,255,0.07)" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="invoice_number"
                    tick={{ fill: "#A1A1AA", fontSize: 10 }}
                    height={36}
                    tickMargin={8}
                  />
                  <YAxis
                    unit="%"
                    tick={{ fill: "#A1A1AA", fontSize: 11 }}
                    domain={[
                      (dataMin) => Math.min(-ucl - 2, Math.floor(dataMin) - 1),
                      (dataMax) => Math.max(ucl + 2, Math.ceil(dataMax) + 2),
                    ]}
                  />
                  <Tooltip content={<CustomChartTooltip />} />
                  <ReferenceLine
                    y={ucl}
                    stroke="#E11D48"
                    strokeDasharray="5 5"
                    label={{ value: `+UCL (+${ucl}%)`, fill: "#E11D48", fontSize: 10, position: "insideTopRight" }}
                  />
                  <ReferenceLine
                    y={0}
                    stroke="#10B981"
                    strokeDasharray="2 2"
                    label={{ value: "Target 0%", fill: "#10B981", fontSize: 10, position: "insideTopLeft" }}
                  />
                  <ReferenceLine
                    y={-ucl}
                    stroke="#E11D48"
                    strokeDasharray="5 5"
                    label={{ value: `-LCL (-${ucl}%)`, fill: "#E11D48", fontSize: 10, position: "insideBottomRight" }}
                  />
                  <Line
                    type="monotone"
                    dataKey="variance_pct"
                    name="Variance %"
                    stroke="#E5C76B"
                    strokeWidth={2}
                    dot={(props) => {
                      const { cx, cy, payload } = props;
                      if (cx == null || cy == null) return null;
                      const ooc = payload?.out_of_control;
                      return (
                        <circle
                          key={`dot-${payload.run_id}`}
                          cx={cx}
                          cy={cy}
                          r={5}
                          fill={ooc ? "#E11D48" : "#10B981"}
                          stroke="#09090B"
                          strokeWidth={1.5}
                        />
                      );
                    }}
                  />
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      {/* Collapsible Lean Six Sigma Methodology Drawer (DMAIC & SIPOC) */}
      <div className="glass-card rounded-lg">
        <button
          type="button"
          onClick={() => setShowMethodology((v) => !v)}
          className="flex w-full items-center justify-between px-5 py-3.5 text-left transition-colors hover:bg-white/[0.02]"
        >
          <div>
            <h2 className="font-display text-xs font-bold uppercase tracking-wider text-[#E5C76B]">
              Lean Six Sigma Methodology
            </h2>
            <p className="mt-0.5 text-[11px] text-zinc-400">
              DMAIC operational framework &amp; SIPOC value-stream boundary map
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded border border-white/10 bg-[#09090B]/70 px-3 py-1.5 text-xs text-zinc-300">
            {showMethodology ? "Collapse" : "Expand Framework"}
            {showMethodology ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </span>
        </button>

        {showMethodology && (
          <div className="space-y-5 border-t border-white/10 p-5">
            {/* DMAIC Executive Strip */}
            <div className="space-y-3">
              <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
                DMAIC Operational Transformation
              </div>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
                {DMAIC_STEPS.map((s) => {
                  const active = activeDmaic === s.key;
                  return (
                    <button
                      key={s.key}
                      type="button"
                      onClick={() => setActiveDmaic(s.key)}
                      className={`rounded border px-3 py-2.5 text-left transition-all ${
                        active
                          ? "border-[#D4AF37] bg-[#D4AF37]/15 shadow-[0_0_16px_rgba(212,175,55,0.16)]"
                          : "border-white/10 bg-[#09090B]/70 hover:border-[#D4AF37]/40"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-xs font-bold text-[#D4AF37]">{s.key}</span>
                        <span className="font-mono text-[10px] uppercase text-zinc-400">{s.phase}</span>
                      </div>
                      <div className="mt-1 truncate text-xs font-semibold text-zinc-100">{s.phase}</div>
                    </button>
                  );
                })}
              </div>

              <div className="rounded border border-[#D4AF37]/30 bg-[#09090B]/80 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-display text-sm font-bold text-[#FAFAFA]">
                    {currentDmaic.phase}: {currentDmaic.title}
                  </h3>
                  <span className="rounded border border-[#D4AF37]/30 bg-[#D4AF37]/10 px-2.5 py-0.5 font-mono text-[10px] text-[#E5C76B]">
                    {currentDmaic.ctq}
                  </span>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-zinc-300">{currentDmaic.body}</p>
              </div>
            </div>

            {/* SIPOC Visual Diagram */}
            <div className="space-y-3">
              <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
                SIPOC Operational Boundary Map
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
                {SIPOC_COLUMNS.map((col, idx) => (
                  <div key={col.title} className="relative rounded border border-white/10 bg-[#09090B]/75 p-3">
                    <div className="mb-2 flex items-center justify-between border-b border-white/10 pb-1.5">
                      <span className="font-mono text-xs font-bold uppercase tracking-wider text-[#E5C76B]">
                        {col.title}
                      </span>
                      {idx < 4 && <ArrowRight className="hidden h-3.5 w-3.5 text-[#D4AF37]/60 md:block" />}
                    </div>
                    <ul className="space-y-1.5 text-xs text-zinc-300">
                      {col.items.map((item) => (
                        <li key={item} className="flex items-start gap-1.5">
                          <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[#D4AF37]" />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
