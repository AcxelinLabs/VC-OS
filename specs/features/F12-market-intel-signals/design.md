# F12 Market-Intel Signals — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

| Component | Design |
|---|---|
| GitHub client | REST API (token in server secrets); org mapping stored per tenant (a fund's mapping is its own data) |
| HN client | public search API `[UNVERIFIED: endpoint + terms]` |
| Signal model | {type, value, source_url, retrieved_at, tenant_id} |
| Report | sections per signal; unavailable markers; heuristic labels |
| Cache | tenant-prefixed keys only (F01-NR-09 pattern) |

**Threats:** confidentiality of fund interest (NR-05), injected web content (NR-06), API key leakage (F19-NR-09 pattern).

**Traceability:** NR-01 → T02 · NR-02 → T03 · NR-03, 04 → T04 · NR-05 → T05 · NR-06 → T04 · NR-07 → T01, T02, T03
