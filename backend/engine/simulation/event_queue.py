"""Priority event queue for the event-driven engine."""

import heapq
from typing import Optional

from engine.simulation.events import Event


class EventQueue:
    """Priority queue for simulation events.

    Events are ordered by timestamp, then by priority (lower = first).
    """

    def __init__(self):
        self._queue: list[tuple] = []
        self._counter: int = 0

    def push(self, event: Event) -> None:
        """Add an event to the queue."""
        # Order by (timestamp, priority, insertion counter) — counter breaks ties deterministically
        heapq.heappush(self._queue, (event.timestamp, event.priority, self._counter, event))
        self._counter += 1

    def pop(self) -> Optional[Event]:
        """Remove and return the highest-priority event."""
        if not self._queue:
            return None
        _, _, _, event = heapq.heappop(self._queue)
        return event

    def peek(self) -> Optional[Event]:
        """Look at the highest-priority event without removing it."""
        if not self._queue:
            return None
        return self._queue[0][3]

    @property
    def is_empty(self) -> bool:
        return len(self._queue) == 0

    def __len__(self) -> int:
        return len(self._queue)

    def clear(self) -> None:
        """Clear all events from the queue."""
        self._queue.clear()
        self._counter = 0
