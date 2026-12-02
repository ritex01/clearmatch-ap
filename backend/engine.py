import hashlib
import io
import json
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

from pypdf import PdfReader

from database import normalize_name, parse_run_row, row_to_dict, utc_now_iso


def d(val: Any) -> Decimal:
    try:
        if val is None or val == "":
            return Decimal("0.00")
        return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0.00")


def d_float(val: Decimal) -> float:
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def triage_pdf(pdf_bytes: bytes) -> Dict[str, Any]:
    file_hash = hashlib.sha256(pdf_bytes).hexdigest()
    file_size_bytes = len(pdf_bytes)
    reader = PdfReader(io.BytesIO(pdf_bytes))
    page_count = len(reader.pages)
    extracted_chunks: List[str] = []
    for page in reader.pages:
        try:
            txt = page.extract_text() or ""
            extracted_chunks.append(txt)
        except Exception:
            continue
    full_text = "\n".join(extracted_chunks).strip()
    text_char_count = len(full_text)
    pdf_type = "SCANNED_IMAGE_PDF" if text_char_count < 25 else "DIGITAL_PDF"
    return {
        "file_hash": file_hash,
        "file_size_bytes": file_size_bytes,
        "page_count": page_count,
        "text_char_count": text_char_count,
        "pdf_type": pdf_type,
        "sample_text_preview": full_text[:300],
    }


def match_vendor(conn: Any, vendor_name: Optional[str], vendor_tax_id: Optional[str]) -> Optional[Dict[str, Any]]:
    rows = [row_to_dict(r) for r in conn.execute("SELECT * FROM vendors").fetchall()]
    if vendor_tax_id:
        clean_tax = vendor_tax_id.strip().upper()
        for v in rows:
            if v["tax_id"].strip().upper() == clean_tax:
                return v

    norm_extracted = normalize_name(vendor_name)
    if not norm_extracted:
        return None

    # Exact normalized match first
    for v in rows:
        if v["normalized_name"] == norm_extracted:
            return v

    # High-confidence token containment match (require strong overlap, e.g., >= 2 tokens or full prefix)
    ext_tokens = set(norm_extracted.split())
    best_match = None
    best_score = 0.0
    for v in rows:
        v_tokens = set(v["normalized_name"].split())
        if not v_tokens:
            continue
        overlap = len(ext_tokens & v_tokens)
        union = len(ext_tokens | v_tokens)
        score = overlap / union if union else 0.0
        # Require at least 60% Jaccard overlap so "Phantom Logistics" never false-matches "Meridian Freight & Logistics"
        if score >= 0.60 and score > best_score:
            best_score = score
            best_match = v
    return best_match


def _parse_iso_date(date_str: Optional[str]) -> Optional[datetime]:
    if not date_str:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(date_str.strip(), fmt)
        except ValueError:
            continue
    return None


def check_duplicate(
    conn: Any,
    file_hash: str,
    matched_vendor_id: Optional[str],
    vendor_name_extracted: Optional[str],
    invoice_number: Optional[str],
    invoice_date: Optional[str],
    total_amount: Decimal,
    window_days: int,
) -> Optional[Dict[str, Any]]:
    # Look at canonical (non-duplicate-rejected) runs ordered oldest first so we link to the true original
    runs = [
        row_to_dict(r)
        for r in conn.execute(
            "SELECT * FROM invoice_runs WHERE duplicate_of_run_id IS NULL ORDER BY created_at ASC"
        ).fetchall()
    ]
    if not runs:
        return None

    # 1. Exact file hash match
    for r in runs:
        if r["file_hash"] == file_hash:
            return {"reason": "identical PDF already submitted", "original_run": r}

    norm_ext_vendor = normalize_name(vendor_name_extracted)
    inv_num_clean = (invoice_number or "").strip().lower()

    # 2. Exact Vendor + Invoice Number match
    for r in runs:
        same_vendor = (
            (matched_vendor_id and r["matched_vendor_id"] == matched_vendor_id)
            or (norm_ext_vendor and normalize_name(r["vendor_name_extracted"]) == norm_ext_vendor)
        )
        r_inv = (r["invoice_number"] or "").strip().lower()
        if same_vendor and inv_num_clean and r_inv and inv_num_clean == r_inv:
            return {
                "reason": f"same vendor and invoice number ({invoice_number})",
                "original_run": r,
            }

    # 3. Fuzzy Duplicate: Same Vendor + Same Total Amount + Invoice Date within ±window_days
    parsed_date = _parse_iso_date(invoice_date)
    for r in runs:
        same_vendor = (
            (matched_vendor_id and r["matched_vendor_id"] == matched_vendor_id)
            or (norm_ext_vendor and normalize_name(r["vendor_name_extracted"]) == norm_ext_vendor)
        )
        if not same_vendor:
            continue
        r_total = d(r["total_amount"])
        if abs(total_amount - r_total) <= Decimal("0.01") and total_amount > Decimal("0.00"):
            r_date = _parse_iso_date(r["invoice_date"])
            if parsed_date and r_date:
                delta_days = abs((parsed_date - r_date).days)
                if delta_days <= window_days:
                    return {
                        "reason": f"same vendor, identical amount (${total_amount:,.2f}), and invoice date within {delta_days} day(s)",
                        "original_run": r,
                    }
    return None


