# VC-OS — Local Docker Testing Guide (platform admin, VC firm users, startup founders)

**Status:** v1.0 (2026-11-23). Written against the Docker Compose stack in this repository. The behaviour in
each section is covered by automated tests on real services: platform and VC admin consoles by
`frontend/e2e/admin.spec.ts` and `services/iam/tests/integration/test_admin_console_e2e.py`, documents and
versions by `frontend/e2e/documents.spec.ts`, memo approval by `frontend/e2e/memo-approval.spec.ts`, the
founder journey by `frontend/e2e/startup.spec.ts` and `services/iam/tests/integration/test_startup_onboarding_e2e.py`.
The compose stack itself is checked by `tools/ci/compose_smoke.py`. Where a feature needs a paid API or is not
built yet, this guide says so instead of describing it.

Setup reference: `docs/deployment/DEPLOYMENT_PLAN.md` (§1–§3). This guide covers the hands-on checks.

---

## 0. Before you start

| Item | Value |
|---|---|
| App (VC firms + platform) | http://localhost:3000 |
| Founder app | http://localhost:3000/startup |
| Keycloak (sign-in pages) | http://localhost:8080 |
| Mailpit (local e-mail inbox) | http://localhost:8025 |
| Kafka from the host | `localhost:29092` |

Accounts seeded by the realm file `infrastructure/keycloak/realm-export.json`. The passwords are
**local-development values only** (committed in that file); never use them on a deployed system:

| Account | Password (local only) | Workspace (tenant) | Role | Use it for |
|---|---|---|---|---|
| `platform-admin@vcos.local` | `platform123` | `vcos-platform` | platform_admin | Platform console: tenants, users, costs |
| `platform-viewer@vcos.local` | `platform123` | `vcos-platform` | platform_viewer | Platform console, read-only |
| `admin@vcfund.com` | `admin123` | `fund-demo` (VC firm) | admin | VC firm administration |
| `partner@vcfund.com` | `partner123` | `fund-demo` | partner | Approvals (memo decisions) |
| `analyst@vcfund.com` | `analyst123` | `fund-demo` | analyst | Day-to-day deal work |
| `analyst@otherfund.com` | `OtherFund-dev-only-2026` | `fund-other` (VC firm) | analyst | Isolation checks (another firm) |
| *(you create it)* | *(you choose it)* | `startup-sandbox:<id>` | founder admin | Founder app (self sign-up, §4) |

**Notes (2026-11-23):**
- The seeded firms `fund-demo` and `fund-other` come from the realm file, so they are not in the platform registry
  until a platform admin clicks **Find existing tenants** (§2 step 2). *(Fixed 2026-11-23 — earlier this guide
  listed it as a known gap.)*
- Self-registration is offered **only** on the founder sign-in page (http://localhost:3000/startup). The VC/platform
  sign-in page has no "Register" link, and an account without a workspace that opens the VC app sees "This account
  has no VC-OS workspace" with a link to the founder app. *(Fixed 2026-11-23 — earlier the VC page offered
  "Register".)*
- If the laptop sleeps or hibernates during a test, open connections drop; reload the page (and for automated
  runs use `-Resume`, §5).

**Paid API note:** tests and features that call Anthropic or Tavily are paused until deployment (owner decision
2026-11-19). AI memo *generation*, AI scoring with a cloud model and web research need `ANTHROPIC_API_KEY` /
`TAVILY_API_KEY` in `.env` and spend money; everything else in this guide works without them.

Use a **private/incognito window per account**, or sign out between accounts (VC/platform and founder
sessions use different sign-in clients).

---

## 1. Start (or update) the stack

```powershell
docker compose build
docker compose up -d
```

After pulling changes that touch the realm file (`infrastructure/keycloak/realm-export.json`), re-import it.
Keycloak keeps the realm in Postgres and imports the file only when the realm does not exist, so delete the
realm and restart Keycloak. **This replaces the local `vc-os` realm, including users you created at runtime:**

```powershell
docker compose exec keycloak /opt/keycloak/bin/kcadm.sh config credentials --server http://localhost:8080 --realm master --user admin --password admin
```

```powershell
docker compose exec keycloak /opt/keycloak/bin/kcadm.sh delete realms/vc-os
```

