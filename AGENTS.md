# ScholarAI Agent Instructions

## Efficient Repository Workflow

**Primary objective:** Minimize unnecessary file reads, repeated exploration, redundant commands, and wasted context without sacrificing correctness, security, maintainability, or test coverage.

### A. Inspect Once

- Inspect the repository structure and relevant architecture at the beginning of each task.
- Identify relevant files, modules, dependencies, existing services, models, tests, and integration points.
- Read relevant files sufficiently before implementing changes.
- Avoid repeatedly inspecting unchanged files or rediscovering information already established.

### B. Maintain Working Notes

- Maintain concise working notes containing important file paths, architectural findings, dependencies, implementation decisions, and outstanding issues.
- Reuse previously established findings when they remain valid.
- Update notes when implementation decisions or relevant files change.
- After context compaction or session restart, use existing notes and Git state to resume efficiently.
- Do not repeat completed investigation without a concrete reason.

### C. Implement Directly

- Once sufficient context is available, move from investigation to implementation.
- Follow the existing architecture and coding conventions.
- Reuse existing services, models, utilities, and components where appropriate.
- Avoid duplicate implementations and unnecessary abstractions.
- Use targeted searches and relevant code sections instead of repeatedly reading entire files.
- Do not perform unrelated refactoring or formatting.

### D. Verify Efficiently

- Run the most relevant targeted tests first.
- Run broader regression tests when changes affect shared functionality or integration points.
- If a test fails, inspect the specific failure and relevant implementation.
- Do not rerun successful tests without a reason.
- Inspect the final Git diff and check for unintended changes.
- Verify security-sensitive changes independently.
- Never claim that functionality or tests were verified unless they were actually checked.

### E. Read Files Again When Necessary

Do not prohibit rereading files completely.

Read a file again when:

- Its contents have changed.
- New dependencies or integration requirements are discovered.
- Previous context is missing or unreliable.
- A test failure requires additional investigation.
- Security or correctness requires independent verification.
- A final review requires checking the complete implementation.

**Important:** Eliminating unnecessary reads is the goal, not eliminating necessary inspection.
