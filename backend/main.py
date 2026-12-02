import asyncio
import json
import os
import re
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from database import (
    init_db,
    normalize_name,
    parse_run_row,
    row_to_dict,
    seed_defaults,
    utc_now_iso,
)
from engine import (
    compute_six_sigma_metrics,
    d,
    d_float,
    evaluate_policy_and_poka_yoke,
    sync_po_ledger,
    triage_pdf,
)
from extractor import (
    extract_invoice_from_pdf,
    generate_executive_decision_narrative,
    get_api_key,
    get_models,
    mask_api_key,
    test_gemini_connection,
    update_env_api_key,
)
from models import (
    ApiKeyTestUpdateRequest,
    HITLActionRequest,
    PolicyUpdate,
    PurchaseOrderCreate,
    VendorCreate,
    VendorStatusUpdate,
)

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
UPLOADS_DIR = BASE_DIR / "uploads"
SAMPLE_INVOICES_DIR = ROOT_DIR / "sample_invoices"
FRONTEND_DIST_DIR = ROOT_DIR / "frontend" / "dist"
FRONTEND_ASSETS_DIR = FRONTEND_DIST_DIR / "assets"

UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE_INVOICES_DIR.mkdir(parents=True, exist_ok=True)


def ensure_sample_invoices() -> None:
    missing = any(not (SAMPLE_INVOICES_DIR / s["filename"]).exists() for s in SCENARIO_CATALOG)
    if missing:
        from generate_samples import main as generate_sample_pdfs

        generate_sample_pdfs()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    ensure_sample_invoices()
    yield


