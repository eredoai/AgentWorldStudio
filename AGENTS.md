# AGENTS.md

## Writing code

- **Keep it simple:** prefer explicit, readable, modular code over clever abstractions. Follow the Zen of Python.
- **Do not guess:** inspect the code, documentation and actual interfaces first. If a material requirement or intended behavior remains ambiguous, ask the user before implementing it.
- **Fix root causes:** do not accumulate speculative patches, heuristics, fallback paths or compatibility shims to hide an unresolved problem.
- **Minimal try/except:** let errors propagate. Catch specific exceptions only when there is an intentional recovery or error-handling strategy. Never silently suppress failures.
- **Clear contracts:** use meaningful names, type annotations and explicit inputs and outputs. Avoid implicit behavior and unnecessary configuration.
- **Keep changes focused:** reuse existing conventions and abstractions. Do not introduce unrelated refactors, premature abstractions or unused code.
- **Targeted comments:** explain non-obvious reasoning, not obvious code, implementation history or your work process.

## Running code and dependencies

- Always use `uv run` to execute Python code and development commands.
- Declare dependencies in `pyproject.toml`; use `uv add` and `uv sync` to manage them. Commit lockfile changes when dependencies change.
- Never edit `.venv/` or installed dependencies directly. Fix dependency issues through proper version pins, source changes or upstream patches.

## Testing

- Write tests as plain pytest functions using fixtures; avoid class-based tests.
- Add tests only when explicitly requested or clearly necessary. Prefer meaningful coverage over test count.
- Test behavior that matters: isolated logic, data transformations, algorithms, contracts and important regressions.
- Avoid testing implementation details or framework glue through extensive mocking and patching. Use real integration tests when external behavior must be verified.
- Never weaken assertions, skip failures or modify tests merely to make them pass.
- Run relevant tests after changes. Report actual results and any checks that could not be run.

## Git

- **Branch prefixes**: use `feat/`, `fix/`, `chore/`; use `exp/` for experiment branches.

## GitHub

- **Draft PRs**: always create PRs as drafts (`gh pr create --draft`).
- **Pull requests**: do not include a test plan unless tests were actually run or the user explicitly requests one.
- **Keep PR descriptions in sync**: update the PR description after pushing changes so it reflects the current state of the branch. Preserve auto-generated blocks.

## Documentation

- Document the current behavior, not implementation history. Keep documentation concise and consistent with the code.
