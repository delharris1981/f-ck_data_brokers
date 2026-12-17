# Desktop GUI and bundled app for f*ck_data_brokers — design

## Intent and why

The tool is a terminal program (~5,600 lines, stdlib only) that writes data-broker deletion letters, sends them, reads replies and chases brokers. The user wants to run it from a normal desktop app window, without Python on the command line, without losing any capability. A second ask: the app should be a real executable (a macOS `.app`), not a `python3` invocation.

## Approaches considered

1. **Tkinter front-end over the existing Python logic, packaged with PyInstaller as a one-folder `.app`** — chosen. The logic stays byte-for-byte the same; only input/output changes. Tkinter ships with macOS system Python, PyInstaller 6.11 is already installed, and zero runtime dependencies are added.
2. **Web/HTML UI (local server + browser)** — rejected: still needs a Python process and a browser, and would duplicate the existing generated HTML pages.
3. **Rust rewrite** — rejected: 5,600 lines of logic plus 25 test files would have to be ported; high risk of silent behavior changes.

## Goals

- GUI covers **25 of the 27 CLI commands**; only `mcp` stays CLI-only (it is a stdio server for AI tools, not an interactive action).
- Sidebar reuses `menu.MENU` (15 actions) and adds a "Lists & advanced" section for `list`, `find`, `skip`, `add`, `noid`, `checkform`, `teach`, `share`, `auto`, `update-list`.
- CLI, hourly registry job and state format/location are untouched.
- No new dependencies; no auto-send without confirmation.

## Constraints

- Python >= 3.8; macOS system Python here is 3.9.6 with Tkinter 8.5.
- `prompts.py` is the only console-input module for `ask`/`read_prompt`/`show`/`confirm_quit`; `commands.do_reply` additionally reads pasted text from `sys.stdin.readline()`.
- `intro.show_first_run_agent()` emits raw ANSI cursor/colour codes; the GUI must not call it.
- `storage.DATA = Path(__file__).parent / 'data'`; in a frozen app `brokers.json` lives inside the bundle and cannot be durably rewritten. GUI `update-list` writes to a user-chosen path instead.

## Decisions

- Add `prompts.set_ui(delegate)`; `ask`, `read_prompt`, `show`, `confirm_quit` route to the delegate when set. All call sites unchanged, console default unchanged.
- New `ui.py`: thread-safe queue, stdout/stderr sink, stdin shim for pasted replies, and a blocking bridge that lets worker-thread commands ask the GUI thread for input via dialogs.
- New `gui.py`: Tk window, sidebar, output pane, dialogs, advanced-action forms, browser buttons for `send.html`/`forms.html`. Commands run in a worker thread; UI polls the queue with `after()`.
- File picker for `update-list` output; when run from source the default is the shipped `brokers.json`, when frozen it is `~/Downloads/brokers.json`.
- Packaging: repo-root `fuck_data_brokers.spec` and `scripts/build_app.sh`, PyInstaller `--onedir --windowed`, output `dist/Fuck Data Brokers.app`. Default icon; no notarization.

## Verification

- `python3 -m unittest` passes unchanged.
- Manual smoke checklist of all 25 GUI actions, including `update-list` writing to a chosen file and `auto` with sending disabled.
- No automated claim that the GUI itself works; Tk interaction is verified by hand.
