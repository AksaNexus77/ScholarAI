# 03 — System Diagrams

> **Status:** Phase 1 architecture baseline — draft for approval.
> All diagrams below are Mermaid. Source mapping: diagrams 1–6 correspond to PDF Diagrams 1–7; the application status machine and module layering diagram are derived from PDF §3 and §5.

## Diagram index

| # | Diagram | PDF source | Purpose |
|---|---|---|---|
| 1 | High-level system architecture | Diagram 1 | Web app, extension, monolith processes, data stores, external services |
| 2 | Backend module dependencies | Diagram 2 | One-way "uses" rules between the 11 modules |
| 3 | Module internal layering | PDF §3 text | `api → application → domain ← infrastructure`; `public.py` only import surface |
| 4 | AI multi-agent orchestration | Diagram 3 | Persisted state machine, 10 agents, approval gate |
| 5 | End-to-end workflow | Diagram 4 + prompt 21 steps | Discovery → matching → approval → submission |
| 6 | End-to-end sequence (21 steps) | Prompt §7 + PDF §§5, 7 | Actor-level sequence across web, API, worker, extension, portal |
| 7 | Application status state machine | PDF §5 | Canonical application statuses and transitions |
| 8 | Chrome extension architecture | PDF §7 + Diagram 6 | Components, permissions, pairing and command flow |
| 9 | Deployment architecture | Diagram 7 | TLS proxy, private network, containers, data services |

---

## 1. High-level system architecture

```mermaid
flowchart LR
  S["Student"]

  subgraph CLIENT["Student side"]
    W["Next.js web app"]
    E["Chrome extension (Manifest V3)"]
  end

  subgraph MONO["Modular monolith: one codebase, one image, three process roles"]
    A["FastAPI API process"]
    B["Scheduler: Celery Beat, exactly one"]
    K["Worker processes: Celery"]
    AI["AI orchestration layer in shared code"]
  end

  subgraph DATA["Private data services"]
    DB[("PostgreSQL")]
    R[("Redis queue and rate limits")]
    O[("Object storage")]
  end

  P["Scholarship portals"]
  X["Official sites and search API"]
  L["LLM provider"]

  S --> W
  S --> E
  E <-->|"visible page only, typed commands"| P
  W -->|"HTTPS, HttpOnly session and CSRF"| A
  E -->|"HTTPS, scoped bearer token"| A
  A --> DB
  A --> R
  A --> O
  B --> R
  R --> K
  K --> DB
  K --> O
  K --> AI
  AI --> L
  K --> X
```

**Consistency notes**

- The API, workers, and scheduler are **processes of the same monolith**, not services. Workers import the same `scholar` modules.
- Web and extension talk **only** to the API.
- Scheduler (Celery Beat) has exactly one replica; worker replicas scale per queue.
- The extension never calls an LLM; the AI orchestration layer lives inside the backend and is invoked by workers.
- Redis is ephemeral (queue, rate limits); PostgreSQL is the source of truth.

---

## 2. Backend module dependencies

Arrows mean "uses" (PDF Diagram 2). Cross-module use is allowed only through the target module's `public.py` interface or its published domain events.

```mermaid
flowchart TB
  admin["admin"] --> scholarships["scholarships (discovery + verification)"]
  admin --> ai["ai (orchestration)"]
  browser["browser"] --> applications["applications"]
  applications --> assessment["assessment (eligibility + matching)"]
  applications --> documents["documents"]
  applications --> profiles["profiles"]
  applications --> ai
  assessment --> profiles
  assessment --> documents
  assessment --> scholarships
  scholarships --> ai
  documents --> ai
  documents --> identity["identity"]
  profiles --> identity
  identity --> audit["audit (append-only)"]
  events{{"domain events + outbox"}} -.-> notifications["notifications"]
  events -.->|"audit events from all modules"| audit
```

**Consistency notes**

- Dependency direction is one-way: `admin` → public interfaces; `browser` → `applications`; `applications` → `assessment`, `documents`, `profiles`, `ai`; `assessment` → `profiles`, `documents`, `scholarships`; `scholarships`/`documents` → `ai`; `documents`/`profiles` → `identity`; `identity` → `audit`; events → `notifications` (and audit).
- `ai` depends on no business module. Modules register their agent steps with `ai`.
- `notifications` and `audit` are event-fed sinks; no module writes to their tables directly.
- Solid edges match PDF Diagram 2. The dashed `events -> audit` edge is an elaboration to make the audit sink explicit; `admin` uses only public interfaces of the modules shown plus other modules' public interfaces (not private repositories).
- Enforced in CI with `import-linter`; a forbidden import fails the build.

---

## 3. Module internal layering

