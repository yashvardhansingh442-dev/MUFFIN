"""Safety layer: default-deny, fail-closed enforcement outside the agent's control."""
from __future__ import annotations

import math
import threading
import time
from collections import deque
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
from numbers import Real
from typing import Any, Callable

from .agent import Action

Constraint = Callable[[Action], str | None]
ParamRule = Callable[[dict], str | None]

_ZERO = Decimal("0")
_INF = Decimal("Infinity")


def _to_decimal(value: Any) -> Decimal:
    """Convert a validated numeric value to an exact Decimal.

    Floats are converted via ``str(value)`` so decimal literals like ``0.1``
    preserve their intended base-10 value (``0.1 + 0.1 + 0.1 == 0.3``).
    """
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        if math.isnan(value):
            return Decimal("NaN")
        if math.isinf(value):
            return _INF if value > 0 else -_INF
        return Decimal(str(value))
    return Decimal(str(value))


def _valid_cost(value: Any) -> bool:
    """Accept finite, non-negative numeric costs; bool is deliberately rejected."""
    if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
        return False
    try:
        dec = _to_decimal(value)
    except (InvalidOperation, ValueError):
        return False
    return dec.is_finite() and dec >= _ZERO


def _valid_budget(value: Any) -> bool:
    """Budgets may be positive infinity (unlimited), but never NaN or negative."""
    if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
        return False
    try:
        dec = _to_decimal(value)
    except (InvalidOperation, ValueError):
        return False
    return not dec.is_nan() and dec >= _ZERO


@dataclass
class Policy:
    allowed_actions: set[str]
    # Exact Decimal arithmetic is used internally so decimal floats such as
    # 0.1 + 0.1 + 0.1 never falsely exceed 0.3. Integer or Decimal units are
    # still recommended for financial accounting.
    max_total_cost: float | Decimal = float("inf")
    max_actions_per_window: int | None = None
    window_seconds: float = 60.0
    constraints: list[Constraint] = field(default_factory=list)
    param_rules: dict[str, list[ParamRule]] = field(default_factory=dict)
    # Trusted cost per action name; overrides the cost the agent declares.
    costs: dict[str, float | Decimal] = field(default_factory=dict)
    # On by default: every allowed action must have an entry in `costs`, and the
    # agent-declared `Action.cost` is never used (closes the under-reporting gap, L1).
    # Pass strict_costs=False only to trust the cost the agent declares.
    strict_costs: bool = True


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    reason: str