```powershell
docker compose restart keycloak
```

Do not use `kc.sh import --override` for this: that command does not resolve the realm file's
`${KC_SMTP_HOST:mailpit}` placeholder, and Keycloak then cannot send e-mail (found 2026-11-23).

**Login theme (2026-11-23), keeping your users:** a realm created before 2026-11-23 does not use the VC-OS login
theme (which hides "Register" on the VC sign-in page). Instead of re-importing, recreate Keycloak with the theme
folder mounted, sign kcadm in again (recreating the container clears its stored login), and switch the theme:

```powershell
docker compose up -d keycloak
```

```powershell
docker compose exec keycloak /opt/keycloak/bin/kcadm.sh config credentials --server http://localhost:8080 --realm master --user admin --password admin
```

```powershell
docker compose exec keycloak /opt/keycloak/bin/kcadm.sh update realms/vc-os -s loginTheme=vcos
```

Check everything is healthy, then run the automated smoke check (sign-in, upload → ingestion → Kafka → RAG,
memo approval round trip, PDF export):

```powershell
docker compose ps
python tools/ci/compose_smoke.py
```

Expected: every service `(healthy)`; the script ends with `SMOKE PASSED`.

---

## 2. Platform admin (SaaS operator)

1. Open http://localhost:3000, sign in as `platform-admin@vcos.local`.
   **Expected:** you land on **Platform**; the sidebar shows only *Platform* and *Notifications* (no deal pages).
2. **Platform → Tenants:** see the registry (VC firms and startup workspaces), status and plan. On a fresh stack
   it is empty: click **Find existing tenants**. **Expected:** "Added 2 existing tenants: fund-demo, fund-other"
   (plus any founder workspaces); they are listed with their tenant id as name. Clicking again says "No missing
   tenants". The button is not shown to `platform-viewer`.
3. **Create a VC firm:** *New tenant* → tenant id (e.g. `fund-test`), display name, first admin's e-mail and name.
   **Expected:** a temporary password is shown **once**. Note it.
