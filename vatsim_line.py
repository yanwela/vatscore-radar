"""A fair line for the few requests a minute VATSIM allows: whoever came first is asked for first, and everybody can see their place.
Without it, waiting visitors would grab free requests at random and one of them could wait for ever."""
import threading
import time
from collections import OrderedDict


class TurnLine:
    def __init__(self, allow, clock=time.monotonic, nap=time.sleep):
        """`allow()`: True when a request may go out now (and counts it)."""
        self._allow, self._clock, self._nap = allow, clock, nap
        self._lock = threading.Lock()
        self._waiting = OrderedDict()  # ticket -> time it joined, in order of arrival

    def place(self, ticket):
        """1 for the first in line, 0 when the ticket is not waiting."""
        with self._lock:
            for k, t in enumerate(self._waiting, 1):
                if t == ticket:
                    return k
        return 0

    def length(self):
        with self._lock:
            return len(self._waiting)

    def take(self, ticket, patience, stop=lambda: False):
        """Waits until it is this ticket's turn and a request may go out: True, or False after `patience` seconds or when `stop()` says so."""
        give_up = self._clock() + patience
        with self._lock:
            self._waiting.setdefault(ticket, self._clock())
        try:
            while True:
                with self._lock:
                    first = next(iter(self._waiting)) == ticket
                    if first and self._allow():
                        return True
                if self._clock() >= give_up or stop():
                    return False
                self._nap(.25)
        finally:
            with self._lock:
                self._waiting.pop(ticket, None)
