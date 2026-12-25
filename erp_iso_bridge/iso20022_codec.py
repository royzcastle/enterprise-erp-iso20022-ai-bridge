"""Deterministic ISO 20022 pain.001 & camt.053 parser with XML-bomb defense and exact Decimal invariants."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import hashlib
from typing import List
import xml.etree.ElementTree as ET

MAX_XML_BYTES = 2_000_000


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


def _safe_parse_xml(xml_str: str) -> ET.Element:
    if not isinstance(xml_str, str) or len(xml_str.encode("utf-8")) > MAX_XML_BYTES:
        raise ValueError("ISO 20022 XML payload missing or exceeds maximum byte limit")
    upper_head = xml_str[:4096].upper()
    if "<!DOCTYPE" in upper_head or "<!ENTITY" in upper_head:
        raise ValueError("DTD and XML entity declarations are prohibited in ISO 20022 payloads")
    try:
        return ET.fromstring(xml_str)
    except ET.ParseError as exc:
        raise ValueError(f"Malformed ISO 20022 XML: {exc}") from exc


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _find_text(elem: ET.Element, path: str) -> str:
    cur = elem
    for p in path.split("/"):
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
    if not d.is_finite() or d <= Decimal("0"):
        raise ValueError("Payment/statement amount must be finite and strictly positive")
    exp = d.as_tuple().exponent
    if isinstance(exp, int) and exp < -2:
        raise ValueError(f"Sub-cent precision beyond 2 decimal places rejected: {val!r}")
    return d.quantize(Decimal("0.01"))


def parse_pain001(xml_str: str) -> List[PaymentInstruction]:
    root = _safe_parse_xml(xml_str)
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
            amt_elem = next((n for n in tx.iter() if _strip_ns(n.tag) == "InstdAmt"), None)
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
    root = _safe_parse_xml(xml_str)
    entries: List[StatementEntry] = []
    for ntry in root.iter():
        if _strip_ns(ntry.tag) != "Ntry":
            continue
        ref = _find_text(ntry, "NtryRef")
        cd = _find_text(ntry, "CdtDbtInd").upper()
        if cd not in ("CRDT", "DBIT"):
            raise ValueError(f"Invalid CdtDbtInd in camt.053 Ntry {ref!r}: {cd!r}")
        amt_elem = next((c for c in ntry if _strip_ns(c.tag) == "Amt"), None)
        if amt_elem is None:
            raise ValueError(f"Missing Amt in camt.053 Ntry {ref}")
        ccy = amt_elem.attrib.get("Ccy", "").upper()
        if len(ccy) != 3:
            raise ValueError(f"Invalid ISO-4217 currency in camt.053: {ccy!r}")
        amt = _parse_amount((amt_elem.text or "").strip())
        e2e = _find_text(ntry, "NtryDtls/TxDtls/Refs/EndToEndId")
        rmt = _find_text(ntry, "NtryDtls/TxDtls/RmtInf/Ustrd")
        entries.append(StatementEntry(ref, ccy, amt, cd, e2e, rmt))
    return entries
