"""Tests for the native-tidy window's scrollable sidebar helpers."""

import unittest
from types import SimpleNamespace

from fuck_data_brokers import gui


class FakeWidget:
    def __init__(self):
        self.bindings = {}

    def bind(self, sequence, handler):
        self.bindings[sequence] = handler


class FakeCanvas:
    def __init__(self):
        self.scrolled = []
        self.configured = {}

    def yview_scroll(self, amount, unit):
        self.scrolled.append((amount, unit))

    def configure(self, **options):
        self.configured.update(options)

    def bbox(self, _tag):
        return (0, 0, 330, 900)


class MacAppearanceTests(unittest.TestCase):
    def test_objc_sender_encodes_selectors_for_ctypes(self):
        calls = []

        def fake_msgSend(*args):
            calls.append(args)
            return 'sent'

        fake_msgSend.argtypes = None
        fake_msgSend.restype = None

        class FakeObjc:
            @staticmethod
            def sel_registerName(name):
                calls.append(('selector', name))
                return name.upper()

        fake = FakeObjc()
        fake.objc_msgSend = fake_msgSend
        sender = gui.objc_sender(fake)
        self.assertEqual(sender('receiver', 'setAppearance:'), 'sent')
        self.assertEqual(calls[0], ('selector', b'setAppearance:'))
        self.assertEqual(calls[1][:2], ('receiver', b'SETAPPEARANCE:'))

    def test_use_light_asks_for_aqua_appearance(self):
        calls = []

        def send(receiver, selector, *args):
            calls.append((receiver, selector, args))
            return ('result', selector)

        ns_app = object()
        classes = {'NSString': object(), 'NSAppearance': object()}
        app = gui.MacAppearance(send, ns_app, lambda name: classes[name])

        app.use_light()

        self.assertEqual([call[1] for call in calls],
                         ['stringWithUTF8String:', 'appearanceNamed:', 'setAppearance:'])
        self.assertEqual(calls[0][2], (b'NSAppearanceNameAqua',))
        self.assertEqual(calls[2][0], ns_app)
        self.assertEqual(calls[2][2], (('result', 'appearanceNamed:'),))


class SidebarScrollTests(unittest.TestCase):
    def test_wheel_steps_reads_mac_wheel_delta(self):
        self.assertEqual(gui.wheel_steps(SimpleNamespace(delta=1)), 1)
        self.assertEqual(gui.wheel_steps(SimpleNamespace(delta=-1)), -1)

    def test_wheel_steps_reads_x11_buttons(self):
        self.assertEqual(gui.wheel_steps(SimpleNamespace(num=4)), 1)
        self.assertEqual(gui.wheel_steps(SimpleNamespace(num=5)), -1)

    def test_bind_sidebar_scroll_routes_events_to_canvas(self):
        widget, canvas = FakeWidget(), FakeCanvas()
        handler = gui.bind_sidebar_scroll(widget, canvas)

        self.assertEqual(set(widget.bindings), {'<MouseWheel>', '<Button-4>', '<Button-5>'})
        self.assertEqual(handler(SimpleNamespace(delta=-1)), 'break')
        handler(SimpleNamespace(num=4))
        self.assertEqual(canvas.scrolled, [(1, 'units'), (-1, 'units')])

    def test_sync_scrollregion_covers_inner_content(self):
        canvas = FakeCanvas()
        gui.sync_scrollregion(canvas)
        self.assertEqual(canvas.configured['scrollregion'], (0, 0, 330, 900))


if __name__ == '__main__':
    unittest.main()
