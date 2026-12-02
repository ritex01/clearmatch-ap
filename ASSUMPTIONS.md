# ClearMatch AP — Engineering & Product Assumptions

1. **API Key & Gemini SDK:**
   - Uses Google's `google-genai` Python SDK (`from google import genai`).
   - During live verification against the provided API key (2026-12-02), `gemini-2.5-flash` and `gemini-2.0-flash` returned `404 NOT_FOUND` (retired for new users), while `gemini-3.5-flash-lite` achieved ~1.8s structured PDF extraction latency. Therefore, `GEMINI_PRIMARY_MODEL` defaults to `gemini-3.5-flash-lite` with automatic fallback to `gemini-3.6-flash` / `gemini-3.8-flash` / `gemini-3.5-flash`. Both models are configurable in `backend/.env`.
   - Accepts Google `AQ.` format API keys without `AIza` prefix restrictions.
   - If the configured API key fails or hits quota during a live run, a deterministic error state or key-update prompt is surfaced cleanly via Settings (`Test API Connection & Update Key`). No fabricated AI outputs are ever produced.

2. **Database & Persistence:**
   - SQLite (`backend/ap_system.db`) is used for zero-dependency single-node persistence with WAL mode enabled for concurrent SSE streaming + read queries.
   - Pre-seeded with realistic Approved Vendors, Purchase Orders (`PO-2026-101` through `PO-2026-105`), and default Poka-Yoke Policy Guardrails.
   - Fresh installs start with 0 invoice runs in the ledger so live demos can execute the 8 scenarios cleanly from scratch (plus a "Reset Demo State" / "Run All 8 Scenarios" convenience control if desired, while keeping individual real runs front-and-center).

3. **Lean Six Sigma Calculations:**
   - **Manual AP Baseline:** 720 seconds (12 minutes) per invoice, used for cycle time reduction and hours saved per 1,000 invoices.
   - **CTQ Opportunities per Invoice:** 6 Poka-Yoke checkpoints per run (1. Approved Vendor, 2. Duplicate Guard, 3. Internal Math Accuracy, 4. Explicit PO & Required Fields, 5. Split-PO Cumulative Cap, 6. Price/Policy Tolerance & Value Cap).
   - **DPMO & Sigma Level:** `DPMO = (Total Failed CTQ Checkpoints / (Total Runs * 6)) * 1,000,000`. Converted to Process Sigma Level (`Z + 1.5` shift standard Six Sigma table/inverse normal approximation), explicitly displaying a "Low Sample Size (n < 30)" advisory badge when total runs are below 30 for statistical rigor.
   - **COPQ Prevented ($):** Sum of `total_amount` on `REJECTED` invoices (duplicates, unapproved vendors) plus excess overbilled dollar variance (`invoice_total - po_cap_or_expected`) on `NEEDS_REVIEW` tolerance/split-PO breaches.
   - **SPC Control Chart:** Plots each matched invoice's `% Variance vs. PO` against Upper Control Limit (`+UCL`, policy tolerance e.g. `+2.0%`) and Lower Control Limit (`-LCL`, `-2.0%`).

4. **Deterministic Financial Math & Poka-Yoke Gates:**
   - All monetary calculations use Python `decimal.Decimal` rounded to 2 decimal places (`ROUND_HALF_UP`).
   - Internal math tolerance is `$0.02` to allow standard penny rounding across line items.
   - Fuzzy duplicate detection checks same vendor (normalized), exact same `total_amount`, and `invoice_date` within `±3 days` (configurable).
   - Split-PO cumulative check sums all previously `APPROVED` (including HITL-approved) runs against that `po_number` plus the current invoice against `po_total * (1 + tolerance_pct / 100)`.

5. **UI & Design System:**
   - Strictly Monochrome Obsidian (`#09090B`, `#111113`, `#18181B`) + Crisp Ivory/White (`#FAFAFA`, `#E4E4E7`) + Metallic Champagne Gold (`#D4AF37`, `#C5A059`, `#E5C76B`) Glassmorphism.
   - Zero purple, violet, indigo, blue, cyan, or teal hues anywhere in CSS, SVG, charts, or badges.
