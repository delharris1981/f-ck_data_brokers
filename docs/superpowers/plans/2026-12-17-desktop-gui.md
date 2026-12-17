# Desktop GUI and bundled app Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a Tkinter desktop GUI that exposes 25 of the 27 CLI commands and package it as a macOS `.app`, leaving the CLI and all core logic unchanged.

**Architecture:** A new `prompts.set_ui` delegate routes console I/O to Tk dialogs while keeping the console default. A worker thread runs existing `cli.run_command`/`menu.MENU` functions; a thread-safe queue moves output and dialog requests to the Tk thread, which polls it with `after()`. PyInstaller bundles the unchanged package and its JSON data.

**Tech Stack:** Python 3.8+, Tkinter/ttk, PyInstaller 6.11, stdlib only.

**Spec:** `docs/superpowers/specs/2026-12-17-desktop-gui-design.md`

## Global Constraints

- No new runtime dependencies (`pyproject.toml` `dependencies = []` stays).
- `python3 -m unittest` must pass unchanged before and after.
- CLI command behaviour, state format, `~/.fuck_data_brokers`/`FDB_HOME` and `pages.py` are untouched.
- Never auto-send: `auto` dialog requires explicit confirmation for `--send`.
- `mcp` stays CLI-only.
- Generated artifacts live inside this repository.

## Review Focus

- A dialog cancelled mid-command must stop the command cleanly (`errors.QuitRequested`) and never save a half-changed state — pinned by `test_cancelling_a_dialog_raises_quit_requested` in Task 2.
- `do_reply` reads pasted text from `sys.stdin.readline()`; in a windowed app that must come from a multi-line dialog, not a terminal — pinned by `test_stdin_shim_supplies_pasted_reply` in Task 2.
- GUI `update-list` must not overwrite the bundle's `brokers.json` — pinned by `test_frozen_default_output_is_outside_bundle` in Task 3.
- Every advanced form must produce an argparse namespace indistinguishable from the CLI's — pinned by `test_every_advanced_command_builds_valid_args` in Task 3.
- Console mode must be byte-for-byte unchanged when no delegate is set — pinned by `test_console_defaults_are_unchanged` in Task 1.

---

### Task 1: Prompt delegate seam

**Files:**
- Modify: `src/fuck_data_brokers/prompts.py`
- Test: `tests/test_prompt_delegate.py`

**Interfaces:**
- Produces: `prompts.set_ui(ui)`, `prompts.clear_ui()`, `prompts.current_ui()`. A delegate must provide `ask(prompt, default='') -> str`, `read(prompt, secret=False) -> str`, `show(value)`, `confirm(text, default=False) -> bool`. `ask`/`read`/`confirm` may raise `errors.QuitRequested`, `EOFError` or `KeyboardInterrupt`.
- Consumes: existing `prompts.ask`, `read_prompt`, `show`, `confirm_quit` call sites.

