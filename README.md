# ScholarAI
An AI-powered autonomous scholarship platform that discovers, verifies, matches, and assists students with fully funded Master's scholarship applications worldwide.

## Architecture baseline (Phase 1 — draft for approval)

Phase 1 architecture and planning documentation is complete and awaiting approval. **No application code has been implemented yet.** The baseline follows the primary reference [`docs/reference/Scholarship Platform Architecture and Technical Design.pdf`](docs/reference/Scholarship%20Platform%20Architecture%20and%20Technical%20Design.pdf) with clearly marked proposals for gaps where the project brief extends the PDF.

- **Start here:** [`docs/architecture/README.md`](docs/architecture/README.md) — architecture index, quick orientation, and approval checklist.
- **Approval decisions and risks:** [`docs/architecture/12-risks-and-open-questions.md`](docs/architecture/12-risks-and-open-questions.md) — conflicts, proposed additions, assumptions A1–A5, open questions, and risk register.

### Architecture documents

| # | Document |
|---|---|
| 01 | [Project overview](docs/architecture/01-project-overview.md) |
| 02 | [System architecture](docs/architecture/02-system-architecture.md) |
| 03 | [System diagrams](docs/architecture/03-system-diagrams.md) |
| 04 | [Database design](docs/architecture/04-database-design.md) |
| 05 | [API design](docs/architecture/05-api-design.md) |
| 06 | [AI agent architecture](docs/architecture/06-ai-agent-architecture.md) |
| 07 | [Security and privacy](docs/architecture/07-security-and-privacy.md) |
| 08 | [Deployment architecture](docs/architecture/08-deployment-architecture.md) |
| 09 | [Project structure](docs/architecture/09-project-structure.md) |
| 10 | [Development roadmap](docs/architecture/10-development-roadmap.md) |
| 11 | [Architecture decisions](docs/architecture/11-architecture-decisions.md) |
| 12 | [Risks and open questions](docs/architecture/12-risks-and-open-questions.md) |

### Baseline at a glance

- **Architecture:** modular monolith (11 modules, enforced boundaries) + separate Celery background worker processes + independent Chrome extension (Manifest V3).
- **Stack:** Next.js / React / TypeScript web app; Python / FastAPI backend; PostgreSQL (with RLS and full-text search); Redis + Celery + Celery Beat; S3-compatible object storage; TypeScript MV3 extension.
- **Scope:** Master's-only, fully funded opportunities worldwide; uncertain funding is labelled **Funding Needs Verification**, never treated as verified; documents are always optional.
- **AI safety:** 10 scoped agents inside a persisted orchestration state machine; deterministic rules decide eligibility; no agent can approve or submit.
- **Approval:** an application version is immutable and hash-bound; "Approve & Apply" is single-use, expires after 24 hours, and is voided by any material change or readback mismatch; unclear submission results are **Submission Unconfirmed** and never auto-retried.

### Status and next step

- **Done in Phase 1:** documentation only (`docs/architecture/` + reference PDF + this README update).
- **Not started:** all code, configs, migrations, dependencies, and tests.
- **To proceed:** review and approve the baseline and the open decisions in [`docs/architecture/12-risks-and-open-questions.md`](docs/architecture/12-risks-and-open-questions.md). After approval, the next step is **Phase 1B — Foundation bootstrap**, followed by a demo and explicit go-ahead before Phase 2.
