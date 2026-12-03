Read `PROJECT_CONTEXT.md` first before making changes.

# Project guidance

- Keep the Home Assistant app's runtime, ingress UI, and MQTT behavior consistent with the existing implementation.
- Update `README.md` or `DEVELOPMENT.md` when user-facing behavior or development procedures change.
- Update `CHANGELOG.md` and bump `config.yaml`'s version for each app code or image change.
- Keep `PROJECT_CONTEXT.md` current when architecture, data flow, dependencies, configuration, commands, conventions, or project status change. Refresh its commit reference and task snapshot when updating it.
- Run the available focused checks before finishing; document any environment-specific checks that could not be run.
- Do not put secrets, credentials, or personal data in project documentation.

## Todo file

Keep `todo.md` in the project root. Read it at the start of work and consult it for outstanding tasks before the built-in OpenChamber Project Todos or a session todo list. When a task is added, changed, finished, or removed, edit `todo.md`; tick off completed tasks. Whenever `todo.md` changes, set its `Last updated:` line to today's date (`YYYY-MM-DD`). Never remove the line or existing tasks.
