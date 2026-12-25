"""Canonical SAP ERP (FI-AP / Order-to-Cash) invoice normalizer with strict validation."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Dict


@dataclass(frozen=True)
class ERPInvoice:
    erp_doc_no: str
    company_code: str
    vendor_id: str
    currency: str
    amount: Decimal
    reference_id: str


def normalize_erp_invoice(raw: Dict[str, str]) -> ERPInvoice:
    required = ("BELNR", "BUKRS", "LIFNR", "WAERS", "WRBTR", "XBLNR")
    missing = [k for k in required if not str(raw.get(k, "")).strip()]
    if missing:
        raise ValueError(f"Malformed SAP FI payload; missing fields: {missing}")
    ccy = str(raw["WAERS"]).strip().upper()
    if len(ccy) != 3:
        raise ValueError(f"Invalid SAP currency: {ccy}")
    try:
        amt = Decimal(str(raw["WRBTR"]).strip()).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError(f"Invalid SAP amount: {raw['WRBTR']}")
    if amt <= Decimal("0"):
        raise ValueError("Invoice amount must be positive")
    return ERPInvoice(
        erp_doc_no=str(raw["BELNR"]).strip(),
        company_code=str(raw["BUKRS"]).strip(),
        vendor_id=str(raw["LIFNR"]).strip(),
        currency=ccy,
        amount=amt,
        reference_id=str(raw["XBLNR"]).strip(),
    )
