import io
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from pypdf import PdfReader

ENV_PATH = Path(__file__).resolve().parent / ".env"

# Cache models that returned 404 NOT_FOUND so we skip them immediately on subsequent calls
_RETIRED_MODELS: Set[str] = set()
# Cache discovered generateContent models per API key for 5 minutes
_DISCOVERED_CACHE: Dict[str, Tuple[float, List[str]]] = {}


class QuotaExhaustedError(RuntimeError):
    """Raised when Gemini models fail due to 429 RESOURCE_EXHAUSTED / quota limits."""


class ExtractedLineItem(BaseModel):
    description: str = ""
    qty: float = 1.0
    unit_price: float = 0.0
    line_total: float = 0.0
    is_bundled: bool = False


class FieldConfidence(BaseModel):
    vendor_name: float = Field(default=0.0, ge=0.0, le=1.0)
    invoice_number: float = Field(default=0.0, ge=0.0, le=1.0)
    invoice_date: float = Field(default=0.0, ge=0.0, le=1.0)
    po_number: float = Field(default=0.0, ge=0.0, le=1.0)
    total_amount: float = Field(default=0.0, ge=0.0, le=1.0)
    line_items: float = Field(default=0.0, ge=0.0, le=1.0)


class InvoiceExtractionResult(BaseModel):
    vendor_name: Optional[str] = None
    vendor_tax_id: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    po_number: Optional[str] = None
    currency: str = "USD"
    subtotal: float = 0.0
    tax_amount: float = 0.0
    shipping_or_other: float = 0.0
    total_amount: float = 0.0
    tax_mode: str = "missing"  # separated | embedded | missing
    line_items: List[ExtractedLineItem] = Field(default_factory=list)
    field_confidence: FieldConfidence = Field(default_factory=FieldConfidence)
    extraction_notes: str = ""
    executive_summary: str = ""


def get_api_key() -> str:
    if ENV_PATH.exists():
        load_dotenv(ENV_PATH, override=True)
    return os.getenv("GEMINI_API_KEY", "").strip()