4. **Create a startup workspace by hand** (optional; founders normally sign up themselves, §4): tenant id
   `startup-sandbox:<something>`. **Expected:** same as step 3; the first user gets the role `admin`. That user
   signs in through the **founder app** (http://localhost:3000/startup → *Sign in*), not the VC app, and must accept
   the terms and data notice on the founder home page before the first upload. *(Corrected 2026-11-23: the earlier
   text said the admin gets "admin, viewer".)*
5. **Suspend / reactivate** the new tenant. **Expected:** while suspended its users cannot sign in.
6. **Costs:** the platform usage view shows cost totals per tenant and a CSV export — metadata and totals only,
   never tenant content (owner decision D3, F29).
7. Sign out, sign in as `platform-viewer@vcos.local`. **Expected:** the console is read-only (no create/suspend).
8. **Isolation check:** a platform admin sees no VC firm's or founder's documents, memos or deals: the deal
   pages are not in the sidebar, and the platform account's own workspace is the platform tenant, so every
   tenant-data query returns only that (empty) workspace.

---

## 3. VC firm users (`fund-demo`)

### 3.1 VC admin — `admin@vcfund.com`
1. Sign in at http://localhost:3000. **Expected:** Dashboard; sidebar with Pipeline, Documents, Memos,
   Approvals, Workflows, Portfolio, Usage & cost, Users, Workspace settings, Notifications, Settings.
2. **Users:** *Add user* (e-mail, name, role analyst/partner/viewer/admin). **Expected:** temporary password shown
   once; the new user must change it at first sign-in. Change a role; disable/enable a user. The last admin cannot
   demote, disable or remove themselves (reason shown).
3. **Workspace settings:** AI models (*Standard* or *Self-hosted only*), monthly AI budget, data retention (days),
   web research on/off → *Save settings*. **Expected:** "Saved (version n)". Fund policy documents are never
   deleted by retention.
4. **Usage & cost:** this week's AI cost and the breakdown by model/tool (counts and cost, no content).
5. **Documents:** upload a PDF/DOCX/XLSX. **Expected:** "Stored and indexed"; it appears under *Documents* as v1.
   *Upload new version* → choose a changed file. **Expected:** "Version 2 was stored and indexed; earlier versions
   are kept"; *All 2 versions* shows v1 as "kept · not used for search".
6. **Sensitive data:** upload a text file containing a card number (e.g. `4111 1111 1111 1111`).
   **Expected:** "Quarantined — sensitive data found"; an admin-only item appears under **Approvals**.

### 3.2 VC analyst — `analyst@vcfund.com`
1. Sign in. **Expected:** no *Users*, *Usage & cost* or *Workspace settings* in the sidebar.
2. **Documents:** upload works as in 3.1 step 5.
3. **Memos:** generating a memo calls a paid model (paused). To exercise approval locally, run
   `python tools/ci/compose_smoke.py` (it seeds a memo and runs the approval round trip), or seed one as in
   `frontend/e2e/memo-approval.spec.ts`. On a memo page: **Submit for approval**. **Expected:** "Waiting for approval".
4. **Export:** *Export Markdown* / *Export PDF* download files with the status line, citations and a
   "Confidential — workspace fund-demo" footer.

### 3.3 VC partner — `partner@vcfund.com`
1. Sign in → **Approvals**. **Expected:** the *Approve memo: …* item with *Read the memo before deciding*.
2. *Return to draft* with a comment, or *Approve memo*. **Expected:** the analyst's memo shows the reason, or
   becomes **Approved** (edits locked; *Start a new draft* makes version n + 1). The analyst gets a notification.

### 3.4 Isolation between firms — `analyst@otherfund.com`
Sign in and open **Documents** and **Memos**. **Expected:** none of `fund-demo`'s documents or memos; opening a
`fund-demo` memo URL shows "Not found".

---

## 4. Startup founders (founder app, F04)

Owner decisions 2026-11-23: founders sign up themselves (same Keycloak realm, separate client `vc-os-startup`),
verify their e-mail, and only then create a workspace. Founder and VC workspaces **never exchange data inside
VC-OS** (product principle 6): a founder e-mails materials to a VC; the VC user uploads them in the VC workspace.

### 4.1 Sign up and create the workspace
1. Open http://localhost:3000/startup. **Expected:** "VC-OS for founders" with *Create an account* and *Sign in*.
2. *Create an account* → Keycloak's registration page: e-mail, first and last name, password → *Register*.
   **Expected:** "verify your email" page. The account has **no workspace** yet and cannot use any page.
3. Open **Mailpit** (http://localhost:8025) → the message from VC-OS → click the verification link.
   **Expected:** you return to **Create your startup workspace**.
4. Enter a company name (optional), tick **both** boxes (terms of use; data notice) → *Create workspace*.
   **Expected:** your workspace page with "role: admin". Ticking nothing shows "Accept both documents to continue".
   (The terms text is a **draft awaiting the owner's approval** — see `frontend/src/content/legal.ts`.)

### 4.2 Use the workspace (founder admin)
1. **Documents:** upload a PDF, PPTX, DOCX or XLSX (≤ 25 MB). **Expected:** "Stored and indexed"; the list says
   documents "cannot be changed or deleted. To update one, upload a new version." A `.txt` file or a file over
   25 MB is refused with a clear message.
2. **Upload new version** of the deck. **Expected:** v2 is current; v1 is kept, not used for search.
3. **Team:** add a member (roles: admin or viewer). **Expected:** temporary password shown once. The member signs
   in at http://localhost:3000/startup → *Sign in*, and must accept the current terms before uploading.
4. **Workspace settings:** AI models, budget and web research can be changed; **data retention is not offered**
   (startup documents are never deleted by retention).
5. **Delete workspace** (danger zone): type `DELETE` → *Delete workspace*. **Expected:** everything of the
   workspace is erased (documents, versions, analyses, user accounts), you are signed out, and a confirmation
   e-mail appears in Mailpit.

### 4.2b Feedback and plan (F05, F06 — added 2026-11-26)
1. **Feedback** (sidebar): *Get improvement feedback* (admins). **Expected today:** a clear refusal — no AI model
   has reached the measured quality floor for this task yet (Claude Sonnet 0.778 < 0.80; local models lower), so
   nothing is generated and the review is not counted ("3 of 3 reviews left"). Once a model passes the floor, the
   memo shows strengths, weaknesses, slide-by-slide suggestions with page numbers, a "comparables not available"
   note and a disclaimer, and can be exported.
2. **Plan** (sidebar): current plan (Free), "N of 3 feedback reviews used in the last 30 days", and Pro/Launch shown
   as "Not available yet" until their limits are set in `config/plans.yaml`.
3. **Stripe test payments** (optional, owner): put your `sk_test_…` key in `.env` as `STRIPE_SECRET_KEY`, run
   `./tools/ci/run_tests_docker.ps1 -Script tools/billing/stripe_setup.py` and add the printed `STRIPE_PRICE_*` lines,
   set Pro/Launch limits in `config/plans.yaml`, then run `stripe listen --forward-to localhost:8001/v1/billing/webhook`
   and put its `whsec_…` in `STRIPE_WEBHOOK_SECRET`; `docker compose up -d iam`. *Upgrade* opens Stripe's test checkout
   (card `4242 4242 4242 4242`, any future date and CVC); after payment the plan page shows Pro.

### 4.3 Founder ↔ VC separation checks
1. Sign in as `analyst@vcfund.com` (VC app). **Expected:** the founder's documents are not in *Documents*;
   no founder workspace appears anywhere.
2. In the founder app, the sidebar shows only *Home, Documents, Feedback, Plan, Team, Workspace settings* — no VC pages.
3. A founder account signing in on the VC app (http://localhost:3000) gets no access: its token is valid only for
   the founder client, and the services refuse it elsewhere.
4. The VC sign-in page (http://localhost:3000 while signed out) has **no "Register" link**; the founder page has one.
   A founder who verified the e-mail but has not created a workspace yet and opens http://localhost:3000/dashboard
   sees **"This account has no VC-OS workspace"** with *Open the founder app*, which leads back to onboarding.
5. Sending material to a VC is done **outside VC-OS** (e-mail); the VC user uploads it in the VC workspace.
   (The VC "feedback e-mail" and founder "investor feedback" upload are **Not built** yet — spec F31.)

---

## 5. Automated checks you can run locally

| What | Command | Needs |
|---|---|---|
| Compose stack smoke test | `python tools/ci/compose_smoke.py` | the compose stack |
| Full backend suites (strict, paid APIs paused) | `./tools/ci/run_tests_docker.ps1 -Strict -Resume` | `tools/ci/test_stores.ps1 up`, `tools/ci/agent_e2e_stack.ps1 up`, test Postgres |
| Frontend: type-check, component tests, build, browser tests | `./tools/ci/ui_e2e.ps1` | the e2e stack above |

`-Resume` reuses suites that already passed with unchanged code — use it after an interrupted run (e.g. the
laptop hibernated).

---

## 6. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| "An email … has been sent to your address", but nothing arrives in your real mailbox | Expected locally: Keycloak sends every e-mail to the local Mailpit inbox (http://localhost:8025), never to the internet. Open Mailpit, find "Verify email" and click the link. For real delivery, add your provider's `KC_SMTP_*` values to `.env` (see `.env.example`) and run `./tools/keycloak/apply_smtp.ps1` (added 2026-11-26). |
| Clicking "Verify email" shows "We are sorry… Action expired" | The link was older than its validity (5 minutes before 2026-11-26; now 12 hours — realm `actionTokenGeneratedByUserLifespan`). Sign in again at http://localhost:3000/startup with the same e-mail and password, click *Click here to re-send the email* on the verification page, and use the NEW message in Mailpit. |
| No verification e-mail in Mailpit | Keycloak sends to `mailpit:1025` (realm setting). Check `docker compose ps mailpit`; re-import the realm (§1) if the realm predates 2026-11-23. |
| Founder sees "Sign-in did not complete" | The startup client's redirect URIs allow `http://localhost:3000/startup/*` and `:3001`; use one of those. |
| "Too many attempts" when creating a workspace | Onboarding is rate-limited (5 attempts per account, 20 per address, per hour). Wait an hour or use another account. |
| Upload refused "Accept the current terms" | A team member has not accepted the current versions: accept on the founder home page. |
| Port already in use (3000/8080/9090) | Another local project holds it (see F17 notes); stop it or change the published port. |

## 7. Stop

```powershell
docker compose down
```
(`docker compose down -v` also deletes all local data volumes.)
