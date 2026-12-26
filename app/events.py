"""Ticket events for features that react to ticket changes, such as customer emails and webhooks.

Domain code calls emit() inside its open write transaction. A listener runs in
that same transaction and only queues work, as rows in its own table, which a
background job delivers later. So a change and the deliveries it queues commit
together, and a slow or failing mail server or webhook never undoes the change.

Events and their data:

- ``ticket.created``: ``source``, ``token`` (the customer's private link token)
- ``message.public``: ``author`` ("agent" or "customer"), ``body``, ``message_id``, ``user_id``
- ``ticket.status_changed``: ``previous``, ``status``, ``user_id`` (None for a customer follow-up)
- ``ticket.link_renewed``: ``token``, ``user_id``

Sample tickets loaded at startup emit nothing.
"""

from collections.abc import Callable

LISTENERS: list[Callable[..., None]] = []


def listen(listener: Callable[..., None]) -> Callable[..., None]:
    """Register ``listener(db, event, ticket_id, **data)``. Registering the same function twice has no effect."""
    if listener not in LISTENERS:
        LISTENERS.append(listener)
    return listener


def emit(db, event: str, ticket_id: int, **data) -> None:
    for listener in LISTENERS:
        listener(db, event, ticket_id, **data)
