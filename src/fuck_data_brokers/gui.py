"""A desktop window over the same commands the command line runs.

The logic lives in the other modules. This file only builds arguments the way `cli` does, runs them in a worker
thread, and shows the printed output and prompts in Tk widgets.
"""

import argparse
import ctypes
import math
import sys
import textwrap
import threading
import webbrowser
from pathlib import Path
from tkinter import BooleanVar, Button, Canvas, Frame, Scrollbar, StringVar, Tk, Toplevel, messagebox, simpledialog, ttk
from tkinter import filedialog
from tkinter.scrolledtext import ScrolledText

from . import cli, commands, errors, menu, prompts, registry, roster, storage, ui

# A quiet, native-looking palette: system greys with a monospace output pane.
TITLE_FONT = ('Helvetica', 16, 'bold')
SECTION_FONT = ('Helvetica', 10, 'bold')
BUTTON_FONT = ('Helvetica', 12)
CAPTION_FONT = ('Helvetica', 11)
MONO_FONT = ('Menlo', 11)
SIDEBAR_WIDTH = 336
WASH = '#EEF3F9'
CARD_WHITE = '#FFFFFF'
CARD_BORDER = '#E6EAF0'
CARD_TEXT = '#1C1C1E'
CARD_MUTED = '#7B828C'
CARD_SHADOW = '#DCE3EC'
CARD_HOVER = '#F2F6FA'
BADGE_COLORS = {'Get started': ('#2B6CD4', '#E7F0FF'),
                'Manage requests': ('#22916B', '#E7F5EF'),
                'More tools': ('#C4772B', '#FFF1E6'),
                'Lists & advanced': ('#5C62C9', '#EEF0FF')}
CARD_X1, CARD_X2 = 8, 328
CARD_HEIGHT, CARD_GAP, SECTION_LEAD = 46, 6, 10
SEARCH_PLACEHOLDER = 'Search tools and brokers…'

# The sidebar groups match the paged console menu.
MENU_GROUPS = [('Get started', list(range(0, 4))), ('Manage requests', list(range(4, 8))),
               ('More tools', list(range(8, len(menu.MENU))))]

ADVANCED = [{'command': 'list', 'label': 'List every request'},
            {'command': 'find', 'label': 'Find a broker by name'},
            {'command': 'skip', 'label': 'Skip a broker (or undo)'},
            {'command': 'add', 'label': 'Add one broker by hand'},
            {'command': 'noid', 'label': 'Carry on without the ID they asked for'},
            {'command': 'checkform', 'label': 'Check what a broker form takes'},
            {'command': 'teach', 'label': 'Teach it what a reply phrase meant'},
            {'command': 'share', 'label': 'Share the rules you taught it'},
            {'command': 'auto', 'label': 'Run the whole routine'},
            {'command': 'update-list', 'label': 'Rebuild the broker list from registries'}]

LABELS = {
    ('list', 'text'): 'Company name contains', ('list', 'page'): 'Page', ('list', 'hide'): 'Hide company names (to share the list)',
    ('list', 'theirs'): 'Note their number: REF NUMBER',
    ('find', 'text'): 'Name or part of a name', ('add', 'name'): 'Broker name', ('add', 'email'): 'Broker email address',
    ('add', 'website'): 'Website (optional)', ('skip', 'text'): 'Name contains, or req-... reference', ('skip', 'undo'): 'Stop skipping them',
    ('noid', 'ref'): 'Request reference (req-...)', ('checkform', 'ref'): 'Request reference (req-...)',
    ('checkform', 'url'): 'Other form page (optional)', ('teach', 'kind'): 'Kind of phrase', ('teach', 'phrase'): 'The phrase itself',
    ('auto', 'limit'): 'How many new letters', ('auto', 'send'): 'Also send the letters by email',
    ('auto', 'inbox'): 'Also read replies from my mailbox',
    ('update-list', 'file'): 'Write the new list to', ('update-list', 'files'): 'Registry files to include (one KEY=FILE per line)',
}


