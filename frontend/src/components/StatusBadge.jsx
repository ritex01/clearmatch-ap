import React from "react";
import { CheckCircle2, AlertTriangle, XCircle } from "lucide-react";

export function StatusBadge({ status, label, size = "sm" }) {
  const text = label || status;
  const pad = size === "lg" ? "px-3 py-1 text-xs" : "px-2 py-0.5 text-[10px]";

  if (status === "APPROVED" || status === "ACTIVE" || status === "PASS" || status === "FULLY_BILLED" || status === "DONE") {
    return (
      <span
        className={`inline-flex items-center gap-1.5 rounded border border-emerald-500/35 bg-emerald-500/10 font-mono font-semibold uppercase tracking-wider text-emerald-400 ${pad}`}
      >
        <CheckCircle2 className={size === "lg" ? "h-3.5 w-3.5" : "h-3 w-3"} />
        {text}
      </span>
    );
  }

  if (status === "NEEDS_REVIEW" || status === "PARTIALLY_BILLED" || status === "WARN" || status === "SUSPENDED" || status === "OPEN") {
    const isGold = status !== "SUSPENDED";
    return (
      <span
        className={`inline-flex items-center gap-1.5 rounded border font-mono font-semibold uppercase tracking-wider ${pad} ${
          isGold
            ? "border-[#D4AF37]/40 bg-[#D4AF37]/10 text-[#E5C76B]"
            : "border-amber-500/40 bg-amber-500/10 text-amber-400"
        }`}
      >
        <AlertTriangle className={size === "lg" ? "h-3.5 w-3.5" : "h-3 w-3"} />
        {text}
      </span>
    );
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded border border-rose-500/40 bg-rose-500/10 font-mono font-semibold uppercase tracking-wider text-rose-400 ${pad}`}
    >
      <XCircle className={size === "lg" ? "h-3.5 w-3.5" : "h-3 w-3"} />
      {text}
    </span>
  );
}
