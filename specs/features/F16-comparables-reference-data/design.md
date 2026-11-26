# F16 Comparables Reference Data — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

| Component | Design |
|---|---|
| Storage | Postgres schema `reference` owned by `vcos_owner`; tenant service roles granted SELECT only; documented exception to F01 tenant RLS (no `tenant_id`; read-only for everyone) |
| Vectors / graph | separate Qdrant collection and Neo4j label namespace `Reference*`, read-only to services |
| Pipeline | operator ETL job: fetch → validate provenance/licence → canonicalise (entity canonicalizer) → load new version |
| Corrections | request log + reviewer action; versioned records |

**Threats:** tenant data leaking into reference data (NR-04 lineage + pipeline isolation), licence violations (NR-03), personal data creep (NR-05), tenants writing to shared data (NR-01 grants).

**Traceability:** NR-01 → T02 · NR-02, 03 → T03 · NR-04 → T04 · NR-05 → T03 · NR-06 → T05 · NR-07 → consumers' tasks
