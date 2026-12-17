"""Action wiring: the window builds the same arguments and runs the same functions as the command line."""

import io
import contextlib
import sys
import unittest
from pathlib import Path
from unittest import mock

from fuck_data_brokers import cli, errors, gui, menu, prompts, registry

from .support import FdbCase


class GuiActionTests(FdbCase):
    def test_build_parser_accepts_every_cli_command(self):
        import argparse
        parser = gui.build_parser()
        subs = [action for action in parser._actions if isinstance(action, argparse._SubParsersAction)]
        self.assertEqual(len(subs), 1)
        self.assertEqual(set(subs[0].choices), {name for name, _, _ in cli.COMMANDS})

    def test_build_argv_uses_the_cli_flags_and_positionals(self):
        self.assertEqual(gui.build_argv('list', {'text': 'acme', 'page': 2, 'hide': True, 'theirs': 'req-1234 ab-9'}),
                         ['list', 'acme', '--page', '2', '--hide', '--theirs', 'req-1234', 'ab-9'])
        self.assertEqual(gui.build_argv('auto', {'limit': 5, 'send': False, 'inbox': True}),
                         ['auto', '--limit', '5', '--inbox'])
        self.assertEqual(gui.build_argv('add', {'name': 'Acme', 'email': 'a@example.com', 'website': ''}),
                         ['add', 'Acme', 'a@example.com'])

    def test_every_advanced_command_builds_valid_args(self):
        parser = gui.build_parser()
        for spec in gui.ADVANCED:
            with self.subTest(command=spec['command']):
                values = gui.default_values(spec['command'])
                for field in gui.field_specs(spec['command']):
                    if field['kind'] == 'text' and not values[field['key']]:
                        values[field['key']] = 'sample'
                    if field['kind'] == 'pair':
                        values[field['key']] = 'req-test ab-1'
                argv = gui.build_argv(spec['command'], values)
                args = parser.parse_args(argv)
                self.assertEqual(args.command, spec['command'])

    def test_advanced_section_covers_the_ten_cli_only_actions(self):
        names = [spec['command'] for spec in gui.ADVANCED]
        self.assertEqual(names, ['list', 'find', 'skip', 'add', 'noid', 'checkform', 'teach', 'share', 'auto', 'update-list'])

    def test_menu_groups_cover_all_fifteen_menu_actions_once(self):
        indices = [number for _, group in gui.MENU_GROUPS for number in group]
        self.assertEqual(indices, list(range(len(menu.MENU))))

    def test_frozen_default_output_is_outside_bundle(self):
        with mock.patch.object(sys, 'frozen', True, create=True):
            frozen = gui.default_output_path()
        self.assertNotEqual(frozen, registry.BUNDLED_LIST)
        self.assertEqual(frozen.parent, Path.home() / 'Downloads')
        with mock.patch.object(sys, 'frozen', False, create=True):
            self.assertEqual(gui.default_output_path(), registry.BUNDLED_LIST)

    def test_dispatch_runs_the_cli_command_under_the_state_lock(self):
        with mock.patch('fuck_data_brokers.storage.one_at_a_time') as lock, \
             mock.patch('fuck_data_brokers.cli.run_command', return_value=0) as run:
            gui.dispatch(['list'])
        lock.assert_called_once_with()
        self.assertEqual(run.call_args[0][0].command, 'list')

    def test_dispatch_menu_loads_state_and_saves_it_like_the_menu(self):
        index = next(n for n, item in enumerate(menu.MENU) if item[0] == 'status')
        with mock.patch('fuck_data_brokers.storage.one_at_a_time') as lock, \
             mock.patch('fuck_data_brokers.storage.save') as save, \
             contextlib.redirect_stdout(io.StringIO()) as shown:
            gui.dispatch_menu(index)
        lock.assert_called_once_with()
        save.assert_called_once()
        self.assertIn('brokers_known', shown.getvalue())

    def test_cancelling_a_dialog_does_not_save_half_changed_state(self):
        index = next(n for n, item in enumerate(menu.MENU) if item[0] == 'setup')

        class Cancelled:
            def ask(self, prompt, default=''):
                raise errors.QuitRequested()

        prompts.set_ui(Cancelled())
        try:
            with mock.patch('fuck_data_brokers.storage.save') as save, \
                 contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(errors.QuitRequested):
                    gui.dispatch_menu(index)
        finally:
            prompts.clear_ui()
        save.assert_not_called()

    def test_dispatch_update_list_does_not_load_state(self):
        with mock.patch('fuck_data_brokers.storage.load', side_effect=AssertionError('no state')), \
             mock.patch('fuck_data_brokers.commands.do_update_list', return_value=0) as update:
            args = gui.build_parser().parse_args(['update-list', '/tmp/brokers.json'])
            with mock.patch('fuck_data_brokers.gui.build_parser', return_value=mock.Mock(parse_args=mock.Mock(return_value=args))):
                gui.dispatch(['update-list', '/tmp/brokers.json'])
        update.assert_called_once_with(args)

    def test_window_widgets_construct(self):
        try:
            root = __import__('tkinter').Tk()
        except Exception as problem:
            self.skipTest('no display available: ' + str(problem))
        try:
            from fuck_data_brokers import ui
            app = gui.Window(root, ui.QueueBus(), ui.Bridge(ui.QueueBus()))
            with contextlib.redirect_stdout(io.StringIO()):
                app.start()
            root.update_idletasks()
            self.assertIsNotNone(app.output)
        finally:
            root.destroy()

    def test_gui_never_plays_the_ansi_intro(self):
        with mock.patch('fuck_data_brokers.intro.show_first_run_agent', side_effect=AssertionError('ANSI in a text pane')), \
             contextlib.redirect_stdout(io.StringIO()):
            gui.dispatch_menu(1)


if __name__ == '__main__':
    unittest.main()
