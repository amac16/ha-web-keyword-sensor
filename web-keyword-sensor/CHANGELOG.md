# Changelog

## 2.0.10

- Relative dates such as “tomorrow” are resolved from the app's local date and
  passed explicitly to both browser navigation and AI evaluation.
- Calendar navigation stops once the requested date is visible; test results
  show the resolved dates and navigation actions.

## 2.0.9

- Disabled checks now collapse to their title and a **Disabled** label while
  keeping the enable switch available.
- AI-context check summaries now show the selected model.

## 2.0.8

- Strengthened AI-guided browser navigation so missing calendar dates prompt
  the model to try Month/Next/Previous controls before stopping.
- Test results now show the browser action sequence; AI navigation also reuses
  saved Browser SSO state.

## 2.0.7

- Added an **Enabled** switch to each saved check so its automatic polling can
  be paused or resumed from the main page without editing the check.
- Disabled checks remain in Home Assistant with their last reported value.

## 2.0.6

- Aligned the case-sensitive, TLS verification, and enabled checkboxes with
  their labels in the check editor.

## 2.0.5

- Added a **Duplicate** action for saved checks. Copies receive a fresh ID and
  the next available integer suffix in the name; previous run and verification
  state is cleared.

## 2.0.4

- TOTP secrets are now normalized (spaces, dashes, lowercase, padding, or a full
  `otpauth://` URI are accepted) and validated as base32 when saved. An invalid
  secret is rejected with a clear message instead of failing every scheduled run
  with `Non-base32 digit found`.
- AI navigation no longer fails on an empty or markdown-wrapped model reply: the
  OpenAI output budget was raised so reasoning models can finish, JSON is
  extracted from surrounding text, and empty replies report the provider status.

## 2.0.3

- Clearing verification to **Verified** now also removes the **Needs Attention**
  label from the entity summary.

## 2.0.2

- Hide verification thumbs when an AI check is already verified while editing.
- Always show the re-check control in edit mode and restore thumbs after the
  re-check completes.
- Color verified status green and failed/pending verification red.

## 2.0.1

- Bumped the app version so Home Assistant rebuilds and installs the visual
  navigation and verification changes from the latest source.

## 2.0.0

- Added persisted result verification with thumbs-up and thumbs-down controls.
- Added an advanced browser re-test flow that uses the selected vision model to
  inspect screenshots and choose safe clicks or scrolls before reevaluating the
  page.
- Added verification status and re-test controls to the check summary.

## 1.9.0

- Added visual page capture for AI context checks.
- OpenAI, Google, and Claude evaluations can now receive the authenticated
  page screenshot as well as page text, allowing models to interpret calendar
  cards, layout, labels, and rendered values.
- Added browser-based capture for no-auth and username/password checks, with a
  text-only fallback if visual capture is unavailable.

## 1.8.4

- Advanced the release version after the authentication form usability fix.

## 1.8.3

- Fixed Advanced fields being revealed automatically when Username/password/TOTP
  mode was selected.

## 1.8.2

- Fixed the Advanced authentication fields toggle by ensuring hidden layout
  elements remain hidden until opened.
- Styled **Advanced** as a compact hyperlink-style control.

## 1.8.1

- Advanced the app version after the authenticated-navigation improvements.

## 1.8.0

- Hardened authenticated navigation for username/password checks.
- The app now opens the login page, follows the form action, auto-detects
  common email/username, password, and TOTP field names, then navigates to the
  configured target URL and rejects a response that still shows a login form.
- `None` authentication now always performs a direct unauthenticated fetch.

## 1.7.3

- Fixed the `...less` prompt control by using delegated click handling after
  the expanded text is rendered.

## 1.7.2

- Styled the prompt expansion control as a compact hyperlink.
- Added `...less` behavior to collapse expanded requests back to 250 characters.

## 1.7.1

- Truncated long saved AI requests to 250 characters with a blue **more...**
  link that expands the full request when clicked.

## 1.7.0

- Recorded and displayed the last run and next eligible scheduled run
  timestamps for scheduled checks and manual tests.

## 1.6.9

- Increased OpenAI Responses output budget and set low reasoning effort for
  reasoning models, preventing short classification results from ending with
  `max_output_tokens` before JSON is returned.

## 1.6.8

- Added a `None` authentication mode, selected by default for new checks.
- Authentication-specific fields now appear only for the selected mode.

## 1.6.7

- Hid the AI profile form by default and added a compact **Add** button to
  reveal it. Editing an existing profile still opens the form automatically.

## 1.6.6

- Displayed each check's selected weekdays and daily start/end time in the
  saved-entry list.

## 1.6.5

- Increased OpenAI Responses output headroom to avoid empty results when
  reasoning consumes the smaller output budget.
- Reported safe provider response status/reason details when an AI check has no
  usable output.

## 1.6.4

- Added a **Test** button beside each saved check to run it immediately.
- Test results return the same entity state and safe attributes that MQTT
  discovery receives, while failures are reported without fabricating a state.

## 1.6.3

- Fixed editing existing checks by replacing fragile inline JSON click handlers
  with safe event listeners and an in-memory check cache.

## 1.6.2

- Updated OpenAI AI checks to use the current Responses API at
  `https://api.openai.com/v1/responses` with structured JSON output.
- Added provider error details so invalid model or request settings are easier
  to diagnose without exposing API keys.

## 1.6.1

- Added a **Test provider** button to verify an AI profile's provider, model,
  and API key without saving or exposing the key.

## 1.6.0

- Added AI context matching with OpenAI, Google Gemini, and Anthropic Claude
  profiles.
- Added protected multi-profile storage, model selection per check, bounded AI
  input/output, and unavailable-on-error behavior that preserves the last state.
- AI text sensors publish a short summary with structured findings as attributes.

## 1.5.0

- Bound concurrent checks with a small worker pool instead of creating an
  unbounded thread per check.
- Keep MQTT and the ingress UI available while the broker is unavailable.
- Bound HTTP response memory, close HTTP sessions, and harden invalid intervals.
- Add browser-operation timeouts, expired-session cleanup, and graceful browser
  shutdown so Chromium cannot accumulate across retries.

## 1.4.2

- Use Playwright's Async API on a dedicated event loop for browser SSO.

## 1.3.3

- Updated Playwright for the Python 3.14 runtime.
- Retained Chromium-based browser SSO support.

## 1.3.2

- Added browser-based SSO authentication through the app ingress UI.
- Added persistent browser sessions for authenticated checks.

## 1.3.1

- Added Playwright and Chromium support for browser-authenticated pages.
- Added authentication status and persistent Home Assistant notifications.

## 1.3.0

- Added the interactive web form for managing checks.
- Added browser SSO controls and basic login fields.

## 1.2.0

- Added optional username/password/TOTP authentication.
- Added authentication failure notifications.

## 1.1.0

- Added weekday and daily time-window scheduling.
- Added persistent check storage.

## 1.0.0

- Initial release.
- Added MQTT discovery sensors for webpage phrase matching.
