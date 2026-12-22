# Scrum Meeting Notes

Only the 24 October entry is recorded as a Scrum meeting. The progress log after it is compiled from the team's task list and Git history; its dates are commit dates, not meeting dates.

## Meeting 1

**Meeting number:** 1
**Date:** 24 October 2026

### Sprint goal
Choose a project idea and set up the team.

### Planned work
| Task | Acceptance criteria |
|---|---|
| Finalize the project idea | One idea chosen |
| Create the GitHub repository | Repository available to the team |
| Distribute tasks | Each member has a task |
| Visualize a working demo | Agreed picture of the demo |

### Decisions made
- Explored ideas and agreed to vote between Pharmacy Management System, Clinic Management, and Event Management & Ticket Booking System.
- Distributed roles and made Nour the Scrum Master.
- Reviewed deadlines and deliverables.

### Next meeting
Agenda: finalize the idea, create the GitHub repository, distribute tasks, visualize a working demo.

# Progress log

## Project setup (late October to November)

**Sprint goal:** Agree the idea and the technical approach

| Team member | Completed | Evidence (issue/PR/commit) |
|---|---|---|
| Team | Chose Pharmacy Management System | No commit evidence |
| Team | Created GitHub repository with an issue for each member | GitHub Issues |
| Team | Visualized a prototype | No commit evidence |
| Team | Decided on the tech stack | No commit evidence |

## Database and foundations (29 November)

**Sprint goal:** Build the database and core modules

| Team member | Completed | Evidence (issue/PR/commit) |
|---|---|---|
| Omar | Database work and medicines table schema | create medicines table schema |
| nourdawoud | Inventory status: alerts, reorder level, expiry | Add inventory status and alerts |
| Omar | SQLite connection, Flask requirements and base structure | add SQLite connection and init_db helper |

## Integration fixes and tests (29 November)

**Sprint goal:** Make the modules consistent and tested

| Team member | Completed | Evidence (issue/PR/commit) |
|---|---|---|
| Omar | Renamed min_stock_level to reorder_level; added barcode lookup and setup instructions | rename and barcode commits |
| Omar | Tests for medicine features | add CRUD, search, validation and integration tests |
| nourdawoud | Flask application factory, inventory blueprint and inventory fixes | Add Flask application factory |

## Features and module integration (29-30 November)

**Sprint goal:** Complete features and connect them in one app

| Team member | Completed | Evidence (issue/PR/commit) |
|---|---|---|
| Omar | Medicine search, edit, deactivate, stricter validation, pages and tests | medicine commits |
| Shrouk, nour mohamed | Sales and supplier pages | Add integrated sales and supplier web interfaces |
| nada | Integrated authentication, dashboard, sales, inventory, supplier and purchases | Integrate ... commits |
| nourdawoud | Inventory, login and dashboard pages; supplier and purchase schema | 30 November commits |

## Phase 1 finalized (by 1 December)

**Sprint goal:** Deliver a working Phase 1 demo

| Team member | Completed | Evidence (issue/PR/commit) |
|---|---|---|
| Team | Finalized Phase 1 software | PR #19, PR #21 |

## Phase 2 planning and frontend (10 December)

**Sprint goal:** Plan Phase 2 and improve the interface

| Team member | Completed | Evidence (issue/PR/commit) |
|---|---|---|
| nourdawoud | Phase 2 deliverables roadmap | docs/phase-2-technical-documentation branch |
| nourdawoud | Polished frontend | premium UI commits |
| nourdawoud | Searchable inventory workspace and stock control redesign | Redesign inventory commits |
| nour mohamed | Interactive point of sale replacing the basic sales form | Replace basic sales form commit |

## Management features and fixes (21-22 December)

**Sprint goal:** Extend management features and fix errors

| Team member | Completed | Evidence (issue/PR/commit) |
|---|---|---|
| shroukfareg | Supplier management | supplier commits |
| nour mohamed | Sales management | PR #51 |
| Team | Merged Phase 2 milestone 1 (frontend and member tasks) to main | main history |
| nada | Made the frontend consistent | PR #39 |
| nour mohamed | Fixed logic errors: pending purchases, deactivated products and others | fix commits, 21 December |

## Dashboard and deployment (21-22 December)

**Sprint goal:** Finish the dashboard and deploy

| Team member | Completed | Evidence (issue/PR/commit) |
|---|---|---|
| nourdawoud | Finalized the dashboard | dashboard commits |
| Omar | CI/CD and Azure deployment | PR #52, PR #53 |