class MacAppearance:
    """The small sequence of Objective-C calls that selects a light appearance."""

    def __init__(self, send, app, class_named):
        self.send, self.app, self.class_named = send, app, class_named

    def use_light(self):
        name = self.send(self.class_named('NSString'), 'stringWithUTF8String:', b'NSAppearanceNameAqua')
        appearance = self.send(self.class_named('NSAppearance'), 'appearanceNamed:', name)
        self.send(self.app, 'setAppearance:', appearance)


def objc_sender(objc):
    """Wrap objc_msgSend with the argument types ctypes needs on macOS."""
    def send(receiver, selector, *args):
        objc.objc_msgSend.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_void_p] * len(args)
        return objc.objc_msgSend(receiver, objc.sel_registerName(selector.encode()), *args)
    return send


def force_light_appearance():
    """Keep this window light and legible even when macOS is in dark mode."""
    if sys.platform != 'darwin':
        return False
    try:
        objc = ctypes.CDLL('/usr/lib/libobjc.A.dylib')
        appkit = ctypes.CDLL('/System/Library/Frameworks/AppKit.framework/AppKit')
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.objc_msgSend.restype = ctypes.c_void_p

        app = ctypes.c_void_p.in_dll(appkit, 'NSApp')
        MacAppearance(objc_sender(objc), app, lambda name: objc.objc_getClass(name.encode())).use_light()
        return True
    except (AttributeError, OSError, ValueError):
        return False


def wheel_steps(event):
    """Normalise a mouse-wheel event to units, positive when scrolling up."""
    button = getattr(event, 'num', None)
    if button in (4, 5):
        return 1 if button == 4 else -1
    delta = getattr(event, 'delta', 0)
    return 1 if delta > 0 else (-1 if delta < 0 else 0)


def bind_sidebar_scroll(widget, canvas):
    """Route platform wheel events to a canvas, returning the shared handler."""
    def scroll(event):
        steps = wheel_steps(event)
        if steps:
            canvas.yview_scroll(-steps, 'units')
        return 'break'

    for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
        widget.bind(sequence, scroll)
    return scroll


def bind_tree_scroll(widget, canvas):
    """Make a widget and all of its children forward wheel events to the sidebar."""
    bind_sidebar_scroll(widget, canvas)
    for child in widget.winfo_children():
        bind_tree_scroll(child, canvas)


def sync_scrollregion(canvas):
    """Keep the scrollable area in step with the content inside it."""
    canvas.configure(scrollregion=canvas.bbox('all'))


def build_action_rows():
    """The 25 actions as presentation-only rows, in sidebar order."""
    rows = []
    for title, indices in MENU_GROUPS:
        for index in indices:
            rows.append({'section': title, 'label': menu.MENU[index][1],
                         'command': menu.MENU[index][0], 'kind': 'menu', 'payload': index})
    for spec in ADVANCED:
        rows.append({'section': 'Lists & advanced', 'label': spec['label'],
                     'command': spec['command'], 'kind': 'advanced', 'payload': spec})
    return rows


def filter_actions(rows, query):
    """Filter by label or command; an empty query shows every action."""
    text = str(query or '').strip().lower()
    if not text:
        return list(rows)
    return [row for row in rows if text in (row['label'] + ' ' + row['command']).lower()]


def wrap_card_label(label, width=30):
    """Wrap to two short lines so labels never reach the card's chevron."""
    lines = textwrap.wrap(label, width=width) or [label]
    if len(lines) > 2:
        lines = lines[:2]
        lines[1] = lines[1][:width - 3].rstrip() + '…'
    return lines


def round_rect_points(x1, y1, x2, y2, radius, steps=4):
    """Coordinates of a rounded rectangle polygon, clockwise from the top right."""
    corners = ((x2 - radius, y1 + radius, -90), (x2 - radius, y2 - radius, 0),
               (x1 + radius, y2 - radius, 90), (x1 + radius, y1 + radius, 180))
    points = []
    for cx, cy, start in corners:
        for step in range(steps + 1):
            angle = math.radians(start + 90.0 * step / steps)
            x = min(max(cx + radius * math.cos(angle), x1), x2)
            y = min(max(cy + radius * math.sin(angle), y1), y2)
            points.extend((x, y))
    return points