def suggest_fallback_po(
    conn: Any,
    matched_vendor_id: Optional[str],
    line_items: List[Dict[str, Any]],
    total_amount: Decimal,
) -> Optional[Dict[str, Any]]:
    if not matched_vendor_id:
        return None
    pos = [
        row_to_dict(r)
        for r in conn.execute(
            "SELECT * FROM purchase_orders WHERE vendor_id = ? AND status IN ('OPEN', 'PARTIALLY_BILLED')",
            (matched_vendor_id,),
        ).fetchall()
    ]
    if not pos:
        return None

    item_text = " ".join((li.get("description") or "").lower() for li in line_items)
    item_tokens = set(item_text.split())
    best_po = None
    best_score = -1.0

    for po in pos:
        po_remaining = max(Decimal("0.00"), d(po["po_total"]) - d(po["billed_amount"]))
        expected_items = json.loads(po.get("expected_items_json") or "[]")
        po_text = (po["description"] + " " + " ".join(expected_items)).lower()
        po_tokens = set(po_text.split())
        token_overlap = len(item_tokens & po_tokens)
        amount_diff = abs(float(total_amount - po_remaining))
        amount_score = 1.0 / (1.0 + amount_diff / 500.0)
        score = token_overlap * 2.0 + amount_score
        if score > best_score:
            best_score = score
            best_po = po
    return best_po


def get_po_previously_billed(conn: Any, po_number: str) -> Decimal:
    rows = conn.execute(
        "SELECT total_amount FROM invoice_runs WHERE matched_po_number = ? AND status = 'APPROVED'",
        (po_number,),
    ).fetchall()
    total = Decimal("0.00")
    for r in rows:
        total += d(r["total_amount"])
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def sync_po_ledger(conn: Any, po_number: str) -> None:
    po = conn.execute("SELECT * FROM purchase_orders WHERE po_number = ?", (po_number,)).fetchone()
    if not po:
        return
    billed = get_po_previously_billed(conn, po_number)
    po_total = d(po["po_total"])
    if billed <= Decimal("0.00"):
        new_status = "OPEN"
    elif billed < po_total:
        new_status = "PARTIALLY_BILLED"
    else:
        new_status = "FULLY_BILLED"
    conn.execute(
        "UPDATE purchase_orders SET billed_amount = ?, status = ? WHERE po_number = ?",
        (d_float(billed), new_status, po_number),
    )


