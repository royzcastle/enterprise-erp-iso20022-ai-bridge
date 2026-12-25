"""Deterministic ISO 20022 pain.001 and camt.053 parser with exact Decimal validation & idempotency keys."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import hashlib
from typing import List
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class PaymentInstruction:
    msg_id: str
    end_to_end_id: str
    debtor_account: str
    creditor_name: str
    currency: str
    amount: Decimal
    remittance_ref: str
    idempotency_key: str


@dataclass(frozen=True)
class StatementEntry:
    entry_ref: str
    currency: str
    amount: Decimal
    credit_debit: str  # CRDT | DBIT
    end_to_end_id: str
    remittance_info: str


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _find_text(elem: ET.Element, path: str) -> str:
    parts = path.split("/")
    cur = elem
    for p in parts:
        found = None
        for child in cur:
            if _strip_ns(child.tag) == p:
                found = child
                break
        if found is None:
            return ""
        cur = found
    return (cur.text or "").strip()


def _parse_amount(val: str) -> Decimal:
    try:
        d = Decimal(val)
    except (InvalidOperation, TypeError):
        raise ValueError(f"Invalid decimal amount: {val!r}")
    if d <= Decimal("0"):
        raise ValueError("Payment/statement amount must be strictly positive")
    return d.quantize(Decimal("0.01"))


def parse_pain001(xml_str: str) -> List[PaymentInstruction]:
    root = ET.fromstring(xml_str)
    msg_id = _find_text(root, "CstmrCdtTrfInitn/GrpHdr/MsgId")
    if not msg_id:
        raise ValueError("Missing GrpHdr/MsgId in pain.001")
    results: List[PaymentInstruction] = []
    for pmt_inf in root.iter():
        if _strip_ns(pmt_inf.tag) != "PmtInf":
            continue
        debtor_acct = _find_text(pmt_inf, "DbtrAcct/Id/IBAN") or _find_text(pmt_inf, "DbtrAcct/Id/Othr/Id")
        for tx in pmt_inf:
            if _strip_ns(tx.tag) != "CdtTrfTxInf":
                continue
            e2e = _find_text(tx, "PmtId/EndToEndId")
            creditor = _find_text(tx, "Cdtr/Nm")
            remit = _find_text(tx, "RmtInf/Ustrd")
            amt_elem = None
            for node in tx.iter():
                if _strip_ns(node.tag) == "InstdAmt":
                    amt_elem = node
                    break
            if amt_elem is None:
                raise ValueError(f"Missing InstdAmt for EndToEndId {e2e}")
            ccy = amt_elem.attrib.get("Ccy", "").upper()
            if len(ccy) != 3:
                raise ValueError(f"Invalid ISO-4217 currency code: {ccy!r}")
            amt = _parse_amount((amt_elem.text or "").strip())
            idem_raw = f"{msg_id}|{e2e}|{debtor_acct}|{ccy}|{amt}"
            idem = hashlib.sha256(idem_raw.encode("utf-8")).hexdigest()[:24]
            results.append(PaymentInstruction(msg_id, e2e, debtor_acct, creditor, ccy, amt, remit, idem))
    return results


def parse_camt053(xml_str: str) -> List[StatementEntry]:
    root = ET.fromstring(xml_str)
    entries: List[StatementEntry] = []
    for ntry in root.iter():
        if _strip_ns(ntry.tag) != "Ntry":
            continue
        ref = _find_text(ntry, "NtryRef")
        cd = _find_text(ntry, "CdtDbtInd")
        amt_elem = None
        for child in ntry:
            if _strip_ns(child.tag) == "Amt":
                amt_elem = child
                break
        if amt_elem is None:
            raise ValueError(f"Missing Amt in camt.053 Ntry {ref}")
        ccy = amt_elem.attrib.get("Ccy", "").upper()
        amt = _parse_amount((amt_elem.text or "").strip())
        e2e = _find_text(ntry, "NtryDtls/TxDtls/Refs/EndToEndId")
        rmt = _find_text(ntry, "NtryDtls/TxDtls/RmtInf/Ustrd")
        entries.append(StatementEntry(ref, ccy, amt, cd, e2e, rmt))
    return entries
