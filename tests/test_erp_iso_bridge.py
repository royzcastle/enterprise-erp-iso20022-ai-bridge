from decimal import Decimal
import unittest
from erp_iso_bridge import normalize_erp_invoice, parse_camt053, parse_pain001, reconcile_and_triage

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
  </Stmt></BkToCstmrStmt>
</Document>'''


class TestERPIsoBridge(unittest.TestCase):
    def test_parse_pain001_deterministic_idempotency(self):
        p1 = parse_pain001(PAIN_XML)[0]
        p2 = parse_pain001(PAIN_XML)[0]
        self.assertEqual(p1.amount, Decimal("1000.50"))
        self.assertEqual(p1.idempotency_key, p2.idempotency_key)

    def test_parse_pain001_rejects_negative_amount(self):
        bad = PAIN_XML.replace("1000.50", "-50.00")
        with self.assertRaises(ValueError):
            parse_pain001(bad)

    def test_parse_pain001_rejects_bad_currency(self):
        bad = PAIN_XML.replace("USD", "US")
        with self.assertRaises(ValueError):
            parse_pain001(bad)

    def test_normalize_erp_invoice_valid(self):
        inv = normalize_erp_invoice({"BELNR": "1001", "BUKRS": "HK01", "LIFNR": "V1", "WAERS": "usd", "WRBTR": "1000.5", "XBLNR": "E2E-1"})
        self.assertEqual(inv.currency, "USD")
        self.assertEqual(inv.amount, Decimal("1000.50"))

    def test_normalize_erp_invoice_missing_field(self):
        with self.assertRaises(ValueError):
            normalize_erp_invoice({"BELNR": "1001"})

    def test_reconcile_stp_bank_fee_escalation_and_unmatched(self):
        stmts = parse_camt053(CAMT_XML)
        invs = [
            normalize_erp_invoice({"BELNR": "1", "BUKRS": "HK01", "LIFNR": "V1", "WAERS": "USD", "WRBTR": "1000.50", "XBLNR": "E2E-1"}),
            normalize_erp_invoice({"BELNR": "2", "BUKRS": "HK01", "LIFNR": "V2", "WAERS": "USD", "WRBTR": "1000.00", "XBLNR": "E2E-2"}),
            normalize_erp_invoice({"BELNR": "3", "BUKRS": "HK01", "LIFNR": "V3", "WAERS": "USD", "WRBTR": "1000.00", "XBLNR": "E2E-3"}),
            normalize_erp_invoice({"BELNR": "4", "BUKRS": "HK01", "LIFNR": "V4", "WAERS": "HKD", "WRBTR": "500.00", "XBLNR": "E2E-4"}),
        ]
        res = {r.erp_doc_no: r for r in reconcile_and_triage(invs, stmts)}
        self.assertEqual(res["1"].status, "AUTO_CLEARED_STP")
        self.assertEqual(res["2"].status, "AUTO_CLEARED_BANK_FEE")
        self.assertEqual(res["3"].status, "ESCALATE_TREASURY")
        self.assertEqual(res["4"].status, "UNMATCHED")

    def test_reconcile_exact_decimal_no_float_drift(self):
        stmts = parse_camt053(CAMT_XML)
        inv = normalize_erp_invoice({"BELNR": "9", "BUKRS": "HK01", "LIFNR": "V1", "WAERS": "USD", "WRBTR": "1000.50", "XBLNR": "E2E-1"})
        r = reconcile_and_triage([inv], stmts)[0]
        self.assertEqual(r.variance, Decimal("0.00"))


if __name__ == "__main__":
    unittest.main()
