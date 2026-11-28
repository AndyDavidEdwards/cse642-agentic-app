# AGENTS.md -- Rules for cse642-agentic-app

1. **This app belongs to Ping Wu, not a demo persona** -- the landing page and any personal content use the name Ping Wu; never reintroduce the fictional "Jordan Rivera" example.
2. **Personal content lives in frontend/src/content.js** -- edit that one file to change what the landing page says; the dev server picks it up live.
3. **Public-facing content only** -- the page may go public, so use Ping's public bio (ping-ai.com); never put private email, salary, employer specifics or keys in app content.
4. **No secrets in the repo** -- API keys (e.g. OPENROUTER_API_KEY) go only in backend/.env, which is gitignored.

## Rules for student collaborators

5. **Never push to main** -- create a branch named `<github-handle>/<short-topic>` (e.g. `keiko-ikeda/add-search-tool`), push it, and open a pull request; Ping reviews and merges.
6. **Leave Ping's personal content alone** -- do not edit frontend/src/content.js, the landing-page bio, LICENSE or this file without Ping's approval in the pull request.
7. **Use your own key in your own backend/.env** -- each student supplies their own API key locally; never commit .env, paste keys into code, or share keys in issues or PRs.
8. **One topic per pull request** -- keep each PR small, describe what changed and how you tested it, and make sure the app still starts with `docker compose up` before asking for review.
