# VC-OS — AWS Multi-Tenant SaaS Deployment Architecture

Cost-optimized, serverless-first deployment of the 13-service VC-OS platform on AWS.
Two tenant classes: **VC firms** (B2B, full feature set) and **Startups** (B2C, self-service pitch-deck feedback tier).

---

## 1. Direct Answers to Your Questions

### Q1. Should each project become a microservice with a separate database?
**Code: yes (already done — 13 services). Database: no.**

Running 13 separate Aurora/RDS clusters = **$1,500+/month minimum** even idle. Instead:

- **One Aurora Serverless v2 PostgreSQL cluster**, shared across all 13 services.
- **One schema per service** (`ingestion`, `entity`, `rag`, `screening`, `financial`, `memo`, `portfolio`, `risk`, `approval`, `agent_runtime`, `iam`, `eval`, `market_intel`).
- Each service owns its schema; cross-service reads are forbidden — services talk via EventBridge or HTTP.
- Tenant isolation enforced by `tenant_id` column on every row + RLS policies (Pool model) or separate schema-per-tenant for enterprise customers (Silo model).

This preserves microservice boundaries (independent deploys, independent scaling, independent codebases) while collapsing infra cost.

### Q2. Lambda vs EC2/Fargate?
**Lambda for ~10 of 13 services. Fargate Spot for 3 long-running edge cases.**

Lambda + API Gateway HTTP API costs ~**$1.00 per million requests** + compute-ms. For a VC firm doing maybe 10k API calls/day, you'll spend cents/day. EC2 t3.medium is $30/month *per service* even at 0% utilization.

The 3 services that should NOT be on pure Lambda:
1. **Ingestion (parser-service)** — large PDF/PPTX parsing can exceed Lambda's 15 min limit and 10 GB memory ceiling. → **Fargate Spot** with SQS-driven autoscaling to zero.
2. **Agent Runtime (workflow engine)** — long-running multi-step agent workflows. → **AWS Step Functions** (Standard for human-in-loop, Express for fast workflows). The agent *worker* code itself runs on Lambda invoked by Step Functions.
3. **RAG embedding pipeline** — bulk re-embedding jobs. → **Fargate Spot batch** triggered by SQS.

Everything else (IAM, screening, financial, memo, portfolio, risk, approval, market intel, entity, rag-query) is FastAPI on Lambda via **Mangum** adapter behind **API Gateway HTTP API**.

### Q3. Two tenant classes (VC firms + Startups)?
**Two Cognito user pools, two API Gateway stages, shared Lambda backend, branching on `cognito:user_pool` claim.**

- `vc-firms` user pool — full RBAC (admin/partner/analyst/viewer), full feature access.
- `startups` user pool — self-service tier, locked to a sandboxed feature subset (upload pitch deck → AI feedback → memo improvement suggestions). Cannot see VC firm data.
- One shared Lambda code path; the JWT verifier injects `user_type` into request context. RLS + ABAC reject cross-tier access.

---

## 2. Topology

