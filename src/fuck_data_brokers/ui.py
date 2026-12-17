"""Thread-safe plumbing between a command worker and the window's main loop.

Commands keep running the same code: they print, ask questions and read pasted text. In the desktop front-end those
four things are routed here, onto a queue the window drains on its own thread. Nothing in this module imports Tk.
"""

import queue
import threading

from . import errors

OUT = 'out'
DIALOG = 'dialog'
DONE = 'done'


class QueueBus:
    """One queue shared by the worker and the window."""

    def __init__(self):
        self._queue = queue.Queue()

    def put(self, message):
        self._queue.put(message)

    def get(self, timeout=None):
        return self._queue.get(timeout=timeout)

    def drain(self):
        messages = []
        while True:
            try:
                messages.append(self._queue.get_nowait())
            except queue.Empty:
                return messages


class TextSink:
    """A stand-in for sys.stdout and sys.stderr that sends printed text to the window."""

    encoding = 'utf-8'

    def __init__(self, bus):
        self.bus = bus

    def write(self, text):
        self.bus.put((OUT, str(text)))

    def flush(self):
        pass

    def isatty(self):
        return False


class Bridge:
    """The delegate installed in prompts: each question waits for the window to answer it."""

    def __init__(self, bus):
        self.bus = bus
        self._pending = set()
        self._lock = threading.Lock()

    def _request(self, kind, **payload):
        done = threading.Event()
        box = {}

        def reply(result=None, error=None):
            box['result'], box['error'] = result, error
            with self._lock:
                self._pending.discard(reply)
            done.set()

        with self._lock:
            self._pending.add(reply)
        self.bus.put((DIALOG, kind, payload, reply))
        done.wait()
        if box['error'] is not None:
            raise box['error']
        return box['result']

    def ask(self, prompt, default=''):
        return self._request('ask', prompt=prompt, default=default)

    def read(self, prompt, secret=False):
        return self._request('read', prompt=prompt, secret=secret)

    def show(self, value):
        return self._request('show', value=value)

    def confirm(self, text, default=False):
        return self._request('confirm', text=text, default=default)

    def read_lines(self):
        return self._request('read_lines')

    def cancel_all(self, error):
        """Answer every outstanding question when the window is closing, so no worker is left waiting."""
        with self._lock:
            waiting = list(self._pending)
        for reply in waiting:
            reply(error=error)


class InputSink:
    """A stand-in for sys.stdin for `reply`, which reads pasted text until a line containing only a dot."""

    encoding = 'utf-8'

    def __init__(self, bridge):
        self.bridge = bridge
        self._lines = None

    def readline(self):
        if self._lines is None:
            text = self.bridge.read_lines()
            self._lines = iter(text.splitlines(keepends=True))
        line = next(self._lines, '')
        if not line:
            self._lines = None  # the next reply action opens a fresh paste dialog
        return line

    def isatty(self):
        return False
