# Canvas Card Sidebar Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the desktop app's sidebar as scrollable rounded card rows and make its output pane readable, matching the approved mockup without changing the CLI or core logic.

**Architecture:** All presentation stays in `src/fuck_data_brokers/gui.py`. Pure helpers build and filter the 25 action rows; a Tk `Canvas` draws rounded cards with badges and chevrons, backed by a real visible scrollbar and wheel bindings on the canvas itself. The right pane keeps the existing output sink and controls, with a proportional default font and a monospace toggle. Every card still dispatches through the existing `run_menu_action` / `open_advanced` methods.

**Tech Stack:** Python 3.13 + Tk 9 in `.venv`, stdlib only; PyInstaller onedir `.app`.

**Spec:** `docs/superpowers/specs/2026-12-17-canvas-card-sidebar-design.md`

## Global Constraints

- Zero new runtime dependencies.
- Keep the native `.app`, the Tk 9 `.venv` requirement, and the current PyInstaller spec unchanged.
- All 25 GUI actions (15 from `menu.MENU` + 10 advanced); `mcp` remains CLI-only.
- No changes to CLI, core logic, state format/location, JSON data, `prompts` delegate, worker bridge, or packaging.
- Output default font is proportional; a Monospace toggle switches to `Menlo 11`.
- No fake traffic-light controls — the native macOS title bar supplies them.

## Review Focus

- The sidebar must visibly scroll: a real draggable scrollbar plus wheel events over blank canvas space, not just child widgets — pinned in Task 2 with a real-Tk test of scrollbar width and `yview` after a wheel event.
- A search with no matches must show an honest empty state, not stale cards or empty section headings — pinned in Task 1 with `test_filter_actions_no_matches_returns_empty` and in Task 2 by redrawing from the filtered rows.
- Clicking a card must invoke its action exactly once through the unchanged dispatch path — pinned in Task 2 with a hit-tag callback test.
- Switching the output font must not clear output or reset its scroll position — pinned in Task 2 with a font-only configure test.
- Table alignment must survive the font toggle — pinned in Task 1 with `test_output_font_monospace_uses_menlo`.

---

### Task 1: Pure row, geometry and font helpers

**Files:**
- Modify: `src/fuck_data_brokers/gui.py`
- Modify: `tests/test_gui_style.py`
- Commit: `docs/superpowers/specs/2026-12-17-canvas-card-sidebar-design.md`, `docs/superpowers/plans/2026-12-17-canvas-card-sidebar.md`

**Interfaces:**
- Consumes: `gui.MENU_GROUPS`, `gui.ADVANCED`, `menu.MENU`, existing `gui.MONO_FONT`.
- Produces: `build_action_rows() -> list[dict]` (keys `section`, `label`, `command`, `kind`, `payload`); `filter_actions(rows, query) -> list[dict]`; `round_rect_points(x1, y1, x2, y2, radius, steps=4) -> list[float]`; `next_index(current, delta, count) -> int`; `output_font(monospace: bool) -> tuple[str, int]`.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_gui_style.py`:

```python
def test_build_action_rows_covers_all_25_actions():
    rows = gui.build_action_rows()
    assert len(rows) == 25
    assert rows[0]['label'] == menu.MENU[0][1]
    assert rows[-1]['command'] == 'update-list'

def test_filter_actions_matches_labels_and_commands():
    rows = gui.build_action_rows()
    found = gui.filter_actions(rows, 'send')
    assert any(r['command'] == 'send' for r in found)
    assert all('send' in (r['label'] + r['command']).lower() for r in found)

def test_filter_actions_no_matches_returns_empty():
    assert gui.filter_actions(gui.build_action_rows(), 'zzzz') == []

def test_round_rect_points_stays_inside_bounds():
    pts = gui.round_rect_points(0, 0, 100, 40, 8)
    assert len(pts) == 40
    assert min(pts[0::2]) >= 0 and max(pts[0::2]) <= 100
    assert min(pts[1::2]) >= 0 and max(pts[1::2]) <= 40

def test_next_index_wraps_in_both_directions():
    assert gui.next_index(0, -1, 25) == 24
    assert gui.next_index(24, 1, 25) == 0

