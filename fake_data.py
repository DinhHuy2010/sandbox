from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from frozendict import frozendict

type Transition = tuple[str, State]
type HandlerType = Callable[[str, State], Transition | None]


@dataclass(frozen=True)
class State:
    steps: int
    data: frozendict[str, Any]

    def update(
        self, changes: Mapping[str, Any] = frozendict(), /, **kwargs: Any
    ) -> "State":
        return replace(self, data=self.data | changes | kwargs)


class TooManyStepsError(RuntimeError):
    def __init__(self, max_steps: int, state: State) -> None:
        super().__init__(max_steps, state)  # keeps .args -> pickle works
        self.max_steps = max_steps
        self.state = state

    def __str__(self) -> str:
        return f"Exceeded maximum steps: {self.max_steps}, current state: {self.state}"


def runtime(
    handler: HandlerType,
    initial_event: str,
    data: Mapping[str, Any],
    *,
    max_steps: int | None = None,
) -> State:
    st = State(steps=0, data=frozendict(data))
    event = initial_event
    while max_steps is None or st.steps < max_steps:
        result = handler(event, st)
        if result is None:
            return st
        event, new_st = result
        st = replace(new_st, steps=st.steps + 1)  # runtime owns the counter
    raise TooManyStepsError(max_steps, st)


def _bump(delta: int) -> Callable[[State], State]:
    return lambda s: s.update(value=s.data.get("value", 0) + delta)


COUNTER_EVENTS: dict[str, Callable[[State], State]] = {
    "increment": _bump(1),
    "decrement": _bump(-1),
}


def handler(event: str, state: State) -> Transition | None:
    if not -50_000 <= state.data.get("value", 0) <= 50_000:
        return None
    action = COUNTER_EVENTS.get(event)
    return None if action is None else (event, action(state))


def multihandlers(
    first: HandlerType | Iterable[HandlerType], *rest: HandlerType
) -> HandlerType:
    handlers: tuple[HandlerType, ...] = (
        (first, *rest) if callable(first) else (*first, *rest)
    )

    def combined_handler(event: str, state: State) -> Transition | None:
        handled = False
        for h in handlers:
            result = h(event, state)
            if result is not None:
                event, state = result
                handled = True
        return (event, state) if handled else None  # nobody handled it -> stop

    return combined_handler