def evaluate_policy_and_poka_yoke(
    conn: Any,
    triage: Dict[str, Any],
    extracted: Dict[str, Any],
) -> Dict[str, Any]:
    policy = row_to_dict(conn.execute("SELECT * FROM policy_config WHERE id = 1").fetchone())
    tolerance_pct = Decimal(str(policy["tolerance_pct"]))
    auto_approve_cap = d(policy["auto_approve_cap"])
    duplicate_window_days = int(policy["duplicate_window_days"])
    math_tol = d(policy["math_tolerance_dollars"])
    require_explicit_po = bool(policy["require_explicit_po"])
    min_conf = float(policy["min_confidence_threshold"])

    vendor_name_ext = extracted.get("vendor_name")
    vendor_tax_ext = extracted.get("vendor_tax_id")
    invoice_number = extracted.get("invoice_number")
    invoice_date = extracted.get("invoice_date")
    due_date = extracted.get("due_date")
    po_number_ext = extracted.get("po_number")
    subtotal = d(extracted.get("subtotal"))
    tax_amount = d(extracted.get("tax_amount"))
    shipping = d(extracted.get("shipping_or_other"))
    total_amount = d(extracted.get("total_amount"))
    tax_mode = extracted.get("tax_mode") or "missing"
    line_items = extracted.get("line_items") or []
    field_conf = extracted.get("field_confidence") or {}

    defect_codes: List[str] = []
    poka_checks: List[Dict[str, Any]] = []

    # --- Gate 1: Approved Vendor Verification ---
    matched_vendor = match_vendor(conn, vendor_name_ext, vendor_tax_ext)
    if not matched_vendor:
        vendor_status = "UNREGISTERED"
        defect_codes.append("UNAPPROVED_VENDOR")
        poka_checks.append(
            {
                "gate": "Approved Vendor Check",
                "status": "FAIL",
                "defect_code": "UNAPPROVED_VENDOR",
                "detail": f"Vendor '{vendor_name_ext or 'Unknown'}' is not in our approved vendor list.",
            }
        )
    elif matched_vendor["status"] != "ACTIVE":
        vendor_status = matched_vendor["status"]
        defect_codes.append("UNAPPROVED_VENDOR")
        poka_checks.append(
            {
                "gate": "Approved Vendor Check",
                "status": "FAIL",
                "defect_code": "UNAPPROVED_VENDOR",
                "detail": f"Vendor '{matched_vendor['name']}' is currently {matched_vendor['status'].lower()} and cannot be paid.",
            }
        )
    else:
        vendor_status = "ACTIVE"
        poka_checks.append(
            {
                "gate": "Approved Vendor Check",
                "status": "PASS",
                "defect_code": None,
                "detail": f"Verified active approved vendor: {matched_vendor['name']}.",
            }
        )

    # --- Gate 2: Duplicate Invoice Guard ---
    dup_hit = check_duplicate(
        conn=conn,
        file_hash=triage["file_hash"],
        matched_vendor_id=matched_vendor["id"] if matched_vendor else None,
        vendor_name_extracted=vendor_name_ext,
        invoice_number=invoice_number,
        invoice_date=invoice_date,
        total_amount=total_amount,
        window_days=duplicate_window_days,
    )
    duplicate_of_run_id: Optional[str] = None
    if dup_hit:
        duplicate_of_run_id = dup_hit["original_run"]["id"]
        defect_codes.append("DUPLICATE_INVOICE")
        poka_checks.append(
            {
                "gate": "Duplicate Invoice Check",
                "status": "FAIL",
                "defect_code": "DUPLICATE_INVOICE",
                "detail": f"Duplicate found ({dup_hit['reason']}) matching earlier payment record {duplicate_of_run_id}.",
            }
        )
    else:
        poka_checks.append(
            {
                "gate": "Duplicate Invoice Check",
                "status": "PASS",
                "defect_code": None,
                "detail": "No duplicate invoice found in payment history.",
            }
        )

    # --- Gate 3: Internal Arithmetic Verification ---
    # If subtotal is 0 and tax is 0 while total > 0 (e.g., single lump-sum invoice), treat subtotal as total for check if line items align
    if subtotal == Decimal("0.00") and tax_amount == Decimal("0.00") and shipping == Decimal("0.00") and total_amount > Decimal("0.00"):
        computed_total = total_amount
    else:
        computed_total = (subtotal + tax_amount + shipping).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    math_diff = abs(computed_total - total_amount)
    line_sum = sum((d(li.get("line_total")) for li in line_items), Decimal("0.00"))
    line_mismatch = (
        len(line_items) > 0
        and subtotal > Decimal("0.00")
        and abs(line_sum - subtotal) > math_tol
    )
    if total_amount <= Decimal("0.00") or math_diff > math_tol or line_mismatch:
        defect_codes.append("MATH_DISCREPANCY")
        reason = (
            f"Line items (${line_sum:,.2f}) do not add up to the printed subtotal (${subtotal:,.2f})."
            if line_mismatch
            else f"Subtotal (${subtotal:,.2f}) + tax (${tax_amount:,.2f}) + other charges (${shipping:,.2f}) equal ${computed_total:,.2f}, not the printed total of ${total_amount:,.2f}."
        )
        poka_checks.append(
            {
                "gate": "Invoice Math Check",
                "status": "FAIL",
                "defect_code": "MATH_DISCREPANCY",
                "detail": reason,
            }
        )
    else:
        poka_checks.append(
            {
                "gate": "Invoice Math Check",
                "status": "PASS",
                "defect_code": None,
                "detail": f"Subtotal, tax, and total add up properly to ${total_amount:,.2f}.",
            }
        )

    # --- Gate 4: Explicit PO & Critical Fields Completeness ---
    missing_fields: List[str] = []
    if not invoice_number:
        missing_fields.append("invoice_number")
    if not invoice_date:
        missing_fields.append("invoice_date")
    if not po_number_ext:
        missing_fields.append("po_number")
    if total_amount <= Decimal("0.00"):
        missing_fields.append("total_amount")

    low_conf_fields = [
        k for k, v in field_conf.items() if isinstance(v, (int, float)) and 0 < v < min_conf
    ]

    suggested_po: Optional[Dict[str, Any]] = None
    matched_po: Optional[Dict[str, Any]] = None
    if po_number_ext:
        row = conn.execute(
            "SELECT * FROM purchase_orders WHERE UPPER(po_number) = UPPER(?)",
            (po_number_ext.strip(),),
        ).fetchone()
        if row:
            matched_po = row_to_dict(row)

    if not matched_po:
        suggested_po = suggest_fallback_po(
            conn=conn,
            matched_vendor_id=matched_vendor["id"] if matched_vendor else None,
            line_items=line_items,
            total_amount=total_amount,
        )

    if missing_fields or (require_explicit_po and not matched_po):
        if "MISSING_PO_OR_FIELDS" not in defect_codes:
            defect_codes.append("MISSING_PO_OR_FIELDS")
        friendly_names = {
            "invoice_number": "invoice number",
            "invoice_date": "invoice date",
            "po_number": "PO number",
            "total_amount": "invoice total",
        }
        detail_parts = []
        if missing_fields:
            readable = [friendly_names.get(f, f) for f in missing_fields]
            detail_parts.append(f"Missing required invoice details: {', '.join(readable)}")
        if po_number_ext and not matched_po:
            detail_parts.append(f"Purchase order '{po_number_ext}' was not found in open POs")
        if suggested_po:
            detail_parts.append(
                f"Suggested matching PO: {suggested_po['po_number']} (${d(suggested_po['po_total']):,.2f} — {suggested_po['description']})"
            )
        if triage["pdf_type"] == "SCANNED_IMAGE_PDF":
            detail_parts.append("Scanned document requires review")
        poka_checks.append(
            {
                "gate": "PO & Required Details Check",
                "status": "FAIL",
                "defect_code": "MISSING_PO_OR_FIELDS",
                "detail": ". ".join(detail_parts) + "." if detail_parts else "Required invoice fields are incomplete.",
            }
        )
    elif low_conf_fields:
        poka_checks.append(
            {
                "gate": "PO & Required Details Check",
                "status": "WARN",
                "defect_code": None,
                "detail": f"All required fields found, though document clarity is below {min_conf:.0%} on: {', '.join(low_conf_fields)}.",
            }
        )
    else:
        poka_checks.append(
            {
                "gate": "PO & Required Details Check",
                "status": "PASS",
                "defect_code": None,
                "detail": f"Purchase order {matched_po['po_number']} and all required invoice details are present.",
            }
        )

    # --- Gate 5: Cumulative Split-PO Cap ---
    previously_billed = Decimal("0.00")
    cumulative_billed = total_amount
    remaining_po_balance: Optional[Decimal] = None
    po_expected_amount: Optional[Decimal] = None
    variance_amount = Decimal("0.00")
    variance_pct = Decimal("0.00")
    is_partial_po = False

    if duplicate_of_run_id:
        poka_checks.append(
            {
                "gate": "Purchase Order Balance Check",
                "status": "WARN",
                "defect_code": None,
                "detail": f"Skipped PO balance check because this invoice duplicates {duplicate_of_run_id}.",
            }
        )
        poka_checks.append(
            {
                "gate": "Price Tolerance & Approval Limit",
                "status": "WARN",
                "defect_code": None,
                "detail": "Skipped price tolerance check for duplicate invoice.",
            }
        )
    elif matched_po:
        po_total = d(matched_po["po_total"])
        po_expected_amount = po_total
        previously_billed = get_po_previously_billed(conn, matched_po["po_number"])
        cumulative_billed = (previously_billed + total_amount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        po_cap = (po_total * (Decimal("1") + tolerance_pct / Decimal("100"))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        remaining_po_balance = max(Decimal("0.00"), (po_total - cumulative_billed).quantize(Decimal("0.01")))

        # Check PO vendor ownership mismatch
        if matched_vendor and matched_po["vendor_id"] != matched_vendor["id"]:
            defect_codes.append("MISSING_PO_OR_FIELDS")
            poka_checks.append(
                {
                    "gate": "Purchase Order Balance Check",
                    "status": "FAIL",
                    "defect_code": "MISSING_PO_OR_FIELDS",
                    "detail": f"PO {matched_po['po_number']} belongs to {matched_po['vendor_name']}, not {matched_vendor['name']}.",
                }
            )
            poka_checks.append(
                {
                    "gate": "Price Tolerance & Approval Limit",
                    "status": "WARN",
                    "defect_code": None,
                    "detail": "Skipped price check because the PO belongs to a different vendor.",
                }
            )
        elif previously_billed > Decimal("0.00"):
            # Subsequent split-PO invoice
            if cumulative_billed > po_cap:
                defect_codes.append("SPLIT_PO_OVERCAP")
                variance_amount = (cumulative_billed - po_total).quantize(Decimal("0.01"))
                variance_pct = ((variance_amount / po_total) * Decimal("100")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                poka_checks.append(
                    {
                        "gate": "Purchase Order Balance Check",
                        "status": "FAIL",
                        "defect_code": "SPLIT_PO_OVERCAP",
                        "detail": f"Previously billed (${previously_billed:,.2f}) plus this invoice (${total_amount:,.2f}) equals ${cumulative_billed:,.2f}, exceeding PO {matched_po['po_number']} limit of ${po_total:,.2f} by ${variance_amount:,.2f}.",
                    }
                )
            else:
                is_partial_po = cumulative_billed < po_total
                variance_amount = Decimal("0.00")
                variance_pct = Decimal("0.00")
                poka_checks.append(
                    {
                        "gate": "Purchase Order Balance Check",
                        "status": "PASS",
                        "defect_code": None,
                        "detail": f"Combined billing (${previously_billed:,.2f} + ${total_amount:,.2f} = ${cumulative_billed:,.2f}) stays within PO {matched_po['po_number']} (${po_total:,.2f}), leaving ${remaining_po_balance:,.2f}.",
                    }
                )
        else:
            # First invoice against this PO
            # Partial milestone billing if significantly below PO total (< 95%)
            if total_amount < (po_total * Decimal("0.95")):
                is_partial_po = True
                variance_amount = Decimal("0.00")
                variance_pct = Decimal("0.00")
                poka_checks.append(
                    {
                        "gate": "Purchase Order Balance Check",
                        "status": "PASS",
                        "defect_code": None,
                        "detail": f"Partial billing of ${total_amount:,.2f} against PO {matched_po['po_number']} (${po_total:,.2f}) leaves ${remaining_po_balance:,.2f} remaining.",
                    }
                )
            else:
                poka_checks.append(
                    {
                        "gate": "Purchase Order Balance Check",
                        "status": "PASS",
                        "defect_code": None,
                        "detail": f"Invoice total (${cumulative_billed:,.2f}) is within authorized PO {matched_po['po_number']} (${po_total:,.2f}).",
                    }
                )

        # --- Gate 6: Price Variance Tolerance & Auto-Approve Dollar Cap ---
        if len(poka_checks) < 6:
            if not is_partial_po and previously_billed == Decimal("0.00"):
                variance_amount = (total_amount - po_total).quantize(Decimal("0.01"))
                variance_pct = ((variance_amount / po_total) * Decimal("100")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )

            if "SPLIT_PO_OVERCAP" in defect_codes:
                poka_checks.append(
                    {
                        "gate": "Price Tolerance & Approval Limit",
                        "status": "FAIL",
                        "defect_code": "SPLIT_PO_OVERCAP",
                        "detail": f"Combined billing exceeds the authorized PO amount by +{variance_pct}% (+${variance_amount:,.2f}).",
                    }
                )
            elif abs(variance_pct) > tolerance_pct and not is_partial_po:
                defect_codes.append("TOLERANCE_BREACH")
                poka_checks.append(
                    {
                        "gate": "Price Tolerance & Approval Limit",
                        "status": "FAIL",
                        "defect_code": "TOLERANCE_BREACH",
                        "detail": f"Invoice exceeds the PO amount by {variance_pct:+}% (${variance_amount:+,.2f}), above the ±{tolerance_pct}% policy allowance.",
                    }
                )
            elif total_amount > auto_approve_cap:
                defect_codes.append("HIGH_VALUE_APPROVAL_REQUIRED")
                poka_checks.append(
                    {
                        "gate": "Price Tolerance & Approval Limit",
                        "status": "FAIL",
                        "defect_code": "HIGH_VALUE_APPROVAL_REQUIRED",
                        "detail": f"Invoice total (${total_amount:,.2f}) exceeds the ${auto_approve_cap:,.2f} automatic approval limit.",
                    }
                )
            elif variance_amount != Decimal("0.00"):
                poka_checks.append(
                    {
                        "gate": "Price Tolerance & Approval Limit",
                        "status": "PASS",
                        "defect_code": None,
                        "detail": f"Price difference of {variance_pct:+}% (${variance_amount:+,.2f}) is within the ±{tolerance_pct}% policy allowance.",
                    }
                )
            else:
                poka_checks.append(
                    {
                        "gate": "Price Tolerance & Approval Limit",
                        "status": "PASS",
                        "defect_code": None,
                        "detail": f"Invoice price matches the purchase order and is under the ${auto_approve_cap:,.2f} auto-approval limit.",
                    }
                )
    else:
        # No matched PO
        poka_checks.append(
            {
                "gate": "Purchase Order Balance Check",
                "status": "WARN",
                "defect_code": None,
                "detail": "Skipped PO balance check because no matching purchase order was found.",
            }
        )
        poka_checks.append(
            {
                "gate": "Price Tolerance & Approval Limit",
                "status": "WARN",
                "defect_code": None,
                "detail": "Skipped price tolerance check pending purchase order assignment.",
            }
        )

    # --- Determine Final Verdict & Badge ---
    # Priority: REJECTED gates (UNAPPROVED_VENDOR, DUPLICATE_INVOICE) > NEEDS_REVIEW gates > APPROVED
    if "UNAPPROVED_VENDOR" in defect_codes:
        status = "REJECTED"
        primary_defect = "UNAPPROVED_VENDOR"
        decision_badge = "REJECTED — UNAPPROVED VENDOR"
    elif "DUPLICATE_INVOICE" in defect_codes:
        status = "REJECTED"
        primary_defect = "DUPLICATE_INVOICE"
        decision_badge = "REJECTED — DUPLICATE INVOICE"
    elif defect_codes:
        status = "NEEDS_REVIEW"
        # Pick highest-signal primary defect for Pareto classification
        priority_order = [
            "SPLIT_PO_OVERCAP",
            "TOLERANCE_BREACH",
            "MISSING_PO_OR_FIELDS",
            "MATH_DISCREPANCY",
            "HIGH_VALUE_APPROVAL_REQUIRED",
        ]
        primary_defect = next((c for c in priority_order if c in defect_codes), defect_codes[0])
        label_map = {
            "SPLIT_PO_OVERCAP": "NEEDS REVIEW — SPLIT-PO OVERCAP",
            "TOLERANCE_BREACH": "NEEDS REVIEW — TOLERANCE BREACH",
            "MISSING_PO_OR_FIELDS": "NEEDS REVIEW — MISSING PO / FIELDS",
            "MATH_DISCREPANCY": "NEEDS REVIEW — MATH DISCREPANCY",
            "HIGH_VALUE_APPROVAL_REQUIRED": "NEEDS REVIEW — HIGH VALUE CAP",
        }
        decision_badge = label_map.get(primary_defect, "NEEDS HUMAN REVIEW")
    else:
        status = "APPROVED"
        primary_defect = None
        if is_partial_po:
            decision_badge = f"APPROVED — PARTIAL PO (${remaining_po_balance:,.2f} REMAINING)"
        elif variance_amount != Decimal("0.00"):
            decision_badge = f"APPROVED — WITHIN ±{tolerance_pct}% TOLERANCE"
        else:
            decision_badge = "AUTO-APPROVED"

    return {
        "status": status,
        "decision_badge": decision_badge,
        "primary_defect_code": primary_defect,
        "defect_codes": defect_codes,
        "matched_vendor": matched_vendor,
        "vendor_status": vendor_status,
        "duplicate_of_run_id": duplicate_of_run_id,
        "matched_po": matched_po,
        "suggested_po": suggested_po,
        "po_expected_amount": d_float(po_expected_amount) if po_expected_amount is not None else None,
        "previously_billed": d_float(previously_billed),
        "cumulative_billed": d_float(cumulative_billed),
        "remaining_po_balance": d_float(remaining_po_balance) if remaining_po_balance is not None else None,
        "variance_amount": d_float(variance_amount),
        "variance_pct": float(variance_pct),
        "is_partial_po": is_partial_po,
        "poka_yoke_checks": poka_checks,
        "policy": policy,
    }


def compute_six_sigma_metrics(conn: Any) -> Dict[str, Any]:
    policy = row_to_dict(conn.execute("SELECT * FROM policy_config WHERE id = 1").fetchone())
    manual_baseline_s = int(policy.get("manual_baseline_seconds", 720))
    tolerance_pct = float(policy.get("tolerance_pct", 2.0))

    raw_runs = conn.execute("SELECT * FROM invoice_runs ORDER BY created_at ASC").fetchall()
    runs = [parse_run_row(r) for r in raw_runs]
    total_runs = len(runs)

    approved_runs = [r for r in runs if r["status"] == "APPROVED"]
    # First-Pass Yield tracks invoices approved cleanly on first pass without requiring HITL override
    clean_first_pass = [r for r in approved_runs if not r.get("hitl_action")]
    review_runs = [r for r in runs if r["status"] == "NEEDS_REVIEW"]
    rejected_runs = [r for r in runs if r["status"] == "REJECTED"]

    fpy_pct = round((len(clean_first_pass) / total_runs) * 100, 1) if total_runs else 0.0
    auto_approval_rate = round((len(approved_runs) / total_runs) * 100, 1) if total_runs else 0.0
    defect_rate_pct = round(((len(review_runs) + len(rejected_runs)) / total_runs) * 100, 1) if total_runs else 0.0

    # Processing time & cycle time reduction
    avg_ms = (
        round(sum(r["processing_time_ms"] for r in runs) / total_runs, 0)
        if total_runs
        else 0.0
    )
    avg_sec = round(avg_ms / 1000.0, 2)
    if total_runs and avg_sec > 0:
        cycle_reduction_pct = round(max(0.0, ((manual_baseline_s - avg_sec) / manual_baseline_s) * 100), 2)
        hours_saved_per_1000 = round(((manual_baseline_s - avg_sec) * 1000) / 3600.0, 1)
    else:
        cycle_reduction_pct = 0.0
        hours_saved_per_1000 = 0.0

    # Total value processed & COPQ prevented ($)
    total_value_processed = Decimal("0.00")
    copq_prevented = Decimal("0.00")
    failed_ctq_count = 0
    total_ctq_opportunities = total_runs * 6  # 6 Poka-Yoke gates per invoice

    defect_counts: Dict[str, Dict[str, Any]] = {}
    defect_labels = {
        "TOLERANCE_BREACH": "Tolerance Breach",
        "MISSING_PO_OR_FIELDS": "Missing PO / Fields",
        "DUPLICATE_INVOICE": "Duplicate Invoice",
        "SPLIT_PO_OVERCAP": "Split-PO Overcap",
        "UNAPPROVED_VENDOR": "Unapproved Vendor",
        "MATH_DISCREPANCY": "Math Discrepancy",
        "HIGH_VALUE_APPROVAL_REQUIRED": "High-Value Cap",
    }

    for r in runs:
        amt = d(r["total_amount"])
        total_value_processed += amt

        checks = r.get("poka_yoke_checks") or []
        for c in checks:
            if c.get("status") == "FAIL":
                failed_ctq_count += 1

        if r["status"] == "REJECTED":
            copq_prevented += amt
        elif r["status"] == "NEEDS_REVIEW":
            var_amt = d(r.get("variance_amount", 0))
            if var_amt > Decimal("0.00"):
                copq_prevented += var_amt
            elif r.get("primary_defect_code") == "MISSING_PO_OR_FIELDS":
                # Unmatched / unverified invoice held before payout
                copq_prevented += Decimal("0.00")

        p_code = r.get("primary_defect_code")
        if r["status"] != "APPROVED" and p_code:
            entry = defect_counts.setdefault(
                p_code,
                {
                    "code": p_code,
                    "label": defect_labels.get(p_code, p_code.replace("_", " ").title()),
                    "count": 0,
                    "exposure_amount": 0.0,
                },
            )
            entry["count"] += 1
            entry["exposure_amount"] = round(entry["exposure_amount"] + float(amt), 2)

    # Pareto sorting + cumulative percentage
    pareto_items = sorted(defect_counts.values(), key=lambda x: x["count"], reverse=True)
    total_defects = sum(item["count"] for item in pareto_items)
    running_count = 0
    for item in pareto_items:
        running_count += item["count"]
        item["pct"] = round((item["count"] / total_defects) * 100, 1) if total_defects else 0.0
        item["cumulative_pct"] = round((running_count / total_defects) * 100, 1) if total_defects else 0.0

    # DPMO & Process Sigma Level (with 1.5 sigma shift standard lookup)
    dpmo = round((failed_ctq_count / total_ctq_opportunities) * 1_000_000, 0) if total_ctq_opportunities else 0.0
    sigma_level = _dpmo_to_sigma(dpmo) if total_runs > 0 else 0.0

    # SPC Variance Control Chart series (PO-matched non-rejected invoices)
    spc_points = []
    for idx, r in enumerate(runs, start=1):
        if r.get("matched_po_number") and r.get("status") != "REJECTED":
            spc_points.append(
                {
                    "index": idx,
                    "run_id": r["id"],
                    "invoice_number": r.get("invoice_number") or r["filename"],
                    "vendor": r.get("matched_vendor_name") or r.get("vendor_name_extracted") or "Unknown",
                    "po_number": r["matched_po_number"],
                    "variance_pct": round(float(r.get("variance_pct") or 0.0), 2),
                    "ucl": tolerance_pct,
                    "lcl": -tolerance_pct,
                    "status": r["status"],
                    "out_of_control": abs(float(r.get("variance_pct") or 0.0)) > tolerance_pct,
                }
            )

    return {
        "total_runs": total_runs,
        "approved_count": len(approved_runs),
        "clean_first_pass_count": len(clean_first_pass),
        "needs_review_count": len(review_runs),
        "rejected_count": len(rejected_runs),
        "fpy_pct": fpy_pct,
        "auto_approval_rate_pct": auto_approval_rate,
        "defect_rate_pct": defect_rate_pct,
        "avg_processing_ms": avg_ms,
        "avg_processing_sec": avg_sec,
        "manual_baseline_sec": manual_baseline_s,
        "cycle_time_reduction_pct": cycle_reduction_pct,
        "hours_saved_per_1000": hours_saved_per_1000,
        "total_value_processed": d_float(total_value_processed),
        "copq_prevented": d_float(copq_prevented),
        "dpmo": dpmo,
        "sigma_level": sigma_level,
        "low_sample_size": total_runs < 30,
        "failed_ctq_count": failed_ctq_count,
        "total_ctq_opportunities": total_ctq_opportunities,
        "tolerance_pct": tolerance_pct,
        "pareto": pareto_items,
        "spc_series": spc_points,
    }


def _dpmo_to_sigma(dpmo: float) -> float:
    if dpmo <= 3.4:
        return 6.0
    if dpmo >= 933193:
        return 0.0
    # Standard Six Sigma table with 1.5 sigma shift interpolation
    table = [
        (3.4, 6.0),
        (233, 5.0),
        (1350, 4.5),
        (6210, 4.0),
        (22750, 3.5),
        (66807, 3.0),
        (158655, 2.5),
        (308538, 2.0),
        (500000, 1.5),
        (691462, 1.0),
        (841345, 0.5),
        (933193, 0.0),
    ]
    for i in range(len(table) - 1):
        d1, s1 = table[i]
        d2, s2 = table[i + 1]
        if d1 <= dpmo <= d2:
            ratio = (dpmo - d1) / (d2 - d1)
            return round(s1 + ratio * (s2 - s1), 2)
    return 1.5
