# Desktop GUI smoke checklist

This is a **manual** checklist. The automated tests prove the command wiring and the window can be built; they do not prove that every action works end to end in a live window. Run through this before releasing a changed GUI.

## Before you start

- Use a throwaway profile so nothing real is touched: set `FDB_HOME` to an empty temporary folder, or use a test machine.
- Run either `PYTHONPATH=src .venv/bin/python scripts/gui_launcher.py` from the repo root (the venv has Tk 9), or the built `dist/Fuck Data Brokers.app`.
- Tick a row only when the action finishes without a traceback in the output pane and the expected result appears.
- Open at least one question dialog and one paste dialog: the prompt text and input field must be visible (Tk 8.5 renders them blank on current macOS; the GUI must use Tk 9).
- The window should stay light and legible even when macOS is in dark mode.
- The left bar shows rounded action cards. Scroll it with the mouse wheel **over the blank canvas as well as over a card**, and drag the scrollbar thumb: all 25 actions, including the last "Lists & advanced" button, must be reachable in a short window.
- Type `send` in the search box: only matching cards remain, with no stale cards behind them. Clear the search to get all 25 back; a term with no matches shows "No matching actions".
- Output starts in a readable proportional font. Toggle **Monospace** to Menlo and back; the text and its scroll position must not change.
- Dialogs are on the main thread; the action runs on a worker thread. The window should stay responsive while a command runs.

## The 15 menu actions

| # | Section | Action | What to check |
|---|---|---|---|
| 1 | Get started | Set up or edit my details | Enter a made-up name and email, pick a jurisdiction; details are saved and shown. |
| 2 | Get started | Browse brokers by region | A region lists brokers; the output pane shows names and addresses. |
| 3 | Get started | Prepare deletion letters for review | Letters are written; the send/forms page button becomes available. |
| 4 | Get started | Send them | With no mail configured, the send page opens in the browser and no mail is sent. |
| 5 | Manage requests | Brokers with only a web form | The forms page opens in the browser. |
| 6 | Manage requests | A broker answered. What now? | Paste a made-up reply ending with a `.` on its own line; the multi-line dialog accepts it and an answer is written. |
| 7 | Manage requests | Chase the quiet ones, complain about the rest | Reads the throwaway requests and reports chases/complaints without sending. |
| 8 | Manage requests | Where things stand | Status text appears in the output pane. |
| 9 | More tools | More you can do for free | Guidance text appears. |
| 10 | More tools | Read their replies from my mailbox | With no mail configured, it fails gracefully (or asks for settings) without a traceback. |
| 11 | More tools | Social media, shops and big tech | The apps submenu opens and its choices work. |
| 12 | More tools | Sellers of work contacts: write to them too? | The business question can be answered and saved. |
| 13 | More tools | Is there a newer version? | It reports up to date or offers an update; no crash. |
| 14 | More tools | Is my password in a leak? | It asks for a password via the password dialog (masked input) and returns a result. |
| 15 | More tools | A form or verification link failed or asks for more details | The form-problem dialog collects the details and records them. |

## The 10 advanced actions

| # | Action | What to check |
|---|---|---|
| 16 | List every request | Filter text, page and "hide company names" fields map to the command; the list appears in the pane. |
| 17 | Find a broker by name | A made-up name returns matches (or an empty result) without a traceback. |
| 18 | Skip a broker (or undo) | Skipping a made-up name is confirmed; running again with Undo checked reverses it. |
| 19 | Add one broker by hand | Name, email and optional website are accepted and the broker is findable. |
| 20 | Carry on without the ID they asked for | A request reference is accepted and the request is updated. |
| 21 | Check what a broker form takes | A request reference (and optional URL) is accepted; read-only result appears. |
| 22 | Teach it what a reply phrase meant | Kind and phrase fields are accepted; the rule is learned. |
| 23 | Share the rules you taught it | The learned rules appear as read-only output. |
| 24 | **Run the whole routine — sending disabled** | Leave "Also send the letters by email" and "Also read replies from my mailbox" unchecked, then confirm. Letters are prepared; **no mail is sent**. |
| 25 | **Rebuild the broker list from registries** | Choose a source file if needed, leave output at the default (or pick a writable path), run it, and confirm the **new list is written to that chosen path**. In a bundled app it must not try to overwrite the app's own bundled list. |

## After you finish

- Quit with the window's close button; any in-flight dialog should be cancelled cleanly.
- Confirm no real letters were sent and no real state directory was modified.
- Note any deviation here with the date and the command used.
