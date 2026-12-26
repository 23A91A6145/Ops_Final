# Day 1 conclusion

This table closes the Day-1 generation pass. "Need" means input still needed from the user. "Provide" means what this generation delivered. "Modify/adjust" means the next change needed before or during PART_02.

| Dimension | What | Where | How | Expectation | Need from you | I will provide | Develop | Input | Modify / adjust |
|---|---|---|---|---|---|---|---|---|---|
| Product | Clear AMO/Ops definition | `PRD.md` | Personas, JTBD, journeys, metrics, non-goals | Honest early-stage scope | Confirm personas and deadline | Product contract | v0.1 scope | User overrides | Narrow or expand scope |
| Technical spec | Buildable contract | `SPEC.md` | FR/NFR, API, config, data model, agents | Unambiguous Day-2 modules | Confirm priorities | Module boundaries | Gateway, quota, router, handoff | Module list | Renumber or reprioritise FRs |
| Agent rules | Safe one-module workflow | `AGENTS.md` | Commands, rules, output format | No secrets, tests first | Confirm rule changes | Coding policy | Prompt discipline | Corrections | Tighten for your workflow |
| Research | Cited evidence | `docs/research/` | Official docs, papers, dated findings | Limits treated as data | Verify account-specific limits | Source-backed findings | Provider facts and gap | URLs/limits | Refresh `verified_on` |
| OpenCode | Version-aware setup | `docs/research/opencode_integration.md`, `opencode*.example` | Legacy and v2 config examples | Live test before adoption | Account and free models | Both config shapes | Config gate | Version/model IDs | Replace UNKNOWN with tested values |
| Repo | Production skeleton | `/home/cherry/Ops/ops` | Git init, CI, pre-commit, package layout | Green checks | Approve path/licence | CI and hooks | Python package | Repo preferences | Rename or move repo |
| CLI | Working version command | `src/ops/cli/main.py` | `argparse`, smoke tests | `ops --version` works | None | `0.1.0.dev1` | More commands later | Command names | Add subcommands in PART_02 |
| Data Hub | Provenance schema | `data_hub/schema.sql` | SQLite tables and indexes | Every datum traceable | Source preferences | Schema and rules | Collectors | Source list | Add tables as needed |
| Business | Open-core plan | `docs/business/` | One paragraph, roadmap, risks | Adoption before revenue | Business constraints | Honest model | Pro features later | Pricing input | Revise roadmap |
| Decisions | ADR trail | `DECISIONS.md` | 14 explicit decisions | Reversible with reason | Overrides | Rationale | Future ADRs | Corrections | Supersede ADRs |
| Testing | Green baseline | `docs/daily_log.md` | pytest, ruff, mypy, pre-commit | Repeatable checks | None | Passing results | More tests each part | Failures | Fix in later parts |
| Stall handling | Log ready | `docs/stall_log.md` | Two-model test matrix | Real switch evidence | Two free models and keys | Test structure | Rotation logic | Attempt records | Fill results after live test |
| Day-2 handoff | Inputs prepared | `inputs/day02_inputs.md` | Readiness table and prompts | Start gateway next | Provider readiness | Prompt and tool examples | Adapters | Local model name | Replace unknowns |

## Final statement

Day 1 is generated and locally green for code quality. It is not a production release and does not claim live free-model validation. The next step is PART_02 implementation, with the missing user inputs filled or explicitly kept as UNKNOWN.
