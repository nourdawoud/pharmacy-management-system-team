# Pharmacy Management System — Project Dashboard

**Repository:** [nourdawoud/pharmacy-management-system-team](https://github.com/nourdawoud/pharmacy-management-system-team)  
**Default branch:** `main`  
**Last status review:** 21 December 2026

## Current release status

| Area | Status | Evidence / next action |
|---|---|---|
| Premium SaaS UI integration | Merged | [PR #33](https://github.com/nourdawoud/pharmacy-management-system-team/pull/33) — merge recorded; the branch comparison showed zero changed files because the same UI tree was already present on main. |
| Authentication and protected routes | Browser check passed | [Issue #27](https://github.com/nourdawoud/pharmacy-management-system-team/issues/27) |
| Medicine management | Browser check passed | [Issue #27](https://github.com/nourdawoud/pharmacy-management-system-team/issues/27) |
| Inventory and expiry views | Browser check passed | [Issue #27](https://github.com/nourdawoud/pharmacy-management-system-team/issues/27) |
| Sales, receipt, and stock deduction | Browser check passed | [Issue #27](https://github.com/nourdawoud/pharmacy-management-system-team/issues/27) |
| Supplier and purchase workflow | Owner reports functional; final pending/arrived behavior should be confirmed in the demo | [Issue #27](https://github.com/nourdawoud/pharmacy-management-system-team/issues/27) |
| Automated tests | <span style="color:green">Passed</span> on the merged main commit — GitHub Actions run #40 | [Workflow run](https://github.com/nourdawoud/pharmacy-management-system-team/actions/runs/50827452086) |
| Documentation | Delegated to Claude | Previous draft PR [#23](https://github.com/nourdawoud/pharmacy-management-system-team/pull/23) was closed without merging |
| Payment success pop-up | Open UI polish item | [Issue #32](https://github.com/nourdawoud/pharmacy-management-system-team/issues/32) |
| GitHub Projects board | Not created yet | Create a real Projects board and add the open issues; this repository dashboard is a status page, not a Projects V2 board |
| Deployment | Not deployed | Choose a hosting provider, connect its account, configure persistent SQLite storage or a production database, and set production secrets |

## Remaining work

### P1 — Release readiness
- [ ] Create and populate a GitHub Projects board using the open project issues.
- [ ] Re-run automated tests against the final `main` commit.
- [ ] Confirm supplier purchase pending → arrived updates stock once.
- [ ] Prepare and rehearse the final demonstration.

### P2 — Final polish and operations
- [ ] Replace the unwanted post-payment “Print Receipt” pop-up with a suitable confirmation/receipt action — [Issue #32](https://github.com/nourdawoud/pharmacy-management-system-team/issues/32).
- [ ] Select hosting and configure persistent production data storage — [Issue #31](https://github.com/nourdawoud/pharmacy-management-system-team/issues/31).
- [ ] Deploy and verify the live application, secrets, persistence, and smoke tests.
- [ ] Complete documentation through the delegated documentation workflow.

## Important deployment note

The current application stores its SQLite database at a fixed local project path (`pharmacy.db`). A production deployment must provide persistent storage or migrate to a managed database. Do not deploy with ephemeral storage and assume pharmacy records will survive restarts. Production must also use a strong secret key and a production WSGI server.

## Project tracking

Open work is tracked in GitHub Issues:
- [#29 Agile backlog and project tracking](https://github.com/nourdawoud/pharmacy-management-system-team/issues/29)
- [#31 Production deployment readiness](https://github.com/nourdawoud/pharmacy-management-system-team/issues/31)
- [#32 Post-payment receipt pop-up](https://github.com/nourdawoud/pharmacy-management-system-team/issues/32)

This file is a repository status dashboard. It does not replace the interactive GitHub Projects board.