```
                              ┌─────────────────────────────┐
                              │      Route 53 + ACM         │
                              └───────────┬─────────────────┘
                                          │
                ┌─────────────────────────┼─────────────────────────┐
                │                         │                         │
        ┌───────▼────────┐       ┌────────▼─────────┐      ┌────────▼────────┐
        │  CloudFront +  │       │  CloudFront +    │      │  CloudFront +   │
        │  S3 (app.vc-os)│       │ S3 (startups.    │      │ API Gateway     │
        │  Next.js (VC)  │       │      vc-os.io)   │      │ (api.vc-os.io)  │
        └────────────────┘       │  Next.js (SU)    │      └────────┬────────┘
                                 └──────────────────┘               │
                                                                    │
        ┌───────────────────────────────────────────────────────────┼──────────────┐
        │                                                           │              │
        │  Cognito User Pool: vc-firms      Cognito User Pool: startups            │
        │  (custom attrs: tenant_id,         (custom attrs: startup_id,            │
        │   firm_name, role)                  company_name, stage)                 │
        │                                                           │              │
        └───────────────────────────────────────────────────────────┼──────────────┘
                                                                    │
                ┌───────────────────────────────────────────────────┴────────┐
                │           API Gateway HTTP API (JWT authorizer)            │
                │                routes/{service}/{proxy+}                   │
                └────────────────────────────┬───────────────────────────────┘
                                             │
        ┌────────────────────────────────────┼────────────────────────────────┐
        │                                    │                                │
        │   ┌─────────────────────────────┐  │  ┌──────────────────────────┐  │
        │   │   LAMBDA (FastAPI/Mangum)   │  │  │   FARGATE SPOT (ECS)    │  │
        │   │  iam, entity, rag-query,    │  │  │  parser-service,         │  │
        │   │  screening, financial,      │  │  │  embedding-batch         │  │
        │   │  memo, portfolio, risk,     │  │  │  (SQS-driven, scale-0)   │  │
        │   │  approval, market-intel,    │  │  └──────────┬───────────────┘  │
        │   │  eval                       │  │             │                  │
        │   └──────────┬──────────────────┘  │             │                  │
        │              │                     │             │                  │
        │              │   ┌─────────────────┴──┐          │                  │
        │              │   │  AWS Step Functions│          │                  │
        │              │   │  (Agent Runtime D) │          │                  │
        │              │   │  Standard + Express│          │                  │
        │              │   └────────┬───────────┘          │                  │
        │              │            │                      │                  │
        └──────────────┼────────────┼──────────────────────┼──────────────────┘
                       │            │                      │
        ┌──────────────▼────────────▼──────────────────────▼─────────────────┐
        │                          DATA & EVENTS                             │
        │                                                                    │
        │  Aurora Serverless v2 Postgres (1 cluster, 13 schemas, pgvector)   │
        │  ──────────────────────────────────────────────────────────────    │
        │  RDS Proxy (Lambda connection pooling)                             │
        │                                                                    │
        │  S3 (tenant-prefixed: tenants/{tenant_id}/raw/, /parsed/, /export/)│
        │  DynamoDB (hot path: workflows, queue items, sessions)             │
        │  Neptune Serverless (graph — entity relationships)                 │
        │  ElastiCache Serverless Redis (rate limit, dedup, hot cache)       │
        │                                                                    │
        │  EventBridge Bus: vc-os-events                                     │
        │  ├── rule: vc.ingestion.raw → SQS → parser Fargate                 │
        │  ├── rule: vc.entity.resolved → Lambda(rag-indexer)                │
        │  ├── rule: vc.startup.scored → Lambda(memo-orchestrator)           │
        │  └── rule: vc.portfolio.alert → Lambda(approval-creator)           │
        │                                                                    │
        │  Bedrock (LLM):                                                    │
        │  ├── claude-sonnet-4-6 (analysis, scoring, memos)                  │
        │  ├── claude-opus-4-6 (IC memos, complex reasoning)                 │
        │  └── titan-embed-text-v2 (embeddings, replaces Ollama)             │
        └────────────────────────────────────────────────────────────────────┘

        Observability: CloudWatch Logs + Metrics + X-Ray (auto via Lambda PowerTools)
        Secrets: AWS Secrets Manager + Parameter Store
        IaC: Terraform (preferred) or AWS CDK
```

---

## 3. Per-Service Compute Mapping

| # | Service | Compute | Why |
|---|---------|---------|-----|
| A1 | connector-service | Lambda + API Gateway | Short HTTP, scale-to-zero |
| A2 | **parser-service** | **Fargate Spot (SQS-driven)** | PDF/PPTX parsing > 15 min, > 10 GB RAM |
| A3 | metadata-extractor | Lambda (EventBridge trigger) | Short, event-driven |
| A4 | ingestion-scheduler | EventBridge Scheduler → Lambda | Native cron replacement |
| B | entity service (extractor + canonicalizer + graph-builder) | Lambda | NER + writes to Neptune |
| C1 | rag-query API | Lambda + API Gateway | Sub-second retrieval |
| C2 | **embedding-pipeline** (bulk) | **Fargate Spot batch** | Long-running batch jobs |
| C3 | document-processor (chunker) | Lambda (S3 trigger) | Per-document, short |
| **D** | **agent-runtime** | **Step Functions + Lambda workers** | Multi-step orchestration, human pause |
| E | screening | Lambda | Single-request scoring |
| F | market-intel | Lambda + Bedrock | Web search + RAG synth |
| G | financial | Lambda | KPI calc + Bedrock summary |
| H | memo | Lambda + Step Functions | Section-by-section assembly |
| I | portfolio | Lambda + EventBridge Scheduler | Cron + alert evaluation |
| J | risk | Lambda + Bedrock | Per-startup scan |
| K | approval | Lambda + DynamoDB Streams | Queue, real-time updates |
| L | eval | Lambda + Fargate (eval runs) | Mixed |
| M | iam | Lambda + Cognito | JWT verifier, ABAC checks |