def next_index(current, delta, count):
    """Wrap an index around a finite action list."""
    return (current + delta) % count


def output_font(monospace):
    """The readable proportional face, or Menlo for aligned tables."""
    return ('Menlo', 11) if monospace else ('Helvetica', 13)


def make_cards_scroller(parent, width):
    """A real, draggable vertical scrollbar beside a wheel-aware card canvas."""
    frame = Frame(parent, width=width)
    frame.pack_propagate(False)
    scrollbar = Scrollbar(frame, orient='vertical', width=10, troughcolor='#DDE4EE',
                          activebackground='#B9C7DA', highlightthickness=0)
    scrollbar.pack(side='right', fill='y')
    canvas = Canvas(frame, width=width - 14, highlightthickness=0, bd=0, bg=WASH)
    canvas.configure(yscrollcommand=scrollbar.set)
    scrollbar.configure(command=canvas.yview)
    canvas.pack(side='left', fill='both', expand=True)
    canvas.configure(scrollregion=(0, 0, width - 14, 2000))
    bind_sidebar_scroll(canvas, canvas)
    return frame, canvas, scrollbar


def draw_cards(canvas, rows, on_click):
    """Draw rounded action cards; return the canvas item ids grouped by command."""
    tags = {}
    hits = []
    y = 6
    section = None
    for index, row in enumerate(rows):
        if row['section'] != section:
            first_section = section is None
            if not first_section:
                y += 12
            section = row['section']
            canvas.create_text(CARD_X1 + 2, y, text=section.upper(), anchor='sw',
                               font=SECTION_FONT, fill=CARD_MUTED, tags=('section',))
            y += SECTION_LEAD if first_section else 16
        top, bottom = y, y + CARD_HEIGHT
        ink, tint = BADGE_COLORS.get(section, ('#2B6CD4', '#E7F0FF'))
        item_tags = ('row-' + str(index), row['command'])
        lines = wrap_card_label(row['label'])
        ids = [canvas.create_polygon(*round_rect_points(CARD_X1 + 2, top + 2, CARD_X2 + 2, bottom + 2, 10),
                                     fill=CARD_SHADOW, outline='', tags=item_tags),
               canvas.create_polygon(*round_rect_points(CARD_X1, top, CARD_X2, bottom, 10),
                                     fill=CARD_WHITE, outline=CARD_BORDER, tags=item_tags),
               canvas.create_polygon(*round_rect_points(CARD_X1 + 10, top + 11, CARD_X1 + 34, top + 35, 7),
                                     fill=tint, outline='', tags=item_tags),
               canvas.create_text(CARD_X1 + 22, top + CARD_HEIGHT / 2, text=row['label'][0].upper(),
                                  font=BUTTON_FONT, fill=ink, tags=item_tags)]
        for number, line in enumerate(lines):
            ids.append(canvas.create_text(CARD_X1 + 42,
                                          top + CARD_HEIGHT / 2 + (number - (len(lines) - 1) / 2) * 16,
                                          text=line, anchor='w', font=('Helvetica', 13),
                                          fill=CARD_TEXT, tags=item_tags))
        ids.append(canvas.create_text(CARD_X2 - 14, top + CARD_HEIGHT / 2, text='›',
                                      font=BUTTON_FONT, fill=CARD_MUTED, tags=item_tags))
        tags.setdefault(row['command'], []).extend(ids)
        hits.append((top, bottom, row, ids[1]))
        y = bottom + CARD_GAP
    if not rows:
        canvas.create_text(CARD_X1 + 8, 16, text='No matching actions', anchor='w',
                           font=CAPTION_FONT, fill=CARD_MUTED, tags=('empty',))

    def locate(event):
        pointer = getattr(event, 'y', -1)
        for top, bottom, row, card in hits:
            if top <= pointer <= bottom:
                return row, card
        return None, None

    def click(event):
        row, _ = locate(event)
        if row is not None:
            on_click(row)

    def hover(event):
        _, card = locate(event)
        if card is not None and hasattr(canvas, 'itemconfigure'):
            canvas.itemconfigure(card, fill=CARD_HOVER)

    def leave(event):
        for _, _, _, card in hits:
            if hasattr(canvas, 'itemconfigure'):
                canvas.itemconfigure(card, fill=CARD_WHITE)

    for sequence in ('<Button-1>', '<Enter>', '<Leave>'):
        canvas.bind(sequence, {'<Button-1>': click, '<Enter>': hover, '<Leave>': leave}[sequence])
    return tags


