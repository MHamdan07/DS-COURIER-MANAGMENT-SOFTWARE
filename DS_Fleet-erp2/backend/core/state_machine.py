from typing import Any, Mapping, Sequence
from .exceptions import StateTransitionError


class StateMachine:
    """
    Helper for enforcing valid state transitions across business models.
    Prevents direct arbitrary status mutations.
    """

    def __init__(
        self,
        current_state: str,
        transitions: Mapping[str, Sequence[str]],
        entity_name: str = "Entity",
    ):
        self.current_state = current_state
        self.transitions = transitions
        self.entity_name = entity_name

    def validate_transition(self, target_state: str) -> None:
        allowed = self.transitions.get(self.current_state, [])
        if target_state not in allowed:
            raise StateTransitionError(
                detail=(
                    f"Invalid state transition for {self.entity_name}: cannot transition "
                    f"from '{self.current_state}' to '{target_state}'. "
                    f"Allowed transitions from '{self.current_state}' are: {list(allowed)}."
                ),
                code="INVALID_STATE_TRANSITION",
            )


def transition_state(
    instance: Any,
    status_field: str,
    target_status: str,
    allowed_transitions: Mapping[str, Sequence[str]],
    entity_name: str = None,
) -> str:
    """
    Validates and applies a state transition to an instance.
    """
    current_status = getattr(instance, status_field)
    name = entity_name or instance.__class__.__name__

    sm = StateMachine(current_state=current_status, transitions=allowed_transitions, entity_name=name)
    sm.validate_transition(target_status)

    setattr(instance, status_field, target_status)
    return target_status