**Result:** ~10 services on Lambda, 3 on Fargate Spot, 2 wrapped in Step Functions, 0 dedicated EC2.

---

## 4. Database Strategy

### Aurora Serverless v2 PostgreSQL — single cluster, 13 schemas

```sql
-- Cluster: vc-os-primary
-- Min ACU: 0.5 (idle ~$43/month)
-- Max ACU: 16 (scales on demand)

CREATE SCHEMA ingestion;
CREATE SCHEMA entity;
CREATE SCHEMA rag;            -- includes pgvector tables
CREATE SCHEMA screening;
CREATE SCHEMA market_intel;
CREATE SCHEMA financial;
CREATE SCHEMA memo;
CREATE SCHEMA portfolio;
CREATE SCHEMA risk;
CREATE SCHEMA approval;
CREATE SCHEMA agent_runtime;
CREATE SCHEMA iam;
CREATE SCHEMA eval;

-- Each service has its own DB user limited to its own schema:
CREATE USER svc_screening WITH PASSWORD '...';
GRANT USAGE ON SCHEMA screening TO svc_screening;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA screening TO svc_screening;
REVOKE ALL ON SCHEMA public FROM svc_screening;
```

### pgvector replaces Qdrant
Aurora supports the `pgvector` extension. Eliminates the separate Qdrant cluster ($200+/month).

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE rag.embeddings (
  id UUID PRIMARY KEY,
  tenant_id UUID NOT NULL,
  document_id UUID NOT NULL,
  chunk_text TEXT NOT NULL,
  embedding vector(1024),       -- titan-embed-text-v2
  metadata JSONB,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX ON rag.embeddings USING ivfflat (embedding vector_cosine_ops);
CREATE INDEX ON rag.embeddings (tenant_id);

-- Row Level Security
ALTER TABLE rag.embeddings ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON rag.embeddings
  USING (tenant_id = current_setting('app.current_tenant')::uuid);
```

### RDS Proxy
**Mandatory** in front of Aurora when Lambda is the consumer. Each Lambda invocation creating a new connection would saturate the cluster instantly. RDS Proxy multiplexes connections across invocations.

### Neptune Serverless for the graph
Replaces self-hosted Neo4j. Min capacity 1 NCU = ~$0.18/hr; pauses to zero when idle.

### DynamoDB for hot paths
- `workflows` table — agent runtime state (Step Functions writes through)
- `approval_queue` — items awaiting human review (with DynamoDB Streams → Lambda for notifications)
- `sessions` — JWT session cache
- `rate_limits` — per-tenant throttling

PAY_PER_REQUEST mode = $0 idle.

---

## 5. Multi-Tenancy Model

### Default: Pool (shared infra, row-level isolation)

Every table carries `tenant_id UUID NOT NULL`. Postgres RLS policies enforce isolation; the application sets `SET LOCAL app.current_tenant = '<id>'` at the start of each request.

```python
# shared/db/session.py
async def get_db_for_tenant(tenant_id: str):
    async with async_session() as session:
        await session.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}'"))
        yield session
```

**S3 paths**:
```
s3://vc-os-tenants/
  tenants/{tenant_id}/raw/{document_id}.pdf
  tenants/{tenant_id}/parsed/{document_id}.json
  tenants/{tenant_id}/exports/{memo_id}.pdf
