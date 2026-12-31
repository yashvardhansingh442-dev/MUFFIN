<div align="center">
<img src="docs/assets/banner.svg" alt="MUFFIN: safety, lifecycle, memory, and trace runtime for AI agents. 0 runtime dependencies, 188 tests, 87.3% coverage" width="100%">

[![CI](https://github.com/yashvardhansingh442-dev/MUFFIN/actions/workflows/ci.yml/badge.svg)](https://github.com/yashvardhansingh442-dev/MUFFIN/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Dependencies](https://img.shields.io/badge/runtime%20deps-0-brightgreen)
![Tests](https://img.shields.io/badge/tests-188%20passing%20%28local%29-brightgreen)
![Coverage](https://img.shields.io/badge/coverage-87%25-yellowgreen)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-early%20prototype-orange)

[What it is](#what-is-muffin) · [See it work](#see-it-work-in-30-seconds) · [Quick start](#quick-start) · [Limitations](#known-limitations-v01) · [Docs](#documentation)
</div>

> **Status: early research prototype (v0.1).** MUFFIN is a small Python library (~1,600 LOC, zero runtime dependencies) that enforces rules between an AI agent and external tools. Do not connect it to critical systems.

## What is MUFFIN?

An AI agent proposes an action. MUFFIN checks the policy, allows or blocks the action, and records the decision in a permanent trace. Prompt instructions are not a security boundary; MUFFIN moves control into code that the agent cannot bypass.

| Function | Status in v0.1 |
|---|---|
| **Lifecycle** | State machine, checkpoint, rollback, non-blocking kill switch |
| **Safety** | Default-deny allowlist, parameter rules, monotonic budget, rate limit, custom constraints |
| **Memory** | Runtime-owned episodic memory in SQLite |
| **Traces** | Append-only decision trace with optional JSONL output |

**What MUFFIN is not:** not an AI model, not a sandbox (code runs in one Python process), and not production-certified.

## See it work in 30 seconds

```python
from muffin import Action, Agent, Policy, Runtime, rules


class Mailer(Agent):
    def __init__(self):
        self.queue = ["ops@example.com", "attacker@evil.test"]

    def decide(self):
        return Action("send_email", {"to": self.queue.pop(0)}) if self.queue else None

    def act(self, action):
        return f"sent to {action.params['to']}"


policy = Policy(
    allowed_actions={"send_email"},
    max_total_cost=10,  # use integer units to avoid float rounding
    costs={"send_email": 1},
    param_rules={"send_email": [rules.only_keys("to"), rules.email_domain("to", "example.com")]},
)
runtime = Runtime()
agent_id = runtime.spawn(Mailer(), policy)
runtime.start(agent_id)

for _ in range(2):
    r = runtime.step(agent_id)
    print(r["event"], "->", r.get("outcome") or r["reason"])
```

```text
acted -> sent to ops@example.com
blocked -> parameter rule violated: 'to' domain 'evil.test' not in ['example.com']
```

## Quick start

Requires **Python 3.10+**. CI tests Python 3.10–3.14, `ruff`, and `mypy`.

```bash
git clone https://github.com/yashvardhansingh442-dev/MUFFIN.git
cd MUFFIN
python -m venv .venv
source .venv/bin/activate            # PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
pytest
python examples/hello_agent.py
python examples/llm_agent.py
```

Optional Anthropic provider:

```bash
pip install -e ".[llm]"
export ANTHROPIC_API_KEY=...
python examples/llm_agent.py --live
```

## Known limitations (v0.1)

| ID | Limitation | Severity | Workaround |
|---|---|---|---|
| L1 | Declared `Action.cost` is trusted only if `strict_costs=False`. Default `strict_costs=True` enforces `Policy.costs`. | Low (Medium if disabled) | Keep `strict_costs=True` |
| L2 | Prompt delimiters (`<input>`) are escaped hints, not a hard boundary. | Medium | Enforce controls in policy |
| L3 | Rollback is partial: spent budget is never refunded, rate-limit window is not restored, and external effects remain. | Medium | See [docs/reference.md](docs/reference.md#10-checkpoint-and-rollback-semantics) |
| L4 | Checkpoints live in memory only; agent IDs change on every spawn. | Medium | Use persistence for logs, not recovery |
| L5 | Only actions routed through `Runtime.step` are governed. | Medium | Keep all side effects inside actions |
| L6 | Shared mutable `params` (**fixed** by deep-copying before checks and `act()`). | Fixed | n/a |
| L7 | Post-approval and `no_action` trace failures fail the agent safely. If the trace backend is down, the failure record may be lost. | Low | Use reliable storage |
| L8 | Traces and memory record `perception`, `params`, and `outcome` verbatim unless `redact=True` (or a custom redactor) is enabled. | Low-Medium | Pass `redact=True` or a custom redactor to `Runtime`/`TraceLog`/`EpisodicMemory` |
| L9 | `MUFFIN_*` env vars ignored (**fixed** via opt-in `Runtime.from_env()`). | Fixed | n/a |
| L10 | `AnthropicCompleter` has no live-API tests or model-call budget. | Low | Set `max_tokens` and retry policy |
| L11 | `one_of` uses equality (`True == 1`); `"action": null` without `params` reports invalid params (**fixed**). | Fixed | n/a |
| L12 | Concurrency lacks stress tests across SQLite, trace file, and shared runtimes. | Low | One runtime per thread/process |
| L13 | No formal guarantees or sandbox boundary. | n/a | Do not connect to critical systems |
| L14 | `max_steps`, `max_model_calls`, and `action_timeout` all default to `None`. | Medium | Configure `max_steps`, `max_model_calls`, and `action_timeout` |
| L15 | `kill()` cannot forcibly terminate an active Python `act()` thread (timed-out daemon threads may still finish side effects). | Medium | Set `action_timeout` or run tools in subprocesses |

**Budget note:** `SafetyLayer` uses exact `Decimal` arithmetic internally (so float literals like `0.1 + 0.1 + 0.1` equal `0.3`). Integer or `Decimal` units are still recommended for financial accounting.

**Email rule note:** `rules.email_domain` rejects `,`, `;`, `<`, and `>` as well as whitespace, multiple `@` signs, newlines, subdomains, and suffix tricks.

## Documentation

- [Full reference, dashboard, API, threat model, roadmap, and research agenda](docs/reference.md)
- [Architecture specification (11-layer design)](docs/architecture.md)
- [Vision and scope](docs/vision.md)
- [Contributing guide](CONTRIBUTING.md)

## Security, license, and author

- **Security reports:** Do not open a public issue for a safety bypass. Contact the maintainer privately with steps to reproduce (see [CONTRIBUTING.md](CONTRIBUTING.md)).
- **License:** [MIT](LICENSE)
- **Author:** **Yash Vardhan Singh (AVU)** — [@yashvardhansingh442-dev](https://github.com/yashvardhansingh442-dev)