def field_specs(command):
    """Derive the form fields from the CLI options, so the two cannot drift apart."""
    entry = next(item for item in cli.COMMANDS if item[0] == command)
    fields = []
    for flag, options in entry[2]:
        key = options.get('dest') or flag.lstrip('-').replace('-', '_')
        flag = flag if flag.startswith('-') else ''  # a positional takes no flag
        if options.get('action') == 'store_true':
            kind, default = 'check', False
        elif options.get('action') == 'append':
            kind, default = 'rows', []
        elif options.get('nargs') == 2:
            kind, default = 'pair', ''
        elif options.get('type') is int:
            kind, default = 'number', options.get('default', 0)
        else:
            kind, default = 'text', options.get('default', '') or ''
        fields.append({'key': key, 'flag': flag, 'kind': kind, 'default': default,
                       'label': LABELS.get((command, key), key.replace('_', ' ').capitalize())})
    return fields


def default_output_path():
    """Inside a bundle the shipped list is read-only; write the new list somewhere the person can find it."""
    if getattr(sys, 'frozen', False):
        return Path.home() / 'Downloads' / 'brokers.json'
    return registry.BUNDLED_LIST


def default_values(command):
    values = {field['key']: field['default'] for field in field_specs(command)}
    if command == 'update-list':
        values['file'] = str(default_output_path())
    return values


def build_argv(command, values):
    """Turn a form's values into the tokens a person would type after the command name."""
    argv = [command]
    for field in field_specs(command):
        value = values.get(field['key'])
        kind = field['kind']
        if kind == 'check':
            if value:
                argv.append(field['flag'])
        elif kind == 'rows':
            for item in value or []:
                if str(item).strip():
                    argv.extend([field['flag'], str(item).strip()])
        elif kind == 'pair':
            if str(value or '').strip():
                argv.extend([field['flag'], *str(value).split()])
        elif value not in (None, ''):
            if field['flag']:
                argv.append(field['flag'])
            argv.append(str(value))
    return argv


def build_parser():
    """The same subcommands and options as the CLI, without its help and version flags."""
    parser = argparse.ArgumentParser(prog='fuck_data_brokers', add_help=False)
    sub = parser.add_subparsers(dest='command')
    for name, text, takes in cli.COMMANDS:
        command = sub.add_parser(name, add_help=False)
        for flag, options in takes:
            command.add_argument(flag, **options)
    return parser


def dispatch(argv):
    """Run one parsed command exactly as the CLI would, including its lock and state save."""
    args = build_parser().parse_args(argv)
    if args.command == 'update-list':
        return commands.attempt(lambda: commands.do_update_list(args))
    if args.command in ('update', 'password'):
        return commands.attempt(commands.do_update if args.command == 'update' else commands.do_password)
    with storage.one_at_a_time():
        return commands.attempt(lambda: cli.run_command(args), '\n')


def dispatch_menu(index):
    """The console menu's own turn(), for the actions whose CLI form differs from the menu step."""
    name, label, function = menu.MENU[index]

    def turn():
        if name in ('update', 'password'):
            return function()
        with storage.one_at_a_time():
            state = roster.keep_current(storage.load())
            commands.attempt(lambda: function(state), '\n')
            storage.save(state)

    return commands.attempt(turn, '\n')