def test_output_font_monospace_uses_menlo():
    assert gui.output_font(True) == ('Menlo', 11)
    assert gui.output_font(False) == ('Helvetica', 13)
```

- [ ] **Step 2: Run to verify RED**

Run: `.venv/bin/python -m unittest tests.test_gui_style -v`
Expected: FAIL with `AttributeError: module 'fuck_data_brokers.gui' has no attribute 'build_action_rows'` (and the other new helpers).

- [ ] **Step 3: Implement the helpers in `src/fuck_data_brokers/gui.py`**

`build_action_rows()` iterates `MENU_GROUPS` then `ADVANCED`, producing one dict per action with `section` from the group title, `label` from `menu.MENU[index][1]` or `spec['label']`, `command` from `menu.MENU[index][0]` or `spec['command']`, `kind` `'menu'` or `'advanced'`, and `payload` the index or spec. `filter_actions(rows, query)` returns all rows when the stripped query is empty; otherwise it is a case-insensitive substring match on `label + ' ' + command`, returning `[]` for an unmatched query. `round_rect_points()` uses `math.cos`/`math.sin` to generate `steps + 1` points per corner (40 coordinates for `steps=4`). `next_index()` wraps modulo `count`. `output_font()` returns the two exact tuples above.

- [ ] **Step 4: Run to verify GREEN**

Run: `.venv/bin/python -m unittest tests.test_gui_style -v`
Expected: PASS (all style tests).

- [ ] **Step 5: Commit design, plan and helpers**

```bash
git add docs/superpowers/specs/2026-12-17-canvas-card-sidebar-design.md docs/superpowers/plans/2026-12-17-canvas-card-sidebar.md src/fuck_data_brokers/gui.py tests/test_gui_style.py
git commit -m "Add card sidebar helpers and readable output font choice"
```

---

### Task 2: Canvas card scroller and window layout

**Files:**
- Modify: `src/fuck_data_brokers/gui.py`
- Modify: `tests/test_gui_style.py`
- Modify: `tests/test_gui_actions.py`

**Interfaces:**
- Consumes: Task 1's `build_action_rows`, `filter_actions`, `round_rect_points`, `next_index`, `output_font`.
- Produces: `make_cards_scroller(parent, width) -> (frame, canvas, scrollbar)`; `draw_cards(canvas, rows, on_click) -> dict[str, list[int]]` (tags by command); `Window.set_filter(text)`; `Window.toggle_monospace()`; `Window.select_relative(delta)`; `Window.activate_selected()`.

- [ ] **Step 1: Write the failing tests**

Define `FakeCanvasWithItems` (records `create_polygon`/`create_text` calls and `<Button-1>` bindings, maps coordinates to a row) and `FakeOutput` (records `configure` calls) in the test module, then add:

```python
@unittest.skipUnless(os.environ.get('DISPLAY') or sys.platform == 'darwin', 'needs a display')
def test_scroller_has_visible_scrollbar_and_wheel_scrolls_canvas():
    root = Tk()
    frame, canvas, scrollbar = gui.make_cards_scroller(root, 336)
    frame.pack(); root.update_idletasks()
    assert scrollbar.winfo_reqwidth() >= 6
    canvas.yview_moveto(0.0)
    canvas.event_generate('<MouseWheel>', delta=-1)
    root.update_idletasks()
    assert canvas.yview()[0] > 0.0
    root.destroy()

def test_draw_cards_binds_one_click_per_row():
    canvas = FakeCanvasWithItems()
    calls = []
    tags = gui.draw_cards(canvas, gui.build_action_rows()[:2], lambda row: calls.append(row))
    assert len(tags) == 2
    assert len(calls) == 0
    click = canvas.bindings['<Button-1>']
    click(SimpleNamespace(x=10, y=20))
    assert len(calls) == 1

def test_toggle_monospace_only_configures_font():
    win = object.__new__(gui.Window)
    win.output = FakeOutput()
    win.monospace = False
    win.toggle_monospace()
    assert win.monospace is True
    assert win.output.configured == {'font': ('Menlo', 11)}
