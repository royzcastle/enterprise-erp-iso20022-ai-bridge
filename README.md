# Enterprise ERP & ISO 20022 AI Integration Bridge

[![CI](https://github.com/royzcastle/enterprise-erp-iso20022-ai-bridge/actions/workflows/ci.yml/badge.svg)](https://github.com/royzcastle/enterprise-erp-iso20022-ai-bridge/actions/workflows/ci.yml)
[![Interactive Sandbox](https://img.shields.io/badge/Live%20Sandbox-Hyperautomation%20%26%20ISO%2020022-0ea5e9)](https://royzcastle.github.io/projects/automation/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Zero-dependency Python reference architecture for Enterprise SAP/ERP Canonical Integration, ISO 20022 Host-to-Host (`pain.001` / `camt.053`) Validation & Idempotency, and Explainable AI Exception Triage with Human Approval Gates.**

> **Interactive Architecture Walkthroughs:**
> - [Hyperautomation & ISO 20022 Control Reference](https://royzcastle.github.io/projects/automation/)
> - [90-Day Enterprise AI CoE & ERP Modernization Blueprint](https://royzcastle.github.io/projects/enterprise-ai-blueprint/)

## Architectural Motivation
Banks, insurers, supply-chain leaders, and multi-entity conglomerates across Hong Kong and Southeast Asia operate mission-critical ERP cores (SAP FI/SD/MM, SuccessFactors, core policy/ledger systems) integrated with Host-to-Host ISO 20022 payment rails. Automating straight-through processing (STP) with AI requires strict **deterministic accounting invariants** so LLMs never hallucinate financial postings:
1. **Exact Decimal & Schema Integrity** — `pain.001` payment initiations and `camt.053` bank statements are validated using exact `Decimal` arithmetic and SHA-256 idempotency fingerprints to block duplicate wire submissions.
2. **Canonical ERP Adapter** — normalizes SAP IDoc/OData vendor invoices into an immutable canonical ledger format with dead-letter routing for malformed records.
3. **Confidence-Gated AI Exception Triage** — matches remittance breaks (FX fee deductions, partial payments, reference typos) with explainable confidence scores; exceptions exceeding materiality ceilings or falling below confidence thresholds automatically escalate to Treasury/CFO approval.

## Architecture Flow

```mermaid
flowchart LR
    SAP["SAP ERP FI-AP / OData"] --> CAN["Canonical Event Normalizer"]
    BANK["Host-to-Host ISO 20022 pain.001 / camt.053"] --> CODEC["Deterministic Codec + Idempotency Check"]
    CAN --> RECON["3-Way Reconciliation & AI Exception Triage"]
    CODEC --> RECON
    RECON -->|Exact Match / High-Conf Minor Fee| STP["Auto-Clear (STP)"]
    RECON -->|Material Variance / Low-Conf| HITL["Treasury / CFO Escalation Queue"]
```

## Quick Start
```bash
python examples/run_h2h_reconciliation.py
python -m unittest discover -s tests -v
```

## Confidentiality & Scope Notice
All XML payloads, ledger records, and routing thresholds are synthetic reference models for architectural demonstration. No employer code or live banking data is included.