def get_models() -> Tuple[str, str]:
    if ENV_PATH.exists():
        load_dotenv(ENV_PATH, override=True)
    primary = os.getenv("GEMINI_PRIMARY_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    fallback = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    return primary, fallback


def mask_api_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 10:
        return "*" * len(key)
    return f"{key[:6]}...{key[-4:]}"


def update_env_api_key(new_key: str) -> None:
    clean_key = new_key.strip()
    lines: List[str] = []
    if ENV_PATH.exists():
        lines = ENV_PATH.read_text(encoding="utf-8").splitlines()
    found = False
    new_lines: List[str] = []
    for line in lines:
        if line.startswith("GEMINI_API_KEY="):
            new_lines.append(f"GEMINI_API_KEY={clean_key}")
            found = True
        else:
            new_lines.append(line)
    if not found:
        new_lines.insert(0, f"GEMINI_API_KEY={clean_key}")
    ENV_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    os.environ["GEMINI_API_KEY"] = clean_key
    _RETIRED_MODELS.clear()
    _DISCOVERED_CACHE.clear()


def _create_client(api_key: Optional[str] = None) -> genai.Client:
    key = (api_key or get_api_key()).strip()
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not configured in backend/.env")
    # Single attempt per model so 404/429 immediately skips to the next model
    return genai.Client(
        api_key=key,
        http_options=types.HttpOptions(
            timeout=12000,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


def _discover_available_models(client: genai.Client, key: str) -> Optional[Set[str]]:
    now = time.time()
    cached = _DISCOVERED_CACHE.get(key)
    if cached and (now - cached[0]) < 300:
        return set(cached[1])
    try:
        names: List[str] = []
        for m in client.models.list():
            actions = getattr(m, "supported_actions", None) or []
            if "generateContent" in actions:
                short_name = (m.name or "").replace("models/", "").strip()
                if short_name:
                    names.append(short_name)
        if names:
            _DISCOVERED_CACHE[key] = (now, names)
            return set(names)
    except Exception:
        pass
    return None


def _build_fallback_chain(client: genai.Client, key: str) -> List[str]:
    primary, fallback = get_models()
    preferred = [
        primary,
        fallback,
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-3.6-flash",
        "gemini-3.5-flash",
    ]
    discovered = _discover_available_models(client, key)
    chain: List[str] = []
    for m in preferred:
        if not m or m in chain or m in _RETIRED_MODELS:
            continue
        if discovered is not None and m not in discovered:
            continue
        chain.append(m)
    # Safety: if discovered filtered everything out, try non-retired preferred models directly
    if not chain:
        chain = [m for m in preferred if m and m not in _RETIRED_MODELS]
    return chain


def _is_404_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return "404" in msg or "NOT_FOUND" in msg or "NO LONGER AVAILABLE" in msg


def _is_429_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return "429" in msg or "RESOURCE_EXHAUSTED" in msg or "QUOTA" in msg


def _call_with_fallback(
    contents: Any,
    config: types.GenerateContentConfig,
    api_key: Optional[str] = None,
) -> Tuple[Any, str]:
    key = (api_key or get_api_key()).strip()
    client = _create_client(api_key=key)
    models_to_try = _build_fallback_chain(client, key)
    last_error: Optional[Exception] = None
    saw_quota_429 = False

    for model_name in models_to_try:
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
            return resp, model_name
        except Exception as exc:
            last_error = exc
            if _is_404_error(exc):
                _RETIRED_MODELS.add(model_name)
                continue
            if _is_429_error(exc):
                saw_quota_429 = True
                continue
            # 503/504/transient: advance immediately to next model
            continue

    if saw_quota_429:
        raise QuotaExhaustedError(f"All Gemini models hit 429 quota limits ({models_to_try}): {last_error}")
    raise RuntimeError(f"Gemini API call failed across models {models_to_try}: {last_error}")


def test_gemini_connection(api_key: Optional[str] = None) -> Dict[str, Any]:
    try:
        resp, model_used = _call_with_fallback(
            contents="ok",
            config=types.GenerateContentConfig(
                max_output_tokens=8,
                temperature=0.0,
            ),
            api_key=api_key,
        )
        return {
            "connected": True,
            "model_used": model_used,
            "response": {"reply": (resp.text or "").strip()},
            "masked_key": mask_api_key((api_key or get_api_key()).strip()),
        }
    except Exception as exc:
        return {
            "connected": False,
            "error": str(exc),
            "masked_key": mask_api_key((api_key or get_api_key()).strip()),
        }


EXTRACTION_PROMPT = """You are a senior Accounts Payable multimodal document extraction engine.
Inspect the attached vendor invoice PDF (which may be a clean digital PDF or a noisy/skewed scanned image PDF).

Extract ALL invoice fields accurately and return ONLY valid JSON matching the schema.
Rules:
1. Never invent or guess a PO number, invoice number, or invoice date if it is absent from the document. Return null for any missing field and set its confidence score near 0.0.
2. NEVER infer, invent, or fabricate a `shipping_or_other`, `tax_amount`, or `subtotal` value just to make numbers add up to `total_amount`. Only populate `shipping_or_other` if an explicit shipping, freight, fuel surcharge, or handling fee line appears on the document; otherwise set `shipping_or_other` to 0.0. Copy printed `subtotal`, `tax_amount`, and `total_amount` verbatim even if they do not reconcile mathematically.
3. Normalize dates to ISO YYYY-MM-DD format if clearly readable, otherwise null.
4. Extract numeric dollar fields cleanly as numbers (no currency symbols or commas).
5. Set `tax_mode` to:
   - "separated" if tax is explicitly broken out as a separate line/amount,
   - "embedded" if tax is noted as included/embedded in line prices,
   - "missing" if no tax information appears.
6. For `line_items`, set `is_bundled` to true if a line item bundles multiple deliverables or services into a single lump sum.
7. Set `field_confidence` (0.0 to 1.0) honestly reflecting legibility and certainty for each key field.
8. Summarize any scan quality issues, missing fields, bundled lines, or surcharges in `extraction_notes`.
9. In `executive_summary`, write 1–2 plain-English sentences for a Finance Director summarizing who billed what, the total amount, PO reference, and any notable surcharges, bundling, or missing details observed on the invoice.
"""


def _parse_money(text_fragment: str) -> float:
    matches = re.findall(r"\$([0-9,]+\.\d{2})", text_fragment)
    if not matches:
        return 0.0
    return float(matches[-1].replace(",", ""))


def _local_pypdf_extract(pdf_bytes: bytes, filename: str, reason: str) -> Tuple[Dict[str, Any], str]:
    """Deterministic local pypdf parser used gracefully when all Gemini models hit 429 quota limits."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    raw_pages = [page.extract_text() or "" for page in reader.pages]
    full_text = "\n".join(raw_pages).strip()
    lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]

    # Scanned image PDF (no extractable text layer)
    if len(full_text) < 25:
        out = InvoiceExtractionResult(
            vendor_name=None,
            invoice_number=None,
            invoice_date=None,
            po_number=None,
            total_amount=0.0,
            tax_mode="missing",
            extraction_notes="Scanned image PDF with 0 extractable text chars; AI quota unavailable for Vision OCR.",
            executive_summary=(
                f"Document {filename} is a scanned image PDF requiring manual review because automated OCR was paused due to API quota limits."
            ),
        ).model_dump()
        out["extraction_mode"] = "Local Fallback (API Quota Limit)"
        out["fallback_reason"] = reason
        return out, "local-pypdf-fallback"

    # Vendor name from top header line
    first_line = lines[0] if lines else ""
    vendor_name = re.split(r"\s*[—|·]\s*(?:REVISED|Tax ID|Second)", first_line, maxsplit=1, flags=re.I)[0].strip()
    if vendor_name.upper().startswith("COMMERCIAL INVOICE"):
        vendor_name = lines[1] if len(lines) > 1 else vendor_name
    # Preserve clean capitalization if all-caps header
    if vendor_name.isupper():
        vendor_name = vendor_name.title()

    tax_id_m = re.search(r"(TAX-[A-Z0-9-]+)", full_text, re.I)
    vendor_tax_id = tax_id_m.group(1).upper() if tax_id_m else None

    inv_m = re.search(
        r"(?:INVOICE\s*#|INVOICE\s*NUMBER|INVOICE\s*NO\.?|COMMERCIAL\s*INVOICE\s*#)\s*[:#]?\s*([A-Z0-9-]+)",
        full_text,
        re.I,
    )
    invoice_number = inv_m.group(1).strip() if inv_m else None

    inv_date_m = re.search(r"(?:INVOICE\s*DATE|ISSUE\s*DATE)\s*[:#]?\s*(\d{4}-\d{2}-\d{2})", full_text, re.I)
    invoice_date = inv_date_m.group(1) if inv_date_m else None

    due_date_m = re.search(r"(?:DUE\s*DATE|Due)\s*[:#]?\s*(\d{4}-\d{2}-\d{2})", full_text, re.I)
    due_date = due_date_m.group(1) if due_date_m else None

    po_m = re.search(
        r"(?:PO\s*NUMBER|REFERENCE\s*PO|PURCHASE\s*ORDER)\s*[:#]?\s*([A-Z0-9-]+)",
        full_text,
        re.I,
    )
    po_number = po_m.group(1).strip().upper() if po_m else None
    if po_number in {"NOT", "NONE", "N/A", "MISSING"}:
        po_number = None

    subtotal = 0.0
    tax_amount = 0.0
    shipping_or_other = 0.0
    total_amount = 0.0
    tax_mode = "missing"
    line_items: List[Dict[str, Any]] = []

    for ln in lines:
        low = ln.lower()
        if any(k in low for k in ["total due", "invoice total", "amount due", "milestone 1 total", "milestone 2 total", "immediate wire total"]):
            val = _parse_money(ln)
            if val > 0:
                total_amount = val
        elif "subtotal" in low:
            subtotal = _parse_money(ln)
        elif "tax" in low and "$" in ln and "tax id" not in low:
            tax_amount = _parse_money(ln)
            tax_mode = "separated" if tax_amount > 0 or "exempt" in low else tax_mode
        elif any(k in low for k in ["surcharge", "shipping", "freight & port"]) and "$" in ln:
            shipping_or_other = _parse_money(ln)
        else:
            # Try line item pattern: description qty $unit $total
            m_li = re.match(r"^(.+?)\s+(\d+(?:\.\d+)?)\s+\$([0-9,]+\.\d{2})\s+\$([0-9,]+\.\d{2})$", ln)
            if m_li:
                desc, qty_s, unit_s, tot_s = m_li.groups()
                line_items.append(
                    {
                        "description": desc.strip(),
                        "qty": float(qty_s),
                        "unit_price": float(unit_s.replace(",", "")),
                        "line_total": float(tot_s.replace(",", "")),
                        "is_bundled": "bundled" in desc.lower(),
                    }
                )

    if total_amount == 0.0 and subtotal > 0:
        total_amount = round(subtotal + tax_amount + shipping_or_other, 2)
    if subtotal == 0.0 and total_amount > 0 and tax_amount == 0.0 and shipping_or_other == 0.0:
        subtotal = total_amount

    conf = FieldConfidence(
        vendor_name=0.95 if vendor_name else 0.0,
        invoice_number=0.95 if invoice_number else 0.0,
        invoice_date=0.95 if invoice_date else 0.0,
        po_number=0.95 if po_number else 0.0,
        total_amount=0.95 if total_amount > 0 else 0.0,
        line_items=0.90 if line_items else 0.70,
    )

    out = InvoiceExtractionResult(
        vendor_name=vendor_name or None,
        vendor_tax_id=vendor_tax_id,
        invoice_number=invoice_number,
        invoice_date=invoice_date,
        due_date=due_date,
        po_number=po_number,
        currency="USD",
        subtotal=subtotal,
        tax_amount=tax_amount,
        shipping_or_other=shipping_or_other,
        total_amount=total_amount,
        tax_mode=tax_mode,
        line_items=[ExtractedLineItem(**li) for li in line_items],
        field_confidence=conf,
        extraction_notes="Extracted via local PDF text parser (Gemini API quota fallback active).",
        executive_summary=(
            f"Invoice {invoice_number or 'N/A'} from {vendor_name or 'Unknown Vendor'} for "
            f"${total_amount:,.2f} (PO: {po_number or 'Missing'}) was parsed locally."
        ),
    ).model_dump()
    out["extraction_mode"] = "Local Fallback (API Quota Limit)"
    out["fallback_reason"] = reason
    return out, "local-pypdf-fallback"


def extract_invoice_from_pdf(pdf_bytes: bytes, filename: str) -> Tuple[Dict[str, Any], str]:
    pdf_part = types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf")
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=InvoiceExtractionResult,
        temperature=0.0,
    )
    try:
        resp, model_used = _call_with_fallback(
            contents=[pdf_part, f"Filename: {filename}\n\n{EXTRACTION_PROMPT}"],
            config=config,
        )
        raw_text = (resp.text or "").strip()
        if raw_text.startswith("```"):
            raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.DOTALL).strip()
        parsed = InvoiceExtractionResult.model_validate_json(raw_text)
        out = parsed.model_dump()
        out["extraction_mode"] = "Gemini Multimodal AI"
        return out, model_used
    except QuotaExhaustedError as exc:
        return _local_pypdf_extract(pdf_bytes, filename, reason=str(exc))


def generate_executive_decision_narrative(
    run_context: Dict[str, Any],
) -> Tuple[Dict[str, Optional[str]], str]:
    """Compose final executive summary and vendor email deterministically (0 extra API calls)."""
    status = run_context.get("status")
    needs_email = status in ("NEEDS_REVIEW", "REJECTED")
    ai_doc_summary = (run_context.get("ai_executive_summary") or "").strip()
    policy_summary = (run_context.get("fallback_summary") or f"Invoice evaluated with status {status}.").strip()

    if ai_doc_summary and ai_doc_summary.lower() not in policy_summary.lower():
        combined_summary = f"{policy_summary} {ai_doc_summary}"
    else:
        combined_summary = policy_summary

    return {
        "executive_summary": combined_summary,
        "vendor_email_subject": run_context.get("fallback_email_subject") if needs_email else None,
        "vendor_email_body": run_context.get("fallback_email_body") if needs_email else None,
    }, "single-call-deterministic"
