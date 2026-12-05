# Project Context

Last updated: 2026-12-05
Verified against commit: 474c659e0d74e84e48c99bb6b7296635b686702c

## 1. Project identity

Web Keyword Sensor is a Home Assistant Supervisor app/add-on. It checks configured HTTP(S) pages and publishes matching results as MQTT discovery entities. The app is packaged as a Docker image and exposes an Ingress management UI.

## 2. Repository layout

- `rootfs/usr/bin/web-keyword-sensor`: polling, scheduling, matching, AI evaluation, and MQTT discovery/state publishing.
- `rootfs/usr/bin/web_ui.py`: Ingress UI, HTTP API, persistent check/profile stores, and interactive browser authentication.
- `rootfs/usr/bin/ai_providers.py`: AI provider integrations.
- `config.yaml`: Supervisor app metadata, version, options, and schema.
- `Dockerfile`: Python runtime, dependencies, Chromium, and rootfs packaging.
- `docker/ingress/`: local development ingress proxy.
- `README.md`: user setup, behavior, and limitations.
- `DEVELOPMENT.md`: local Home Assistant development and deployment procedure.
- `CHANGELOG.md`: release history.
- `compose.yaml`: optional Home Assistant Core development setup; the documented preferred test target is the HAOS Hyper-V VM.
- `tests/test_web_ui.py`: standard-library unit tests for check persistence, browser-action flow, and relative-date context.

## 3. Runtime and data flow

1. `web-keyword-sensor` loads app options and initializes the persistent check store, AI profile store, browser sessions, MQTT client, and check scheduler.
2. The UI in `web_ui.py` serves check management and AI-profile forms/API on port 8099 through Home Assistant Ingress. Disabled checks collapse to their title, a **Disabled** label, and the enable switch; AI-context summaries show the selected model ID.
3. Enabled checks fetch pages directly or through Playwright, evaluate an exact phrase or AI context request, and publish state, availability, and bounded attributes to MQTT. AI-context checks use Playwright plus the selected model for up to six page clicks/scrolls before evaluation; relative dates are anchored to the app's local date/timezone and the Test response shows the resolved dates and action sequence. Checks can be paused or resumed from the ingress list; disabled checks are skipped by the scheduler while their Home Assistant entity and last retained MQTT state remain.
4. Home Assistant creates entities using MQTT discovery.

Persistent app data is stored under `/data`: `checks.json` (including each check's enabled state), `ai-profiles.json`, and browser authentication state. Check and AI profile stores write atomically and use restrictive permissions. API responses omit password and TOTP values; AI API keys are not returned.

Check duplication is handled inside the persistent store so credentials are copied without sending them to the browser. Each copy has a fresh check ID and a unique numeric name suffix; run/verification metadata is cleared. Browser SSO storage is check-ID-specific and is not shared with a duplicate.

## 4. Configuration and dependencies

The Supervisor options include MQTT connection/discovery settings, request timeout, worker concurrency, response size limit, and initial checks. The image uses Python 3.13 with `paho-mqtt`, `requests`, `pyotp`, `playwright`, and Anthropic's Python SDK; Chromium is installed in the image.

The app accepts HTTP and HTTPS page URLs. AI integrations support OpenAI, Google Gemini, and Anthropic. No Home Assistant API token is required for normal MQTT discovery; Supervisor notification integration uses `SUPERVISOR_TOKEN` when available.

## 5. Development and verification

See `DEVELOPMENT.md` for the recommended HAOS Hyper-V development setup and local update procedure. The documented app update flow requires bumping `version` in `config.yaml`, copying changed files into the local app share, then checking for updates and rebuilding/updating the app.

Run the standard-library unit tests with `python -m unittest discover -s tests`. `python -m py_compile` can perform a syntax check on Python files. Verify user-facing behavior in the HAOS Ingress UI when the local VM is available.

## 6. Conventions and safeguards

- Preserve checks' independent scheduling and bounded worker/request limits.
- Keep secrets out of browser responses, MQTT attributes, and logs.
- Keep browser SSO state tied to its check ID and in memory/dedicated app storage.
- Document app behavior in `README.md`; release notes and app version belong in `CHANGELOG.md` and `config.yaml`.
- Keep the local HA test network isolated as described in `DEVELOPMENT.md`.

## 7. Current project state

The checked-out branch is `main`; the verified commit is listed above. The app version is `2.0.10`. It includes per-check enable/disable switches on the main ingress page, compact summaries for paused checks, selected-model labels for AI-context checks, scheduler support for paused checks, AI-guided Playwright navigation, explicit relative-date context, and standard-library unit tests.

## 8. Unknowns and maintenance notes

- Automated CI workflow: Unknown; no workflow files were present in the app directory at verification.
- The project-context skill and its metrics schema/script are unavailable in this environment. Do not invent a `project-metrics` schema or values; add/refresh that block when the project-context tooling is available.

## 9. Open task snapshot

Snapshot of `todo.md` (Last updated: 2026-12-03): no open tasks.
