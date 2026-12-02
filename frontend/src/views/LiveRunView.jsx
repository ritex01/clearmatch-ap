import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  FileUp,
  Loader2,
  Play,
  Sparkles,
  Upload,
  XCircle,
} from "lucide-react";
import { consumePipelineSSE } from "../api";
import { DecisionInspector } from "../components/DecisionInspector";
import { StatusBadge } from "../components/StatusBadge";

const DEFAULT_STAGES = [
  { stage: 1, short: "Document Upload", name: "Document Ingestion & Format Triage", status: "IDLE", latency_ms: 0, summary: "PDF text-layer inspection & file fingerprint", details: {} },
  { stage: 2, short: "AI Extraction", name: "Multimodal AI Field Extraction", status: "IDLE", latency_ms: 0, summary: "Gemini Multimodal structured extraction", details: {} },
  { stage: 3, short: "Vendor Check", name: "Approved Vendor Verification", status: "IDLE", latency_ms: 0, summary: "Approved Vendor Registry check", details: {} },
  { stage: 4, short: "Duplicate Check", name: "Duplicate Invoice Guard", status: "IDLE", latency_ms: 0, summary: "File, invoice # & date window check", details: {} },
  { stage: 5, short: "PO & Price Rules", name: "PO Match, Split-PO & Tolerance Rules", status: "IDLE", latency_ms: 0, summary: "Math, PO balance & price tolerance", details: {} },
  { stage: 6, short: "Final Decision", name: "Decision, Audit Trail & Telemetry", status: "IDLE", latency_ms: 0, summary: "Ledger commit & executive summary", details: {} },
];

const SCENARIO_SUBTITLES = {
  1: "PO-2026-101 · Exact $4,800.00 match",
  2: "PO-2026-102 · +1.4% freight within 2% limit",
  3: "PO-2026-103 · Billed $9,000 on $8,000 PO",
  4: "PO-2026-104 · Milestone 1 ($6,000 of $10,000)",
  5: "PO-2026-104 · Milestone 2 ($5,200 after #04 → exceeds $10k)",
  6: "Resubmitted invoice · Duplicate of Run 01",
  7: "Scanned image invoice · Missing PO number",
  8: "Unapproved vendor · $7,450.00 blocked",
};

