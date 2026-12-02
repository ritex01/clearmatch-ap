const API_BASE = "";

async function requestJson(url, options = {}) {
  const res = await fetch(`${API_BASE}${url}`, options);
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      message = data.detail || data.message || message;
    } catch {
      const txt = await res.text();
      if (txt) message = txt;
    }
    throw new Error(message);
  }
  return res.json();
}

export const api = {
  getHealth: () => requestJson("/api/health"),
  getScenarios: () => requestJson("/api/scenarios"),
  getRuns: (status = "ALL", search = "") => {
    const params = new URLSearchParams();
    if (status && status !== "ALL") params.set("status", status);
    if (search) params.set("search", search);
    const qs = params.toString();
    return requestJson(`/api/runs${qs ? `?${qs}` : ""}`);
  },
  getRun: (runId) => requestJson(`/api/runs/${encodeURIComponent(runId)}`),
  getRunPdfUrl: (runId) => `/api/runs/${encodeURIComponent(runId)}/pdf`,
  submitHitl: (runId, payload) =>
    requestJson(`/api/runs/${encodeURIComponent(runId)}/hitl`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getSixSigmaMetrics: () => requestJson("/api/metrics/six-sigma"),
  getPurchaseOrders: () => requestJson("/api/purchase-orders"),
  createPurchaseOrder: (payload) =>
    requestJson("/api/purchase-orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getVendors: () => requestJson("/api/vendors"),
  createVendor: (payload) =>
    requestJson("/api/vendors", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateVendorStatus: (vendorId, status) =>
    requestJson(`/api/vendors/${encodeURIComponent(vendorId)}/status`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    }),
  getPolicy: () => requestJson("/api/policy"),
  updatePolicy: (payload) =>
    requestJson("/api/policy", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  testOrUpdateApiKey: (payload) =>
    requestJson("/api/settings/test-api-key", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  resetDemoState: () =>
    requestJson("/api/demo/reset", {
      method: "POST",
    }),
};

export async function consumePipelineSSE(url, fetchOptions, { onStage, onComplete, onError }) {
  const res = await fetch(url, fetchOptions);
  if (!res.ok) {
    let msg = `Stream request failed (${res.status})`;
    try {
      const j = await res.json();
      msg = j.detail || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() || "";

    for (const block of blocks) {
      const lines = block.split("\n");
      let eventType = "message";
      let dataStr = "";
      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataStr += line.slice(5).trim();
        }
      }
      if (!dataStr) continue;
      let parsed = {};
      try {
        parsed = JSON.parse(dataStr);
      } catch {
        continue;
      }
      if (eventType === "stage" && onStage) onStage(parsed);
      else if (eventType === "complete" && onComplete) onComplete(parsed);
      else if (eventType === "error" && onError) onError(parsed);
    }
  }
}

export function formatCurrency(val) {
  const num = Number(val || 0);
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(num);
}

export function formatPct(val, signed = false) {
  const num = Number(val || 0);
  const str = `${Math.abs(num).toFixed(2)}%`;
  if (!signed) return `${num.toFixed(1)}%`;
  if (num > 0) return `+${num.toFixed(2)}%`;
  if (num < 0) return `-${str}`;
  return "0.00%";
}
