"""Event bus.

DESIGN PATTERN (Behavioral): OBSERVER
-------------------------------------
The ``EventBus`` is the *subject*.  When something important happens (an
application is submitted, a status changes, an employer is approved ...) the
facade publishes an event.  Independent *observers* (notifications, audit log,
SMTP mail delivery and its status log) subscribe to the events they care about. The code that causes
an event never needs to know who reacts to it, so new reactions can be added
without touching the business logic.
"""
from collections import defaultdict


class Observer:
    """Interface every observer implements."""

    def update(self, event, payload):
        raise NotImplementedError


class EventBus:
    def __init__(self):
        self._subscribers = defaultdict(list)

    def subscribe(self, event, observer):
        """Subscribe to one event name, or '*' for every event."""
        if observer not in self._subscribers[event]:
            self._subscribers[event].append(observer)

    def unsubscribe(self, event, observer):
        if observer in self._subscribers[event]:
            self._subscribers[event].remove(observer)

    def publish(self, event, **payload):
        for observer in self._subscribers[event] + self._subscribers["*"]:
            observer.update(event, payload)