export function LiveRunView({
  scenarios,
  runs = [],
  currentRun,
  setCurrentRun,
  onRunCompleted,
  onJumpToRun,
}) {
  const [stages, setStages] = useState(DEFAULT_STAGES);
  const [expandedStage, setExpandedStage] = useState(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [selectedScenarioId, setSelectedScenarioId] = useState(1);
  const [showAllSamples, setShowAllSamples] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const fileInputRef = useRef(null);

  useEffect(() => {
    if (scenarios.length && !scenarios.some((s) => s.id === selectedScenarioId)) {
      setSelectedScenarioId(scenarios[0].id);
    }
  }, [scenarios, selectedScenarioId]);

  const runStream = async (url, fetchOptions) => {
    setIsStreaming(true);
    setErrorMsg("");
    setExpandedStage(null);
    setStages(DEFAULT_STAGES.map((s) => ({ ...s, status: "PENDING", latency_ms: 0 })));

    try {
      await consumePipelineSSE(url, fetchOptions, {
        onStage: (stagePayload) => {
          setStages((prev) =>
            prev.map((s) => (s.stage === stagePayload.stage ? { ...s, ...stagePayload } : s))
          );
        },
        onComplete: (payload) => {
          if (payload?.run) {
            setCurrentRun(payload.run);
            if (onRunCompleted) onRunCompleted(payload.run);
          }
        },
        onError: (errPayload) => {
          setErrorMsg(errPayload?.message || "Pipeline execution error.");
        },
      });
    } catch (err) {
      setErrorMsg(err.message || "Failed to connect to live SSE pipeline.");
    } finally {
      setIsStreaming(false);
    }
  };

  const handleFileUpload = (file) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setErrorMsg("Only PDF files are supported by ClearMatch AP.");
      return;
    }
    const formData = new FormData();
    formData.append("file", file);
    runStream("/api/invoices/process-stream", {
      method: "POST",
      body: formData,
    });
  };

  const handleRunScenario = (scenarioId) => {
    if (isStreaming || !scenarioId) return;
    setSelectedScenarioId(scenarioId);
    runStream(`/api/scenarios/${scenarioId}/run-stream`, { method: "POST" });
  };

  const displayStages =
    isStreaming || stages.some((s) => s.status !== "IDLE")
      ? stages
      : currentRun?.stage_trace?.length === 6
      ? currentRun.stage_trace.map((st, idx) => ({
          ...DEFAULT_STAGES[idx],
          ...st,
        }))
      : DEFAULT_STAGES;

  const activeStep = displayStages.find((s) => s.status === "RUNNING");
  const selectedScenario = scenarios.find((s) => s.id === Number(selectedScenarioId));

  const getStageIcon = (status) => {
    if (status === "RUNNING") return <Loader2 className="h-3.5 w-3.5 animate-spin text-[#D4AF37]" />;
    if (status === "DONE") return <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />;
    if (status === "WARN") return <AlertTriangle className="h-3.5 w-3.5 text-[#E5C76B]" />;
    if (status === "FAIL") return <XCircle className="h-3.5 w-3.5 text-rose-400" />;
    return <Clock className="h-3.5 w-3.5 text-zinc-500" />;
  };

  return (
    <div className="space-y-6">
      {/* Generous Upload Dropzone + Compact Quick Test Invoices Selector */}
      <div className="space-y-3">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            const f = e.dataTransfer.files?.[0];
            if (f) handleFileUpload(f);
          }}
          onClick={() => !isStreaming && fileInputRef.current?.click()}
          className={`glass-card flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed px-6 py-10 text-center transition-all ${
            dragActive
              ? "border-[#D4AF37] bg-[#D4AF37]/10"
              : "border-white/15 hover:border-[#D4AF37]/50 hover:bg-white/[0.02]"
          } ${isStreaming ? "pointer-events-none opacity-65" : ""}`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleFileUpload(f);
              e.target.value = "";
            }}
          />
          <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full border border-[#D4AF37]/35 bg-[#D4AF37]/10">
            {isStreaming ? (
              <Loader2 className="h-5 w-5 animate-spin text-[#E5C76B]" />
            ) : (
              <FileUp className="h-5 w-5 text-[#E5C76B]" />
            )}
          </div>
          <h2 className="font-display text-base font-semibold text-zinc-100">
            {isStreaming ? "Processing Vendor Invoice..." : "Drop Vendor Invoice PDF or Click to Upload"}
          </h2>
          <p className="mt-1.5 max-w-lg text-xs text-zinc-400">
            Ingests digital and scanned PDFs, extracts structured line items, and validates vendor, duplicate, and PO tolerance controls in real time.
          </p>
          <button
            type="button"
            disabled={isStreaming}
            className="btn-gold mt-4 inline-flex items-center gap-2 rounded-md px-4 py-2 text-xs"
          >
            <Upload className="h-3.5 w-3.5" />
            Upload Invoice PDF
          </button>
        </div>

        {/* Compact 1-Row Quick Test Invoices Bar + Optional Expandable Drawer */}
        <div className="glass-card rounded-lg px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#D4AF37]" />
              <span className="font-display text-xs font-semibold uppercase tracking-wider text-[#E5C76B]">
                Sample Invoices
              </span>
              <span className="hidden text-xs text-zinc-500 sm:inline">
                Quick Test Invoices
              </span>
            </div>

            <div className="flex flex-1 flex-wrap items-center justify-end gap-2">
              <select
                aria-label="Quick Test Invoices"
                value={selectedScenarioId}
                disabled={isStreaming}
                onChange={(e) => setSelectedScenarioId(Number(e.target.value))}
                className="min-w-[260px] max-w-md flex-1 rounded border border-white/15 bg-[#09090B] px-3 py-1.5 text-xs text-zinc-100 focus:border-[#D4AF37] focus:outline-none"
              >
                {scenarios.map((s) => {
                  const count = runs.filter((r) => r.filename === s.filename).length;
                  const sub = SCENARIO_SUBTITLES[s.id] || s.subtitle;
                  return (
                    <option key={s.id} value={s.id}>
                      {s.title} — {sub} {count > 0 ? `(×${count})` : ""}
                    </option>
                  );
                })}
              </select>

              <button
                type="button"
                disabled={isStreaming || !selectedScenario?.available}
                onClick={() => handleRunScenario(selectedScenarioId)}
                className="btn-gold inline-flex items-center gap-1.5 rounded px-3.5 py-1.5 text-xs"
              >
                <Play className="h-3 w-3" />
                Run Sample
              </button>

              <button
                type="button"
                onClick={() => setShowAllSamples((v) => !v)}
                className="btn-obsidian inline-flex items-center gap-1 rounded px-2.5 py-1.5 text-xs"
              >
                {showAllSamples ? "Hide List" : "All 8 Samples"}
                {showAllSamples ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
              </button>
            </div>
          </div>

          {showAllSamples && (
            <div className="mt-3 grid grid-cols-1 gap-2 border-t border-white/10 pt-3 sm:grid-cols-2 lg:grid-cols-4">
              {scenarios.map((s) => {
                const count = runs.filter((r) => r.filename === s.filename).length;
                const sub = SCENARIO_SUBTITLES[s.id] || s.subtitle;
                return (
                  <button
                    key={s.id}
                    type="button"
                    disabled={isStreaming || !s.available}
                    onClick={() => handleRunScenario(s.id)}
                    className="flex flex-col justify-between rounded border border-white/10 bg-[#09090B]/70 p-2.5 text-left transition-all hover:border-[#D4AF37]/45 hover:bg-[#18181B] disabled:opacity-50"
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-mono text-[10px] font-semibold text-[#E5C76B]">
                        0{s.id} {count > 0 && <span className="text-zinc-400">· ×{count}</span>}
                      </span>
                      <StatusBadge status={s.expected} />
                    </div>
                    <div className="mt-1 text-xs font-medium text-zinc-100">
                      {s.title.replace(/^\d+\s*·\s*/, "")}
                    </div>
                    <div className="mt-0.5 truncate text-[11px] text-zinc-400">{sub}</div>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-950/30 px-4 py-3 text-xs text-rose-200">
          <strong>Pipeline Error:</strong> {errorMsg}
        </div>
      )}

      {/* Slim Horizontal 6-Step Progress Stepper Bar */}
      <div className="glass-card rounded-lg px-4 py-3">
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-display text-xs font-semibold uppercase tracking-wider text-[#E5C76B]">
              Execution Pipeline
            </span>
            <span className="text-[11px] text-zinc-400">
              {activeStep
                ? `Running Step ${activeStep.stage}: ${activeStep.summary}`
                : currentRun
                ? `Completed in ${currentRun.processing_time_ms} ms · Click any step to inspect telemetry`
                : "Click any step to inspect control logic"}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3 lg:grid-cols-6">
            {displayStages.map((st) => {
              const isExpanded = expandedStage === st.stage;
              const pillStyle =
                st.status === "RUNNING"
                  ? "border-[#D4AF37] bg-[#D4AF37]/15 text-[#FAFAFA]"
                  : st.status === "FAIL"
                  ? "border-rose-500/35 bg-rose-950/20 text-zinc-100"
                  : st.status === "WARN"
                  ? "border-[#D4AF37]/35 bg-[#D4AF37]/10 text-zinc-100"
                  : st.status === "DONE"
                  ? "border-emerald-500/30 bg-emerald-950/15 text-zinc-100"
                  : "border-white/10 bg-[#09090B]/60 text-zinc-300";

              return (
                <button
                  key={st.stage}
                  type="button"
                  onClick={() => setExpandedStage(isExpanded ? null : st.stage)}
                  className={`flex items-center justify-between gap-2 rounded border px-3 py-2 text-left transition-all hover:border-[#D4AF37]/45 ${pillStyle}`}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    {getStageIcon(st.status)}
                    <span className="truncate text-xs font-medium">
                      {st.stage}. {st.short || st.name}
                    </span>
                  </div>
                  <span className="shrink-0 font-mono text-[10px] tabular-nums text-zinc-400">
                    {st.latency_ms ? `${st.latency_ms}ms` : ""}
                  </span>
                </button>
              );
            })}
          </div>

          {(expandedStage || activeStep) && (
            <div className="rounded border border-white/10 bg-[#09090B]/85 px-3.5 py-2.5 text-xs">
              {(() => {
                const target =
                  displayStages.find((s) => s.stage === expandedStage) || activeStep;
                if (!target) return null;
                return (
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-mono text-[11px] font-semibold text-[#E5C76B]">
                          STEP 0{target.stage} · {target.name}
                        </span>
                        <p className="mt-0.5 text-xs text-zinc-300">{target.summary}</p>
                      </div>
                      {expandedStage && (
                        <button
                          type="button"
                          onClick={() => setExpandedStage(null)}
                          className="text-[11px] text-zinc-400 hover:text-zinc-100"
                        >
                          Collapse
                        </button>
                      )}
                    </div>
                    {expandedStage && target.details && Object.keys(target.details).length > 0 && (
                      <pre className="max-h-44 overflow-auto rounded border border-white/5 bg-black/50 p-2.5 font-mono text-[11px] text-zinc-300">
                        {JSON.stringify(target.details, null, 2)}
                      </pre>
                    )}
                  </div>
                );
              })()}
            </div>
          )}
        </div>
      </div>

      {/* Split-Screen Decision Inspector (shown only when a run is active) */}
      {currentRun && (
        <DecisionInspector
          run={currentRun}
          onRunUpdated={(updated) => {
            setCurrentRun(updated);
            if (onRunCompleted) onRunCompleted(updated);
          }}
          onJumpToRun={onJumpToRun}
        />
      )}
    </div>
  );
}
