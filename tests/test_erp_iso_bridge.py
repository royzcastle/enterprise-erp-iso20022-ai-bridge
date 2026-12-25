from decimal import Decimal
import unittest
from erp_iso_bridge import StatementEntry, normalize_erp_invoice, parse_camt053, parse_pain001, reconcile_and_triage

PAIN_XML = '''<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.001.001.03">
  <CstmrCdtTrfInitn>
    <GrpHdr><MsgId>M1</MsgId></GrpHdr>
    <PmtInf>
      <DbtrAcct><Id><IBAN>HK991000</IBAN></Id></DbtrAcct>
      <CdtTrfTxInf>
        <PmtId><EndToEndId>E2E-1</EndToEndId></PmtId>
        <Amt><InstdAmt Ccy="USD">1000.50</InstdAmt></Amt>
        <Cdtr><Nm>Vendor A</Nm></Cdtr>
        <RmtInf><Ustrd>Ref 1</Ustrd></RmtInf>
      </CdtTrfTxInf>
    </PmtInf>
  </CstmrCdtTrfInitn>
</Document>'''

CAMT_XML = '''<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.02">
  <BkToCstmrStmt><Stmt>
    <Ntry><NtryRef>S1</NtryRef><Amt Ccy="USD">1000.50</Amt><CdtDbtInd>DBIT</CdtDbtInd>
      <NtryDtls><TxDtls><Refs><EndToEndId>E2E-1</EndToEndId></Refs><RmtInf><Ustrd>E2E-1</Ustrd></RmtInf></TxDtls></NtryDtls>
    </Ntry>
    <Ntry><NtryRef>S2</NtryRef><Amt Ccy="USD">975.00</Amt><CdtDbtInd>DBIT</CdtDbtInd>
      <NtryDtls><TxDtls><Refs><EndToEndId>E2E-2</EndToEndId></Refs><RmtInf><Ustrd>E2E-2</Ustrd></RmtInf></TxDtls></NtryDtls>
    </Ntry>
    <Ntry><NtryRef>S3</NtryRef><Amt Ccy="USD">600.00</Amt><CdtDbtInd>DBIT</CdtDbtInd>
      <NtryDtls><TxDtls><Refs><EndToEndId>E2E-3</EndToEndId></Refs><RmtInf><Ustrd>E2E-3</Ustrd></RmtInf></TxDtls></NtryDtls>
    </Ntry>
    <Ntry><NtryRef>S4</NtryRef><Amt Ccy="USD">1000.50</Amt><CdtDbtInd>CRDT</CdtDbtInd>
      <NtryDtls><TxDtls><Refs><EndToEndId>E2E-CRDT</EndToEndId></Refs><RmtInf><Ustrd>Reversal</Ustrd></RmtInf></TxDtls></NtryDtls>
    </Ntry>
  </Stmt></BkToCstmrStmt>
</Document>'''


class TestERPIsoBridge(unittest.TestCase):
    def test_parse_pain001_rejects_dtd_xxe_and_nan_and_subcent(self):
        xxe = "<!DOCTYPE foo [<!ENTITY xxe 'boom'>]>" + PAIN_XML
        with self.assertRaises(ValueError):
            parse_pain001(xxe)
        with self.assertRaises(ValueError):
            parse_pain001(PAIN_XML.replace("1000.50", "NaN"))
        with self.assertRaises(ValueError):
            parse_pain001(PAIN_XML.replace("1000.50", "Infinity"))
        with self.assertRaises(ValueError):
            parse_pain001(PAIN_XML.replace("1000.50", "10.005"))

    def test_parse_pain001_deterministic_idempotency(self):
        p1 = parse_pain001(PAIN_XML)[0]
        p2 = parse_pain001(PAIN_XML)[0]
        self.assertEqual(p1.amount, Decimal("1000.50"))
        self.assertEqual(p1.idempotency_key, p2.idempotency_key)

    def test_normalize_erp_invoice_rejects_nan(self):
        with self.assertRaises(ValueError):
            normalize_erp_invoice({"BELNR": "1", "BUKRS": "HK01", "LIFNR": "V1", "WAERS": "USD", "WRBTR": "NaN", "XBLNR": "E1"})

    def test_reconcile_ignores_crdt_for_ap_debit_and_handles_empty_entry_refs(self):
        stmts = parse_camt053(CAMT_XML)
        invs = [
            normalize_erp_invoice({"BELNR": "1", "BUKRS": "HK01", "LIFNR": "V1", "WAERS": "USD", "WRBTR": "1000.50", "XBLNR": "E2E-1"}),
            normalize_erp_invoice({"BELNR": "2", "BUKRS": "HK01", "LIFNR": "V2", "WAERS": "USD", "WRBTR": "1000.00", "XBLNR": "E2E-2"}),
            normalize_erp_invoice({"BELNR": "3", "BUKRS": "HK01", "LIFNR": "V3", "WAERS": "USD", "WRBTR": "1000.00", "XBLNR": "E2E-3"}),
            normalize_erp_invoice({"BELNR": "5", "BUKRS": "HK01", "LIFNR": "V5", "WAERS": "USD", "WRBTR": "1000.50", "XBLNR": "E2E-CRDT"}),
        ]
        res = {r.erp_doc_no: r for r in reconcile_and_triage(invs, stmts)}
        self.assertEqual(res["1"].status, "AUTO_CLEARED_STP")
        self.assertEqual(res["2"].status, "AUTO_CLEARED_BANK_FEE")
        self.assertEqual(res["3"].status, "ESCALATE_TREASURY")
        self.assertEqual(res["5"].status, "UNMATCHED")

        # Empty entry_ref entries should not collide
        dup_stmts = [
            StatementEntry("", "USD", Decimal("100.00"), "DBIT", "R1", "R1"),
            StatementEntry("", "USD", Decimal("200.00"), "DBIT", "R2", "R2"),
        ]
        dup_invs = [
            normalize_erp_invoice({"BELNR": "A", "BUKRS": "HK01", "LIFNR": "V1", "WAERS": "USD", "WRBTR": "100.00", "XBLNR": "R1"}),
            normalize_erp_invoice({"BELNR": "B", "BUKRS": "HK01", "LIFNR": "V2", "WAERS": "USD", "WRBTR": "200.00", "XBLNR": "R2"}),
        ]
        dup_res = reconcile_and_triage(dup_invs, dup_stmts)
        self.assertTrue(all(r.status == "AUTO_CLEARED_STP" for r in dup_res))


if __name__ == "__main__":
    unittest.main()