class Modal:
    """A small modal window whose value is read after wait_window returns."""

    def __init__(self, parent, title):
        self.top = Toplevel(parent)
        self.top.title(title)
        self.top.transient(parent)
        self.top.grab_set()
        self.value = None
        self.cancelled = True

    def finish(self, value=None, cancelled=False):
        self.value, self.cancelled = value, cancelled
        self.top.grab_release()
        self.top.destroy()

    def wait(self):
        self.top.wait_window(self.top)
        if self.cancelled:
            raise errors.QuitRequested()
        return self.value


class Window:
    def __init__(self, root, bus, bridge):
        self.root, self.bus, self.bridge = root, bus, bridge
        self.busy = False
        self.output = None
        self.cards_canvas = None
        self.cards_scrollbar = None
        self.search = None
        self.mono_button = None
        self.rows = build_action_rows()
        self.visible_rows = list(self.rows)
        self.selected = 0
        self.monospace = False
        self.status = StringVar(value='Ready')
        self.root.title('Fuck Data Brokers')
        self.root.geometry('1120x740')
        self.root.configure(bg=WASH)
        self.root.protocol('WM_DELETE_WINDOW', self.close)

    def search_text(self):
        """Treat the placeholder as an empty query."""
        if self.search is None:
            return ''
        value = self.search.get()
        return '' if value == SEARCH_PLACEHOLDER else value

    def clear_placeholder(self):
        if self.search.get() == SEARCH_PLACEHOLDER:
            self.search.delete('0', 'end')

    def restore_placeholder(self):
        if not self.search.get().strip():
            self.search.insert(0, SEARCH_PLACEHOLDER)

    def row_top(self, index):
        """Y coordinate of a visible card, used for the keyboard focus ring."""
        y = 6
        section = None
        for number, row in enumerate(self.visible_rows):
            if row['section'] != section:
                first_section = section is None
                if not first_section:
                    y += 12
                section = row['section']
                y += SECTION_LEAD if first_section else 16
            if number == index:
                return y
            y += CARD_HEIGHT + CARD_GAP
        return None

    def highlight_selected(self):
        canvas = self.cards_canvas
        if canvas is None:
            return
        canvas.delete('focus')
        top = self.row_top(self.selected)
        if top is None:
            return
        canvas.create_polygon(*round_rect_points(CARD_X1 - 2, top - 2, CARD_X2 + 2,
                                                  top + CARD_HEIGHT + 2, 12),
                              fill='', outline='#2B6CD4', width=2, tags=('focus',))

    def set_filter(self, text):
        """Redraw the sidebar from matching rows; an empty result shows the empty state."""
        self.visible_rows = filter_actions(build_action_rows(), text)
        self.selected = 0
        self.cards_canvas.delete('all')
        draw_cards(self.cards_canvas, self.visible_rows, self.activate_row)
        sync_scrollregion(self.cards_canvas)
        self.cards_canvas.yview_moveto(0.0)
        self.highlight_selected()

    def activate_row(self, row):
        if row['kind'] == 'menu':
            self.run_menu_action(row['payload'])
        else:
            self.open_advanced(row['payload'])

    def toggle_monospace(self):
        """Change only the output font, leaving the text and its scroll position alone."""
        self.monospace = not self.monospace
        self.output.configure(font=output_font(self.monospace))
        button = getattr(self, 'mono_button', None)
        if button is not None:
            button.configure(text='Monospace: ' + ('on' if self.monospace else 'off'))

    def select_relative(self, delta):
        if not self.visible_rows:
            return
        self.selected = next_index(self.selected, delta, len(self.visible_rows))
        self.highlight_selected()

    def activate_selected(self):
        if self.visible_rows:
            self.activate_row(self.visible_rows[self.selected])

    def start(self):
        shell = ttk.Frame(self.root, padding=(14, 12, 14, 10))
        shell.pack(fill='both', expand=True)
        header = ttk.Frame(shell)
        header.pack(fill='x', pady=(0, 8))
        ttk.Label(header, text='Fuck Data Brokers', font=TITLE_FONT).pack(side='left')
        ttk.Label(header, text='Deletion letters · requests · replies', font=CAPTION_FONT,
                  foreground=CARD_MUTED).pack(side='left', padx=(12, 0), pady=(6, 0))
        ttk.Separator(shell, orient='horizontal').pack(fill='x', pady=(0, 10))
        main = ttk.Frame(shell)
        main.pack(fill='both', expand=True)

        left = ttk.Frame(main, width=SIDEBAR_WIDTH)
        left.pack(side='left', fill='y', padx=(0, 14))
        left.pack_propagate(False)
        self.search = ttk.Entry(left, font=CAPTION_FONT)
        self.search.insert(0, SEARCH_PLACEHOLDER)
        self.search.pack(fill='x', pady=(0, 8), ipady=3)
        self.search.bind('<KeyRelease>', lambda event: self.set_filter(self.search_text()))
        self.search.bind('<FocusIn>', lambda event: self.clear_placeholder())
        self.search.bind('<FocusOut>', lambda event: self.restore_placeholder())
        frame, self.cards_canvas, self.cards_scrollbar = make_cards_scroller(left, SIDEBAR_WIDTH)
        frame.pack(fill='both', expand=True)
        self.cards_canvas.bind('<Up>', lambda event: self.select_relative(-1))
        self.cards_canvas.bind('<Down>', lambda event: self.select_relative(1))
        self.cards_canvas.bind('<Return>', lambda event: self.activate_selected())
        self.set_filter('')

        right = ttk.Frame(main)
        right.pack(side='left', fill='both', expand=True)
        controls = ttk.Frame(right)
        controls.pack(fill='x', pady=(0, 8))
        ttk.Label(controls, textvariable=self.status, font=CAPTION_FONT,
                  foreground=CARD_MUTED).pack(side='left')
        self.mono_button = ttk.Button(controls, text='Monospace: off', command=self.toggle_monospace)
        self.mono_button.pack(side='right', padx=3)
        ttk.Button(controls, text='Open send page', command=lambda: self.open_page('send.html')).pack(side='right', padx=3)
        ttk.Button(controls, text='Open forms page', command=lambda: self.open_page('forms.html')).pack(side='right', padx=3)
        ttk.Button(controls, text='Clear output', command=self.clear_output).pack(side='right', padx=3)
        ttk.Separator(right, orient='horizontal').pack(fill='x', pady=(0, 8))
        self.output = ScrolledText(right, wrap='word', height=28, font=output_font(False),
                                   spacing1=3, spacing3=3, bg=CARD_WHITE, fg=CARD_TEXT,
                                   insertbackground=CARD_TEXT, highlightbackground=CARD_BORDER, bd=1)
        self.output.configure(state='disabled')
        self.output.pack(fill='both', expand=True)

        self.root.after(50, self.pump)
        print(menu.BANNER.strip() + '\n\nChoose an action on the left. Output from the tool appears here.')

    def pump(self):
        for message in self.bus.drain():
            if message[0] == ui.OUT:
                self.output.configure(state='normal')
                self.output.insert('end', message[1])
                self.output.see('end')
                self.output.configure(state='disabled')
            elif message[0] == ui.DIALOG:
                self.answer_dialog(*message[1:])
            elif message[0] == ui.DONE:
                self.busy = False
                self.status.set('Finished: ' + str(message[1]) + (' — cancelled' if len(message) > 2 and message[2] else ''))
        self.root.after(50, self.pump)

    def clear_output(self):
        self.output.configure(state='normal')
        self.output.delete('1.0', 'end')
        self.output.configure(state='disabled')

    def open_page(self, name):
        path = storage.outbox(name)
        if not path.exists():
            messagebox.showinfo('Nothing on that page yet', 'Run letters or forms first; the page is written then.', parent=self.root)
            return
        webbrowser.open(path.as_uri())

    def run_menu_action(self, index):
        name, label, _ = menu.MENU[index]
        self.run_action(label, lambda: dispatch_menu(index))

    def run_action(self, label, work):
        if self.busy:
            messagebox.showinfo('One thing at a time', 'Wait for the current action to finish.', parent=self.root)
            return
        self.busy = True
        self.status.set('Running: ' + label)

        def target():
            cancelled = False
            try:
                work()
            except errors.QuitRequested:
                cancelled = True
            except BaseException as problem:  # a worker must never die without a word in the output pane
                self.bus.put((ui.OUT, '\n' + type(problem).__name__ + ': ' + str(problem) + '\n'))
            finally:
                self.bus.put((ui.DONE, label, cancelled))

        threading.Thread(target=target, daemon=True).start()

    def answer_dialog(self, kind, payload, reply):
        try:
            if kind == 'ask':
                value = simpledialog.askstring('Question', payload['prompt'], initialvalue=payload.get('default', ''), parent=self.root)
                if value is None:
                    raise errors.QuitRequested()
            elif kind == 'read':
                value = self.ask_text(payload['prompt'], secret=payload.get('secret', False))
            elif kind == 'read_lines':
                value = self.ask_lines()
            elif kind == 'show':
                self.show_json(payload['value'])
                value = None
            elif kind == 'confirm':
                value = messagebox.askyesno('Please confirm', payload['text'],
                                            default='yes' if payload.get('default') else 'no', parent=self.root)
            else:
                raise errors.Oops('Unknown desktop question: ' + str(kind))
            reply(result=value)
        except BaseException as problem:
            reply(error=problem)

    def ask_text(self, prompt, secret=False):
        dialog = Modal(self.root, 'Answer')
        ttk.Label(dialog.top, text=prompt).pack(anchor='w', padx=12, pady=(12, 4))
        entry = ttk.Entry(dialog.top, width=44, show='*' if secret else '')
        entry.pack(padx=12, pady=4)
        entry.focus_set()

        def ok():
            dialog.finish(entry.get())

        ttk.Button(dialog.top, text='OK', command=ok).pack(pady=8)
        entry.bind('<Return>', lambda event: ok())
        dialog.top.bind('<Escape>', lambda event: dialog.finish(cancelled=True))
        return dialog.wait()

    def ask_lines(self):
        dialog = Modal(self.root, 'Paste the reply')
        ttk.Label(dialog.top, text='Paste the broker\'s reply, then press OK. A line with only a dot ends it.').pack(anchor='w', padx=12, pady=(12, 4))
        text = ScrolledText(dialog.top, width=80, height=18, wrap='word')
        text.pack(padx=12, pady=4)
        text.focus_set()
        ttk.Button(dialog.top, text='OK', command=lambda: dialog.finish(text.get('1.0', 'end'))).pack(pady=8)
        return dialog.wait()

    def show_json(self, value):
        import json
        dialog = Modal(self.root, 'Result')
        text = ScrolledText(dialog.top, width=90, height=26, wrap='word')
        text.pack(padx=12, pady=12)
        text.insert('1.0', json.dumps(value, indent=1, ensure_ascii=False))
        text.configure(state='disabled')
        ttk.Button(dialog.top, text='Close', command=dialog.finish).pack(pady=(0, 12))
        dialog.cancelled = False
        self.root.wait_window(dialog.top)

    def open_advanced(self, spec):
        command = spec['command']
        values = default_values(command)
        dialog = Toplevel(self.root)
        dialog.title(spec['label'])
        dialog.transient(self.root)
        dialog.grab_set()
        widgets = {}
        for field in field_specs(command):
            row = ttk.Frame(dialog)
            row.pack(fill='x', padx=12, pady=4)
            ttk.Label(row, text=field['label'], width=46, anchor='w').pack(side='left')
            if field['kind'] == 'check':
                var = BooleanVar(value=bool(values[field['key']]))
                ttk.Checkbutton(row, variable=var).pack(side='left')
                widgets[field['key']] = var
            elif field['kind'] == 'rows':
                box = ScrolledText(row, width=52, height=3, wrap='word')
                box.pack(side='left')
                widgets[field['key']] = box
            else:
                var = StringVar(value=str(values[field['key']]))
                ttk.Entry(row, textvariable=var, width=52).pack(side='left')
                widgets[field['key']] = var

        if command == 'update-list':
            ttk.Button(dialog, text='Choose where to save...', command=lambda: self.choose_output(widgets['file'])).pack(anchor='w', padx=12)
            ttk.Button(dialog, text='Add a downloaded registry file...', command=lambda: self.choose_registry(widgets['files'])).pack(anchor='w', padx=12, pady=(0, 6))

        def accept():
            chosen = {}
            for field in field_specs(command):
                widget = widgets[field['key']]
                if field['kind'] == 'rows':
                    chosen[field['key']] = [line.strip() for line in widget.get('1.0', 'end').splitlines() if line.strip()]
                else:
                    chosen[field['key']] = widget.get()
            if command == 'auto' and chosen.get('send') and not messagebox.askyesno(
                    'Send letters by email?', 'This will send mail from your configured mailbox. Continue?', parent=dialog):
                return
            if command == 'update-list' and not str(chosen.get('file', '')).strip():
                messagebox.showerror('Choose a file', 'Pick where the new broker list should be written.', parent=dialog)
                return
            argv = build_argv(command, chosen)
            dialog.grab_release()
            dialog.destroy()
            self.run_action(spec['label'], lambda: dispatch(argv))

        buttons = ttk.Frame(dialog)
        buttons.pack(fill='x', padx=12, pady=12)
        ttk.Button(buttons, text='Run', command=accept).pack(side='right', padx=4)
        ttk.Button(buttons, text='Cancel', command=lambda: (dialog.grab_release(), dialog.destroy())).pack(side='right')

    def choose_output(self, var):
        chosen = filedialog.asksaveasfilename(title='Write the new broker list to', initialfile=Path(var.get()).name,
                                              initialdir=str(Path(var.get()).parent), parent=self.root)
        if chosen:
            var.set(chosen)

    def choose_registry(self, widget):
        key = simpledialog.askstring('Registry', 'Which registry? ca, or or tx', parent=self.root)
        if key not in ('ca', 'or', 'tx'):
            messagebox.showerror('Unknown registry', 'Use ca, or or tx.', parent=self.root)
            return
        chosen = filedialog.askopenfilename(title='Downloaded registry CSV', parent=self.root)
        if chosen:
            line = key + '=' + chosen + '\n'
            widget.insert('end', line if not widget.get('1.0', 'end').strip() else line)

    def close(self):
        self.bridge.cancel_all(errors.QuitRequested())
        self.root.destroy()


def install_tk_compat(interpreter):
    """Keep standard dialogs working when Tk has dropped the old Mac window-style command.

    Tk 9 removed ::tk::unsupported::MacWindowStyle, which simpledialog still calls on macOS.
    A no-op command is enough: the dialogs work as ordinary windows.
    """
    if not interpreter.call('info', 'commands', '::tk::unsupported::MacWindowStyle'):
        interpreter.createcommand('::tk::unsupported::MacWindowStyle', lambda *args: '')


def main():
    bus = ui.QueueBus()
    bridge = ui.Bridge(bus)
    root = Tk()
    force_light_appearance()
    install_tk_compat(root.tk)
    app = Window(root, bus, bridge)
    saved = sys.stdout, sys.stderr, sys.stdin
    prompts.set_ui(bridge)
    sys.stdout = sys.stderr = ui.TextSink(bus)
    sys.stdin = ui.InputSink(bridge)
    try:
        app.start()
        root.mainloop()
    finally:
        sys.stdout, sys.stderr, sys.stdin = saved
        prompts.clear_ui()


if __name__ == '__main__':
    main()
