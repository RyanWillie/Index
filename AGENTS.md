# AGENTS.md

Repository-level instructions for coding agents working in this project.

## Required Validation After Feature Changes

When implementing a new feature or behavior change, do not stop at static/code-only checks. Always run a real interaction test of the changed behavior before marking work complete.

### Frontend / Electron / Terminal Features

1. Run an interactive Electron smoke test:
   - `npm --prefix frontend run smoke:terminal`
   - If bundles changed or are stale, use:
     - `npm --prefix frontend run smoke:terminal:fresh`
2. Review artifacts generated in:
   - `/Users/ryanwilliamson/Development/Projects/Index/output/playwright/live-smoke/`
3. Confirm behavior using:
   - screenshot(s)
   - terminal buffer output (`terminal_buffer_tail.txt`)
   - JSON result summary (`electron_terminal_smoke_results.json`)

### Non-Terminal UI Features

Use Playwright to interact with the exact UI path you changed (not just page load), and capture a screenshot + result notes.

### Backend-Only Features

Run the relevant backend tests, and if the change affects user-visible behavior, verify via the app flow that exercises the updated endpoint.

## Completion Rule

A feature is not complete until:

1. The changed behavior is exercised in a live app interaction.
2. Evidence artifacts are produced or referenced.
3. Any failures are reported with concrete repro details and file paths.
