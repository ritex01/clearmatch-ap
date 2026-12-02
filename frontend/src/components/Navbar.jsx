import React from "react";
import {
  Activity,
  Award,
  Layers,
  Play,
  RotateCcw,
  ShieldCheck,
} from "lucide-react";

const TABS = [
  { id: "live", label: "Live Run Workspace", icon: Play },
  { id: "dashboard", label: "Operations Dashboard", icon: Layers },
  { id: "six-sigma", label: "Process Quality", icon: Award },
  { id: "policy", label: "Procurement & Policy", icon: ShieldCheck },
];

export function Navbar({ activeTab, setActiveTab, health, onResetDemo, resetting }) {
  const isHealthy = health?.status === "ok" && health?.api_key_configured;

  return (
    <header className="sticky top-0 z-40 border-b border-white/10 bg-[#09090B]/90 backdrop-blur-xl">
      <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-4 px-5 py-3">
        {/* Brand */}
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded border border-[#D4AF37]/50 bg-[#18181B] shadow-[0_0_16px_rgba(212,175,55,0.18)]">
            <span className="font-display text-sm font-bold tracking-tight text-[#E5C76B]">CM</span>
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-display text-base font-bold tracking-tight text-[#FAFAFA]">
                ClearMatch <span className="text-[#D4AF37]">AP</span>
              </span>
            </div>
            <p className="text-[11px] text-zinc-400">
              Autonomous Accounts Payable Engine
            </p>
          </div>
        </div>

        {/* Navigation Tabs */}
        <nav className="flex flex-wrap items-center gap-1 rounded-md border border-white/10 bg-[#111113]/80 p-1">
          {TABS.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-2 rounded px-3 py-1.5 text-xs font-medium transition-all ${
                  active
                    ? "border border-[#D4AF37]/45 bg-[#D4AF37]/15 text-[#E5C76B] shadow-[0_0_14px_rgba(212,175,55,0.16)]"
                    : "border border-transparent text-zinc-400 hover:bg-white/5 hover:text-zinc-100"
                }`}
              >
                <Icon className={`h-3.5 w-3.5 ${active ? "text-[#D4AF37]" : "text-zinc-500"}`} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </nav>

        {/* System Health & Demo Reset */}
        <div className="flex items-center gap-2.5">
          <div
            className="flex items-center gap-2 rounded border border-white/10 bg-[#111113]/90 px-3 py-1.5"
            title={health ? `Model: ${health.primary_model} · Key: ${health.masked_key || "None"}` : "Checking backend..."}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                isHealthy ? "bg-emerald-400 shadow-[0_0_8px_#10B981]" : "bg-rose-500"
              }`}
            />
            <Activity className="h-3.5 w-3.5 text-zinc-400" />
            <span className="font-mono text-[11px] text-zinc-200">
              {isHealthy ? `${health.primary_model}` : "Offline"}
            </span>
          </div>

          <button
            onClick={onResetDemo}
            disabled={resetting}
            className="btn-obsidian flex items-center gap-1.5 rounded px-2.5 py-1.5 text-xs font-medium"
            title="Reset runs & PO balances back to clean pre-demo state"
          >
            <RotateCcw className={`h-3.5 w-3.5 ${resetting ? "animate-spin" : ""}`} />
            <span className="hidden sm:inline">{resetting ? "Resetting..." : "Reset Demo"}</span>
          </button>
        </div>
      </div>
    </header>
  );
}
