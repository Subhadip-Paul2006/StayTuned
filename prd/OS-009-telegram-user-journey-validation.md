---
id: OS-009
title: Telegram User Journey & Live Research Functional Validation
status: completed
dependencies:
  - OS-001
  - OS-002
  - OS-003
  - OS-004
  - OS-005
  - OS-006
  - OS-007
  - OS-008
priority: critical
phase: user_journey_validation
---

# OS-009: Telegram User Journey & Live Research Functional Validation

## 1. Unique ID & Title
- **ID:** `OS-009`
- **Title:** Telegram User Journey & Live Research Functional Validation

## 2. Dependencies
- **Upstream Dependencies:** `["OS-001", "OS-002", "OS-003", "OS-004", "OS-005", "OS-006", "OS-007", "OS-008"]`
- **Downstream Dependents:** `[]`

## 3. Goals
Validate and repair the complete Telegram user journey for Opportunity Scout (`@Timepazz_Bot`) so every main menu button and research flow executes its actual advertised function:
1. **Browse Categories:** Display all 6 categories, verify all category callbacks, trigger live research, and provide progress indicators and meaningful results or diagnostics.
2. **Quick Research All:** Execute multi-category research across all configured sources, deduplicating findings and applying factual evidence validation without fabricating data.
3. **Research Custom URL:** Accept user-provided URLs in FSM dialog, validate scheme, hostname, DNS resolution, and private/loopback/cloud metadata IP restrictions, execute isolated research, preserve user filter preferences, and support pagination.
4. **Ephemeral Filters:** Provide verified-only, free-only, and online/offline/hybrid toggles with reset functionality. Wire ephemeral filters directly into the research orchestrator so toggles actually affect discovery results.
5. **About & Privacy:** Present accurate information on public access, temporary in-memory execution, zero persistent databases/profiles, and truthful external processing boundaries.
6. **Provider Blocker Transparency:** When upstream providers encounter errors (e.g., HTTP 403 policy forbidden on Google GenAI, HTTP 403 anti-bot WAFs on public portals, Obscura unverified), ensure the user receives transparent, honest diagnostic messages rather than silent failures.
7. **Multi-User Acceptance:** Verify that multiple independent Telegram users can interact concurrently with completely isolated FSM filters, pagination caches, and rate-limiting counters.

## 4. Acceptance Criteria
- **AC-009-1 (Category Browsing & Research Execution):** All 6 category buttons in `category_menu.py` trigger research in `research.py` and output formatted cards or clear zero-result/diagnostic cards.
- **AC-009-2 (Quick Research All Pipeline):** `menu:research_all` queries all active catalog sources without category filtering, applying deduplication and evidence-backed freshness checking.
- **AC-009-3 (Custom URL Security & Processing):** URL submissions undergo scheme validation, hostname checks, and DNS resolution SSRF filtering (rejecting RFC1918, 127.0.0.1, 169.254.169.254, .internal, .local); valid URLs are processed with request cleanup and pagination support.
- **AC-009-4 (Ephemeral Filter Integration):** Toggling filters (`verified_only`, `free_only`, `mode` [online/offline/hybrid]) in FSM context directly feeds into `ResearchOrchestrator.execute_research`, altering filtered results accordingly.
- **AC-009-5 (Transparent Provider Feedback):** Provider warnings (e.g., unreachable sources, anti-bot WAFs, AI policy restrictions) are surfaced in `ResearchResponse.warnings` and presented to the user.
- **AC-009-6 (Multi-User Isolation & Rate Limiting):** Two independent users (`user_A`, `user_B`) do not cross-contaminate filter states, pagination caches, or rate limits.
- **AC-009-7 (Quality Assurance & Regression Testing):** All existing and new automated unit and integration tests pass cleanly.

## 5. Out-of-Scope Items
- Adding persistent databases or Redis caches.
- Implementing Discord platform bot logic.
- Deploying to AWS EC2.
- Starting a second Telegram polling worker while another bot process runs.
