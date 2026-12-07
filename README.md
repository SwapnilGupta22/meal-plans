# Council Multi-Agent Decision Framework

A small OpenCode multi-agent framework for making non-trivial decisions with an independent 3-judge council and a chair who synthesizes the final ruling.

## Agents

- `council-chair` (primary): Frames the decision packet, convenes the judges in parallel, compares verdicts, runs a focused rebuttal only when needed, and issues the final ruling.
- `council/feasibility` (subagent): Evaluates technical/practical feasibility, effort, dependencies, sequencing, reversibility, and operational fit.
- `council/risk` (subagent): Evaluates failure modes, security/safety/privacy/data integrity, reliability, blast radius/rollback, unknowns, and hard blockers.
- `council/value` (subagent): Evaluates user/problem fit, impact vs. effort, scope discipline, and measurable success criteria.

## How it works

1. **Frame the decision packet** – the chair clarifies the decision, constraints, options (including "do nothing" when relevant), success criteria, evidence, and missing evidence.
2. **Independent round (parallel)** – the chair sends the identical packet to all 3 judges as separate subagent runs with fresh context. Judges do not see each other's outputs.
3. **Compare** – the chair identifies consensus, disagreements, hard blockers, and key uncertainties, separating evidence from assumptions.
4. **Rebuttal (only if needed)** – if there is a material conflict or a hard blocker, the chair runs one follow-up round with only the conflicted judge(s), quoting the specific disagreement to rebut/resolve.
5. **Final ruling** – the chair synthesizes a decision, preserves dissent, and lists conditions/next steps.

## Usage

Start OpenCode in this directory and select the `council-chair` agent (or set it as default in `opencode.jsonc`), then describe the decision:

```text
Use council-chair. Decision: Should we migrate our job queue from cron scripts to a managed queue service?
Context: ...
Options: ...
```

Or ask the default agent to delegate:

```text
Use the council-chair agent to evaluate this decision: <your decision>
```

## Design notes

- **Independence:** judges run as separate subagents (fresh context) and receive the same packet.
- **Evidence over opinion:** judges must cite evidence, label assumptions/unknowns, and never fabricate.
- **Safety:** any `HARD BLOCKER` blocks approval until resolved or explicitly accepted with mitigation.
- **Maturity:** prefer the smallest reversible option that meets the success criteria; make tradeoffs explicit.

## Files

- `opencode.jsonc` – project config (default agent, agent permissions wiring)
- `.opencode/agents/council-chair.md` – chair/orchestrator agent
- `.opencode/agents/council/feasibility.md` – feasibility judge
- `.opencode/agents/council/risk.md` – risk judge
- `.opencode/agents/council/value.md` – value judge
