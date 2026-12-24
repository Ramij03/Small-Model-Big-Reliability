# Small-Model-Big-Reliability

Read `SPEC.md` for the project rules. Where they differ, "Agreed changes to the spec" in `.claude/prds/small-model-big-reliability.prd.md` wins.

## Workflow: ECC

In this project, use the ECC plugin (`ecc:*`) skills for every development step. This replaces the global instructions to use the `superpowers` and `mattpocock-skills` plugins and the global `system-design` skill. Do not run a second skill for a step that ECC covers.

Load only the skills that the current task needs. Skip skills for stacks this project does not use.

| Step | ECC skill |
|---|---|
| Requirements | `intent-driven-development`, `product-capability` |
| Planning | `blueprint` for multi-session work, otherwise `orch-add-feature` |
| Building the first version from a spec | `orch-build-mvp` |
| Architecture | `hexagonal-architecture` when boundaries need it, `architecture-decision-records` |
| API design | `api-design`, `contract-first` |
| Backend | `backend-patterns`, `error-handling`, plus the skill for the chosen framework |
| Auth and authorization | `security-review` |
| Rate limiting | `api-design`, `backend-patterns`; `redis-patterns` only if Redis is used |
| Database schemas and queries | `postgres-patterns` (or the chosen database's skill), `database-migrations` |
| UI design | `frontend-design-direction`, `design-system` |
| Frontend | `frontend-patterns`, `frontend-a11y`, plus the skill for the chosen framework |
| Tests | `tdd-workflow`, `e2e-testing` |
| Bug fixes | `orch-fix-defect` |
| Code review | `code-reviewer` agent, plus the reviewer agent for the language |
| Security review | `security-reviewer` agent for auth, user input, queries, secrets and external calls |
| QA before finishing | `verification-loop`, `browser-qa` |
| Release | `deployment-patterns`, `production-audit` |

## Rules

- Get approval for the plan before writing code, and approval before each commit.
- Match the process to the size of the change. A trivial fix needs no plan.
- ECC hooks are off (`ECC_HOOKS_ENABLED=false` in `.claude/settings.local.json`).