```

IAM policy on the Lambda execution role grants S3 access only to the prefix matching the tenant in the request JWT — enforced via session policies generated at request time.

### Enterprise tier: Silo (per-tenant database)
For VC firms with strict data residency requirements, give them a dedicated Aurora Serverless cluster + dedicated S3 bucket. Same code path; only the connection string changes (resolved from Secrets Manager keyed by `tenant_id`).

Decision matrix:

| Tenant SLA | Model | Aurora cluster | S3 bucket |
|------------|-------|----------------|-----------|
| Free / Startup tier | Pool | Shared | Shared bucket, prefix isolation |
| VC Firm Standard | Pool + RLS | Shared | Shared bucket, prefix isolation |
| VC Firm Enterprise | Silo | Dedicated cluster | Dedicated bucket |

---

## 6. Identity — Two Cognito User Pools

### Pool 1: `vc-os-firms`
Custom attributes:
- `custom:tenant_id` (UUID — VC firm ID)
- `custom:firm_name`
- `custom:role` (admin / partner / analyst / viewer)

Federated identity providers: SSO via SAML/OIDC for enterprise firms (Okta, Google Workspace).

### Pool 2: `vc-os-startups`
Custom attributes:
- `custom:startup_id`
- `custom:company_name`
- `custom:stage` (idea / pre-seed / seed / series-a)

Sign-up open (no admin approval). Email verification required.

### API Gateway authorizer
JWT authorizer attached to API Gateway HTTP API. Both pools' JWKS endpoints registered. Lambda receives:

```python
# shared/auth/cognito.py
def get_principal(event) -> Principal:
    claims = event["requestContext"]["authorizer"]["jwt"]["claims"]
    pool_id = claims["iss"].split("/")[-1]

    if pool_id == VC_FIRMS_POOL_ID:
        return Principal(
            user_type="vc_firm",
            tenant_id=claims["custom:tenant_id"],
            role=claims["custom:role"],
            user_id=claims["sub"],
        )
    elif pool_id == STARTUPS_POOL_ID:
        return Principal(
            user_type="startup",
            tenant_id=f"startup-sandbox:{claims['custom:startup_id']}",
            role="startup_self",
            user_id=claims["sub"],
        )
```

The `tenant_id` for startups is namespaced (`startup-sandbox:<id>`) so RLS policies cleanly separate startup data from VC firm data even in the shared cluster.

---

## 7. Startup Self-Service Tier

**Subdomain**: `startups.vc-os.io` → CloudFront → S3 (separate Next.js build with reduced UI).

**Allowed Lambda routes** (enforced by API Gateway resource policy + IAM):
- `POST /v1/upload` — pitch deck upload to S3 (own prefix)
- `POST /v1/startups/me/analyze` — triggers Step Functions workflow:
  1. Parser service extracts deck
  2. Screening service runs scorecard (returns dimensions + weaknesses)
  3. Memo service generates **improvement memo** (not investment memo) — sections: Strengths, Weaknesses, Specific Slide Suggestions, Comparable Funded Companies, Recommended Next Steps
  4. Result stored in `startup_feedback` schema
- `GET /v1/startups/me/feedback` — fetch own feedback history
- `GET /v1/startups/me/scorecard` — own latest score

**Forbidden** (returns 403): everything under `/v1/portfolio`, `/v1/approvals`, `/v1/memos` (other than self), `/v1/risk`, `/v1/financial/{any other startup_id}`, `/v1/iam`.

**Quota**: 3 free deck analyses/month, then paywall via Stripe (monthly subscription tier).

**Sandbox isolation**: Startups write to their own pgvector partitions (`tenant_id = 'startup-sandbox:<id>'`); their content is **never** retrieved by VC firm RAG queries (filter explicitly excludes `tenant_id LIKE 'startup-sandbox:%'` for VC firm queries).

---

## 8. Event Bus — EventBridge replaces Kafka

| Old Kafka Topic | New EventBridge Detail-Type | Target |
|-----------------|---------------------------|--------|
| `vc.ingestion.raw` | `Ingestion.RawDocument` | SQS → parser Fargate |
| `vc.entity.resolved` | `Entity.Resolved` | Lambda(rag-indexer), Lambda(screening) |
| `vc.startup.scored` | `Startup.Scored` | Lambda(memo-orchestrator) |
| `vc.portfolio.alert` | `Portfolio.AlertTriggered` | Lambda(approval-creator), SNS(email) |
| `vc.approval.requested` | `Approval.Requested` | DynamoDB(via Lambda), SES email |
| `vc.workflow.completed` | `Workflow.Completed` | CloudWatch metric |

EventBridge cost: **$1.00 per million events**. For VC-OS-scale traffic this is functionally free.

For services that need replayability/ordered processing (rare), use SQS FIFO between EventBridge and the consumer.

---

## 9. LLM — Bedrock replaces direct Anthropic + Ollama

**Current `shared/llm/client.py` task router:**
```python
if task in EXTRACTION:        ollama(llama3.2)
elif task in ANALYSIS:        anthropic(sonnet-4-6)
elif task in COMPLEX:         anthropic(opus-4-6)
```

**On AWS:**
```python
# All via boto3 bedrock-runtime, no API keys, no egress fees
if task in EXTRACTION:        bedrock("anthropic.claude-haiku-4-5")
elif task in ANALYSIS:        bedrock("anthropic.claude-sonnet-4-6")
elif task in COMPLEX:         bedrock("anthropic.claude-opus-4-6")

