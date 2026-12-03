# Contributing

1. Pick or open an issue, assign yourself.
2. Branch from `main`: `type/short-name` (e.g. `feat/shelf-alert`, `fix/rtsp-reconnect`).
3. Commits: `type: what changed` — types `feat`, `fix`, `refactor`, `docs`, `chore`.
4. Keep PRs small; at least one teammate reviews before merge.
5. Code and comments in English; discussion can be in Mongolian.

## Never commit

- Camera footage, store photos, face data, customer data.
- Secrets: put them in `.env.local` (git-ignored). Keep `.env.example` with empty values.
- Large model weights — share them outside git and note the source in `docs/licenses.md`.