```mermaid
flowchart TB
  subgraph MOD["One module: api / application / domain / infrastructure"]
    API["api: routers, request and response schemas"]
    APP["application: use cases, transactions, event handling"]
    DOM["domain: entities, rules, invariants, no I/O"]
    INF["infrastructure: repositories, ORM models, adapters"]
    API --> APP
    APP --> DOM
    APP --> INF
    INF --> DOM
  end
  OTHER["Other module"] -->|"imports only public.py"| PUB["public.py: DTOs, service interfaces, event contracts"]
  PUB --> APP
  EVT["Outbox dispatcher"] -->|"delivers domain events"| SUB["Event subscribers (same or other module)"]
  SUB --> APP
```

- `domain` imports nothing from `api`, `application`, or `infrastructure`.
- Other modules never import `infrastructure` or repositories.
- Events that start jobs are inserted into `outbox` in the same transaction as the state change.

---

## 4. AI multi-agent orchestration

```mermaid
flowchart TB
  Q["Queued job from Celery worker"] --> O["Orchestrator: persisted state machine, budget, permissions"]
  O --> P["Profile Agent"]
  O --> D["Document Agent"]
  O --> R["Research Agent"]
  O --> N["Notification Agent"]
  R --> V["Verification Agent"]
  V --> E["Eligibility Agent"]
  D --> E
  P --> E
  E --> M["Matching Agent"]
  M --> AP["Application Agent"]
  AP --> H{"Student approves exact version hash?"}
  H -->|"yes: live single-use approval"| BR["Browser Agent"]
  H -->|"no: edits or missing items"| AP
  BR --> T["Tracking Agent"]
```

**Consistency notes**

- Matches PDF Diagram 3: `Queued job → Orchestrator`; orchestrator fans out Profile/Document/Research/Notification; Research → Verification → Eligibility; Document and Profile → Eligibility; Eligibility → Matching → Application → Student approval → Browser → Tracking.
- **No agent can approve or submit.** The Student approval gate is outside agent authority; the Browser Agent can only plan commands, and the extension executes only with a valid server-side grant.
- Deterministic (no LLM): Profile, Notification, Tracking agents, and Eligibility rule decisions. LLM-assisted with structured outputs: Document, Research, Verification, Application, Browser planning; Matching rules/scores are computed in code (LLM may only phrase explanations from computed factors, never alter scores or preferences).
- Shared contract: input `{workflow_id, task_id, user_id, input, schema_version}` → output `{status, output, evidence, errors}`.
- Details: [06 — AI agent architecture](06-ai-agent-architecture.md).

---

## 5. End-to-end workflow

```mermaid
flowchart TD
  A["Register, profile, fields"] --> B["Optional documents, connect Chrome"]
  B --> C["Discover and verify"]
  C --> D["Eligibility and matching"]
  D --> F{"Required items present?"}
  F -->|"no"| G["Notify student"]
  G --> H["Student adds item"]
  H --> D
  F -->|"yes"| I["Prepare version and drafts"]
  I --> J["Fill form, save draft if supported"]
  J --> K["Student reviews everything"]
  K -->|"edit"| I
  K -->|"Approve and Apply"| L{"Readback matches hash?"}
  L -->|"no"| I
  L -->|"yes"| M["Submit"]
  M --> N{"Confirmation recognised?"}
  N -->|"yes"| P["Submitted, store receipt"]
  N -->|"no"| Q["Submission Unconfirmed"]
```

Matches PDF Diagram 4. Document upload and browser connection are optional at registration; `Required items present?` refers to **application** requirements, not profile-completion gating.

---

## 6. End-to-end sequence (21-step student workflow)

This sequence implements the 21 workflow steps in the brief; the table after the diagram maps each step.

```mermaid
sequenceDiagram
  actor S as Student
  participant W as Web dashboard
  participant A as API: modular monolith
  participant K as Worker and AI orchestration
  participant X as Chrome extension
  participant P as Scholarship portal

  S->>W: Register, verify email, sign in
  W->>A: Create account and session
  S->>W: Complete profile and preferred academic fields
  W->>A: Save profile, academic records, preferred fields
  S->>W: Optionally upload available documents
  W->>A: Upload document versions
  S->>W: Request browser pairing code
  W->>A: Create 5-minute one-time pairing code
  S->>X: Enter pairing code
  X->>A: Exchange code for revocable scoped token
  A-->>X: Browser-endpoints-only token
  S->>W: Start discovery, or scheduled refresh runs
  W->>A: POST workflow discovery
  A->>K: Queue research via outbox
  K->>K: Research Agent finds candidates, Verification Agent checks official sources
  K->>A: Store cycles, sources, claims with quotes
  K->>A: Eligibility rules, gaps, Matching Agent score and reasons
  A-->>W: Matches, missing items, notifications
  S->>W: Supply missing information or documents
  W->>A: Update profile or upload document, re-assess
  S->>W: Start application preparation
  W->>A: Create application version
  A->>K: Application Agent drafts answers from confirmed facts
  K-->>X: Fill, attach, save draft commands on bound origin
  X->>P: Act only on bound HTTPS origin
  X->>A: Result and readback
  A-->>W: Ready for Review notification
  S->>W: Review every field, document, declaration, destination
  S->>W: Tick legal declarations and click Approve and Apply
  W->>A: Approval for exact version hash
  A-->>X: Readback request, then submit grant only if hash still matches
  X->>P: Click submit once
  X->>A: Confirmation or unknown result
  A-->>W: Submitted with receipt, or Submission Unconfirmed
  S->>W: Record Under Review, Accepted, or Rejected update
```