# Embeddings (replacing local Ollama embeddings):
bedrock("amazon.titan-embed-text-v2")  # 1024-dim, $0.02 per 1M tokens
```

**Why Bedrock vs direct Anthropic API:**
- No data egress charges (Bedrock runs in-region)
- IAM-based access (no API key in Secrets Manager)
- Per-tenant CloudWatch metrics out of the box
- VPC endpoint available (data never leaves your VPC)
- Bedrock Guardrails for prompt-injection / PII filtering at the model layer

**Cost note:** Bedrock pricing == Anthropic API pricing for the same models. Switch is operationally cheaper, not unit-cheaper. The cost savings come from eliminating Ollama hosting (no GPU instance needed).

---

## 10. Frontend Hosting

- `app.vc-os.io` — VC firm Next.js app → **AWS Amplify Hosting** (or CloudFront + S3 with the Next.js static export). Amplify handles SSR Lambda automatically.
- `startups.vc-os.io` — Startup Next.js app → same setup, separate Amplify app.

Cost: Amplify free tier covers ~5 GB storage + 15 GB transfer. Beyond that, $0.15/GB.

---

## 11. Observability

| Concern | AWS service |
|---------|-------------|
| Logs | CloudWatch Logs (auto from Lambda) |
| Metrics | CloudWatch Metrics + custom via Lambda PowerTools |
| Distributed tracing | AWS X-Ray (one env var on Lambda) |
| Dashboards | CloudWatch Dashboards (no Grafana cluster) |
| LLM trace inspection | Langfuse Cloud (managed, $29/month) — keep for prompt debugging |
| Alerting | CloudWatch Alarms → SNS → Slack/email |

Drop self-hosted Prometheus / Grafana / Loki — too expensive and operationally heavy for the traffic volume.

---

## 12. Estimated Monthly Cost (Dev / Small VC Firm Workload)

Workload assumption: 1 VC firm, 10 users, ~10k API calls/day, 200 docs ingested/month, 50 memos/month, 1k pitch deck startup uploads/month.

| Service | Configuration | $/month |
|---------|---------------|---------|
| Aurora Serverless v2 | 0.5–2 ACU avg | $50–80 |
| RDS Proxy | always-on | $20 |
| Neptune Serverless | 1 NCU, paused often | $30 |
| Lambda (10 services) | 5M invocations, 512 MB avg | $10–25 |
| API Gateway HTTP API | 5M requests | $5 |
| Step Functions Standard | 100k transitions | $2.50 |
| Fargate Spot (parser) | 50 hrs/month, 2 vCPU 4 GB | $5 |
| EventBridge | 5M events | $5 |
| S3 | 100 GB + reqs | $5 |
| DynamoDB | PAY_PER_REQUEST, low | $3 |
| Cognito | < 50k MAU free, then $0.0055/MAU | $0–10 |
| Bedrock (Claude) | scoring + memos | $30–200 |
| Bedrock (Titan embed) | 200 docs/month | $1 |
| ElastiCache Serverless Redis | 1 GB | $15 |
| CloudWatch + X-Ray | logs + traces | $10 |
| Amplify Hosting (2 apps) | within free tier mostly | $0–10 |
| Route 53 + ACM | hosted zone | $1 |
| **TOTAL (idle to light)** | | **~$190–420** |
| **TOTAL (active firm + 1k startup uploads)** | | **~$500–800** |

Compare against the always-on equivalent:
- 13 × t3.medium EC2 = $400
- RDS Postgres db.t3.medium = $60
- Self-hosted Qdrant = $80
- Self-hosted Neo4j = $80
- MSK 3-broker = $360
- Self-hosted Keycloak (EC2) = $30
- Prometheus/Grafana/Loki stack = $80
- Anthropic API + Ollama GPU instance = $200+
- **TOTAL: $1,300+** before any actual usage

**Savings: 3–6×, with elastic scaling included.**

---

## 13. Code Changes Required

### 13.1 New shared modules

```
shared/
├── aws/
│   ├── __init__.py
│   ├── bedrock_client.py        # boto3 Bedrock wrapper, replaces shared/llm
│   ├── cognito_verifier.py      # JWT verifier for both pools
│   ├── eventbridge_publisher.py # replaces Kafka producer
│   ├── s3_tenant_storage.py     # tenant-prefixed S3 client
│   └── secrets.py               # Secrets Manager helper
├── adapters/
│   └── lambda_handler.py        # Mangum wrapper for FastAPI apps
```

### 13.2 Per-service `lambda_handler.py`

```python
# services/screening/app/lambda_handler.py
from mangum import Mangum
from app.main import create_app