- [ ] **Step 1: Write failing tests** for console default (`confirm_quit` reads `input`, `show` prints JSON, `ask` applies default), delegate routing (`ask`, `read(secret=True)`, `show`, `confirm_quit` all call the delegate and nothing on stdin/stdout), and `clear_ui()` restoring console behaviour.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_prompt_delegate -v` and confirm failure (functions missing).
- [ ] **Step 3: Implement** module-level `_ui`, `set_ui`, `clear_ui`, `current_ui`; route `ask` (before its current body), `read_prompt` (top), `show` (top) and `confirm_quit` (top) through the delegate when set. Leave every non-delegate branch exactly as it is.
- [ ] **Step 4: Run** the test module and confirm PASS.
- [ ] **Step 5: Run** the whole suite and confirm PASS.
- [ ] **Step 6: Commit** `prompts.py` and `tests/test_prompt_delegate.py`.

### Task 2: Thread bridge and I/O sinks

**Files:**
- Create: `src/fuck_data_brokers/ui.py`
- Test: `tests/test_ui_bridge.py`

**Interfaces:**
- Produces:
  - `ui.QueueBus` with `put(message)`, `get(timeout)`, `drain()` holding tuples `('out', text)`, `('dialog', kind, payload, reply)`, `('done',)`.
  - `ui.TextSink(bus)` — drop-in `sys.stdout`/`sys.stderr`: `write`, `flush`, `isatty() -> False`, `encoding = 'utf-8'`.
  - `ui.InputSink(bridge)` — drop-in `sys.stdin`: `readline()` returns successive lines from a single `bridge.read_lines()` result, then `''`; `isatty() -> False`, `encoding = 'utf-8'`.
  - `ui.Bridge(bus)` implementing the Task 1 delegate interface: `ask`, `read`, `show`, `confirm`, `read_lines() -> str`. Each posts `('dialog', kind, payload, reply)` to the bus and blocks on an `Event` until the Tk thread calls `reply(result=None, error=None)`; errors are re-raised in the worker thread. `Bridge.cancel_all(error)` calls every outstanding `reply(error=...)`.
- Consumes: `prompts.set_ui`, `errors.QuitRequested`.

- [ ] **Step 1: Write failing tests**: delegate call posts a dialog message and returns the supplied answer; `reply(error=...)` re-raises in the caller; `cancel_all` raises `QuitRequested` in any blocked caller; `TextSink.write` emits `('out', ...)`; `InputSink.readline()` splits a pasted reply into lines then returns `''`; `flush` and `isatty` behaviour.
- [ ] **Step 2: Run** the test module and confirm failure.
- [ ] **Step 3: Implement** `ui.py` with a `queue.Queue` bus, `threading.Event`-based request/reply, and no Tk imports.
- [ ] **Step 4: Run** the test module and confirm PASS.
- [ ] **Step 5: Run** the whole suite and confirm PASS.
- [ ] **Step 6: Commit** `ui.py` and `tests/test_ui_bridge.py`.

### Task 3: Tk window, action forms and dispatch

**Files:**
- Create: `src/fuck_data_brokers/gui.py`
- Test: `tests/test_gui_actions.py`

**Interfaces:**
- Consumes: `menu.MENU`, `cli.COMMANDS`, `cli.run_command`, `commands`, `storage`, `roster`, `prompts`, `ui.Bridge`, `ui.QueueBus`, `ui.TextSink`, `ui.InputSink`, `pages`, `webbrowser`.
- Produces:
  - `gui.build_parser()` — argparse parser with exactly `cli.COMMANDS` subcommands (no `--version`/help).
  - `gui.build_argv(command, values)` — values keyed by each command's flag/positional dest; produces the same token list a person would type. Empty text values are omitted; `store_true` flags appear only when true; `--theirs` receives its two values.
  - `gui.dispatch(argv)` — parse via `build_parser`; special-case `update-list` (`commands.do_update_list(args)`), `update`/`password` (`commands.attempt` without state), otherwise `with storage.one_at_a_time(): commands.attempt(lambda: cli.run_command(args), '\n')`.
  - `gui.dispatch_menu(index)` — mirror `menu.py`'s `turn()` using `menu.MENU[index]`.
  - `gui.MENU_GROUPS` — `(title, indices)` grouping of `menu.MENU`: 'Get started' 0–3, 'Manage requests' 4–7, 'More tools' 8–14.
  - `gui.ADVANCED` — action specs with fields and `command` names for the ten advanced commands.
  - `gui.main()` — construct window, install bridge/sinks, run queue pump; calling `main()` from a script starts the app.

- [ ] **Step 1: Write failing tests** for: `build_parser` accepts all 27 commands; `build_argv('list', {...})` yields expected tokens; `test_every_advanced_command_builds_valid_args` parses every `ADVANCED` command's default values successfully; `test_frozen_default_output_is_outside_bundle` checks the default output path when `sys.frozen` is set; `dispatch` on `list` with a temp `FDB_HOME` calls `cli.run_command` inside `one_at_a_time`; `dispatch_menu` mirrors menu.py state handling for a harmless action. Mock network/mail for anything that could send.
- [ ] **Step 2: Run** the test module and confirm failure.
- [ ] **Step 3: Implement `gui.py`** with:
  - a `ttk.Notebook`/sectioned sidebar built from `MENU_GROUPS` and `ADVANCED`;
  - an output `ScrolledText` that receives `('out', ...)` messages from the pump;
  - a modal dialog for each `Bridge` kind: `ask` (entry prefilled with default), `read` (password entry when `secret`, otherwise entry; plus a multi-line text dialog for `read_lines`), `show` (read-only JSON in a scrolled text window), `confirm` (yes/no);
  - a worker thread per action, with a Run button disabled while busy and an "Open send page"/"Open forms page" button using `storage.outbox` + `webbrowser.open`;
  - `update-list` form: source file picker, optional `KEY=FILE` rows, save dialog using the frozen/source-aware default;
  - `auto` form: limit, "also send", "also read inbox"; when send is checked, require an explicit confirm dialog;
  - window close calls `bridge.cancel_all(errors.QuitRequested())`, restores `sys.stdout`/`sys.stderr`/`sys.stdin`, clears the delegate and destroys the root;
  - no call to `intro.show_first_run_agent()`.
- [ ] **Step 4: Run** the test module and confirm PASS.
- [ ] **Step 5: Run** the whole suite and confirm PASS.
- [ ] **Step 6: Commit** `gui.py` and `tests/test_gui_actions.py`.

### Task 4: Packaging

**Files:**
- Create: `fuck_data_brokers.spec`
- Create: `scripts/build_app.sh`

**Interfaces:**
- Produces: `./scripts/build_app.sh` builds `dist/Fuck Data Brokers.app` with PyInstaller `--onedir --windowed`, entry `src/fuck_data_brokers/gui.py`, adding `src` to `sys.path`; bundles `src/fuck_data_brokers/data/*.json` to `fuck_data_brokers/data`; hidden imports `tkinter.ttk`, `tkinter.scrolledtext`, `tkinter.messagebox`, `tkinter.filedialog`.

- [ ] **Step 1: Write the spec file and build script** with no icon and no notarization; script should be executable and refuse to run if PyInstaller is missing.
- [ ] **Step 2: Run** `bash -n scripts/build_app.sh` and `python3 -c "import ast; ast.parse(open('fuck_data_brokers.spec').read())"`; confirm success.
- [ ] **Step 3: Run** the build script and confirm `dist/Fuck Data Brokers.app` exists and contains `Contents/MacOS` plus bundled `data/*.json`.
- [ ] **Step 4: Commit** the spec and script (not `build/` or `dist/`).

### Task 5: Verification and docs

**Files:**
- Modify: `README.md`
- Create: `docs/gui-smoke-checklist.md`

**Interfaces:**
- Consumes: all prior tasks.

- [ ] **Step 1: Write a smoke checklist** covering all 25 GUI actions, with explicit rows for `update-list` writing to a chosen file and `auto` with sending disabled.
- [ ] **Step 2: Add a short README section** on running from source (`python3 -m fuck_data_brokers.gui` with `src` on `PYTHONPATH` or the launcher) and building the app.
- [ ] **Step 3: Run** `python3 -m unittest` and confirm PASS.
- [ ] **Step 4: Run** a launch smoke check of the GUI from source with a timeout and confirm a window opens (do not claim automated proof of interaction).
- [ ] **Step 5: Commit** docs.