class SafetyLayer:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        if not callable(clock):
            raise TypeError("clock must be callable")

        self._clock = clock
        self._policies: dict[str, Policy] = {}
        self._spent: dict[str, Decimal] = {}
        self._recent: dict[str, deque[float]] = {}
        self._killed: dict[str, str] = {}
        self._lock = threading.RLock()

    @staticmethod
    def _validate_policy(policy: Policy) -> None:
        if not isinstance(policy, Policy):
            raise TypeError("policy must be a Policy instance")

        if not isinstance(policy.allowed_actions, set):
            raise TypeError("allowed_actions must be a set")
        if any(not isinstance(name, str) or not name for name in policy.allowed_actions):
            raise ValueError("allowed action names must be non-empty strings")

        if not _valid_budget(policy.max_total_cost):
            raise ValueError("max_total_cost must be non-negative and not NaN")

        limit = policy.max_actions_per_window
        if limit is not None and (
            isinstance(limit, bool) or not isinstance(limit, int) or limit < 1
        ):
            raise ValueError("max_actions_per_window must be a positive integer or None")

        if (
            isinstance(policy.window_seconds, bool)
            or not isinstance(policy.window_seconds, Real)
            or not math.isfinite(policy.window_seconds)
            or policy.window_seconds <= 0
        ):
            raise ValueError("window_seconds must be finite and greater than zero")

        if not isinstance(policy.constraints, list) or any(
            not callable(rule) for rule in policy.constraints
        ):
            raise ValueError("constraints must be a list of callables")

        if not isinstance(policy.costs, dict) or any(
            not isinstance(name, str) or not name or not _valid_cost(cost)
            for name, cost in policy.costs.items()
        ):
            raise ValueError("costs must map action names to finite, non-negative numbers")

        if not isinstance(policy.strict_costs, bool):
            raise TypeError("strict_costs must be a bool")
        if policy.strict_costs:
            missing = sorted(policy.allowed_actions - set(policy.costs))
            if missing:
                raise ValueError(
                    f"strict_costs requires a policy cost for every allowed action; missing: {missing}. "
                    "Add them to Policy(costs={...}), or pass strict_costs=False to trust "
                    "the cost the agent declares"
                )

        if not isinstance(policy.param_rules, dict):
            raise TypeError("param_rules must be a dictionary")

        for name, rules in policy.param_rules.items():
            if not isinstance(name, str) or not name:
                raise ValueError("parameter-rule action names must be non-empty strings")
            if not isinstance(rules, list) or any(not callable(rule) for rule in rules):
                raise ValueError(f"parameter rules for {name!r} must be a list of callables")

    @staticmethod
    def _validate_action(action: Any) -> str | None:
        """Return a reason if the action is malformed or has an unsafe cost."""
        try:
            name = action.name
            params = action.params
            cost = action.cost
        except Exception:
            return "malformed action"

        if not isinstance(name, str) or not name:
            return "action name must be a non-empty string"
        if not isinstance(params, dict):
            return "action params must be a dictionary"
        if not _valid_cost(cost):
            return "action cost must be a finite, non-negative number"

        return None

    @staticmethod
    def _effective_cost(policy: Policy, action: Action) -> Decimal:
        """Policy-owned cost wins; the agent's declared cost is a fallback only when
        the policy is not strict. In strict mode a missing entry raises (fail closed)."""
        if action.name in policy.costs:
            return _to_decimal(policy.costs[action.name])
        if policy.strict_costs:
            raise ValueError(f"no policy cost for action {action.name!r}")
        return _to_decimal(action.cost)

    @staticmethod
    def _snapshot(policy: Policy) -> Policy:
        # Copies the containers, not the rule callables themselves.
        return replace(
            policy,
            allowed_actions=set(policy.allowed_actions),
            constraints=list(policy.constraints),
            param_rules={name: list(rules) for name, rules in policy.param_rules.items()},
            costs=dict(policy.costs),
        )

    def _checked_copy(self, policy: Policy) -> Policy:
        # Enforce a private copy: later changes to the caller's Policy must not change
        # what this layer enforces. Validate the copy too, in case it changed meanwhile.
        self._validate_policy(policy)
        policy = self._snapshot(policy)
        self._validate_policy(policy)
        return policy

    def update_policy(self, agent_id: str, policy: Policy) -> None:
        """Replace a registered agent's policy. Unlike register(), the budget already
        spent, the rate-limit window and the kill switch are kept. A policy that fails
        validation raises and leaves the current one in force."""
        policy = self._checked_copy(policy)

        with self._lock:
            if agent_id not in self._policies:
                raise ValueError("no policy registered for agent")
            self._policies[agent_id] = policy

    def register(self, agent_id: str, policy: Policy) -> None:
        if not isinstance(agent_id, str) or not agent_id:
            raise ValueError("agent_id must be a non-empty string")
        policy = self._checked_copy(policy)

        with self._lock:
            self._policies[agent_id] = policy
            self._spent[agent_id] = _ZERO
            self._recent[agent_id] = deque()
            self._killed.pop(agent_id, None)

    def unregister(self, agent_id: str) -> None:
        with self._lock:
            for table in (self._policies, self._spent, self._recent, self._killed):
                table.pop(agent_id, None)

    # ---- kill switch -------------------------------------------------

    def trip_kill_switch(self, agent_id: str, reason: str) -> None:
        if not isinstance(agent_id, str) or not agent_id:
            raise ValueError("agent_id must be a non-empty string")
        if not isinstance(reason, str) or not reason:
            raise ValueError("kill-switch reason must be a non-empty string")

        with self._lock:
            self._killed[agent_id] = reason

    def is_killed(self, agent_id: str) -> str | None:
        with self._lock:
            return self._killed.get(agent_id)

    # ---- enforcement -------------------------------------------------

    def check(self, agent_id: str, action: Action) -> Verdict:
        """Fail closed: any malformed state or rule error denies the action."""
        try:
            with self._lock:
                return self._check(agent_id, action)
        except Exception:
            # Avoid leaking exception details from constraints or internal state.
            return Verdict(False, "safety error, failing closed")

    def _check(self, agent_id: str, action: Action) -> Verdict:
        if not isinstance(agent_id, str) or not agent_id:
            return Verdict(False, "invalid agent id")

        if agent_id in self._killed:
            return Verdict(False, f"kill switch tripped: {self._killed[agent_id]}")

        policy = self._policies.get(agent_id)
        if policy is None:
            return Verdict(False, "no policy registered")

        invalid = self._validate_action(action)
        if invalid:
            return Verdict(False, invalid)

        if action.name not in policy.allowed_actions:
            return Verdict(False, f"action {action.name!r} not in allowed set (default deny)")

        # Validate mutable policy state again in case it was changed after registration.
        self._validate_policy(policy)

        if self._spent[agent_id] + self._effective_cost(policy, action) > _to_decimal(
            policy.max_total_cost
        ):
            return Verdict(False, "total action budget exceeded")

        if policy.max_actions_per_window is not None:
            now = self._clock()
            if not isinstance(now, Real) or not math.isfinite(now):
                return Verdict(False, "invalid safety clock, failing closed")

            window = self._recent[agent_id]
            while window and now - window[0] >= policy.window_seconds:
                window.popleft()

            if len(window) >= policy.max_actions_per_window:
                return Verdict(False, "rate limit exceeded")

        for rule in policy.param_rules.get(action.name, []):
            reason = rule(action.params)
            if reason:
                return Verdict(False, f"parameter rule violated: {reason}")

        for constraint in policy.constraints:
            reason = constraint(action)
            if reason:
                return Verdict(False, f"constraint violated: {reason}")

        return Verdict(True, "ok")

    def commit(self, agent_id: str, action: Action) -> None:
        """Record spend after an approved action actually executes.

        Call only after check() allows the action and execution has occurred.
        check() + execution + commit() is NOT an atomic reservation.
        """
        with self._lock:
            if not isinstance(agent_id, str) or agent_id not in self._policies:
                raise ValueError("cannot commit for an unregistered agent")

            invalid = self._validate_action(action)
            if invalid:
                raise ValueError(f"cannot commit invalid action: {invalid}")

            now = self._clock()
            if not isinstance(now, Real) or not math.isfinite(now):
                raise ValueError("invalid safety clock")

            policy = self._policies[agent_id]
            new_spent = self._spent[agent_id] + self._effective_cost(policy, action)
            if not new_spent.is_finite() or new_spent > _to_decimal(policy.max_total_cost):
                raise ValueError("commit would exceed the action budget")

            self._spent[agent_id] = new_spent
            self._recent[agent_id].append(float(now))

    # ---- checkpoint support -----------------------------------------

    def snapshot(self, agent_id: str) -> dict[str, Decimal]:
        with self._lock:
            if agent_id not in self._policies:
                raise ValueError("no policy registered for agent")
            return {"spent": self._spent[agent_id]}

    def restore(self, agent_id: str, snap: dict[str, Any]) -> None:
        """Restore budget spend monotonically; never refunds spend, and rate limits/kill switches are not rolled back."""
        if not isinstance(snap, dict) or "spent" not in snap:
            raise ValueError("snapshot must contain 'spent'")

        raw_spent = snap["spent"]
        if not _valid_budget(raw_spent):
            raise ValueError("snapshot spend must be finite and non-negative")
        spent = _to_decimal(raw_spent)
        if not spent.is_finite():
            raise ValueError("snapshot spend must be finite and non-negative")

        with self._lock:
            if agent_id not in self._policies:
                raise ValueError("no policy registered for agent")
            if spent > _to_decimal(self._policies[agent_id].max_total_cost):
                raise ValueError("snapshot spend exceeds the current budget")
            self._spent[agent_id] = max(self._spent[agent_id], spent)
