# Contributing

Thanks for your interest in contributing to OctoPrint Temperature ETA.

## Before you start

- Please keep issues and pull requests focused: **one bug/feature per PR**.
- If your change affects user-facing behavior, please describe how you tested it.

## GitHub workflow (protected `main`)

This repository uses a protected default branch (`main`). Please:

- Create a feature branch in your fork (or within the repo if you have access)
- Open a Pull Request into `main` (direct pushes to `main` are blocked)
- Ensure required CI checks pass before merging
- Resolve review conversations (if any)

## Bug reports

When reporting a bug, please include:

- OctoPrint version
- Plugin version
- Steps to reproduce (as minimal as possible)
- Relevant log excerpts
- Screenshots if applicable

## Development setup

This plugin is a standard Python project.

- Create and activate a virtual environment
- Install in editable mode

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e ".[develop]"
```

Notes:

- The plugin runtime and development environment target Python 3.9 to 3.15.
- Install tooling directly from project metadata with `python -m pip install -e ".[develop]"`.
- If you downloaded the repo as a ZIP, executable bits may be missing on scripts. Restore them with `chmod +x scripts/*.sh` if needed.

## Running tests

```bash
pytest
```

## Pre-commit (formatting & linting)

The pre-commit hooks (isort and Ruff for Python, djLint for templates, Prettier
for JS, LESS, JSON and YAML, plus codespell, ShellCheck and lessc) format and
check the code on every commit; CI runs the same hooks. They also scan staged
changes for secrets (gitleaks) and refuse commits made directly on `main`, `dev`,
`master` or `testing`. Install them once per clone:

```bash
pre-commit install
```

Run all checks before pushing:

```bash
pre-commit run --all-files
```

## Coding style

- Indentation: **4 spaces** (no tabs)
- Language: **English** in code, comments, docs, and commit messages
- No `print()` for logging: use OctoPrint plugin logging (`self._logger`)
- Keep changes minimal and focused; avoid unrelated refactors
- Do not add dead code (e.g. commented-out experiments)

### Frontend & styles

- Prefer changing **LESS** sources (`octoprint_temp_eta/static/less`) over compiled CSS.
- Avoid inline styles in templates.

## Internationalization (i18n)

- All user-facing strings must be translatable.
- In templates use `{{ _('...') }}`.
- In JavaScript use OctoPrint's `gettext`.

If you add or change strings, update and compile catalogs:

```bash
pybabel extract -F babel.cfg -o translations/messages.pot .
pybabel update -i translations/messages.pot -d translations
pybabel compile -d translations
```

## What not to commit

Do not commit generated or environment-specific files such as:

- `dist/`, `build/`, `*.egg-info/`
- `__pycache__/`, `.pytest_cache/`, `.coverage/`, `htmlcov/`
- local virtual environments (`.venv/`)
- IDE/editor configs (`.idea/`, `.vscode/`)
