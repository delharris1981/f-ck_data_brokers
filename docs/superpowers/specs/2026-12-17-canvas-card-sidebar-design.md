# Canvas-card sidebar — design

Status: approved by human partner on 2026-12-17 from the `Frosted hybrid · readable output` mockup.

## Intent

The desktop app works but looks and feels clunky: the left sidebar's scrollbar is packed to 1×1 pixels (invisible and undraggable), wheel events are bound only to child labels/buttons, and the actions are flat classic buttons with 2px gaps. The output pane uses a terminal monospace face that the human partner found hard to read.

Goal: make the window look like the approved mockup — a light, rounded, card-based hybrid of macOS and Windows 11 — while keeping the native `.app`, the CLI, and every command path exactly as they are.

## Approaches considered

1. **Canvas-drawn cards in Tk (chosen)** — keep the native app; draw rounded card rows, badges, chevrons and a real scrollbar on a Tk `Canvas`. Closest match to the mockup, zero new dependencies, no change to packaging. Costs custom hit-testing, hover and keyboard handling.
2. **Native ttk rows** — simpler, fully native, but square corners and no rounded cards; rejected as too far from the approved look.
3. **Browser-based HTML/CSS UI** — maximum styling freedom with stdlib `http.server` + `webbrowser`, but changes the app into a localhost server plus browser window and requires rebuilding the dialog bridge; rejected because the human partner chose to keep the native app.
4. **Third-party frameworks** (CustomTkinter, ttkbootstrap, PyQt, Kivy, pywebview) — all add dependencies; ruled out by the zero-new-dependency constraint.

## Design

### Palette and typography

- Window wash `#EEF3F9` to `#E9EEF5` (a subtle vertical gradient drawn on a background canvas); cards `#FFFFFF`; borders `#E6EAF0`; primary text `#1C1C1E`; muted text `#7B828C`.
- Badge accents: blue `#2B6CD4` on `#E7F0FF`, green `#22916B` on `#E7F5EF`, orange `#C4772B` on `#FFF1E6`, violet `#5C62C9` on `#EEF0FF`.
- UI font: system UI (`Helvetica` / `-apple-system` fallback) — title 16 bold, section 10 bold with letter spacing, rows 12.5, output 13 with 1.65 line spacing.
- Output default font is proportional, not monospace; a **Monospace: off/on** toggle in the controls row switches the output widget between the UI font and `Menlo 11` for aligned tables.

### Layout

- Native macOS title bar stays (real traffic lights and window title); no duplicate fake controls are drawn.
- Content header: app name and a short caption, then the two-column body.
- **Left column, 336px:** search field with placeholder `Search tools and brokers…` that filters the action list live; below it a scrollable canvas with a real visible scrollbar. Section headings `GET STARTED`, `MANAGE REQUESTS`, `MORE TOOLS`, `LISTS & ADVANCED` with a horizontal rule. All 25 actions (15 from `menu.MENU` + 10 advanced) are card rows.
- Each card row: 24px rounded badge with a single monochrome glyph, the action label, and a `›` chevron on the right. Cards have a 1px border and a soft offset shadow; hover tints the card, keyboard selection shows an accent focus ring. Full-colour emoji are deliberately replaced by glyphs in tinted badges because Tk cannot reliably render colour emoji.
- Scrolling: wheel events bound to the canvas (so they work over blank space as well as cards), a draggable scrollbar with a real thumb, and `scrollregion` updated whenever the card list or window size changes.
- **Right column:** status line, controls row (`Clear output`, `Open forms page`, `Open send page`, `Monospace: off`), and the output text pane with a light border.

### Behaviour constraints

- Every row dispatches through the exact same `run_menu_action(index)` / `open_advanced(spec)` paths as today; the canvas is presentation only.
- Search filters by both action label and command name; matching hides non-matching rows and empty section headings and recomputes the scroll region.
- The output sink, worker thread, dialog bridge, `storage.one_at_a_time()` wrapping, `prompts.set_ui` delegate and ANSI-intro skip are unchanged.
- No changes to CLI, core logic, state format/location, JSON data, PyInstaller spec, or packaging. `mcp` remains CLI-only.

## Non-goals / anti-goals

- No new runtime dependencies; no change to the `.venv`/Tk 9 requirement already established.
- No new commands, no logic changes, no auto-send, no state changes.
- No attempt to mimic iOS-style translucency beyond the subtle wash — Tk cannot blur the desktop.
- No fake traffic-light buttons (the native title bar already provides them).

## Verification

- Tests for: scrollbar requested width and pack order; wheel binding on the canvas; rounded-card drawing and hit tags; search filtering/hiding rows; output font toggle; unchanged action dispatch.
- Screenshots: full window, sidebar scrolled to the bottom, search filtered, monospace toggled on.
- Full suite green under both `python3` and `.venv/bin/python`; rebuild `dist/Fuck Data Brokers.app` and launch it.
- Manual smoke of all 25 actions per `docs/gui-smoke-checklist.md`, updated for search and the output toggle.
