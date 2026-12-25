"""3-way ERP-to-ISO20022 reconciliation and confidence-gated AI exception triage."""
from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher
from typing import List

from .erp_canonical import ERPInvoice
from .iso20022_codec import StatementEntry


@dataclass(frozen=True)
class ReconciliationResult:
    erp_doc_no: str
    statement_ref: str
    status: str  # AUTO_CLEARED_STP | AUTO_CLEARED_BANK_FEE | ESCALATE_TREASURY | UNMATCHED
    variance: Decimal
    confidence: float
    rationale: str


def reconcile_and_triage(
    invoices: List[ERPInvoice],
    statements: List[StatementEntry],
    max_auto_fee_variance: Decimal = Decimal("50.00"),
    expected_cd: str = "DBIT",
) -> List[ReconciliationResult]:
    results: List[ReconciliationResult] = []
    used_stmt_indices = set()

    for inv in invoices:
        best_idx = None
        best_stmt = None
        best_sim = 0.0
        for idx, st in enumerate(statements):
            if idx in used_stmt_indices or st.currency != inv.currency:
                continue
            if st.credit_debit and st.credit_debit != expected_cd:
                continue
            if st.end_to_end_id == inv.reference_id:
                best_idx = idx
                best_stmt = st
                best_sim = 1.0
                break
            sim = SequenceMatcher(None, inv.reference_id.lower(), f"{st.end_to_end_id} {st.remittance_info}".lower()).ratio()
            if sim > best_sim:
                best_sim = sim
                best_idx = idx
                best_stmt = st

        if best_stmt is None or best_idx is None or best_sim < 0.45:
            results.append(
                ReconciliationResult(
                    inv.erp_doc_no,
                    "",
                    "UNMATCHED",
                    inv.amount,
                    0.0,
                    "No direction/currency-compatible bank statement entry found; route to AP ops queue",
                )
            )
            continue

        used_stmt_indices.add(best_idx)
        variance = (inv.amount - best_stmt.amount).quantize(Decimal("0.01"))
        abs_var = abs(variance)

        if abs_var == Decimal("0.00") and best_sim >= 0.85:
            results.append(
                ReconciliationResult(
                    inv.erp_doc_no,
                    best_stmt.entry_ref,
                    "AUTO_CLEARED_STP",
                    variance,
                    round(best_sim, 3),
                    "Exact amount and reference match; cleared straight-through",
                )
            )
        elif Decimal("0.00") < variance <= max_auto_fee_variance and best_sim >= 0.85:
            results.append(
                ReconciliationResult(
                    inv.erp_doc_no,
                    best_stmt.entry_ref,
                    "AUTO_CLEARED_BANK_FEE",
                    variance,
                    round(best_sim * 0.95, 3),
                    f"Minor intermediary bank fee deduction ({inv.currency} {variance}) within policy threshold",
                )
            )
        else:
            results.append(
                ReconciliationResult(
                    inv.erp_doc_no,
                    best_stmt.entry_ref,
                    "ESCALATE_TREASURY",
                    variance,
                    round(best_sim * 0.7, 3),
                    f"Material variance ({inv.currency} {variance}) or fuzzy reference (sim={best_sim:.2f}); requires human Treasury approval",
                )
            )
    return results