```

- [ ] **Step 2: Run to verify RED**

Run: `.venv/bin/python -m unittest tests.test_gui_style tests.test_gui_actions -v`
Expected: FAIL with `AttributeError: ... 'make_cards_scroller'` / `'draw_cards'` / `'toggle_monospace'`.

- [ ] **Step 3: Implement the scroller and layout in `src/fuck_data_brokers/gui.py`**

`make_cards_scroller()` uses a classic `Scrollbar` with `width=8`, packed **before** the canvas (`side='right', fill='y'`); the `Canvas` is packed second with `side='left', fill='both', expand=True`. This fixes the previous 1×1 scrollbar. Bind `<MouseWheel>`, `<Button-4>` and `<Button-5>` on the canvas itself via `bind_sidebar_scroll`. `draw_cards()` draws each row as a rounded white polygon with a 1px border, a soft offset shadow polygon, a tinted rounded badge with a single glyph, the label text and a `›` chevron; each item gets a `row-N` tag, and `<Button-1>`/`<Enter>`/`<Leave>` bindings call the callback once for the row under the pointer. Keep the existing `run_menu_action`, `open_advanced`, `pump`, `answer_dialog`, `close` and `open_page` methods untouched. Rewrite `Window.start()` to use the frosted two-column layout: a search `Entry` with placeholder `Search tools and brokers…` above the scroller on the left; status, the three existing buttons plus a `Monospace: off` button, and the output `ScrolledText` on the right. `set_filter()` redraws from `filter_actions(build_action_rows(), text)` and syncs the scroll region; `toggle_monospace()` only calls `output.configure(font=output_font(...))`; `select_relative()`/`activate_selected()` provide Up/Down/Return navigation. Remove the old `make_sidebar`, `sidebar_section` and `sidebar_button` methods and update any tests that referenced them.

- [ ] **Step 4: Run to verify GREEN**

Run: `.venv/bin/python -m unittest tests.test_gui_style tests.test_gui_actions -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/fuck_data_brokers/gui.py tests/test_gui_style.py tests/test_gui_actions.py
git commit -m "Draw scrollable card sidebar and readable output pane"
```

---

### Task 3: Screenshots, docs and release verification

**Files:**
- Modify: `README.md`
- Modify: `docs/gui-smoke-checklist.md`
- Modify: `.superpowers/sdd/2026-12-17-desktop-gui/progress.md` (ledger, gitignored)

**Interfaces:**
- Consumes: the finished `Window` from Task 2.

- [ ] **Step 1: Capture screenshots and review them**

Run a scratch `.venv/bin/python` script that builds `Window`, after `start()` writes `build/cards-window.png`, scrolls the sidebar to the bottom and writes `build/cards-scrolled.png`, filters to `send` and writes `build/cards-filtered.png`, and toggles monospace and writes `build/cards-mono.png`. Read each image; fix visible layout defects before continuing.

- [ ] **Step 2: Update docs**

README: describe the card sidebar, search field, visible scrollbar and readable output with Monospace toggle. Smoke checklist: add rows for scroll-by-wheel and by thumb, search filtering, and the output font toggle; keep all 25 action rows.

- [ ] **Step 3: Run the full suite under both interpreters**

Run: `python3 -m unittest` and `.venv/bin/python -m unittest`
Expected: `OK (skipped=2)` in both.

- [ ] **Step 4: Rebuild and launch the app**

Run: `bash scripts/build_app.sh`, then launch `dist/Fuck Data Brokers.app/Contents/MacOS/Fuck Data Brokers` in the background for 4s.
Expected: build completes, process stays alive, screenshot of the running app matches the mockup.

- [ ] **Step 5: Ledger and commit**

Append verification evidence and any rulings to the ledger, then:

```bash
git add README.md docs/gui-smoke-checklist.md
git commit -m "Document the card sidebar and readable output"
```

## Closing checks

- Full suite green under both interpreters after the final commit.
- `git status --short` clean apart from gitignored build/ledger files.
- No merge or push; keep branch `desktop-gui` as the human partner chose earlier.
