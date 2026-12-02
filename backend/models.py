from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class PolicyUpdate(BaseModel):
    tolerance_pct: Optional[float] = Field(None, ge=0.0, le=50.0)
    auto_approve_cap: Optional[float] = Field(None, ge=0.0)
    duplicate_window_days: Optional[int] = Field(None, ge=0, le=90)
    math_tolerance_dollars: Optional[float] = Field(None, ge=0.0, le=10.0)
    require_explicit_po: Optional[bool] = None
    min_confidence_threshold: Optional[float] = Field(None, ge=0.1, le=1.0)
    manual_baseline_seconds: Optional[int] = Field(None, ge=60, le=3600)


class VendorCreate(BaseModel):
    id: Optional[str] = None
    name: str = Field(..., min_length=2)
    tax_id: str = Field(..., min_length=2)
    email: str = Field(..., min_length=3)
    status: str = Field(default="ACTIVE", pattern="^(ACTIVE|SUSPENDED|UNAPPROVED)$")
    category: str = Field(default="General")
    payment_terms: str = Field(default="Net 30")


class VendorStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(ACTIVE|SUSPENDED|UNAPPROVED)$")


class PurchaseOrderCreate(BaseModel):
    po_number: str = Field(..., min_length=3)
    vendor_id: str
    description: str
    po_total: float = Field(..., gt=0.0)
    currency: str = Field(default="USD")
    expected_items: List[str] = Field(default_factory=list)


class HITLActionRequest(BaseModel):
    action: str = Field(..., pattern="^(APPROVE_OVERRIDE|REJECT)$")
    reviewer: str = Field(default="Finance Controller")
    note: str = Field(default="")


class ApiKeyTestUpdateRequest(BaseModel):
    api_key: Optional[str] = None
    save_to_env: bool = True