app = create_app()
handler = Mangum(app, lifespan="off")
```

API Gateway points all `/v1/screening/*` routes at this Lambda.

### 13.3 LLM router rewrite

```python
# shared/aws/bedrock_client.py
import boto3
import json

bedrock = boto3.client("bedrock-runtime", region_name="us-east-1")

MODEL_BY_TASK = {
    "extraction":    "anthropic.claude-haiku-4-5",
    "classification":"anthropic.claude-haiku-4-5",
    "analysis":      "anthropic.claude-sonnet-4-6",
    "memo_draft":    "anthropic.claude-sonnet-4-6",
    "ic_memo":       "anthropic.claude-opus-4-6",
}

def complete(task: str, prompt: str, max_tokens: int = 2000) -> str:
    model_id = MODEL_BY_TASK.get(task, "anthropic.claude-sonnet-4-6")
    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    resp = bedrock.invoke_model(modelId=model_id, body=json.dumps(body))
    return json.loads(resp["body"].read())["content"][0]["text"]
```

### 13.4 Event publishing

```python
# shared/aws/eventbridge_publisher.py
import boto3, json
events = boto3.client("events")

def publish(detail_type: str, detail: dict, source: str = "vc-os"):
    events.put_events(Entries=[{
        "Source": source,
        "DetailType": detail_type,
        "Detail": json.dumps(detail),
        "EventBusName": "vc-os-events",
    }])
```

### 13.5 Tenant context propagation

Every Lambda handler must extract `tenant_id` from the Cognito JWT and inject it into the DB session:

```python
# shared/aws/middleware.py
@app.middleware("http")
async def tenant_context(request, call_next):
    principal = get_principal(request.scope["aws.event"])
    request.state.tenant_id = principal.tenant_id
    request.state.user_type = principal.user_type
    request.state.role = principal.role
    return await call_next(request)
```

### 13.6 Step Functions for agent runtime

Convert `services/agent-runtime/app/workflows/*.py` definitions to Amazon States Language JSON. Each agent step becomes a Lambda task; human approval becomes a `Wait for Callback` task that resumes when the approval Lambda calls `SendTaskSuccess`.

### 13.7 Drop these files when migrating

- `docker-compose.yml` (keep for local dev only)
- `services/*/Dockerfile` (replace with Lambda layer or container image deployment)
- Anything that imports `kafka-python` (replace with EventBridge SDK)
- Anything that imports `qdrant-client` (replace with pgvector queries)
- `services/iam/keycloak/*` (replace with Cognito CDK/Terraform)

---

## 14. Infrastructure as Code

**Recommended: Terraform** (existing `infrastructure/terraform/` directory already aligns).

Module layout:
```
infrastructure/terraform/
├── modules/
│   ├── network/              # VPC, subnets, NAT, endpoints
│   ├── aurora_serverless/    # cluster + RDS Proxy + secrets
│   ├── neptune_serverless/
│   ├── cognito/              # both user pools
│   ├── api_gateway/          # HTTP API + JWT authorizer + routes
│   ├── lambda_service/       # reusable per-service Lambda module
│   ├── fargate_worker/       # SQS-driven Fargate Spot service
│   ├── step_functions/       # agent runtime state machines
│   ├── eventbridge/          # bus + rules
│   ├── s3_tenant_storage/
│   ├── dynamodb_tables/
│   ├── elasticache_serverless/
│   ├── cloudfront_amplify/
│   └── observability/        # CloudWatch dashboards + alarms
└── envs/
    ├── dev/
    ├── staging/
    └── prod/
```

Each Lambda service is one `module "lambda_service"` invocation:

```hcl
module "screening_service" {
  source       = "../../modules/lambda_service"
  service_name = "screening"
  handler      = "app.lambda_handler.handler"
  memory_mb    = 1024
  timeout_s    = 30
  env = {
    DB_HOST       = module.aurora.proxy_endpoint
    EVENT_BUS     = module.eventbridge.bus_name
    BEDROCK_REGION = "us-east-1"
  }
  api_gateway_routes = ["POST /v1/screening/{startup_id}/score", "GET /v1/screening/pipeline"]
}
```

13 of these = whole platform deployed.

**Alternative: AWS CDK in Python** if the team prefers staying in Python end-to-end.

---

## 15. Migration Plan (incremental from current state)

1. **Week 1** — Provision baseline AWS infra: VPC, Aurora Serverless v2, RDS Proxy, both Cognito pools, EventBridge bus, S3 buckets. Run schema migrations.
2. **Week 2** — Add `shared/aws/` modules (Bedrock client, Cognito verifier, EventBridge publisher). Add Mangum to one service (IAM) as proof of concept. Deploy via Terraform.
3. **Week 3** — Migrate read-only services next (screening, financial, risk, memo, market-intel). Each is a new Lambda + API Gateway route + Terraform module instance.
4. **Week 4** — Migrate event-driven flow: ingestion → EventBridge → parser Fargate → metadata Lambda → entity Lambda → embedding Lambda → pgvector.
5. **Week 5** — Convert agent-runtime workflows to Step Functions. Keep old Temporal flows running until parity verified.
6. **Week 6** — Stand up startup self-service tier: separate Cognito pool, separate frontend Amplify app, restricted API Gateway stage, quota enforcement.
7. **Week 7** — Cut over DNS, decommission old infra, baseline cost.

---

## 16. Open Decisions

These need a call before implementation:

- **Region**: `us-east-1` (cheapest, all Bedrock models available) vs `eu-west-1` (GDPR for EU VC firms). Recommend dual-region active-active later; start single-region.
- **Stripe vs AWS Marketplace** for startup tier billing.
- **Langfuse self-hosted on Fargate** vs **Langfuse Cloud** ($29/month). Recommend Cloud for ops simplicity.
- **WAF**: AWS WAF in front of CloudFront + API Gateway is +$5/month + $1/rule. Enable from day 1 for the public startup tier; optional for VC firm tier.
- **Backup strategy**: Aurora has continuous backup; set retention 35 days. S3 versioning + lifecycle to Glacier after 90 days for parsed docs.

---

## Summary

| Question | Answer |
|----------|--------|
| Microservices? | Yes — keep all 13 (already done). |
| Database per service? | No — 1 Aurora Serverless cluster, 13 schemas, RLS for tenant isolation. |
| Lambda or EC2? | Lambda for 10 services, Fargate Spot for 3 long-running, Step Functions for orchestration. Zero dedicated EC2. |
| Multi-tenancy? | Pool model (RLS) by default; Silo model for enterprise tier. |
| Two tenant types? | Two Cognito user pools, shared Lambda backend, branching on user pool claim, separate frontends. |
| Estimated cost? | ~$200–500/month idle-to-light, ~$500–800/month for active firm. 3–6× cheaper than always-on. |
| LLM? | Bedrock (Claude Sonnet/Opus + Titan embeddings). Drop direct Anthropic API + Ollama. |
| Frontend? | Two Next.js apps on Amplify Hosting, two subdomains (`app.` and `startups.`). |
| IaC? | Terraform with reusable modules; one module instance per Lambda service. |