**Workflow step traceability**

| Step | Workflow step (brief §7) | Components | Guarantee |
|---|---|---|---|
| 1 | Student registers | Web, `identity` | Email verified; unique email; session with CSRF protection |
| 2 | Completes profile | Web, `profiles` | Profile usable with no documents |
| 3 | Selects preferred Master's fields | Web, `profiles` taxonomy | Multi-select hierarchy + explicit custom text; AI never silently changes selections |
| 4 | Uploads any optional documents | Web, `documents`, worker | Optional; scan + extract; versioned |
| 5 | Connects own Chrome browser | Web, `browser`, extension | 5-min one-time code → revocable scoped token |
| 6 | AI discovers fully funded Master's worldwide | Worker, `ai`, `scholarships` | Master's only; official sources; candidates deduped |
| 7 | Verification Agent checks official sources | Worker, `scholarships` | Claims need verbatim quotes on official domains; conflicts to review |
| 8 | Eligibility Agent evaluates requirements | `assessment` | Deterministic rules; `pass / fail / unknown`; unknown ≠ pass |
| 9 | Matching compares with profile/preferences | `assessment` | Score + reasons; preferred fields considered; no preference mutation |
| 10 | System identifies missing info/documents | `assessment`, `documents` | Requirement Need × State; input hash for staleness |
| 11 | Dashboard notifies missing requirements | `notifications`, dashboard | What is missing, why, and how to supply it |
| 12 | Student supplies missing items | Web, `profiles`/`documents` | Events trigger re-evaluation |
| 13 | AI prepares application details and drafts | `ai`, `applications` | Drafts only from confirmed facts; gaps become questions |
| 14 | Browser Agent prepares via authorized browser | `browser`, extension | Typed commands on bound HTTPS origin; per-portal policy checked |
| 15 | Saved as draft when portal supports it | Extension, portal | Only permitted commands; manual fallback if unsupported |
| 16 | Dashboard notifies ready for review | `notifications` | Ready-for-approval alert |
| 17 | Student reviews every field, document, declaration, destination | Web, `applications` | Approval screen shows version hash and exact content |
| 18 | Student explicitly approves specific application | Web, API | Version hash + fresh sign-in + personally ticked declarations; single live approval; 24 h expiry |
| 19 | Browser Agent submits only after valid approval | Browser Agent, extension, `browser` | Readback must match hash; any difference voids approval; submit clicked once |
| 20 | System verifies submission result | Extension, `applications` | Recognised confirmation required; receipts stored |
| 21 | Status and reference info updated | `applications`, `notifications` | `Submitted` or `Submission Unconfirmed`; student enters Under Review / Accepted / Rejected |

---

## 7. Application status state machine

```mermaid
stateDiagram-v2
  state "Missing Information" as MissingInformation
  state "Ready for Review" as ReadyForReview
  state "Awaiting Approval" as AwaitingApproval
  state "Submission Unconfirmed" as SubmissionUnconfirmed
  state "Under Review" as UnderReview

  [*] --> Discovered
  Discovered --> Verified
  Verified --> Matched
  Matched --> Preparing
  Preparing --> MissingInformation: required items missing
  MissingInformation --> Preparing: student supplies items and re-evaluation runs
  Preparing --> ReadyForReview: version complete
  ReadyForReview --> Preparing: edits or material change
  ReadyForReview --> AwaitingApproval: student approves exact version hash
  AwaitingApproval --> Preparing: approval voided, expired, or readback mismatch
  AwaitingApproval --> Submitted: confirmation recognised
  AwaitingApproval --> SubmissionUnconfirmed: result unclear or interrupted submit
  SubmissionUnconfirmed --> Submitted: student later confirms submission
  Submitted --> UnderReview: student update
  UnderReview --> Accepted: student update
  UnderReview --> Rejected: student update
  Accepted --> [*]
  Rejected --> [*]
```

**Notes**

