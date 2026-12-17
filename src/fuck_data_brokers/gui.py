"""A desktop window over the same commands the command line runs.

The logic lives in the other modules. This file only builds arguments the way `cli` does, runs them in a worker
thread, and shows the printed output and prompts in Tk widgets.
"""

import argparse
import sys
import threading
import webbrowser
from pathlib import Path
from tkinter import BooleanVar, Button, StringVar, Tk, Toplevel, messagebox, simpledialog, ttk
from tkinter import filedialog
from tkinter.scrolledtext import ScrolledText

from . import cli, commands, errors, menu, prompts, registry, roster, storage, ui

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
        self.status = StringVar(value='Ready')
        self.root.title('Fuck Data Brokers')
        self.root.geometry('1120x740')
        self.root.protocol('WM_DELETE_WINDOW', self.close)

    def start(self):
        main = ttk.Frame(self.root)
        main.pack(fill='both', expand=True, padx=10, pady=10)
        sidebar = ttk.Frame(main, width=330)
        sidebar.pack(side='left', fill='y', padx=(0, 10))
        sidebar.pack_propagate(False)
        for title, indices in MENU_GROUPS:
            group = ttk.LabelFrame(sidebar, text=title, padding=6)
            group.pack(fill='x', pady=(0, 8))
            for index in indices:
                name, label, _ = menu.MENU[index]
                Button(group, text=label, wraplength=290, anchor='w', justify='left',
                       command=lambda n=index: self.run_menu_action(n)).pack(fill='x', pady=2)
        advanced = ttk.LabelFrame(sidebar, text='Lists & advanced', padding=6)
        advanced.pack(fill='x')
        for spec in ADVANCED:
            Button(advanced, text=spec['label'], wraplength=290, anchor='w', justify='left',
                   command=lambda s=spec: self.open_advanced(s)).pack(fill='x', pady=2)

        right = ttk.Frame(main)
        right.pack(side='left', fill='both', expand=True)
        controls = ttk.Frame(right)
        controls.pack(fill='x', pady=(0, 6))
        ttk.Label(controls, textvariable=self.status).pack(side='left')
        ttk.Button(controls, text='Open send page', command=lambda: self.open_page('send.html')).pack(side='right', padx=3)
        ttk.Button(controls, text='Open forms page', command=lambda: self.open_page('forms.html')).pack(side='right', padx=3)
        ttk.Button(controls, text='Clear output', command=self.clear_output).pack(side='right', padx=3)
        self.output = ScrolledText(right, wrap='word', height=30)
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
