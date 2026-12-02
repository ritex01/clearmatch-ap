# ClearMatch AP
### Lean Six Sigma–Driven Autonomous Accounts Payable (AP) Invoice Processing System

ClearMatch AP is a full-stack, live-executable Accounts Payable automation platform that combines **multimodal Gemini AI document extraction** (`google-genai` SDK) with a **deterministic Python `Decimal` Poka-Yoke policy engine**, **real-time SSE pipeline streaming**, **SQLite ledger persistence**, and **live Lean Six Sigma telemetry** (DMAIC, SIPOC, FPY, DPMO, Sigma Level, Pareto 80/20, and SPC Variance Control Charts).

---

## Architecture

- **Backend (`backend/`):**
  - `main.py` — FastAPI REST & SSE (`text/event-stream`) server
  - `extractor.py` — Official `google-genai` multimodal PDF extraction (`gemini-2.5-flash` primary, `gemini-2.0-flash` fallback) + Executive Decision Summary & Vendor Clarification Email drafting
  - `engine.py` — Deterministic Python `Decimal` Poka-Yoke gates (Approved Vendor, Duplicate SHA-256/Invoice/#/`±3d` Fuzzy Lock, Internal Math, Explicit PO & Suggested Fallback PO, Split-PO Cumulative Cap, Tolerance & Value Cap) + Six Sigma analytics
  - `database.py` — SQLite WAL persistence (`backend/ap_system.db`) with pre-seeded Vendors, POs, and Policy Guardrails
  - `generate_samples.py` — Generates 8 realistic digital and rasterized-scanned PDF invoices in `sample_invoices/`
- **Frontend (`frontend/`):**
  - React 18 (Vite) + Tailwind CSS + Lucide React + Recharts
  - Luxury Monochrome Obsidian + Champagne Gold Glassmorphism (`#09090B` / `#111113` / `#FAFAFA` / `#D4AF37`)
  - 4 views: **Live Run Workspace**, **Operations Dashboard**, **Six Sigma Hub**, **Procurement & Policy**

---

## Quick Start (Windows)

1. **Backend setup:**
   ```powershell
   python -m venv backend\venv
   backend\venv\Scripts\pip.exe install -r backend\requirements.txt
   copy backend\.env.example backend\.env
   # Set GEMINI_API_KEY in backend\.env
   backend\venv\Scripts\python.exe backend\generate_samples.py
   ```
2. **Frontend setup:**
   ```powershell
   cd frontend
   npm install
   cd ..
   ```
3. **Run both services:**
   Double-click `start.bat` or run:
   ```powershell
   start.bat
   ```
   - Frontend: `http://127.0.0.1:5173`
   - Backend API: `http://127.0.0.1:8000/docs`

---

## 8-Scenario Demo Suite (`sample_invoices/`)

1. `01_happy_path_apex_cloud.pdf` — Exact PO match (`$4,800.00`) → **APPROVED**
2. `02_tolerance_pass_freight.pdf` — `+1.4%` freight surcharge within `±2.0%` → **APPROVED (Within Tolerance)**
3. `03_overcharge_variance_breach.pdf` — Bundled lines + separated tax, `+12.5%` breach → **NEEDS_REVIEW**
4. `04_split_po_milestone1.pdf` — Partial Milestone 1 (`$6,000` of `$10,000`) → **APPROVED (Partial PO)**
5. `05_split_po_milestone2_overcap.pdf` — Cumulative `$11,200 > $10,000` on `PO-2026-104` → **NEEDS_REVIEW**
6. `06_duplicate_apex_cloud.pdf` — Alternate PDF layout (diff SHA-256), same vendor + Inv # as Run 01 → **REJECTED (Duplicate)**
7. `07_scanned_messy_missing_po.pdf` — Genuine skewed grayscale scan (0 text chars), missing PO & Date → **NEEDS_REVIEW (Suggested PO)**
8. `08_unapproved_vendor_fraud.pdf` — Unregistered vendor `Phantom Logistics LLC` → **REJECTED**
