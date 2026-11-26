/** @type {import('next').NextConfig} */

// There is no API gateway in front of the backend services: each is its own FastAPI container
// serving /v1/... . The browser calls /svc/<service>/v1/... (frontend/src/lib/api.ts) and these
// rewrites proxy it to that service, so one service's paths can never collide with another's.
// Destinations default to Docker Compose service names (port 8000); override with
// <NAME>_SERVICE_URL for local runs (tools/ci/agent_e2e_stack.ps1 prints them).
// Fixed 2026-11-19: the old rewrites mapped /api/v1/... to /api/v1/... on each service, a path no
// service serves, so every page request returned 404.
const SERVICES = {
  screening: "SCREENING_SERVICE_URL",
  memo: "MEMO_SERVICE_URL",
  financial: "FINANCIAL_SERVICE_URL",
  risk: "RISK_SERVICE_URL",
  portfolio: "PORTFOLIO_SERVICE_URL",
  approval: "APPROVAL_SERVICE_URL",
  "agent-runtime": "AGENT_RUNTIME_SERVICE_URL",
  ingestion: "INGESTION_SERVICE_URL",
  eval: "EVAL_SERVICE_URL",
  iam: "IAM_SERVICE_URL",
};

const nextConfig = {
  output: "standalone",
  async rewrites() {
    return Object.entries(SERVICES).map(([name, envVar]) => ({
      source: `/svc/${name}/:path*`,
      destination: `${process.env[envVar] || `http://${name}:8000`}/:path*`,
    }));
  },
};

export default nextConfig;
