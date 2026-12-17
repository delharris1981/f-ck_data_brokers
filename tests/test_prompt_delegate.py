"""The console is the default; a desktop UI can take over every prompt without changing call sites."""

import contextlib
import io
import json
import unittest
from unittest import mock

from fuck_data_brokers import prompts

from .support import FdbCase


class FakeUI:
    def __init__(self):
        self.calls = []

    def ask(self, prompt, default=''):
        self.calls.append(('ask', prompt, default))
        return 'from ui'

    def read(self, prompt, secret=False):
        self.calls.append(('read', prompt, secret))
        return 'secret from ui'

    def show(self, value):
        self.calls.append(('show', value))

    def confirm(self, text, default=False):
        self.calls.append(('confirm', text, default))
        return True


class PromptDelegateTests(FdbCase):
    def tearDown(self):
        prompts.clear_ui()
        super().tearDown()

    def test_console_defaults_are_unchanged(self):
        with mock.patch('builtins.input', return_value='yes') as answer:
            self.assertTrue(prompts.confirm_quit())
        answer.assert_called_once_with('Are you sure you want to quit? [y/N] ')
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown):
            prompts.show({'a': 1})
        self.assertEqual(shown.getvalue(), json.dumps({'a': 1}, indent=1, ensure_ascii=False) + '\n')
        with mock.patch.object(prompts, 'read_prompt', return_value='  Avery  ') as read:
            self.assertEqual(prompts.ask('Name', 'Default'), 'Avery')
        read.assert_called_once_with('Name [Default]: ')
        with mock.patch.object(prompts, 'read_prompt', return_value='   ') as read:
            self.assertEqual(prompts.ask('Name', 'Default'), 'Default')

    def test_delegate_receives_ask_and_supplies_the_answer(self):
        ui = FakeUI()
        prompts.set_ui(ui)
        with mock.patch('builtins.input', side_effect=AssertionError('the console must not be used')):
            self.assertEqual(prompts.ask('Your name', 'Avery'), 'from ui')
        self.assertEqual(ui.calls, [('ask', 'Your name', 'Avery')])

    def test_delegate_receives_secret_read(self):
        ui = FakeUI()
        prompts.set_ui(ui)
        with mock.patch('builtins.input', side_effect=AssertionError('the console must not be used')):
            self.assertEqual(prompts.read_prompt('App password: ', secret=True), 'secret from ui')
        self.assertEqual(ui.calls, [('read', 'App password: ', True)])

    def test_delegate_receives_show_and_confirm(self):
        ui = FakeUI()
        prompts.set_ui(ui)
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown), mock.patch('builtins.input', side_effect=AssertionError('console')):
            prompts.show({'b': 2})
            self.assertTrue(prompts.confirm_quit())
        self.assertEqual(shown.getvalue(), '')
        self.assertEqual(ui.calls, [('show', {'b': 2}), ('confirm', 'Are you sure you want to quit? [y/N] ', False)])

    def test_clear_ui_restores_the_console(self):
        ui = FakeUI()
        prompts.set_ui(ui)
        self.assertIs(prompts.current_ui(), ui)
        prompts.clear_ui()
        self.assertIsNone(prompts.current_ui())
        with mock.patch('builtins.input', return_value='no') as answer:
            self.assertFalse(prompts.confirm_quit())
        answer.assert_called_once()


if __name__ == '__main__':
    unittest.main()
