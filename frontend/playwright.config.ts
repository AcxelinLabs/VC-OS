import { defineConfig, devices } from "@playwright/test";

/**
 * Browser end-to-end tests against the REAL stack (no mocks): Keycloak sign-in, the ingestion,
 * approval, memo, financial, portfolio and agent-runtime services, Kafka, Postgres and the
 * S3-compatible store. Start it first:
 *   ./tools/ci/test_stores.ps1 up; ./tools/ci/agent_e2e_stack.ps1 up
 * then: npx playwright test   (or tools/ci/ui_e2e.ps1)
 * No test calls a paid model API (memo generation is not exercised; memos are seeded).
 */
const svc = (port: number) => `http://localhost:${port}`;

export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  expect: { timeout: 20_000 },
  workers: 1,                       // tests share the demo tenant's queue
  fullyParallel: false,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:3001",
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
  },
  webServer: {
    command: "npx next dev --port 3001",   // 3000 is taken on dev machines that run Grafana
    url: "http://localhost:3001",
    timeout: 180_000,
    reuseExistingServer: true,
    env: {
      NEXT_PUBLIC_KEYCLOAK_URL: "http://localhost:58080",
      NEXT_PUBLIC_KEYCLOAK_REALM: "vc-os",
      NEXT_PUBLIC_KEYCLOAK_CLIENT: "vc-os-frontend",
      FINANCIAL_SERVICE_URL: svc(58101),
      PORTFOLIO_SERVICE_URL: svc(58102),
      MEMO_SERVICE_URL: svc(58104),
      INGESTION_SERVICE_URL: svc(58105),
      APPROVAL_SERVICE_URL: svc(58106),
      AGENT_RUNTIME_SERVICE_URL: svc(58107),
      EVAL_SERVICE_URL: svc(58108),
      IAM_SERVICE_URL: svc(58109),
    },
  },
});
