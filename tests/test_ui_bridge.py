"""The worker thread and the Tk thread pass prompts and output through one small queue."""

import threading
import unittest

from fuck_data_brokers import errors, ui

from .support import FdbCase


def eventually(bus, timeout=2):
    return bus.get(timeout=timeout)


class UiBridgeTests(FdbCase):
    def test_delegate_call_posts_a_dialog_and_returns_the_answer(self):
        bus, box = ui.QueueBus(), {}
        bridge = ui.Bridge(bus)
        worker = threading.Thread(target=lambda: box.setdefault('answer', bridge.ask('Name', 'Avery')))
        worker.start()
        kind, payload, reply = eventually(bus)[1:]
        self.assertEqual(kind, 'ask')
        self.assertEqual(payload, {'prompt': 'Name', 'default': 'Avery'})
        reply('Avery Exampleton')
        worker.join(timeout=2)
        self.assertEqual(box['answer'], 'Avery Exampleton')

    def test_reply_error_is_raised_in_the_calling_thread(self):
        bus, box = ui.QueueBus(), {}
        bridge = ui.Bridge(bus)
        def ask():
            try:
                bridge.read('Password: ', secret=True)
            except BaseException as problem:
                box['error'] = problem
        worker = threading.Thread(target=ask)
        worker.start()
        _, _, _, reply = eventually(bus)
        reply(error=errors.QuitRequested())
        worker.join(timeout=2)
        self.assertIsInstance(box['error'], errors.QuitRequested)

    def test_cancel_all_stops_every_waiting_dialog(self):
        bus, box = ui.QueueBus(), {}
        bridge = ui.Bridge(bus)
        def ask():
            try:
                bridge.read('Anything: ')
            except BaseException as problem:
                box['error'] = problem
        worker = threading.Thread(target=ask)
        worker.start()
        eventually(bus)
        bridge.cancel_all(errors.QuitRequested())
        worker.join(timeout=2)
        self.assertIsInstance(box['error'], errors.QuitRequested)

    def test_text_sink_queues_output_and_looks_like_a_stream(self):
        bus = ui.QueueBus()
        sink = ui.TextSink(bus)
        sink.write('hello')
        sink.write(' world\n')
        sink.flush()
        self.assertFalse(sink.isatty())
        self.assertEqual(sink.encoding, 'utf-8')
        self.assertEqual(bus.drain(), [('out', 'hello'), ('out', ' world\n')])

    def test_stdin_shim_supplies_a_pasted_reply_line_by_line(self):
        class FakeBridge:
            def __init__(self):
                self.calls = 0
            def read_lines(self):
                self.calls += 1
                return 'Hello there\nThis is the reply\n'
        bridge = FakeBridge()
        lines = ui.InputSink(bridge)
        self.assertEqual([lines.readline() for _ in range(3)], ['Hello there\n', 'This is the reply\n', ''])
        self.assertEqual(bridge.calls, 1)
        self.assertFalse(lines.isatty())

    def test_stdin_shim_opens_a_fresh_paste_for_each_reply(self):
        class FakeBridge:
            def __init__(self):
                self.pastes = ['First reply\n.\n', 'Second reply\n.\n']
                self.calls = 0
            def read_lines(self):
                text = self.pastes[self.calls]
                self.calls += 1
                return text
        bridge = FakeBridge()
        lines = ui.InputSink(bridge)
        self.assertEqual([lines.readline() for _ in range(3)], ['First reply\n', '.\n', ''])
        self.assertEqual([lines.readline() for _ in range(3)], ['Second reply\n', '.\n', ''])
        self.assertEqual(bridge.calls, 2)


if __name__ == '__main__':
    unittest.main()