app = FastAPI(title="ClearMatch AP API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if FRONTEND_ASSETS_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_ASSETS_DIR)), name="frontend-assets")


def _sse_event(event_type: str, payload: Dict[str, Any]) -> str:
    return f"event: {event_type}\ndata: {json.dumps(payload)}\n\n"


SCENARIO_CATALOG = [
    {
        "id": 1,
        "filename": "01_happy_path_apex_cloud.pdf",
        "title": "01 · Happy Path Exact Match",
        "vendor": "Apex Cloud Services Inc.",
        "expected": "APPROVED",
        "subtitle": "PO-2026-101 · $4,800.00 exact match",
    },
    {
        "id": 2,
        "filename": "02_tolerance_pass_freight.pdf",
        "title": "02 · Freight Tolerance Pass",
        "vendor": "Meridian Freight & Logistics",
        "expected": "APPROVED",
        "subtitle": "PO-2026-102 · +1.4% within ±2.0%",
    },
    {
        "id": 3,
        "filename": "03_overcharge_variance_breach.pdf",
        "title": "03 · Overcharge +12.5% Breach",
        "vendor": "Vanguard Precision Hardware",
        "expected": "NEEDS_REVIEW",
        "subtitle": "PO-2026-103 · $9,000 vs $8,000 PO",
    },
    {
        "id": 4,
        "filename": "04_split_po_milestone1.pdf",
        "title": "04 · Split-PO Milestone #1",
        "vendor": "Stratos Enterprise Consulting",
        "expected": "APPROVED",
        "subtitle": "PO-2026-104 · $6,000 of $10,000",
    },
    {
        "id": 5,
        "filename": "05_split_po_milestone2_overcap.pdf",
        "title": "05 · Split-PO Milestone #2 Overcap",
        "vendor": "Stratos Enterprise Consulting",
        "expected": "NEEDS_REVIEW",
        "subtitle": "PO-2026-104 · Cumulative $11,200 > $10,000",
    },
    {
        "id": 6,
        "filename": "06_duplicate_apex_cloud.pdf",
        "title": "06 · Business-Logic Duplicate",
        "vendor": "Apex Cloud Services Inc.",
        "expected": "REJECTED",
        "subtitle": "Diff PDF hash · Same Inv # as Run 01",
    },
    {
        "id": 7,
        "filename": "07_scanned_messy_missing_po.pdf",
        "title": "07 · Scanned PDF & Missing PO",
        "vendor": "Summit Office & Facilities Supply",
        "expected": "NEEDS_REVIEW",
        "subtitle": "0 text chars · Vision OCR · Fallback PO",
    },
    {
        "id": 8,
        "filename": "08_unapproved_vendor_fraud.pdf",
        "title": "08 · Unapproved Vendor Fraud",
        "vendor": "Phantom Logistics LLC",
        "expected": "REJECTED",
        "subtitle": "Unregistered vendor · $7,450.00 blocked",
    },
]


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    primary, fallback = get_models()
    key = get_api_key()
    return {
        "status": "ok",
        "service": "ClearMatch AP",
        "api_key_configured": bool(key),
        "masked_key": mask_api_key(key),
        "primary_model": primary,
        "fallback_model": fallback,
        "timestamp": utc_now_iso(),
    }


@app.post("/api/settings/test-api-key")
def test_or_update_api_key(req: ApiKeyTestUpdateRequest) -> Dict[str, Any]:
    key_to_test = (req.api_key or "").strip() or get_api_key()
    if not key_to_test:
        raise HTTPException(status_code=400, detail="No API key provided or configured.")
    result = test_gemini_connection(api_key=key_to_test)
    if result.get("connected") and req.api_key and req.save_to_env:
        update_env_api_key(req.api_key)
        result["saved"] = True
    else:
        result["saved"] = False
    return result


@app.get("/api/scenarios")
def list_scenarios() -> List[Dict[str, Any]]:
    items = []
    for s in SCENARIO_CATALOG:
        p = SAMPLE_INVOICES_DIR / s["filename"]
        items.append({**s, "available": p.exists(), "size_bytes": p.stat().st_size if p.exists() else 0})
    return items


def _generate_run_id(conn: Any) -> str:
    count = conn.execute("SELECT COUNT(*) AS c FROM invoice_runs").fetchone()["c"]
    seq = count + 1
    suffix = uuid.uuid4().hex[:4].upper()
    return f"RUN-2026-{seq:04d}-{suffix}"


def _build_fallback_context(extracted: Dict[str, Any], eval_res: Dict[str, Any]) -> Dict[str, Any]:
    inv_no = extracted.get("invoice_number") or "N/A"
    vendor = (
        eval_res["matched_vendor"]["name"]
        if eval_res["matched_vendor"]
        else (extracted.get("vendor_name") or "Unknown Vendor")
    )
    total = float(extracted.get("total_amount") or 0)
    po_num = (
        eval_res["matched_po"]["po_number"]
        if eval_res["matched_po"]
        else (extracted.get("po_number") or "Missing")
    )
    status = eval_res["status"]
    defect = eval_res["primary_defect_code"]

    if status == "APPROVED":
        if eval_res.get("is_partial_po"):
            fallback_summary = (
                f"Invoice {inv_no} from {vendor} for ${total:,.2f} passed all automated control checks "
                f"against {po_num} as a partial billing, leaving ${eval_res['remaining_po_balance']:,.2f} remaining."
            )
        elif eval_res.get("variance_amount", 0) != 0:
            fallback_summary = (
                f"Invoice {inv_no} from {vendor} for ${total:,.2f} ({eval_res['variance_pct']:+}% vs. PO {po_num}) "
                f"is within policy tolerance and was automatically approved."
            )
        else:
            fallback_summary = (
                f"Invoice {inv_no} from {vendor} for ${total:,.2f} passed all automated control checks "
                f"against {po_num} and was automatically approved."
            )
        subj = None
        body = None
    elif status == "REJECTED":
        reason_detail = (
            f"matches earlier payment record {eval_res['duplicate_of_run_id']}"
            if defect == "DUPLICATE_INVOICE" and eval_res.get("duplicate_of_run_id")
            else "vendor is not on our approved vendor list"
        )
        fallback_summary = (
            f"Invoice {inv_no} from {vendor} for ${total:,.2f} was automatically rejected because {reason_detail}."
        )
        subj = f"Invoice {inv_no} Rejected — Action Required"
        body = (
            f"Dear {vendor} Billing Team,\n\n"
            f"Your invoice {inv_no} (${total:,.2f}) was automatically rejected by ClearMatch AP.\n"
            f"Reason: {eval_res['decision_badge']} ({reason_detail}).\n"
            f"Please review and contact Accounts Payable Operations if you believe this was submitted in error.\n\n"
            f"Regards,\nAccounts Payable Operations — ClearMatch AP"
        )
    else:
        failed_details = [c["detail"] for c in eval_res["poka_yoke_checks"] if c.get("status") == "FAIL"]
        issue_text = failed_details[0] if failed_details else eval_res["decision_badge"]
        fallback_summary = (
            f"Invoice {inv_no} from {vendor} for ${total:,.2f} requires manager review: {issue_text}"
        )
        subj = f"Clarification Needed: Invoice {inv_no} (PO: {po_num})"
        body = (
            f"Dear {vendor} Billing Team,\n\n"
            f"We received invoice {inv_no} for ${total:,.2f}, which has been placed on hold for manager review.\n"
            f"Finding: {issue_text}\n"
            f"Please provide a corrected invoice or supporting PO documentation so we can release payment promptly.\n\n"
            f"Regards,\nAccounts Payable Operations — ClearMatch AP"
        )

    return {
        "status": status,
        "decision_badge": eval_res["decision_badge"],
        "primary_defect_code": defect,
        "vendor": vendor,
        "invoice_number": inv_no,
        "invoice_date": extracted.get("invoice_date"),
        "po_number": po_num,
        "suggested_po_number": eval_res["suggested_po"]["po_number"] if eval_res["suggested_po"] else None,
        "invoice_total": total,
        "po_expected_amount": eval_res["po_expected_amount"],
        "previously_billed": eval_res["previously_billed"],
        "cumulative_billed": eval_res["cumulative_billed"],
        "remaining_po_balance": eval_res["remaining_po_balance"],
        "variance_amount": eval_res["variance_amount"],
        "variance_pct": eval_res["variance_pct"],
        "duplicate_of_run_id": eval_res["duplicate_of_run_id"],
        "poka_yoke_checks": eval_res["poka_yoke_checks"],
        "ai_executive_summary": extracted.get("executive_summary"),
        "fallback_summary": fallback_summary,
        "fallback_email_subject": subj,
        "fallback_email_body": body,
    }


async def _execute_pipeline_stream(pdf_bytes: bytes, filename: str) -> AsyncGenerator[str, None]:
    from database import db_session

    total_start = time.perf_counter()
    stage_trace: List[Dict[str, Any]] = []

    def emit_stage(idx: int, name: str, status: str, latency_ms: int, summary: str, details: Any = None) -> str:
        entry = {
            "stage": idx,
            "name": name,
            "status": status,
            "latency_ms": latency_ms,
            "summary": summary,
            "details": details or {},
        }
        # Update or append in stage_trace when stage finishes
        if status in ("DONE", "WARN", "FAIL"):
            existing = next((s for s in stage_trace if s["stage"] == idx), None)
            if existing:
                existing.update(entry)
            else:
                stage_trace.append(entry)
        return _sse_event("stage", entry)

    try:
        # --- STAGE 1: Document Ingestion & Format Triage ---
        yield emit_stage(1, "Document Ingestion & Format Triage", "RUNNING", 0, "Inspecting PDF text layer & SHA-256 hash...")
        await asyncio.sleep(0.05)
        t1 = time.perf_counter()
        triage = await asyncio.to_thread(triage_pdf, pdf_bytes)
        s1_ms = max(1, int((time.perf_counter() - t1) * 1000))
        triage_label = (
            f"Scanned Image PDF ({triage['text_char_count']} text chars — Vision OCR Path)"
            if triage["pdf_type"] == "SCANNED_IMAGE_PDF"
            else f"Digital PDF ({triage['text_char_count']} text chars, {triage['page_count']} page)"
        )
        yield emit_stage(
            1,
            "Document Ingestion & Format Triage",
            "WARN" if triage["pdf_type"] == "SCANNED_IMAGE_PDF" else "DONE",
            s1_ms,
            triage_label,
            {
                "sha256": triage["file_hash"],
                "size_bytes": triage["file_size_bytes"],
                "page_count": triage["page_count"],
                "pdf_type": triage["pdf_type"],
                "text_char_count": triage["text_char_count"],
            },
        )

        # --- STAGE 2: Multimodal AI Field Extraction ---
        yield emit_stage(2, "Multimodal AI Field Extraction", "RUNNING", 0, "Extracting structured fields via Gemini Multimodal...")
        t2 = time.perf_counter()
        extracted, ai_model_used = await asyncio.to_thread(extract_invoice_from_pdf, pdf_bytes, filename)
        s2_ms = max(1, int((time.perf_counter() - t2) * 1000))
        extraction_mode = extracted.get("extraction_mode", "Gemini Multimodal AI")
        is_local_fallback = extraction_mode != "Gemini Multimodal AI"
        ext_summary = (
            f"{extracted.get('vendor_name') or 'Unknown Vendor'} · Inv #{extracted.get('invoice_number') or 'MISSING'} "
            f"· ${float(extracted.get('total_amount') or 0):,.2f} ({extraction_mode if is_local_fallback else ai_model_used})"
        )
        yield emit_stage(
            2,
            "Multimodal AI Field Extraction",
            "WARN" if is_local_fallback else "DONE",
            s2_ms,
            ext_summary,
            {
                "model": ai_model_used,
                "extraction_mode": extraction_mode,
                "vendor_name": extracted.get("vendor_name"),
                "invoice_number": extracted.get("invoice_number"),
                "po_number": extracted.get("po_number"),
                "total_amount": extracted.get("total_amount"),
                "tax_mode": extracted.get("tax_mode"),
                "field_confidence": extracted.get("field_confidence"),
            },
        )

        # --- STAGE 3, 4, 5: Deterministic Poka-Yoke Policy Evaluation ---
        yield emit_stage(3, "Approved Vendor Verification", "RUNNING", 0, "Checking Approved Vendor Registry...")
        await asyncio.sleep(0.04)
        t_eval = time.perf_counter()
        with db_session() as conn:
            eval_res = evaluate_policy_and_poka_yoke(conn, triage, extracted)
        eval_ms = max(1, int((time.perf_counter() - t_eval) * 1000))

        checks = eval_res["poka_yoke_checks"]
        g1 = checks[0]
        g2 = checks[1]
        g3, g4, g5, g6 = checks[2], checks[3], checks[4], checks[5]

        # Stage 3 result
        yield emit_stage(
            3,
            "Approved Vendor Verification",
            "FAIL" if g1["status"] == "FAIL" else "DONE",
            max(1, eval_ms // 3),
            g1["detail"],
            g1,
        )

        # Stage 4 result
        yield emit_stage(4, "Duplicate Invoice Guard", "RUNNING", 0, "Running SHA-256, exact & fuzzy duplicate locks...")
        await asyncio.sleep(0.04)
        yield emit_stage(
            4,
            "Duplicate Invoice Guard",
            "FAIL" if g2["status"] == "FAIL" else "DONE",
            max(1, eval_ms // 3),
            g2["detail"],
            {"check": g2, "duplicate_of_run_id": eval_res["duplicate_of_run_id"]},
        )

        # Stage 5 result (PO matching, Split-PO, Tolerance)
        yield emit_stage(5, "PO Match, Split-PO & Tolerance Rules", "RUNNING", 0, "Reconciling Decimal math, cumulative PO balance & tolerance...")
        await asyncio.sleep(0.04)
        s5_failures = [c for c in (g3, g4, g5, g6) if c["status"] == "FAIL"]
        s5_warns = [c for c in (g3, g4, g5, g6) if c["status"] == "WARN"]
        s5_status = "FAIL" if s5_failures else ("WARN" if s5_warns else "DONE")
        s5_summary = (
            s5_failures[0]["detail"]
            if s5_failures
            else (s5_warns[0]["detail"] if s5_warns else g6["detail"])
        )
        yield emit_stage(
            5,
            "PO Match, Split-PO & Tolerance Rules",
            s5_status,
            max(1, eval_ms // 3),
            s5_summary,
            {
                "checks": [g3, g4, g5, g6],
                "matched_po": eval_res["matched_po"]["po_number"] if eval_res["matched_po"] else None,
                "suggested_po": eval_res["suggested_po"]["po_number"] if eval_res["suggested_po"] else None,
                "variance_pct": eval_res["variance_pct"],
            },
        )

        # --- STAGE 6: Final Decision, Audit Trail, PO Ledger Update & Six Sigma Telemetry ---
        yield emit_stage(6, "Decision, Audit Trail & Telemetry", "RUNNING", 0, "Generating executive summary & committing SQLite ledger...")
        t6 = time.perf_counter()
        narrative_ctx = _build_fallback_context(extracted, eval_res)
        narrative, _ = await asyncio.to_thread(generate_executive_decision_narrative, narrative_ctx)

        processing_time_ms = max(1, int((time.perf_counter() - total_start) * 1000))
        s6_ms = max(1, int((time.perf_counter() - t6) * 1000))

        # Provisional trace entry for stage 6 before persistence
        stage_trace.append(
            {
                "stage": 6,
                "name": "Decision, Audit Trail & Telemetry",
                "status": "FAIL" if eval_res["status"] == "REJECTED" else ("WARN" if eval_res["status"] == "NEEDS_REVIEW" else "DONE"),
                "latency_ms": s6_ms,
                "summary": f"{eval_res['decision_badge']} · {processing_time_ms}ms total",
                "details": {"status": eval_res["status"], "primary_defect_code": eval_res["primary_defect_code"]},
            }
        )

        with db_session() as conn:
            run_id = _generate_run_id(conn)
            safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", filename)
            stored_pdf_path = UPLOADS_DIR / f"{run_id}_{safe_name}"
            stored_pdf_path.write_bytes(pdf_bytes)

            now = utc_now_iso()
            audit_trail = [
                {
                    "timestamp": now,
                    "actor": "ClearMatch AP Engine",
                    "event": "PIPELINE_COMPLETED",
                    "status": eval_res["status"],
                    "note": eval_res["decision_badge"],
                }
            ]

            matched_vendor = eval_res["matched_vendor"]
            matched_po = eval_res["matched_po"]
            suggested_po = eval_res["suggested_po"]

            conn.execute(
                """
                INSERT INTO invoice_runs (
                    id, filename, file_path, file_hash, file_size_bytes, page_count, pdf_type, text_char_count,
                    vendor_name_extracted, matched_vendor_id, matched_vendor_name, vendor_status,
                    invoice_number, invoice_date, due_date, po_number_extracted, matched_po_number, suggested_po_number,
                    currency, subtotal, tax_amount, shipping_or_other, total_amount, tax_mode,
                    po_expected_amount, previously_billed, cumulative_billed, remaining_po_balance,
                    variance_amount, variance_pct, status, decision_badge, primary_defect_code, defect_codes_json,
                    duplicate_of_run_id, extracted_json, field_confidence_json, line_items_json,
                    poka_yoke_checks_json, stage_trace_json, executive_summary,
                    vendor_email_subject, vendor_email_body, processing_time_ms, ai_model_used,
                    audit_trail_json, created_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?
                )
                """,
                (
                    run_id,
                    filename,
                    str(stored_pdf_path),
                    triage["file_hash"],
                    triage["file_size_bytes"],
                    triage["page_count"],
                    triage["pdf_type"],
                    triage["text_char_count"],
                    extracted.get("vendor_name"),
                    matched_vendor["id"] if matched_vendor else None,
                    matched_vendor["name"] if matched_vendor else None,
                    eval_res["vendor_status"],
                    extracted.get("invoice_number"),
                    extracted.get("invoice_date"),
                    extracted.get("due_date"),
                    extracted.get("po_number"),
                    matched_po["po_number"] if matched_po else None,
                    suggested_po["po_number"] if suggested_po else None,
                    extracted.get("currency") or "USD",
                    d_float(d(extracted.get("subtotal"))),
                    d_float(d(extracted.get("tax_amount"))),
                    d_float(d(extracted.get("shipping_or_other"))),
                    d_float(d(extracted.get("total_amount"))),
                    extracted.get("tax_mode") or "missing",
                    eval_res["po_expected_amount"],
                    eval_res["previously_billed"],
                    eval_res["cumulative_billed"],
                    eval_res["remaining_po_balance"],
                    eval_res["variance_amount"],
                    eval_res["variance_pct"],
                    eval_res["status"],
                    eval_res["decision_badge"],
                    eval_res["primary_defect_code"],
                    json.dumps(eval_res["defect_codes"]),
                    eval_res["duplicate_of_run_id"],
                    json.dumps(extracted),
                    json.dumps(extracted.get("field_confidence") or {}),
                    json.dumps(extracted.get("line_items") or []),
                    json.dumps(eval_res["poka_yoke_checks"]),
                    json.dumps(stage_trace),
                    narrative["executive_summary"],
                    narrative.get("vendor_email_subject"),
                    narrative.get("vendor_email_body"),
                    processing_time_ms,
                    ai_model_used,
                    json.dumps(audit_trail),
                    now,
                ),
            )

            if matched_po and eval_res["status"] == "APPROVED":
                sync_po_ledger(conn, matched_po["po_number"])

            saved_row = conn.execute("SELECT * FROM invoice_runs WHERE id = ?", (run_id,)).fetchone()
            saved_run = parse_run_row(saved_row)

        yield _sse_event(
            "stage",
            stage_trace[-1],
        )
        yield _sse_event("complete", {"run": saved_run})

    except Exception as exc:
        yield _sse_event("error", {"message": str(exc)})


@app.post("/api/invoices/process-stream")
async def process_invoice_stream(file: UploadFile = File(...)) -> StreamingResponse:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    pdf_bytes = await file.read()
    if not pdf_bytes or not pdf_bytes.lstrip().startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF document.")
    return StreamingResponse(
        _execute_pipeline_stream(pdf_bytes, file.filename),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/scenarios/{scenario_id}/run-stream")
async def run_scenario_stream(scenario_id: int) -> StreamingResponse:
    scenario = next((s for s in SCENARIO_CATALOG if s["id"] == scenario_id), None)
    if not scenario:
        raise HTTPException(status_code=404, detail=f"Scenario {scenario_id} not found.")
    pdf_path = SAMPLE_INVOICES_DIR / scenario["filename"]
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail=f"Sample PDF {scenario['filename']} not generated yet.")
    pdf_bytes = pdf_path.read_bytes()
    return StreamingResponse(
        _execute_pipeline_stream(pdf_bytes, scenario["filename"]),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/runs")
def list_runs(
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
) -> List[Dict[str, Any]]:
    from database import db_session

    with db_session() as conn:
        rows = conn.execute("SELECT * FROM invoice_runs ORDER BY created_at DESC").fetchall()
    runs = [parse_run_row(r) for r in rows]
    if status and status != "ALL":
        runs = [r for r in runs if r["status"] == status]
    if search:
        q = search.strip().lower()
        runs = [
            r
            for r in runs
            if q in (r["id"] or "").lower()
            or q in (r["filename"] or "").lower()
            or q in (r.get("matched_vendor_name") or r.get("vendor_name_extracted") or "").lower()
            or q in (r.get("invoice_number") or "").lower()
            or q in (r.get("matched_po_number") or r.get("po_number_extracted") or "").lower()
        ]
    return runs


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> Dict[str, Any]:
    from database import db_session

    with db_session() as conn:
        row = conn.execute("SELECT * FROM invoice_runs WHERE id = ?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Run not found.")
    return parse_run_row(row)


@app.get("/api/runs/{run_id}/pdf")
def get_run_pdf(run_id: str) -> FileResponse:
    from database import db_session

    with db_session() as conn:
        row = conn.execute("SELECT file_path, filename FROM invoice_runs WHERE id = ?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Run not found.")
    path = Path(row["file_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored PDF file not found on disk.")
    return FileResponse(
        path=str(path),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{row["filename"]}"'},
    )


@app.post("/api/runs/{run_id}/hitl")
def submit_hitl_action(run_id: str, req: HITLActionRequest) -> Dict[str, Any]:
    from database import db_session

    with db_session() as conn:
        row = conn.execute("SELECT * FROM invoice_runs WHERE id = ?", (run_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Run not found.")
        run = parse_run_row(row)

        now = utc_now_iso()
        new_status = "APPROVED" if req.action == "APPROVE_OVERRIDE" else "REJECTED"
        new_badge = (
            "APPROVED — HUMAN OVERRIDE"
            if req.action == "APPROVE_OVERRIDE"
            else "REJECTED — HUMAN REVIEW"
        )
        audit = run.get("audit_trail") or []
        audit.append(
            {
                "timestamp": now,
                "actor": req.reviewer or "Finance Controller",
                "event": f"HITL_{req.action}",
                "status": new_status,
                "note": req.note or ("Approved via manual controller override." if new_status == "APPROVED" else "Rejected during HITL review."),
            }
        )

        # If approving an invoice that had a suggested PO but no matched PO, bind the suggested PO
        matched_po = run.get("matched_po_number") or run.get("suggested_po_number")
        conn.execute(
            """
            UPDATE invoice_runs
            SET status = ?, decision_badge = ?, matched_po_number = ?,
                hitl_action = ?, hitl_reviewer = ?, hitl_note = ?, hitl_timestamp = ?,
                audit_trail_json = ?
            WHERE id = ?
            """,
            (
                new_status,
                new_badge,
                matched_po,
                req.action,
                req.reviewer,
                req.note,
                now,
                json.dumps(audit),
                run_id,
            ),
        )
        if matched_po:
            sync_po_ledger(conn, matched_po)

        updated = conn.execute("SELECT * FROM invoice_runs WHERE id = ?", (run_id,)).fetchone()
        return parse_run_row(updated)


@app.get("/api/metrics/six-sigma")
def get_six_sigma_metrics() -> Dict[str, Any]:
    from database import db_session

    with db_session() as conn:
        return compute_six_sigma_metrics(conn)


@app.get("/api/purchase-orders")
def list_purchase_orders() -> List[Dict[str, Any]]:
    from database import db_session

    with db_session() as conn:
        rows = conn.execute("SELECT * FROM purchase_orders ORDER BY po_number ASC").fetchall()
    result = []
    for r in rows:
        item = row_to_dict(r)
        item["expected_items"] = json.loads(item.pop("expected_items_json", "[]") or "[]")
        item["remaining_balance"] = round(max(0.0, float(item["po_total"]) - float(item["billed_amount"])), 2)
        item["utilization_pct"] = (
            round((float(item["billed_amount"]) / float(item["po_total"])) * 100, 1)
            if float(item["po_total"]) > 0
            else 0.0
        )
        result.append(item)
    return result


@app.post("/api/purchase-orders")
def create_purchase_order(po: PurchaseOrderCreate) -> Dict[str, Any]:
    from database import db_session

    with db_session() as conn:
        existing = conn.execute(
            "SELECT po_number FROM purchase_orders WHERE UPPER(po_number) = UPPER(?)",
            (po.po_number.strip(),),
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail=f"PO {po.po_number} already exists.")
        vendor = conn.execute("SELECT * FROM vendors WHERE id = ?", (po.vendor_id,)).fetchone()
        if not vendor:
            raise HTTPException(status_code=404, detail=f"Vendor {po.vendor_id} not found.")
        now = utc_now_iso()
        conn.execute(
            """
            INSERT INTO purchase_orders (
                po_number, vendor_id, vendor_name, description, po_total, billed_amount,
                currency, status, expected_items_json, created_at
            ) VALUES (?, ?, ?, ?, ?, 0.0, ?, 'OPEN', ?, ?)
            """,
            (
                po.po_number.strip().upper(),
                vendor["id"],
                vendor["name"],
                po.description.strip(),
                round(po.po_total, 2),
                po.currency,
                json.dumps(po.expected_items),
                now,
            ),
        )
        row = conn.execute("SELECT * FROM purchase_orders WHERE po_number = ?", (po.po_number.strip().upper(),)).fetchone()
        item = row_to_dict(row)
        item["expected_items"] = json.loads(item.pop("expected_items_json", "[]") or "[]")
        item["remaining_balance"] = item["po_total"]
        item["utilization_pct"] = 0.0
        return item


@app.get("/api/vendors")
def list_vendors() -> List[Dict[str, Any]]:
    from database import db_session

    with db_session() as conn:
        rows = conn.execute("SELECT * FROM vendors ORDER BY id ASC").fetchall()
    return [row_to_dict(r) for r in rows]


@app.post("/api/vendors")
def create_vendor(v: VendorCreate) -> Dict[str, Any]:
    from database import db_session

    with db_session() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM vendors").fetchone()["c"]
        vid = (v.id or f"VEND-{count + 1:03d}").strip().upper()
        existing = conn.execute("SELECT id FROM vendors WHERE id = ?", (vid,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail=f"Vendor ID {vid} already exists.")
        now = utc_now_iso()
        conn.execute(
            """
            INSERT INTO vendors (id, name, normalized_name, tax_id, email, status, category, payment_terms, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                vid,
                v.name.strip(),
                normalize_name(v.name),
                v.tax_id.strip(),
                v.email.strip(),
                v.status,
                v.category.strip(),
                v.payment_terms.strip(),
                now,
            ),
        )
        row = conn.execute("SELECT * FROM vendors WHERE id = ?", (vid,)).fetchone()
        return row_to_dict(row)


@app.patch("/api/vendors/{vendor_id}/status")
def update_vendor_status(vendor_id: str, req: VendorStatusUpdate) -> Dict[str, Any]:
    from database import db_session

    with db_session() as conn:
        existing = conn.execute("SELECT id FROM vendors WHERE id = ?", (vendor_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Vendor not found.")
        conn.execute("UPDATE vendors SET status = ? WHERE id = ?", (req.status, vendor_id))
        row = conn.execute("SELECT * FROM vendors WHERE id = ?", (vendor_id,)).fetchone()
        return row_to_dict(row)


@app.get("/api/policy")
def get_policy() -> Dict[str, Any]:
    from database import db_session

    with db_session() as conn:
        row = conn.execute("SELECT * FROM policy_config WHERE id = 1").fetchone()
    d_row = row_to_dict(row)
    d_row["require_explicit_po"] = bool(d_row.get("require_explicit_po", 1))
    return d_row


@app.put("/api/policy")
def update_policy(req: PolicyUpdate) -> Dict[str, Any]:
    from database import db_session

    with db_session() as conn:
        current = row_to_dict(conn.execute("SELECT * FROM policy_config WHERE id = 1").fetchone())
        updates = {
            "tolerance_pct": req.tolerance_pct if req.tolerance_pct is not None else current["tolerance_pct"],
            "auto_approve_cap": req.auto_approve_cap if req.auto_approve_cap is not None else current["auto_approve_cap"],
            "duplicate_window_days": req.duplicate_window_days if req.duplicate_window_days is not None else current["duplicate_window_days"],
            "math_tolerance_dollars": req.math_tolerance_dollars if req.math_tolerance_dollars is not None else current["math_tolerance_dollars"],
            "require_explicit_po": int(req.require_explicit_po) if req.require_explicit_po is not None else current["require_explicit_po"],
            "min_confidence_threshold": req.min_confidence_threshold if req.min_confidence_threshold is not None else current["min_confidence_threshold"],
            "manual_baseline_seconds": req.manual_baseline_seconds if req.manual_baseline_seconds is not None else current["manual_baseline_seconds"],
            "updated_at": utc_now_iso(),
        }
        conn.execute(
            """
            UPDATE policy_config SET
                tolerance_pct = ?, auto_approve_cap = ?, duplicate_window_days = ?,
                math_tolerance_dollars = ?, require_explicit_po = ?, min_confidence_threshold = ?,
                manual_baseline_seconds = ?, updated_at = ?
            WHERE id = 1
            """,
            (
                updates["tolerance_pct"],
                updates["auto_approve_cap"],
                updates["duplicate_window_days"],
                updates["math_tolerance_dollars"],
                updates["require_explicit_po"],
                updates["min_confidence_threshold"],
                updates["manual_baseline_seconds"],
                updates["updated_at"],
            ),
        )
        row = conn.execute("SELECT * FROM policy_config WHERE id = 1").fetchone()
        out = row_to_dict(row)
        out["require_explicit_po"] = bool(out.get("require_explicit_po", 1))
        return out


@app.post("/api/demo/reset")
def reset_demo_state() -> Dict[str, Any]:
    seed_defaults(force_reset=True)
    ensure_sample_invoices()
    # Remove uploaded PDFs safely
    for f in UPLOADS_DIR.glob("*.pdf"):
        try:
            f.unlink()
        except Exception:
            pass
    return {"reset": True, "timestamp": utc_now_iso()}


# --- SPA Frontend Catch-All (MUST remain at the very bottom after all /api routes) ---
@app.get("/{full_path:path}")
def serve_frontend_spa(full_path: str):
    if full_path == "api" or full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found.")
    if FRONTEND_DIST_DIR.exists():
        dist_root = FRONTEND_DIST_DIR.resolve()
        if full_path:
            candidate = (dist_root / full_path).resolve()
            if candidate.is_file() and candidate.is_relative_to(dist_root):
                return FileResponse(str(candidate))
        index_html = dist_root / "index.html"
        if index_html.exists():
            return FileResponse(str(index_html))
    raise HTTPException(status_code=404, detail="Frontend production build not found.")


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
