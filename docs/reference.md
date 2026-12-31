<div align="center">
<img src="assets/banner.svg" alt="MUFFIN.AI: a safety-and-memory runtime for AI agents. 0 runtime dependencies, 184 tests, 87% coverage, about 9 microseconds per safety check" width="100%">

[![CI](https://github.com/yashvardhansingh442-dev/MUFFIN/actions/workflows/ci.yml/badge.svg)](https://github.com/yashvardhansingh442-dev/MUFFIN/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Dependencies](https://img.shields.io/badge/runtime%20deps-0-brightgreen)
![Tests](https://img.shields.io/badge/tests-184%20passing%20%28local%29-brightgreen)
![Coverage](https://img.shields.io/badge/coverage-87%25-yellowgreen)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-early%20prototype-orange)

[What it is](#what-is-muffin) · [See it work](#see-it-work-in-30-seconds) · [Dashboard](#project-dashboard) · [Quick start](#11-quick-start) · [Limitations](#15-known-limitations-v01) · [Roadmap](#16-roadmap)
</div>

> **Status: early research prototype (v0.1).** MUFFIN is a Python runtime of about 1,600 lines of code. The larger platform in the docs is a design goal, not shipped software. Each section states whether a feature is **implemented**, **partial**, or **planned**. Third-party facts were checked in **October 2026** (see [References](#21-references)). Verify them before you rely on them.

---

## What is MUFFIN?

**In one sentence:** MUFFIN is a small Python library between an AI agent and external tools. The agent proposes an action. MUFFIN checks the policy, allows or blocks the action, and records the decision.

**Why this matters:** An agent that sends email, edits files, calls APIs, or spends money can fail or follow malicious input. Prompt instructions are not a security boundary. MUFFIN enforces rules in code that the agent cannot bypass.

**Model:** Think of a security checkpoint and a flight recorder. Each action passes fixed rules at the checkpoint. The trace records each decision for audit and replay.

```mermaid
flowchart LR
    subgraph WITHOUT["Without MUFFIN"]
        A1["AI agent"] -->|"acts directly"| W1[("Email, files, APIs, money")]
    end
    subgraph WITH["With MUFFIN"]
        A2["AI agent"] -->|"proposes an action"| M{{"MUFFIN runtime"}}
        M -->|"allowed"| W2[("Real world")]
        M -->|"blocked"| X["Denied and logged"]
        M -.->|"every decision"| L[("Trace and memory")]
    end
```

### Four core functions

| Function | Purpose | Status in v0.1 |
|---|---|---|
| **Lifecycle** | Start, pause, resume, roll back, and stop an agent | ✅ State machine, checkpoint, rollback, kill switch |
| **Safety** | Control which actions an agent can run | ✅ Allowlist, parameter rules, budget, rate limit, constraints |
| **Memory** | Store past agent events | ✅ Episodic memory in SQLite (semantic and procedural planned) |
| **Traces** | Record each decision and its reason | ✅ Append-only decision trace with JSONL output |

### What MUFFIN is not

- ❌ Not an AI model or AGI. It wraps an agent.
- ❌ Not a sandbox. Code runs in one Python process. Direct side effects outside MUFFIN are not governed (see [L5](#15-known-limitations-v01)).
- ❌ Not production-ready. Do not connect it to critical systems.

---

## See it work in 30 seconds

This agent tries to send two emails. The policy allows only `example.com`.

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
    max_total_cost=10,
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

The second email does not execute. The trace records the block, the reason, and the proposed action. See more examples in the [usage guide](#12-usage-guide).

### One step in the runtime

<img src="assets/flow.svg" alt="Flow of one step: the AI agent proposes an action, MUFFIN runs eight ordered safety checks; if all pass the action is executed then recorded in memory and trace, and if any fails it is blocked and the reason is recorded" width="100%">

### Terms

| Term | Definition |
|---|---|
| **Agent** | Code or an LLM that decides the next action |
| **Action** | A request to run an operation. It runs only after approval |
| **Policy** | Rules for one agent: allowed actions, arguments, budget, and rate limit |
| **Step** | One loop: perceive, decide, check, act, and record |
| **Trace** | Permanent record of each decision, including blocked actions |
| **Checkpoint / rollback** | Save and restore internal state. Does not undo external effects or refund spend |
| **Kill switch** | Immediately stop approval of new actions for an agent |

---

## Project dashboard

### Modules
| Image | Description |
|---|---|
| <img src="assets/kpis.svg" alt="Key numbers" width="100%"> | Snapshot from 29 Oct 2026 (Python 3.12). Run `python scripts/make_readme_assets.py` to regenerate all images in `docs/assets/`. |

<img src="assets/code_map.svg" alt="Non-blank lines per module" width="100%">
<img src="assets/quality.svg" alt="Tests per file and line coverage per module" width="100%">
<img src="assets/latency.svg" alt="Safety check latency histogram and step cost comparison" width="100%">
<img src="assets/owasp.svg" alt="OWASP agentic risks ASI01 to ASI10 coverage" width="100%">
<img src="assets/limitations.svg" alt="Documented limitations by severity" width="100%">
<img src="assets/roadmap.svg" alt="Roadmap progress across stages A to E" width="100%">

Uncovered lines in `runtime.py` are rare failure paths. Tests for `providers.py` use a stand-in SDK, not the live API. Timings are order-of-magnitude values from one machine. See [section 7.3](#73-coverage-against-the-owasp-agentic-top-10), [section 14](#14-testing), [section 15](#15-known-limitations-v01), and [section 16](#16-roadmap).

---

## Table of Contents

1. [The problem](#1-the-problem) · 2. [The thesis](#2-the-thesis) · 3. [Scope](#3-what-muffin-is-and-is-not) · 4. [Landscape](#4-landscape-and-positioning) · 5. [Architecture](#5-architecture) · 6. [API reference](#6-core-concepts-and-api-reference) · 7. [Safety model](#7-safety-model) · 8. [Memory](#8-memory) · 9. [Observability](#9-observability) · 10. [Rollback](#10-checkpoint-and-rollback-semantics) · 11. [Quick start](#11-quick-start) · 12. [Usage guide](#12-usage-guide) · 13. [Configuration](#13-configuration) · 14. [Testing](#14-testing) · 15. [Limitations](#15-known-limitations-v01) · 16. [Roadmap](#16-roadmap) · 17. [Research agenda](#17-research-agenda) · 18. [Layout](#18-repository-layout-and-docs-map) · 19. [Contributing](#19-contributing) · 20. [Security & license](#20-security-license-and-author) · 21. [References](#21-references)

---

## 1. The problem

A model is only one part of an agent system. Deployed agents also need controlled execution, state persistence, recovery, and audit records. Teams often rebuild these controls per project.

### 1.1 Agents act with real permissions

A bad chatbot reply wastes time. A bad agent action deletes data, merges code, or sends private information. The impact equals the union of all tools and credentials the agent can reach. Multi-step execution lets errors compound.

### 1.2 Shared threat vocabulary

In December 2025, the OWASP GenAI Security Project published the **OWASP Top 10 for Agentic Applications 2026** ([ref 1](#21-references)). An updated LLM Top 10 followed in August 2026 ([ref 2](#21-references)).

| ID | Risk | Summary |
|---|---|---|
| ASI01 | Agent Goal Hijack | Untrusted content redirects the agent objective |
| ASI02 | Tool Misuse & Exploitation | Legitimate tools cause harmful results |
| ASI03 | Identity & Privilege Abuse | Credentials are shared, borrowed, or over-scoped |
| ASI04 | Agentic Supply Chain Vulnerabilities | Compromised frameworks, tools, or prompts |
| ASI05 | Unexpected Code Execution | Text input triggers unintended code execution |
| ASI06 | Memory & Context Poisoning | Malicious data enters trusted memory |
| ASI07 | Insecure Inter-Agent Communication | Spoofed or altered agent-to-agent messages |
| ASI08 | Cascading Failures | One failure propagates across workflows |
| ASI09 | Human-Agent Trust Exploitation | Agent output misleads a human approver |
| ASI10 | Rogue Agents | Agents act outside policy while appearing normal |

A July 2026 summary lists 2025 incidents that motivated this list, including EchoLeak (CVE-2025-32711) and accidental database deletion ([ref 3](#21-references)). Read primary disclosures before you cite them.

### 1.3 Prompts are not a security boundary

Prompt injection is not solved by prompt wording alone. Research recommends structural constraints: after an agent reads untrusted input, block consequential actions ([ref 4](#21-references)).

The **"lethal trifecta"** combines three conditions: private data access, untrusted content exposure, and external communication ([ref 5](#21-references)). Avoid combining all three. MUFFIN enforces these limits in code, not in prompts.

### 1.4 Operational gaps

1. **Ephemeral state:** Context disappears unless you persist it.
2. **Unbounded actions:** Models can propose actions outside permissions or budgets.
3. **Opaque execution:** A final answer does not show which actions ran.
4. **Failure recovery:** Crashes and interrupted runs need explicit handling.
5. **Blind spots:** Without structured events, loops and latency are hard to debug.
6. **Fragmentation:** Teams rebuild policy checks, memory, logs, and recovery repeatedly.

---

## 2. The thesis

> **Agents need more than model intelligence. They need runtime infrastructure that governs execution over time.**

This is a hypothesis to test with developers, not a guarantee that infrastructure alone makes agents reliable.

### 2.1 Agent proposes, runtime decides

An agent only returns a proposed `Action`. The runtime sends it to the safety layer. It runs only if approved. Agent code does not receive the safety layer object. This is a convention in one Python process, not process isolation (see L5 and L13).

### 2.2 Reference monitor model

In OS security, a **reference monitor** checks every access attempt. Saltzer and Schroeder's 1975 principles map directly to MUFFIN ([ref 6](#21-references)):

| Principle | Meaning | MUFFIN implementation |
|---|---|---|
| Fail-safe defaults | Deny unless allowed | `Policy.allowed_actions`; exceptions deny |
| Complete mediation | Check every access | `Runtime.step` calls `SafetyLayer.check` for each action |
| Least privilege | Grant minimum access | Per-agent policies, `only_keys`, `one_of`, `email_domain` |
| Economy of mechanism | Keep trusted code small | Safety logic is short and readable |
| Audit | Record decisions | Trace records every step, including blocks |

### 2.3 Infrastructure analogy

| Existing system | Role | MUFFIN analogue |
|---|---|---|
| Operating system | Lifecycle and permissions | Agent lifecycle and action permissions |
| Kubernetes | Workload orchestration | Lifecycle and future coordination |
| Datadog / OpenTelemetry | Monitoring and traces | Visibility into runs and failures |
| Payment rails | Auditable transactions | Policy-enforced action execution |

### 2.4 Design principles

1. Keep safety in the execution path, not in prompts.
2. Make decisions, outcomes, and failures observable.
3. Treat agent explanations as evidence, not proof.
4. Use small interfaces and replaceable backends.
5. Test denials, bad inputs, tool errors, and crashes.
6. Capture minimum required telemetry.
7. Separate memory storage from learning claims.
8. State limitations clearly.

---

## 3. What MUFFIN is, and is not

| MUFFIN **is** | MUFFIN **is not** |
|---|---|
| A runtime prototype for memory, policy enforcement, and traces | A foundation model, AGI, or alignment solution |
| A small, zero-dependency reference implementation | A hardened security boundary or certified product |
| A testbed for minimal runtime policy models | A complete robotics operating system |
| Model-agnostic (`complete(system, prompt) -> str`) | Locked to one model vendor |
| Explicit about gaps (see [limitations](#15-known-limitations-v01)) | A guarantee that agents are safe |

**Target users:** Developers building tool-using agents with explicit permissions and audit logs, and researchers testing runtime controls. Stage B validates this audience.

---

## 4. Landscape and positioning

Summary as of October 2026 ([refs 7-14](#21-references)).

### 4.1 Agent frameworks

Frameworks such as LangGraph, OpenAI Agents SDK, Claude Agent SDK, Google ADK, Microsoft Agent Framework, CrewAI, Pydantic AI, and Mastra provide loops, tool calling, and orchestration ([ref 7](#21-references)).

**MUFFIN role:** MUFFIN wraps an agent. It is not a full agent-authoring framework.

### 4.2 Runtime governance

- **Microsoft Agent Governance Toolkit** (MIT, April 2026): policy engine with YAML, OPA/Rego, and Cedar, execution rings, sagas, and a kill switch ([ref 8](#21-references)).
- **OWASP Agent Control Standard (ACS):** open specification for lifecycle hooks, guardian enforcement, OpenTelemetry/OCSF tracing, and Agent BOM ([refs 9-10](#21-references)).

**MUFFIN difference:** One small integrated core (lifecycle, memory, safety, trace) of ~1,600 lines with zero dependencies.

### 4.3 Memory systems

Common memory types are **episodic**, **semantic**, and **procedural** ([ref 11](#21-references)). Letta uses agent-editable blocks; Mem0 extracts scoped memories outside the agent.

**MUFFIN difference:** Only runtime-owned episodic memory exists today. The agent cannot rewrite its own history.

### 4.4 Observability

OpenTelemetry GenAI conventions define spans like `create_agent`, `invoke_agent`, and `execute_tool` ([ref 12](#21-references)). Status is **Development**.

**MUFFIN difference:** Local JSONL traces today. Boundary export mapping is planned.

### 4.5 Standards and regulation

NIST CAISI launched an AI Agent Standards Initiative in February 2026. The EU AI Act timeline has reported changes under the 2026 digital omnibus ([refs 13-14](#21-references)). Audit logs, permissions, and stop controls are baseline expectations.

### 4.6 Summary map

| Need | Examples | MUFFIN today |
|---|---|---|
| Agent authoring | LangGraph, OpenAI/Claude SDKs, ADK, CrewAI | `Agent`, `LLMAgent` (minimal) |
| Policy enforcement | Microsoft AGT, OWASP ACS | Allowlist, rules, budget, rate limit, kill switch |
| Memory | Letta, Mem0 | SQLite episodic events |
| Observability | OpenTelemetry GenAI, Langfuse, Datadog | JSONL decision trace |
| Durable execution | LangGraph, Temporal | In-process checkpoint and rollback |
| Standards | OWASP ASI, ACS, NIST CAISI | Planned |

---

## 5. Architecture

### 5.1 Current step loop

All runtime code lives in `src/muffin/`. `Runtime.step()` runs this sequence:

```text
raw input
   │
   ▼
perceive ─▶ update_beliefs ─▶ decide ───────────────▶ proposed Action (or None)
   │                                                        │
   │ exception ─▶ state = FAILED                            │ None ─▶ trace "no_action"
   │                                                        ▼
   │                                          SafetyLayer.check(agent_id, action)
   │              kill switch → policy → action shape/cost → allowlist
   │                  → total budget → rate limit → parameter rules → constraints
   │                                                        │
   │                                  ┌─────────────────────┴─────────────────────┐
   │                               blocked                                     allowed
   │                    memory "blocked" + trace "blocked"       kill switch re-checked; trace "action_started"
   │                                                                              │
   │                                                                      agent.act(action)
   │                                                       exception ─▶ FAILED    │ ok
   │                                                                              ▼
   │                                              safety.commit (spend cost, record time)
   │                                              memory "action" + trace "acted"
   ▼
returns the trace entry for this step
```

| Module | Responsibility | Key types |
|---|---|---|
| `agent.py` | Base agent interface and action proposal | `Agent`, `Action` |
| `runtime.py` | Lifecycle, step loop, checkpoint, rollback | `Runtime`, `State`, `MuffinRuntimeError` |
| `safety.py` | Default-deny checks, budget, rate limit, kill switch | `SafetyLayer`, `Policy`, `Verdict` |
| `rules.py` | Fail-closed parameter checks | `required`, `only_keys`, `one_of`, `matches`, `max_len`, `number_between`, `email_domain` |
| `memory.py` | SQLite episodic event log | `EpisodicMemory` |
| `trace.py` | Append-only JSONL trace log | `TraceLog` |
| `llm_agent.py` | LLM decision loop and tool wrapper | `LLMAgent`, `Tool` |
| `providers.py` | Model provider wrapper | `Completer`, `AnthropicCompleter` |

### 5.2 Lifecycle state machine

```mermaid
stateDiagram-v2
    [*] --> configured: spawn
    configured --> running: start
    running --> paused: pause
    paused --> running: resume
    running --> failed: exception in perceive / decide / act
    configured --> paused: rollback
    running --> paused: rollback
    configured --> terminated: kill
    running --> terminated: kill
    paused --> terminated: kill
    failed --> terminated: kill
    terminated --> [*]
```

| Operation | Allowed from | Result |
|---|---|---|
| `spawn(agent, policy)` | n/a | Creates 32-hex agent ID in `configured` state |
| `start` | `configured` | Moves to `running` |
| `pause` / `resume` | `running` / `paused` | Moves to `paused` / `running` |
| `step` / `run` | `running` | Runs one or more steps; `run` stops if state changes |
| `checkpoint` | `configured`, `running`, `paused` | Returns checkpoint ID |
| `rollback(id, cp)` | `configured`, `running`, `paused` | Restores state and memory; keeps spent budget; ends `paused` |
| `kill(id, reason)` | any state | Trips kill switch and reports `terminated` at once; does not interrupt an active `act()` (L15) |

Invalid transitions raise `MuffinRuntimeError`. You can only kill a `failed` agent. You cannot restart a `terminated` agent.

### 5.3 Target 11-layer stack

**Only parts of L2, L3, L6, and L8 exist today.**

```mermaid
flowchart TB
    L10["L10 · External Interface<br/>API · SDK · Documentation"]
    L9["L9 · Human Interface<br/>Operator controls · Approvals · Audit"]
    L8["L8 · Observability<br/>Traces · Logs · Metrics · Alerts"]
    L7["L7 · Multi-Agent Coordination<br/>Messaging · Scheduling"]
    L6["L6 · Safety Layer<br/>Policies · Budgets · Kill switches"]
    L5["L5 · Planning Services<br/>Goals · Subgoals · World models"]
    L4["L4 · Learning Engine<br/>Evaluation · Experiments · Versioning"]
    L3["L3 · Memory Services<br/>Working · Episodic · Semantic · Procedural"]
    L2["L2 · Cognitive Runtime<br/>Lifecycle · Execution · Resources"]
    L1["L1 · Operating Environment<br/>Linux · Processes · Containers · Network"]
    L0["L0 · Physical Substrate<br/>Compute · Sensors · Actuators"]
    L0 --> L1 --> L2 --> L3 --> L4 --> L5 --> L6 --> L7 --> L8 --> L9 --> L10
```

| Layer | Purpose | Status |
|---|---|---|
| L0 Physical substrate | Hardware, sensors, actuators | Out of scope |
| L1 Operating environment | OS, processes, containers | Assumed; no sandbox |
| L2 Cognitive runtime | Lifecycle and execution | **Prototype** |
| L3 Memory services | Durable experience | Episodic only |
| L4 Learning engine | Evaluation and versioning | Planned |
| L5 Planning services | Goals and world models | Planned |
| L6 Safety layer | Policies, budgets, stop controls | **Initial controls** |
| L7 Multi-agent coordination | Messaging and scheduling | Planned |
| L8 Observability | Traces, metrics, dashboards | JSONL traces only |
| L9 Human interface | Approvals and overrides | Planned |
| L10 External interface | Stable APIs and SDKs | Evolving Python API |

Rules: build bottom-up, connect adjacent layers only, keep interfaces explicit, and keep safety checks in the execution path. See [docs/architecture.md](architecture.md).

---

## 6. Core concepts and API reference

All symbols below are exported from `muffin`.

### 6.1 `Agent` and `Action`

`Action(name, params={}, cost=1.0)` is an immutable proposal. `cost` must be finite and `>= 0`. By default (`strict_costs=True`), `Policy.costs` overrides `Action.cost` (see [L1](#15-known-limitations-v01)).

Subclass `Agent` and implement `decide` and `act`:

| Method | Required | Purpose |
|---|---|---|
| `perceive(raw_input)` | no | Converts raw input to a perception |
| `update_beliefs(perception)` | no | Updates internal agent state |
| `decide() -> Action \| None` | **yes** | Returns next proposed action or `None` |
| `act(action) -> Any` | **yes** | Runs an approved action and returns the outcome |
| `explain() -> str \| None` | no | Records stated reason as `explanation` |
| `get_state()` / `set_state(state)` | no | Saves and restores agent state for rollback |

### 6.2 `Policy` and `SafetyLayer`

| `Policy` | `max_total_cost`, `costs` | Use **integer units** (such as cents or tokens). Float rounding can block exact sums like `0.1 + 0.1 + 0.1 > 0.3`. |

```python
Policy(
    allowed_actions: set[str],                       # default deny
    max_total_cost: float = inf,                     # lifetime budget
    max_actions_per_window: int | None = None,       # rate limit
    window_seconds: float = 60.0,
    constraints: list[Callable[[Action], str | None]] = [],
    costs: dict[str, float] = {},                    # trusted cost per action
    strict_costs: bool = True,                       # require Policy.costs for every allowed action
    param_rules: dict[str, list[Callable[[dict], str | None]]] = {},
)
```

Rules return a denial string or `None` to allow. `SafetyLayer.check()` returns `Verdict(allowed, reason)`. `register()` stores a private copy of the policy containers. Use `runtime.update_policy(agent_id, new_policy)` to update a live agent while keeping spend, rate window, and kill switch state.

### 6.3 Parameter rules (`muffin.rules`)

All parameter rules fail closed on missing keys, wrong types, or invalid shapes.

| Rule | Denies when |
|---|---|
| `required(*keys)` | A required key is missing |
| `only_keys(*keys)` | Any unexpected key is present |
| `one_of(key, values)` | Key is missing or value is not in `values` |
| `matches(key, pattern)` | Value is not a string or fails `re.fullmatch` |
| `max_len(key, n)` | Value is not a string or exceeds length `n` |
| `number_between(key, lo, hi)` | Value is not numeric, is `bool`/`NaN`, or is out of range |
| `email_domain(key, *domains)` | Value is not one valid email in `domains` (exact, case-insensitive) |

### 6.4 `Runtime`

| Method | Purpose |
|---|---|
| `Runtime(db_path=":memory:", trace_path=None, safety=None, max_steps=None)` | Creates a runtime; `max_steps` caps steps per agent |
| `Runtime.from_env(**kwargs)` | Reads `MUFFIN_DB_PATH` and `MUFFIN_TRACE_PATH` defaults |
| `spawn(agent, policy) -> agent_id` | Registers an agent and policy |
| `start / pause / resume / kill` | Controls agent lifecycle |
| `state(agent_id) -> State` | Returns current lifecycle state |
| `checkpoint(agent_id) -> checkpoint_id` | Saves agent state, memory marker, spend, and step count |
| `rollback(agent_id, checkpoint_id)` | Restores state and memory; keeps spent budget; ends `paused` |
| `step(agent_id, raw_input=None) -> dict` | Runs one loop and returns the trace entry |
| `run(agent_id, inputs) -> list[dict]` | Runs steps until inputs end or state leaves `running` |
| `close()` | Closes SQLite DB (also supports `with Runtime() as rt:`) |

Attributes: `runtime.memory`, `runtime.safety`, `runtime.trace`.

### 6.5 `EpisodicMemory`

Methods: `write(agent_id, kind, data)`, `recent(agent_id, limit)`, `search(agent_id, text, limit)`, `count(agent_id)`, `last_id(agent_id)`, `truncate_after(agent_id, marker_id)`, and `close()`.

### 6.6 `LLMAgent`, `Tool`, and providers

```python
Tool(name, description, fn, cost=1.0)
LLMAgent(complete, tools, goal, history_limit=8)
AnthropicCompleter(model="claude-sonnet-5-5", max_tokens=1024, timeout=30.0, max_retries=2)
```

`complete` is any `Callable[[str, str], str]`. `LLMAgent` expects JSON `{"action", "params", "reason"}`. Model errors and invalid JSON become safe `no_action` steps. Unknown tools pass through to `SafetyLayer` so policy denies them.

---

## 7. Safety model

### 7.1 Enforcement order

Checks run in order. The first denial stops execution and writes to memory and trace.

| # | Check | Denial reason (short) |
|---|---|---|
| 1 | Kill switch active? | `kill switch tripped: <reason>` |
| 2 | Policy registered? | `no policy registered` |
| 3 | Action valid (name, dict `params`, finite cost `>= 0`, not `bool`)? | `action ...` invalid message |
| 4 | Action in `allowed_actions`? | `action '<n>' not in allowed set (default deny)` |
| 5 | Lifetime budget ok? | `total action budget exceeded` |
| 6 | Rate limit ok? | `rate limit exceeded` |
| 7 | Parameter rules pass? | `parameter rule violated: <reason>` |
| 8 | Custom constraints pass? | `constraint violated: <reason>` |

Any exception inside checks denies the action (`safety error, failing closed`). Cost is committed only after `act()` succeeds.

### 7.2 Threat model

A full `docs/threat-model.md` file is planned.

**In scope:**
- Hijacked or mistaken models proposing disallowed actions or hallucinated tools.
- Allowed actions with invalid arguments.
- Loops bounded by budget and rate limit.
- Immediate operator kill switch.

**Out of scope:**
- Direct side effects in `act()` that bypass the runtime.
- Under-reported `Action.cost` when `strict_costs=False` ([L1](#15-known-limitations-v01)).
- Interrupting an in-flight `act()` during `kill()` ([L15](#15-known-limitations-v01)).
- Sandboxing, credential theft, supply-chain attacks, and egress control.
- Detecting goal hijack itself.

### 7.3 Coverage against the OWASP Agentic Top 10

| Risk | Coverage | Implemented | Missing |
|---|---|---|---|
| ASI01 Goal Hijack | **Partial** | Allowlist and param rules limit impact | No detection; delimiters are hints only (L2) |
| ASI02 Tool Misuse | **Partial** | Allowlist, param rules, budget, rate limit | Manual rules; no sandbox |
| ASI03 Identity & Privilege | **None** | Per-agent policy | No identity or scoped credentials |
| ASI04 Supply Chain | **None** | n/a | No SBOM, signing, or provenance |
| ASI05 Code Execution | **None** | n/a | No sandbox or egress filter |
| ASI06 Memory Poisoning | **None** | Runtime-owned log | No write validation or trust tags |
| ASI07 Inter-Agent Comms | **n/a** | Single agent handle | No messaging layer |
| ASI08 Cascading Failures | **Partial** | Budget, rate limit, `failed`, kill, rollback | No circuit breakers or isolation |
| ASI09 Human-Agent Trust | **None** | n/a | No raw-action approval gate |
| ASI10 Rogue Agents | **Partial** | Kill switch and trace | No anomaly baselines |

### 7.4 Policy design rules

- Start with least privilege. Allow only required actions.
- Put `only_keys` first for each action.
- Prefer `one_of` over `matches`.
- Bound all strings and numbers with `max_len` and `number_between`.
- Set `Policy.costs` based on risk. Keep `strict_costs=True`.
- Write tests that prove bad actions are blocked.

### 7.5 Planned: restricted mode after untrusted input

After an agent reads untrusted data, restrict allowed actions ([ref 4](#21-references)). CaMeL separates control flow and data flow with capabilities ([ref 15](#21-references)). A planned MUFFIN experiment adds a taint-aware read-only mode.

---

## 8. Memory

### 8.1 Current implementation

`EpisodicMemory` stores events in SQLite:

```sql
events(id INTEGER PRIMARY KEY AUTOINCREMENT,
       agent_id TEXT NOT NULL, ts REAL NOT NULL,
       kind TEXT NOT NULL, data TEXT NOT NULL)
-- index on (agent_id, id)
```

The runtime writes `action`, `blocked`, and `failure` events. Set `db_path` to a file path to persist across runs.

- The runtime never injects stored memory into prompts automatically.
- Rollback deletes memory events newer than the checkpoint. The trace stays intact.

### 8.2 Memory taxonomy

| Type | Question | Content | Status |
|---|---|---|---|
| Working | What am I doing now? | Context, active plan | Agent-owned (`get_state` / `set_state`) |
| Episodic | What happened? | Timestamped events | **Implemented** (SQLite) |
| Semantic | What is true? | Facts and relations | Planned |
| Procedural | How do I do it? | Skills and rules | Planned |

### 8.3 Planned work

1. Separate persistence from learning claims.
2. Add provenance and schema checks on writes (ASI06).
3. Scope memory by agent, user, and session.
4. Add retention and deletion rules.
5. Add stable agent IDs across restarts.
6. Evaluate consolidation with benchmarks.

---

## 9. Observability

### 9.1 Decision trace

Every lifecycle change and step appends an entry to `runtime.trace` and optional JSONL file. The trace is never truncated.

Base fields: `decision_id`, `agent_id`, `ts`, `event`.

| Event | Extra fields |
|---|---|
| `spawned`, `started`, `paused`, `resumed` | `state` |
| `action_started` | `step`, `action`, `params`, `explanation` (written before `act()`) |
| `acted` | `step`, `action`, `params`, `verdict`, `outcome`, `explanation` |
| `blocked` | `step`, `action`, `params`, `reason`, `explanation` |
| `no_action` | `step`, `perception`, `explanation` |
| `outcome_unknown` | `step`, `action` (`act()` raised) |
| `outcome_recording_failed` | `step`, `action` (`act()` returned; persistence failed) |
| `failed` | `step`, `message` (fixed text, never raw exception) |
| `checkpoint` | `checkpoint_id`, `step` |
| `rollback` | `checkpoint_id`, `memory_events_removed`, `step`, `state` |
| `killed` | `reason`, `step` |
| `policy_updated` | `state` |

```json
{"decision_id": "771cc1ea2c6f4acfad44a3a404ddaaf5", "agent_id": "f256906652594ed89bda9d6806665f11", "ts": 1792750539.12961, "event": "acted", "step": 1, "action": "increment", "params": {"by": 1}, "verdict": "ok", "outcome": 1, "explanation": "keep counting"}
```

Treat `explanation` as debug evidence, not proof.

### 9.2 Planned standards export

Map MUFFIN events at the boundary ([refs 9, 12](#21-references)):

| MUFFIN event | Planned OpenTelemetry operation |
|---|---|
| `spawned` | `create_agent` |
| One `step` | `invoke_agent` |
| `acted` | `execute_tool` |
| `blocked` | `execute_tool` (denied) or event |
| `failed` | Error span |

| ACS hook | MUFFIN equivalent |
|---|---|
| User message / session start | `perceive` and `start` |
| Tool call (pre-execution) | `SafetyLayer.check` |
| Tool result | `act` outcome |
| Memory write | `EpisodicMemory.write` |
| Subagent spawn | Not yet implemented |
| Session end | `kill` |

### 9.3 Privacy

Current traces store `perception`, `params`, and `outcome` verbatim. Failure messages use fixed text. Planned: opt-in capture and redaction hooks.

---

## 10. Checkpoint and rollback semantics

Rollback restores internal state only. It does not undo external actions or refund spent budget.

| Component | Restored on rollback | Notes |
|---|---|---|
| Agent state | **Yes** | Only what `get_state()` returns |
| Episodic memory | **Yes** | Newer events are deleted |
| Spent budget | **No (never refunded)** | Spend is monotonic; rollback cannot reduce it |
| Step counter | **Yes** | |
| Lifecycle state | Set to `paused` | Call `resume()` to continue |
| Rate-limit window | **No** | Known limitation (L3) |
| Kill switch | **No** | Terminated agents cannot roll back |
| `failed` state | **Not allowed** | Kill the agent instead |
| Trace log | **No** | Permanent audit log; adds `rollback` entry |
| External side effects | **No** | Sent emails stay sent |
| Checkpoints | **Not persisted** | Stored in process memory only |

### 10.1 Durable-execution lesson

Engines like LangGraph isolate side effects so replay does not repeat them ([ref 16](#21-references)).

### 10.2 Planned: side-effect ledger

1. Record idempotency keys before execution.
2. Tag actions as reversible, compensable, or irreversible.
3. Report irreversible effects during rollback and run compensations where defined.
4. Persist checkpoints and agent IDs across restarts.

### 10.3 Example output

```text
before: 5 5
after:  2 2 paused
```

The trace keeps all rolled-back steps and adds a `rollback` entry with `memory_events_removed: 3`.

---

## 11. Quick start

Requires **Python 3.10+**. CI tests Python 3.10 through 3.14, `ruff`, and `mypy`. Runtime dependencies: none.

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

| Example | Demonstrates |
|---|---|
| `examples/hello_agent.py` | Policy checks, budget, rollback, kill switch, trace |
| `examples/llm_agent.py` | Scripted hijacked model blocked by policy (offline by default) |

---

## 12. Usage guide

### 12.1 Minimal agent
See [See it work in 30 seconds](#see-it-work-in-30-seconds) and `examples/hello_agent.py`.
### 12.2 Parameter rules

```python
policy = Policy(
    allowed_actions={"lookup", "send_email"},
    max_total_cost=20,
    costs={"lookup": 1, "send_email": 5},
    param_rules={
        "lookup": [rules.only_keys("order"), rules.matches("order", r"[A-Z]-\d+")],
        "send_email": [rules.only_keys("to", "body"),
                       rules.email_domain("to", "example.com"),
                       rules.max_len("body", 200)],
    },
)
```
### 12.3 Checkpoint, rollback, and kill switch

```python
cp = runtime.checkpoint(agent_id)
runtime.run(agent_id, range(3))
runtime.rollback(agent_id, cp)  # state and memory rewind; spent budget is kept; agent is paused
runtime.resume(agent_id)
runtime.update_policy(agent_id, Policy(
    {"increment"}, max_total_cost=20, costs={"increment": 1},
    param_rules={"increment": [rules.only_keys("by"), rules.number_between("by", 1, 5)]},
))
runtime.kill(agent_id, "operator stop")
```

### 12.4 LLM agent

```python
import json
from muffin import LLMAgent, Policy, Runtime, Tool

replies = iter([
    json.dumps({"action": "add", "params": {"a": 2, "b": 3}, "reason": "sum"}),
    json.dumps({"action": "format_disk", "params": {}, "reason": "injected"}),
])
tools = [Tool("add", "add two numbers. params: a, b", lambda a, b: a + b, cost=1)]
runtime = Runtime()
aid = runtime.spawn(
    LLMAgent(lambda s, p: next(replies), tools, goal="do arithmetic"),
    Policy(allowed_actions={"add"}, max_total_cost=10, costs={"add": 1}),
)
runtime.start(aid)
```

See `examples/llm_agent.py` for the full offline and `--live` demos.
### 12.5 Read the trace

```python
import json
entries = [json.loads(line) for line in open("traces/ckpt.jsonl", encoding="utf-8")]
blocked = [e for e in entries if e["event"] == "blocked"]
print(len(entries), "entries;", len(blocked), "blocked")
```

With `jq`: `jq -c 'select(.event=="blocked")' traces/ckpt.jsonl`.

---

## 13. Configuration

| Setting | How to set | Default |
|---|---|---|
| Memory database | `Runtime(db_path=...)` | `":memory:"` |
| Trace file | `Runtime(trace_path=...)` | `None` |
| Safety layer / clock | `Runtime(safety=SafetyLayer(clock=...))` | `time.monotonic` |
| Anthropic provider | `AnthropicCompleter(model=..., max_tokens=..., timeout=..., max_retries=...)` | `claude-sonnet-5-5`, 1024, 30 s, 2 |
| Environment paths | `Runtime.from_env()` reads `MUFFIN_DB_PATH`, `MUFFIN_TRACE_PATH` | Ignored by `Runtime()` |
| API key | `ANTHROPIC_API_KEY` env var | None |

`Runtime()` does not read environment variables automatically. Inject a clock into `SafetyLayer` for deterministic rate-limit tests.

---

## 14. Testing

The test suite has **188 test cases** across 7 files and runs in ~2 seconds. CI (`.github/workflows/ci.yml`) runs `pytest` on Python 3.10–3.14, both examples, `ruff`, and `mypy`.

| File | Tests | Scope |
|---|---|---|
| `tests/test_runtime.py` | 44 | Lifecycle, default deny, budget, rate limit, constraints, kill switch, rollback (non-refundable budget and loop regression test), `NaN` input on `no_action` failing safely, `max_steps`, `params` snapshotting, `from_env` |
| `tests/test_param_rules.py` | 24 | `only_keys`, `required`, `one_of`, `matches` (`fullmatch`), `max_len`, `number_between`, `email_domain` smuggling checks (including `, ; < >` rejection) |
| `tests/test_llm_agent.py` | 29 | Tool execution, blocked tools, prompt injection containment, JSON parsing, outage handling, `<input>` escaping, history rollback |
| `tests/test_safety.py` | 39 | Cost validation, strict costs, policy copying, budget, rate limit, kill switch, `unregister`, restore validation |
| `tests/test_memory.py` | 20 | Order, isolation, literal LIKE search, rollback truncation, validation, persistence |
| `tests/test_provider.py` | 14 | `AnthropicCompleter` with a stand-in SDK (timeout, retries, truncation, invalid args) |
| `tests/test_trace.py` | 18 | Unique IDs, JSONL output, reserved fields, detached records, write-failure handling |

**Coverage:** ~87% line coverage overall. `runtime.py` is lowest (~78%, rare failure paths). `providers.py` tests use a stand-in SDK, not the live API.

**Rule:** Each safety control must have a test that proves it blocks invalid actions.

**Open test gaps:** hung `act()` timeout (L15), rate-limit rollback, failure injection, concurrency stress tests, and optional live-API tests.

---

## 15. Known limitations (v0.1)

| ID | Limitation | Severity | Workaround |
|---|---|---|---|
| L1 | Declared `Action.cost` is trusted only if `strict_costs=False`. Default `strict_costs=True` enforces `Policy.costs`. | Low (Medium if disabled) | Keep `strict_costs=True` |
| L2 | Prompt delimiters (`<input>`) are escaped hints, not a hard boundary against persuasion. | Medium | Enforce controls in policy |
| L3 | Rollback is partial: spent budget is never refunded, rate-limit window is not restored, and external effects remain. | Medium | See [section 10](#10-checkpoint-and-rollback-semantics) |
| L4 | Checkpoints live in memory only; agent IDs change on every spawn. | Medium | Use persistence for logs, not recovery |
| L5 | Only actions routed through `Runtime.step` are governed. | Medium | Keep all side effects inside actions |
| L6 | Shared mutable `params` (**fixed** by deep-copying before checks and `act()`). | Fixed | n/a |
| L7 | Post-approval failures mark the agent `failed`; trace loss can still drop the record. | Low | Use reliable storage |
| L8 | Traces record `perception`, `params`, and `outcome` verbatim. | Low-Medium | Do not pass secrets |
| L9 | `MUFFIN_*` env vars ignored (**fixed** via opt-in `Runtime.from_env()`). | Fixed | n/a |
| L10 | `AnthropicCompleter` has no live-API tests or model-call budget. | Low | Set `max_tokens` and retry policy |
| L11 | `one_of` uses equality (`True == 1`); `"action": null` without `params` reports invalid params. | Low | n/a |
| L12 | Concurrency lacks stress tests across SQLite, trace file, and shared runtimes. | Low | One runtime per thread/process |
| L13 | No formal guarantees or sandbox boundary. | n/a | Do not connect to critical systems |
| L14 | `max_steps` defaults to `None`; no model-call budget or tool timeout. | Medium | Set `max_steps` and timeouts |
| L15 | `kill()` cannot interrupt an active `act()`. | Medium | Use tool timeouts or subprocesses |

---

## 16. Roadmap

### Stage A: core runtime reliability *(in progress)*

- [x] Package structure, runtime prototype, agent/policy API, episodic memory, traces, LLM agent
- [x] Reconcile failing tests with code
- [ ] Confirm CI passes across Python 3.10–3.14 on GitHub
- [x] Make `kill()` take effect immediately without waiting for `act()` (L15, partial)
- [ ] Stop hung actions via tool timeouts or separate processes (L15)
- [x] Reject invalid action costs and enforce `Policy.costs` with `strict_costs=True` (L1)
- [x] Escape untrusted input in `LLMAgent.build_prompt` (L2, partial)
- [ ] Tag tool results as untrusted; evaluate randomized delimiters (L2)
- [ ] Restore rate-limit window on rollback (L3)
- [ ] Persist checkpoints and stable agent IDs (L4)
- [x] Deep-copy `params` after `decide()` and before `act()` (L6)
- [x] Guard `explain`, memory, and trace failures (L7)
- [x] Add `SafetyLayer.unregister` for failed spawns (L11)
- [x] Add `Runtime.from_env()` (L9)
- [x] Add `Runtime(max_steps=...)` (L14, partial)
- [x] Add provider timeout, retries, and truncation errors (L10)
- [ ] Add model-call budget and tool timeouts (L14)
- [ ] Write `docs/threat-model.md` and CI adversarial tests
- [ ] Document rollback semantics and add adversarial tests
- [x] Add `ruff`, `mypy`, and example smoke tests to CI

### Stage B: validate the problem

- [ ] Interview agent builders on failure modes and costs
- [ ] Pick one workflow, one metric, and design partners
- [ ] Publish findings and decide next direction

### Stage C: first vertical slice

- [ ] File-based declarative policies
- [ ] Human approval gate showing raw actions (ASI09)
- [ ] ACS-aligned hooks and OpenTelemetry exporter ([section 9.2](#92-planned-standards-export))
- [ ] Side-effect ledger with idempotency keys ([section 10.2](#102-planned-side-effect-ledger))
- [ ] Production memory backend and crash-recovery tests

### Stage D: expand after validation

- [ ] Semantic memory with write validation and provenance (ASI06)
- [ ] Taint-aware restricted mode ([section 7.5](#75-planned-restricted-mode-after-untrusted-input))
- [ ] Per-agent identity and scoped credentials (ASI03)
- [ ] Planning primitives and policy/model versioning
- [ ] Authenticated multi-agent messaging and isolation (ASI07, ASI08)
- [ ] Containerized execution and sandboxing (ASI05)

### Stage E: long-term platform

- [ ] Modular memory, learning, evaluation, and planning services
- [ ] Operator console and behavioral baselines (ASI10)
- [ ] Stable SDK/API with verified benchmarks
- [ ] Robotics and simulation integrations with independent safety review

---

## 17. Research agenda

| # | Question | Experiment | Metric |
|---|---|---|---|
| R1 | Smallest policy model that blocks attacks safely? | Run AgentDojo-style tasks across policy tiers | Attack success vs task completion |
| R2 | Does taint-aware restricted mode pay off? | Replay prompt injections with and without mode | Blocked bad actions vs false blocks |
| R3 | What is the runtime mediation cost? | Benchmark `SafetyLayer.check` as rules grow | p50 and p99 latency |
| R4 | Can rollback stay accurate on side effects? | Inject faults before, during, and after `act()` | Unreported state divergence |
| R5 | How effective is memory-write validation? | Run memory-poisoning tests with/without checks | Poison persistence rate |
| R6 | How often does `explanation` match execution? | Compare explanations with outcomes in traces | Divergence rate |
| R7 | Do events map cleanly to ACS and OpenTelemetry? | Build and test exporters ([section 9.2](#92-planned-standards-export)) | Required field coverage |
| R8 | Does raw-action approval reduce human errors? | Compare raw action vs agent summary | Approval error rate |

A feature is **implemented** only with code, an example, and tests. It is **production-ready** only after security, reliability, and deployment validation.

---

## 18. Repository layout and docs map

```text
MUFFIN/
├── README.md                     this file
├── CONTRIBUTING.md
├── LICENSE                       MIT
├── pyproject.toml                package metadata; extras: dev, llm
├── .env.example
├── .github/workflows/ci.yml      ruff + mypy; pytest on Python 3.10–3.14; example smoke tests
├── docs/
│   ├── vision.md                 project vision and scope
│   ├── architecture.md           11-layer design specification
│   └── assets/                   README dashboard images
├── src/muffin/
│   ├── agent.py  runtime.py  safety.py  rules.py
│   ├── memory.py  trace.py  llm_agent.py  providers.py
├── tests/                        test_runtime.py, test_param_rules.py, test_llm_agent.py,
│                                 test_safety.py, test_memory.py, test_trace.py, test_provider.py
├── examples/                     hello_agent.py, llm_agent.py
├── scripts/make_readme_assets.py regenerates docs/assets/ images
├── mathematics/                  Pillar 1 tracker
├── systems/                      Pillar 2 tracker
├── Physics_&_sim/                Pillar 3 tracker
├── cognitive-architecture/       Pillar 4 tracker
└── founder-intelligence/         Pillar 5 tracker and interview guide
```

---

## 19. Contributing

Read [CONTRIBUTING.md](../CONTRIBUTING.md). Open an issue before changing the safety layer or public API.

Engineering rules:
- Connect adjacent layers only.
- Keep safety outside agent control.
- Default deny; fail closed.
- Test every change, including blocked paths.
- Record new runtime behavior in the trace.
- Keep state changes compatible with checkpoint and rollback.
- Prefer the Python standard library.

---

## 20. Security, license, and author

**Security reports:** Do not open a public issue for a safety bypass. Contact the maintainer privately with steps to reproduce (see [CONTRIBUTING.md](../CONTRIBUTING.md)).

**Safe usage:** Use least-privilege credentials. Keep API keys and `.env` files out of git. Treat prompts, retrieved data, and tool output as untrusted. Require human approval for irreversible actions. Avoid logging secrets. Do not connect this prototype to critical systems.

**No warranty or safety guarantee** is implied by a policy, budget, trace, or kill switch.

**License:** [MIT](../LICENSE).

**Author:** **Yash Vardhan Singh (AVU)**, founder of MUFFIN.AI. GitHub: [@yashvardhansingh442-dev](https://github.com/yashvardhansingh442-dev).

---

## 21. References

Third-party sources checked in **October 2026**:

1. OWASP GenAI Security Project, *OWASP Top 10 for Agentic Applications for 2026* (Dec 2025). https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/
2. Cloud Security Alliance, research note on OWASP 2026 LLM Top 10 and ACS (Aug 2026). https://labs.cloudsecurityalliance.org/research/csa-research-note-owasp-genai-top10-2026-agent-control-stand/
3. Cycode, *OWASP Top 10 for Agentic Applications* (Jul 2026). https://cycode.com/blog/owasp-top-10-agentic-applications/
4. Beurer-Kellner et al., *Design Patterns for Securing LLM Agents against Prompt Injections* (2025). https://arxiv.org/pdf/2506.08837
5. Simon Willison, *The lethal trifecta for AI agents* (Jun 2025). https://simonw.substack.com/p/the-lethal-trifecta-for-ai-agents
6. Saltzer and Schroeder, *The Protection of Information in Computer Systems*, IEEE (1975).
7. Developers Digest, *Choosing an Agent Framework in Late 2026*. https://www.developersdigest.tech/blog/choosing-an-agent-framework-late-2026
8. Microsoft Open Source Blog, *Introducing the Agent Governance Toolkit* (Apr 2026). https://opensource.microsoft.com/blog/2026/04/02/introducing-the-agent-governance-toolkit/
9. OWASP, *Agent Control Standard (ACS)*. https://genai.owasp.org/resource/agent-control-standard-acs/ and https://github.com/Agent-Control-Standard/ACS
10. Pillar Security, *ACS v0.1.0* (May 2026). https://www.pillar.security/blog/standardizing-the-control-plane-for-ai-agents-pillars-role-in-acs-v0-1-0
11. Packer et al., *MemGPT* (arXiv 2310.08560); overview: https://forkast.news/glossary/agent-memory/
12. OpenTelemetry GenAI semantic conventions: https://github.com/open-telemetry/semantic-conventions-genai and https://www.dash0.com/knowledge/opentelemetry-genai-semantic-conventions-explained
13. Cloud Security Alliance, *NIST's AI Agent Standards Initiative*. https://labs.cloudsecurityalliance.org/research/csa-research-note-nist-ai-agent-standards-regulatory-framewo/
14. Elevate Consult, *EU AI Act Timeline* (2026). https://elevateconsult.com/insights/eu-ai-act-timeline-2026-deadlines/
15. Debenedetti et al., *Defeating Prompt Injections by Design* (CaMeL) and AgentDojo (NeurIPS 2024).
16. LangChain, *Durable execution* (LangGraph docs). https://docs.langchain.com/oss/python/langgraph/durable-execution

---

<div align="center">*Build deliberately. Measure honestly. Make safety inspectable.*</div>
