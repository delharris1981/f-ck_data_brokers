import unittest

from fuck_data_brokers import gui


class FakeInterpreter:
    def __init__(self, existing=()):
        self.existing = existing
        self.commands = {}

    def call(self, *args):
        if args[:2] == ('info', 'commands'):
            return self.existing
        raise AssertionError('unexpected Tcl call: ' + repr(args))

    def createcommand(self, name, function):
        self.commands[name] = function


class TkCompatibilityTests(unittest.TestCase):
    def test_missing_macwindowstyle_is_installed_as_a_no_op(self):
        interpreter = FakeInterpreter()
        gui.install_tk_compat(interpreter)
        command = interpreter.commands['::tk::unsupported::MacWindowStyle']
        self.assertEqual(command('style', '.dialog', 'moveableModal', ''), '')

    def test_existing_macwindowstyle_is_left_alone(self):
        interpreter = FakeInterpreter(existing=('::tk::unsupported::MacWindowStyle',))
        gui.install_tk_compat(interpreter)
        self.assertEqual(interpreter.commands, {})


if __name__ == '__main__':
    unittest.main()
