import React, { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { Navbar } from "./components/Navbar";
import { LiveRunView } from "./views/LiveRunView";
import { DashboardView } from "./views/DashboardView";
import { SixSigmaView } from "./views/SixSigmaView";
import { ProcurementPolicyView } from "./views/ProcurementPolicyView";

export function App() {
  const [activeTab, setActiveTab] = useState("live");
  const [health, setHealth] = useState(null);
  const [scenarios, setScenarios] = useState([]);
  const [runs, setRuns] = useState([]);
  const [metrics, setMetrics] = useState(null);
  const [purchaseOrders, setPurchaseOrders] = useState([]);
  const [vendors, setVendors] = useState([]);
  const [policy, setPolicy] = useState(null);
  const [currentRun, setCurrentRun] = useState(null);
  const [resetting, setResetting] = useState(false);

  const refreshAll = useCallback(async () => {
    try {
      const [h, sc, r, m, pos, v, pol] = await Promise.all([
        api.getHealth(),
        api.getScenarios(),
        api.getRuns(),
        api.getSixSigmaMetrics(),
        api.getPurchaseOrders(),
        api.getVendors(),
        api.getPolicy(),
      ]);
      setHealth(h);
      setScenarios(sc);
      setRuns(r);
      setMetrics(m);
      setPurchaseOrders(pos);
      setVendors(v);
      setPolicy(pol);
      setCurrentRun((prev) => {
        if (!prev && r.length > 0) return r[0];
        if (prev) {
          const updated = r.find((x) => x.id === prev.id);
          return updated || prev;
        }
        return null;
      });
    } catch {
      setHealth({ status: "error", api_key_configured: false });
    }
  }, []);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  const handleResetDemo = async () => {
    setResetting(true);
    try {
      await api.resetDemoState();
      setCurrentRun(null);
      await refreshAll();
    } finally {
      setResetting(false);
    }
  };

  const handleJumpToRun = async (runId) => {
    try {
      const target = await api.getRun(runId);
      setCurrentRun(target);
      setActiveTab("live");
    } catch {
      // ignore
    }
  };

  return (
    <div className="obsidian-canvas min-h-screen text-[#FAFAFA]">
      <Navbar
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        health={health}
        onResetDemo={handleResetDemo}
        resetting={resetting}
      />

      <main className="mx-auto max-w-[1600px] px-5 py-5">
        {activeTab === "live" && (
          <LiveRunView
            scenarios={scenarios}
            runs={runs}
            currentRun={currentRun}
            setCurrentRun={setCurrentRun}
            onRunCompleted={refreshAll}
            onJumpToRun={handleJumpToRun}
          />
        )}
        {activeTab === "dashboard" && (
          <DashboardView
            runs={runs}
            metrics={metrics}
            onRunUpdated={refreshAll}
            onJumpToRun={handleJumpToRun}
          />
        )}
        {activeTab === "six-sigma" && <SixSigmaView metrics={metrics} />}
        {activeTab === "policy" && (
          <ProcurementPolicyView
            purchaseOrders={purchaseOrders}
            vendors={vendors}
            policy={policy}
            health={health}
            onDataChanged={refreshAll}
          />
        )}
      </main>
    </div>
  );
}

export default App;
