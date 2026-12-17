"""Tests for the native-tidy window's scrollable sidebar helpers."""

import os
import sys
import unittest
from types import SimpleNamespace
from tkinter import Tk

from fuck_data_brokers import gui, menu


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


class FakeCanvasWithItems:
    def __init__(self):
        self.bindings = {}
        self.items = []
        self.deleted = []
        self.configured = {}
        self._next_id = 0

    def create_polygon(self, *coords, **options):
        self._next_id += 1
        self.items.append(('polygon', self._next_id, coords, options))
        return self._next_id

    def create_text(self, x, y, **options):
        self._next_id += 1
        self.items.append(('text', self._next_id, (x, y), options))
        return self._next_id

    def bind(self, sequence, handler):
        self.bindings[sequence] = handler

    def itemconfigure(self, item, **options):
        pass

    def delete(self, *tags):
        self.deleted.append(tags)

    def bbox(self, *args):
        return (0, 0, 330, 900)

    def configure(self, **options):
        self.configured.update(options)

    def yview_moveto(self, *args):
        pass


class FakeOutput:
    def __init__(self):
        self.configured = {}

    def configure(self, **options):
        self.configured.update(options)


class CardCanvasTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('DISPLAY') or sys.platform == 'darwin', 'needs a display')
    def test_scroller_has_visible_scrollbar_and_wheel_scrolls_canvas(self):
        root = Tk()
        frame, canvas, scrollbar = gui.make_cards_scroller(root, 336)
        frame.configure(height=200)
        frame.pack()
        canvas.configure(height=200)
        root.update_idletasks()
        if canvas.winfo_height() < 10:
            self.skipTest('this Tk cannot report a canvas viewport height')
        self.assertGreaterEqual(scrollbar.winfo_reqwidth(), 6)
        canvas.yview_moveto(0.0)
        canvas.event_generate('<MouseWheel>', delta=-1)
        root.update_idletasks()
        self.assertGreater(canvas.yview()[0], 0.0)
        root.destroy()

    def test_draw_cards_binds_one_click_per_row(self):
        canvas = FakeCanvasWithItems()
        calls = []
        tags = gui.draw_cards(canvas, gui.build_action_rows()[:2], lambda row: calls.append(row))
        self.assertEqual(len(tags), 2)
        self.assertEqual(len(calls), 0)
        click = canvas.bindings['<Button-1>']
        click(SimpleNamespace(x=10, y=20))
        self.assertEqual(len(calls), 1)

    def test_set_filter_clears_old_cards_before_drawing(self):
        canvas = FakeCanvasWithItems()
        window = gui.Window.__new__(gui.Window)
        window.cards_canvas = canvas
        window.visible_rows = []
        window.selected = 0
        window.set_filter('send')
        self.assertIn(('all',), canvas.deleted)

    def test_toggle_monospace_only_configures_font(self):
        win = object.__new__(gui.Window)
        win.output = FakeOutput()
        win.monospace = False
        win.toggle_monospace()
        self.assertTrue(win.monospace)
        self.assertEqual(win.output.configured, {'font': ('Menlo', 11)})


class CardHelperTests(unittest.TestCase):
    def test_build_action_rows_covers_all_25_actions(self):
        rows = gui.build_action_rows()
        self.assertEqual(len(rows), 25)
        self.assertEqual(rows[0]['label'], menu.MENU[0][1])
        self.assertEqual(rows[-1]['command'], 'update-list')

    def test_filter_actions_matches_labels_and_commands(self):
        rows = gui.build_action_rows()
        found = gui.filter_actions(rows, 'send')
        self.assertTrue(any(r['command'] == 'send' for r in found))
        self.assertTrue(all('send' in (r['label'] + r['command']).lower() for r in found))

    def test_filter_actions_no_matches_returns_empty(self):
        self.assertEqual(gui.filter_actions(gui.build_action_rows(), 'zzzz'), [])

    def test_round_rect_points_stays_inside_bounds(self):
        pts = gui.round_rect_points(0, 0, 100, 40, 8)
        self.assertEqual(len(pts), 40)
        self.assertGreaterEqual(min(pts[0::2]), 0)
        self.assertLessEqual(max(pts[0::2]), 100)
        self.assertGreaterEqual(min(pts[1::2]), 0)
        self.assertLessEqual(max(pts[1::2]), 40)

    def test_next_index_wraps_in_both_directions(self):
        self.assertEqual(gui.next_index(0, -1, 25), 24)
        self.assertEqual(gui.next_index(24, 1, 25), 0)

    def test_output_font_monospace_uses_menlo(self):
        self.assertEqual(gui.output_font(True), ('Menlo', 11))
        self.assertEqual(gui.output_font(False), ('Helvetica', 13))

    def test_long_single_line_labels_wrap_before_the_chevron(self):
        for label in ('Teach it what a reply phrase meant',
                      'Read their replies from my mailbox',
                      'Carry on without the ID they asked'):
            lines = gui.wrap_card_label(label)
            self.assertEqual(len(lines), 2)
            self.assertTrue(all(len(line) <= 30 for line in lines))

    def test_every_card_label_fits_the_space_before_the_chevron(self):
        try:
            root = Tk()
        except Exception:
            self.skipTest('no Tk display')
        self.addCleanup(root.destroy)
        if int(str(root.tk.call('info', 'patchlevel')).split('.')[0]) < 9:
            self.skipTest('Tk 8.5 cannot measure the card font reliably')
        from tkinter.font import Font
        font = Font(root, family='Helvetica', size=13)
        limit = gui.CARD_X2 - 14 - 8 - (gui.CARD_X1 + 42)
        for row in gui.build_action_rows():
            for line in gui.wrap_card_label(row['label']):
                self.assertLessEqual(font.measure(line), limit, row['label'])


if __name__ == '__main__':
    unittest.main()
