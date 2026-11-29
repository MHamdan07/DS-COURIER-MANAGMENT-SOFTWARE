import logging
from collections import defaultdict
from typing import Any, Callable

logger = logging.getLogger(__name__)

_subscribers: dict[str, list[Callable[..., Any]]] = defaultdict(list)


def subscribe(name: str, handler: Callable[..., Any]) -> None:
    """
    Subscribes a callback handler to an event name.
    """
    if handler not in _subscribers[name]:
        _subscribers[name].append(handler)


def publish(name: str, **payload: Any) -> None:
    """
    Publishes an event with payload to all registered handlers.
    Catches and logs any unexpected exceptions to ensure an event handler
    never crashes the event publishing pipeline.
    """
    handlers = list(_subscribers.get(name, []))
    for handler in handlers:
        try:
            handler(**payload)
        except Exception:
            logger.exception("Error executing event handler %s for event '%s'", handler, name)
