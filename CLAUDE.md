# CLAUDE.md — Dev Hub

Local dashboard for tracking Git repositories, releases and Ollama. FastAPI backend in
`backend/`, React frontend in `frontend/`. Usage, configuration and the launcher are covered
in `README.md`.

## Validation

Work is done when `scripts/check.sh` passes and every behavior change has a test. The script
runs Ruff, pytest, type checking and Vitest, and sets up `.venv` and `node_modules` if they
are missing:

```bash
bash scripts/check.sh    # Linux or Git Bash
```

Individual steps, from the repository root (on Linux, replace `.venv\Scripts\` with
`.venv/bin/`):

```powershell
.venv\Scripts\python -m ruff check backend
.venv\Scripts\python -m pytest backend/tests
npm --prefix frontend test
npm --prefix frontend run build    # types + build; overwrites the frontend/dist in use
```

CI runs on Windows because the launcher and `ProactorEventLoop` tests are skipped on Linux.
If you change those parts from a Linux environment, say in the PR that only CI validated them.

To run the app in development, use two terminals (Vite proxies `/api`):

```powershell
.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 3333 --reload
npm --prefix frontend run dev
```

When testing the app by hand:

- Point `DEVHUB_WORKSPACE` at a temporary folder with test repositories. The default is the
  parent folder, which holds the user's real repositories, and the Fetch button runs
  `git fetch --prune` on them.
- Don't save settings: `PUT /api/config` overwrites `devhub.config.json`, which is not
  versioned and cannot be recovered.

## Security

The app can access the user's personal repositories, and any page open in the browser can try
to call the local API. Therefore:

- **Scanned repositories are read-only.** They may contain uncommitted work. The only
  exception is `fetch`, which only updates remote-tracking refs.
- **All git calls go through `git_service.run_git`.** It validates only the subcommand, not
  the arguments: `remote` and `symbolic-ref` can also write, so use them only to read.
- **All `gh` calls go through `github_service._exec_gh`, for queries only.** It accepts any
  argument and uses the user's authenticated account, which has write access.
- **Subprocesses take an argument list, never a shell** (`shell=False` or
  `asyncio.create_subprocess_exec`), because folder and branch names are external input.
- **A `repo_name` from the API must match a discovered repository** before it becomes a path;
  otherwise `..` or a link would expose the rest of the disk.
- **Bind only to `127.0.0.1`.** The API has no authentication; on `0.0.0.0`, the whole network
  could read the repositories.
- **Ollama never edits files.** Model output is untrusted text, for display only.

## What the code doesn't make obvious

- `SecurityHeadersMiddleware` is added last so that it is the outermost one and also covers
  responses rejected by the others. The custom middlewares are pure ASGI because
  `BaseHTTPMiddleware` can hold back SSE streaming.
- On Windows, `uvicorn --reload` uses an event loop that cannot create subprocesses. That is
  why `gh` falls back to a `ProactorEventLoop` in a thread; don't remove it as dead code.
- `start-devhub.ps1` has to stay in UTF-8 **with BOM**: without it, Windows PowerShell 5.1
  corrupts accented characters.
- `frontend/src/api/types.ts` is synced by hand with the backend models. Frontend tests mock
  `fetch`, so a mismatch breaks nothing: update both sides.
- `GET /api/repos` queries GitHub only with `includeGithub=true`, so the list opens quickly.
- The version lives in three places: `APP_VERSION` in `backend/app/main.py`,
  `backend/pyproject.toml` and `frontend/package.json`.
- Tailwind is v4, configured through the Vite plugin: don't create `tailwind.config.js`.

## Conventions

- Interface text is in Brazilian Portuguese (PT-BR), the language of the app's users.
- Python functions have typed parameters and return values: the Ruff setup here doesn't check
  this.
- Changes to usage or configuration also update `README.md`.

## Git & Commits

- Write commit messages, PR titles and descriptions, and documentation in **English**, using
  **Conventional Commits** (`feat:`, `fix:`, `chore:`, `ci:`, `docs:`, `refactor:`, `test:`).
- This applies going forward: never rewrite existing history to translate old commits.
- Never add `Co-Authored-By` trailers or AI tool footers.

## Autonomous Delivery (No Manual Command Dumps)

- Complete tasks end-to-end on a feature branch: run local checks, commit, push, open a PR
  (`gh pr create`), wait for CI (`gh pr checks --watch`), merge once it is green
  (`gh pr merge --merge --delete-branch`), and sync local `main`
  (`git switch main && git pull origin main`).
- Don't stop and hand the user a list of `!` shell commands for routine git, PR, merge or
  release steps that `.claude/settings.json` allows. Stop and ask only when CI still fails
  after fix attempts, a destructive operation is genuinely needed, or an explicit safety rule
  blocks the action.