- Source: PDF §5 status sequence `Discovered → Verified → Matched → Preparing ⇄ Missing Information → Ready for Review → Awaiting Approval → Submitted or Submission Unconfirmed → Under Review → Accepted or Rejected`.
- **Under Review, Accepted, Rejected are entered by the student** (PDF).
- `Submission Unconfirmed` is reachable only after an approval existed; it is never auto-converted to `Submitted` without recognised confirmation. Submit is never retried automatically.
- Any material change after approval (answers, documents, profile facts, scholarship rules, destination) voids the approval and returns the application to preparation.

---

## 8. Chrome extension architecture

### 8.1 Extension components

```mermaid
flowchart LR
  subgraph EXT["Chrome extension: Manifest V3 package"]
    POP["Popup: pairing code entry, connection status, revoke"]
    BG["Background service worker: poll commands, state guard, origin allowlist"]
    CS["Content script: inspect, fill, select, readback on bound origin"]
    ST["chrome.storage: connection metadata, token handle"]
    AL["chrome.alarms: wake-up polling"]
  end

  subgraph BACKEND["Backend API"]
    BA["browser endpoints: scoped bearer token only"]
    BM["browser module + Browser Agent"]
    AP["applications + approval service"]
  end

  PORTAL["Scholarship portal: bound HTTPS origin"]

  POP --> BG
  AL --> BG
  BG --> ST
  BG -->|"HTTPS poll and report"| BA
  BA --> BM
  BM --> AP
  BG -->|"chrome.scripting / messages"| CS
  CS -->|"visible form fields only"| PORTAL
```

- Permissions: `storage`, `alarms`, `scripting`; host access requested per portal (HTTPS). **No** `history`, `cookies`, or `debugger`.
- The extension never calls an LLM and never executes downloaded code; commands are a fixed typed enum: `inspect`, `fill`, `select`, `attach`, `next`, `readback`, `submit`.
- No access to unrelated browsing history; content script activates only on the origin bound to the application and never reads unrelated tabs.

### 8.2 Pairing, command, and submit sequence

```mermaid
sequenceDiagram
  participant S as Student
  participant W as Web app
  participant A as API and Browser Agent
  participant E as Extension
  participant P as Portal

  S->>W: Request pairing code
  W-->>S: One-time code, 5 minute expiry
  S->>E: Enter code
  E->>A: Exchange for scoped token
  A-->>E: Revocable token usable only on browser endpoints
  E->>A: Poll for commands
  A-->>E: Inspect and fill commands
  E->>P: Act on approved origin over HTTPS
  E->>A: Result and readback
  S->>W: Approve and Apply
  W->>A: Approve version hash
  A-->>E: Readback, then submit grant
  E->>A: Current form values
  A-->>E: Submit only if unchanged and approval still live
  E->>P: Click submit once
  E->>A: Confirmation or unknown
  A-->>W: Submitted or Submission Unconfirmed
```

- Commands wait if the browser is closed, then expire. Extended browser inactivity is handled by MV3 alarms + server-held state.
- Expired portal session → pause and ask the student to sign in.
- Changed layout or low confidence → stop, show the field, never guess.
- Interruption → inspect the page again before continuing; if interrupted during submit → `Submission Unconfirmed`.
- Per-portal automation policy: unknown or forbidden automation → manual mode; CAPTCHA/OTP/identity checks are always completed by the student.
- Attachment: one-time short-lived download links; if a portal blocks automated attaching, the student attaches the file.

---

## 9. Deployment architecture

```mermaid
flowchart LR
  U["Student browser and Chrome extension"] -->|"HTTPS"| T["TLS proxy"]
  T --> W["web container: Next.js"]
  T --> A["api container: FastAPI"]

  subgraph PRIVATE["Private network"]
    A
    K["worker containers: Celery"]
    B["one scheduler: Celery Beat"]
    D[("PostgreSQL: managed, encrypted, PITR")]
    R[("Redis: queue and rate limits")]
    S[("Object storage: private, versioned, encrypted")]
  end

  A --> D
  A --> R
  A --> S
  B --> R
  R --> K
  K --> D
  K --> S
  K -->|"outbound HTTPS with egress allowlist"| EXT["Official sites, search API, LLM provider, email provider"]
```

- Diagram matches PDF Diagram 7 plus the outbound dependency that workers have on external services.
- Backups: PostgreSQL point-in-time recovery + versioned object storage; encrypted; **RPO ≤ 15 min, RTO ≤ 4 h**.
- See [08 — Deployment architecture](08-deployment-architecture.md) for environments, CI/CD, and monitoring.

---

## 10. Diagram maintenance rules

- Update the diagram in the same change as the code or design that changes it.
- Keep diagrams consistent with: 11 modules, 10 agents, 12 application statuses, 5 funding statuses, 7 required-document states (2 Need values × 5 State values), 7 browser commands, and 4 process/deployment groups (web, API, worker, scheduler + one extension).
- Validate changed Mermaid blocks (Mermaid CLI or IDE preview) before merging; Mermaid syntax errors fail documentation review.
