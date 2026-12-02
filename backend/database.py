import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path(__file__).resolve().parent / "ap_system.db"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_name(value: Optional[str]) -> str:
    if not value:
        return ""
    cleaned = re.sub(r"[^a-z0-9\s]", " ", value.lower())
    # Remove common legal suffixes for resilient matching while preserving core identity
    tokens = [
        t
        for t in cleaned.split()
        if t not in {"inc", "incorporated", "llc", "ltd", "limited", "corp", "corporation", "co"}
    ]
    return " ".join(tokens).strip()


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS vendors (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                normalized_name TEXT NOT NULL,
                tax_id TEXT NOT NULL,
                email TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'ACTIVE',
                category TEXT NOT NULL,
                payment_terms TEXT NOT NULL DEFAULT 'Net 30',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS purchase_orders (
                po_number TEXT PRIMARY KEY,
                vendor_id TEXT NOT NULL,
                vendor_name TEXT NOT NULL,
                description TEXT NOT NULL,
                po_total REAL NOT NULL,
                billed_amount REAL NOT NULL DEFAULT 0.0,
                currency TEXT NOT NULL DEFAULT 'USD',
                status TEXT NOT NULL DEFAULT 'OPEN',
                expected_items_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                FOREIGN KEY (vendor_id) REFERENCES vendors(id)
            );

            CREATE TABLE IF NOT EXISTS policy_config (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                tolerance_pct REAL NOT NULL DEFAULT 2.0,
                auto_approve_cap REAL NOT NULL DEFAULT 25000.0,
                duplicate_window_days INTEGER NOT NULL DEFAULT 3,
                math_tolerance_dollars REAL NOT NULL DEFAULT 0.02,
                require_explicit_po INTEGER NOT NULL DEFAULT 1,
                min_confidence_threshold REAL NOT NULL DEFAULT 0.80,
                manual_baseline_seconds INTEGER NOT NULL DEFAULT 720,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS invoice_runs (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                file_size_bytes INTEGER NOT NULL,
                page_count INTEGER NOT NULL,
                pdf_type TEXT NOT NULL,
                text_char_count INTEGER NOT NULL DEFAULT 0,
                vendor_name_extracted TEXT,
                matched_vendor_id TEXT,
                matched_vendor_name TEXT,
                vendor_status TEXT,
                invoice_number TEXT,
                invoice_date TEXT,
                due_date TEXT,
                po_number_extracted TEXT,
                matched_po_number TEXT,
                suggested_po_number TEXT,
                currency TEXT DEFAULT 'USD',
                subtotal REAL DEFAULT 0.0,
                tax_amount REAL DEFAULT 0.0,
                shipping_or_other REAL DEFAULT 0.0,
                total_amount REAL DEFAULT 0.0,
                tax_mode TEXT,
                po_expected_amount REAL,
                previously_billed REAL DEFAULT 0.0,
                cumulative_billed REAL DEFAULT 0.0,
                remaining_po_balance REAL,
                variance_amount REAL DEFAULT 0.0,
                variance_pct REAL DEFAULT 0.0,
                status TEXT NOT NULL,
                decision_badge TEXT NOT NULL,
                primary_defect_code TEXT,
                defect_codes_json TEXT NOT NULL DEFAULT '[]',
                duplicate_of_run_id TEXT,
                extracted_json TEXT NOT NULL DEFAULT '{}',
                field_confidence_json TEXT NOT NULL DEFAULT '{}',
                line_items_json TEXT NOT NULL DEFAULT '[]',
                poka_yoke_checks_json TEXT NOT NULL DEFAULT '[]',
                stage_trace_json TEXT NOT NULL DEFAULT '[]',
                executive_summary TEXT NOT NULL DEFAULT '',
                vendor_email_subject TEXT,
                vendor_email_body TEXT,
                processing_time_ms INTEGER NOT NULL DEFAULT 0,
                ai_model_used TEXT,
                hitl_action TEXT,
                hitl_reviewer TEXT,
                hitl_note TEXT,
                hitl_timestamp TEXT,
                audit_trail_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            );
            """
        )
    seed_defaults()


def seed_defaults(force_reset: bool = False) -> None:
    now = utc_now_iso()
    with db_session() as conn:
        if force_reset:
            conn.execute("DELETE FROM invoice_runs;")
            conn.execute("DELETE FROM purchase_orders;")
            conn.execute("DELETE FROM vendors;")
            conn.execute("DELETE FROM policy_config;")

        # Seed policy config if empty
        row = conn.execute("SELECT id FROM policy_config WHERE id = 1").fetchone()
        if not row:
            conn.execute(
                """
                INSERT INTO policy_config (
                    id, tolerance_pct, auto_approve_cap, duplicate_window_days,
                    math_tolerance_dollars, require_explicit_po, min_confidence_threshold,
                    manual_baseline_seconds, updated_at
                ) VALUES (1, 2.0, 25000.0, 3, 0.02, 1, 0.80, 720, ?)
                """,
                (now,),
            )

        # Seed vendors if empty
        v_count = conn.execute("SELECT COUNT(*) AS c FROM vendors").fetchone()["c"]
        if v_count == 0:
            vendors = [
                (
                    "VEND-001",
                    "Apex Cloud Services Inc.",
                    normalize_name("Apex Cloud Services Inc."),
                    "TAX-US-8841201",
                    "billing@apexcloud.io",
                    "ACTIVE",
                    "Cloud Infrastructure",
                    "Net 30",
                    now,
                ),
                (
                    "VEND-002",
                    "Meridian Freight & Logistics",
                    normalize_name("Meridian Freight & Logistics"),
                    "TAX-US-4419082",
                    "ar@meridianfreight.com",
                    "ACTIVE",
                    "Freight & Shipping",
                    "Net 30",
                    now,
                ),
                (
                    "VEND-003",
                    "Vanguard Precision Hardware",
                    normalize_name("Vanguard Precision Hardware"),
                    "TAX-US-7731904",
                    "invoices@vanguardhardware.com",
                    "ACTIVE",
                    "Hardware & Equipment",
                    "Net 45",
                    now,
                ),
                (
                    "VEND-004",
                    "Stratos Enterprise Consulting",
                    normalize_name("Stratos Enterprise Consulting"),
                    "TAX-US-5520193",
                    "accounts@stratosconsult.com",
                    "ACTIVE",
                    "Advisory & Implementation",
                    "Net 30",
                    now,
                ),
                (
                    "VEND-005",
                    "Summit Office & Facilities Supply",
                    normalize_name("Summit Office & Facilities Supply"),
                    "TAX-US-3391045",
                    "billing@summitsupply.co",
                    "ACTIVE",
                    "Facilities & Supplies",
                    "Net 30",
                    now,
                ),
                (
                    "VEND-006",
                    "Obsidian Security Audits Ltd.",
                    normalize_name("Obsidian Security Audits Ltd."),
                    "TAX-US-9912041",
                    "finance@obsidiansec.io",
                    "SUSPENDED",
                    "Cybersecurity",
                    "Net 30",
                    now,
                ),
            ]
            conn.executemany(
                """
                INSERT INTO vendors (
                    id, name, normalized_name, tax_id, email, status, category, payment_terms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                vendors,
            )

        # Seed purchase orders if empty
        po_count = conn.execute("SELECT COUNT(*) AS c FROM purchase_orders").fetchone()["c"]
        if po_count == 0:
            pos = [
                (
                    "PO-2026-101",
                    "VEND-001",
                    "Apex Cloud Services Inc.",
                    "Q4 Production Kubernetes & GPU Cluster Hosting",
                    4800.00,
                    0.0,
                    "USD",
                    "OPEN",
                    json.dumps(
                        [
                            "Dedicated GPU Compute Nodes (4x)",
                            "Enterprise Managed Kubernetes Control Plane",
                            "High-Throughput Egress & Snapshot Backup",
                        ]
                    ),
                    now,
                ),
                (
                    "PO-2026-102",
                    "VEND-002",
                    "Meridian Freight & Logistics",
                    "East Coast Warehouse Palletized Freight",
                    5000.00,
                    0.0,
                    "USD",
                    "OPEN",
                    json.dumps(
                        [
                            "Dedicated LTL Freight Corridor - Route B",
                            "Climate-Controlled Pallet Handling",
                        ]
                    ),
                    now,
                ),
                (
                    "PO-2026-103",
                    "VEND-003",
                    "Vanguard Precision Hardware",
                    "Data Center Rack Switches & Fiber Transceivers",
                    8000.00,
                    0.0,
                    "USD",
                    "OPEN",
                    json.dumps(
                        [
                            "48-Port 25GbE Top-of-Rack Switch",
                            "QSFP28 Optical Transceiver Bundle",
                        ]
                    ),
                    now,
                ),
                (
                    "PO-2026-104",
                    "VEND-004",
                    "Stratos Enterprise Consulting",
                    "ERP & Six Sigma AP Workflow Architecture",
                    10000.00,
                    0.0,
                    "USD",
                    "OPEN",
                    json.dumps(
                        [
                            "Milestone 1: Discovery & Process Mapping",
                            "Milestone 2: Integration & UAT Sign-off",
                        ]
                    ),
                    now,
                ),
                (
                    "PO-2026-105",
                    "VEND-005",
                    "Summit Office & Facilities Supply",
                    "HQ Executive Ergonomic Workstations & Lighting",
                    3250.00,
                    0.0,
                    "USD",
                    "OPEN",
                    json.dumps(
                        [
                            "Ergonomic Task Chairs (5x)",
                            "Acoustic Desk Partition Panels",
                            "LED Task Lamp Units",
                        ]
                    ),
                    now,
                ),
            ]
            conn.executemany(
                """
                INSERT INTO purchase_orders (
                    po_number, vendor_id, vendor_name, description, po_total, billed_amount,
                    currency, status, expected_items_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                pos,
            )


def row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return dict(row) if row is not None else {}


def parse_run_row(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    json_fields = [
        ("defect_codes_json", "defect_codes", []),
        ("extracted_json", "extracted", {}),
        ("field_confidence_json", "field_confidence", {}),
        ("line_items_json", "line_items", []),
        ("poka_yoke_checks_json", "poka_yoke_checks", []),
        ("stage_trace_json", "stage_trace", []),
        ("audit_trail_json", "audit_trail", []),
    ]
    for src, dst, default in json_fields:
        raw = d.pop(src, None)
        try:
            d[dst] = json.loads(raw) if raw else default
        except Exception:
            d[dst] = default
    return d
