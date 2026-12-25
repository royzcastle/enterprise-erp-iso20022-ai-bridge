import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from erp_iso_bridge import normalize_erp_invoice, parse_camt053, parse_pain001, reconcile_and_triage

SAMPLE_PAIN = '''<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.001.001.03">
  <CstmrCdtTrfInitn>
    <GrpHdr><MsgId>MSG-HK-20261225-01</MsgId></GrpHdr>
    <PmtInf>
      <DbtrAcct><Id><IBAN>HK001234567890</IBAN></Id></DbtrAcct>
      <CdtTrfTxInf>
        <PmtId><EndToEndId>INV-2026-8801</EndToEndId></PmtId>
        <Amt><InstdAmt Ccy="HKD">125000.00</InstdAmt></Amt>
        <Cdtr><Nm>Pacific Cloud Supplies Ltd</Nm></Cdtr>
        <RmtInf><Ustrd>SAP FI Doc 1900001</Ustrd></RmtInf>
      </CdtTrfTxInf>
    </PmtInf>
  </CstmrCdtTrfInitn>
</Document>'''

SAMPLE_CAMT = '''<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.02">
  <BkToCstmrStmt><Stmt>
    <Ntry>
      <NtryRef>STMT-001</NtryRef>
      <Amt Ccy="HKD">125000.00</Amt>
      <CdtDbtInd>DBIT</CdtDbtInd>
      <NtryDtls><TxDtls><Refs><EndToEndId>INV-2026-8801</EndToEndId></Refs><RmtInf><Ustrd>INV-2026-8801</Ustrd></RmtInf></TxDtls></NtryDtls>
    </Ntry>
    <Ntry>
      <NtryRef>STMT-002</NtryRef>
      <Amt Ccy="HKD">49970.00</Amt>
      <CdtDbtInd>DBIT</CdtDbtInd>
      <NtryDtls><TxDtls><Refs><EndToEndId>INV-2026-8802</EndToEndId></Refs><RmtInf><Ustrd>INV-2026-8802 WIRE FEE</Ustrd></RmtInf></TxDtls></NtryDtls>
    </Ntry>
  </Stmt></BkToCstmrStmt>
</Document>'''


def main():
    pmts = parse_pain001(SAMPLE_PAIN)
    print(f"[pain.001] Parsed {len(pmts)} payment(s), idempotency_key={pmts[0].idempotency_key}")
    stmts = parse_camt053(SAMPLE_CAMT)
    invs = [
        normalize_erp_invoice({"BELNR": "1900001", "BUKRS": "HK01", "LIFNR": "V100", "WAERS": "HKD", "WRBTR": "125000.00", "XBLNR": "INV-2026-8801"}),
        normalize_erp_invoice({"BELNR": "1900002", "BUKRS": "HK01", "LIFNR": "V200", "WAERS": "HKD", "WRBTR": "50000.00", "XBLNR": "INV-2026-8802"}),
    ]
    for res in reconcile_and_triage(invs, stmts):
        print(" ", res.erp_doc_no, "->", res.status, "| var:", res.variance, "|", res.rationale)


if __name__ == "__main__":
    main()
