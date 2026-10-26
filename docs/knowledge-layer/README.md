# Knowledge layer — status, assessment and roadmap

**This is an illustrative mockup, not production code.** It is shared on a dedicated branch so the workbench's maintainers and their agents can see it, run it, and decide what to build for real. As of 2026-10-26 it is merged with `main` at `e490eb1f`, and its 28 tests pass (`tests/test_knowledge_layer.py`).

Design: [`docs/superpowers/specs/2026-10-02-knowledge-layer-design.md`](../superpowers/specs/2026-10-02-knowledge-layer-design.md). This page supersedes that document's §6 where they differ. Evidence and claim skills: [`skills/`](skills/README.md).

## What it is

The layer has three parts.

- **A workspace store.** `<workspace>/mira/` holds JSON-LD records in the [MIRA](https://purl.org/mira-science/mira) vocabulary:
  - a pinned copy of a model specification and its discourse graph
  - a board read as structure
  - a **local discourse graph** that agents and people write to
- **A write gate.** Writes go propose → scratch → shared candidate → accepted or rejected by a person, with every transaction logged.
- **Four pages:** Graph (claims with support levels, evidence, requests, review queue), Spec (inputs, readouts, decisions, stages, lint), Canvas (the board joined to the store) and MIRA store (records, accounts, transactions, API).

The worked example is the v1 basement-membrane specification from the AICS lumenoid collaboration.

## How to tell what is real

- **Python modules:** each module's docstring opens with a `STATUS` block (Works · Stand-in · Local only). Each stand-in in the code carries a `MOCKUP:` comment.
- **Pages:** each page opens with a strip listing what on that page works, what is illustrative, and what only works locally.
- **Buttons:** a dashed button tagged **mockup** only names the route it would call.
- **Records:** a record chipped **staged for the mockup** was written by a script standing in for an agent.
- **API:** the MIRA store page lists every route as *live* or *designed, not built*.

## Files

| Path | What |
|---|---|
| `vivarium_workbench/lib/mira_store.py` | Read side: loads `mira/`, merges overlays, indexes nodes and relations, computes support levels |
| `vivarium_workbench/lib/mira_writes.py` | Write side: propose / submit / revise / promote / write one node; batch checks V1–V7; hash-chained `tx.jsonl` |
| `vivarium_workbench/lib/knowledge_views.py` | Page payloads, spec lint L1–L9, API table |
| `vivarium_workbench/lib/tldraw_board.py` | Reads an offline `.tldraw` board as structure |
| `vivarium_workbench/lib/mira_validate.py` | MIRA SHACL run with results sorted into known defect / declared extension / unexpected |
| `vivarium_workbench/static/knowledge.{js,css}`, `templates/index.html.j2` | The four pages and their rail section |
| `vivarium_workbench/api/app.py` | `/api/knowledge/*`, `/api/mira/*`, `/api/dg/*` routes (tag "Knowledge layer (mockup)") |
| `vivarium_workbench/lib/ai_tools.py` | One line: the in-app assistant cannot call `POST /api/mira/promote` |
| `scripts/seed_knowledge_demo.py` | Builds a `mira/` store from pulls saved as files (stands in for the designed Pin route) |
| `scripts/replay_agent_script.py` | Replays a scripted multi-agent session through the real routes (stands in for agents) |
| `tests/test_knowledge_layer.py` | 28 tests against a synthetic store; no real data |

No real workspace data is in this repository. The demo store was built from files kept elsewhere, and its figures and board images are git-ignored.

## Assessment: what works, what is a stand-in, what is local only

| Feature | State | Why it only works locally today | What making it real takes |
|---|---|---|---|
| Store read side + Graph page | **Works** (tested) | Reads the workspace's `mira/` folder, which the workspace template does not create | Add `mira/` to the template; run the tests in CI |
| Propose → scratch → shared → accept/reject; hash-chained log; stale-write refusal | **Works** (tested; real writes) | One server's file lock. Two servers on one workspace are kept apart only by `expected_head`. Accounts are self-declared; "only a person can accept" checks a declared account kind | Real sign-in (the workbench's GitHub login); a store that handles several writers; a rule for who may accept |
| Agents writing records | **Mockup** | The demo agents are a replayed script, and the viva-lumenoid records were written by scripts run from an agent session. No workbench agent calls these routes | A tool surface (MCP) over the routes, plus skills that propose results from a finished study's `findings` |
| Spec page (inputs and roles, readouts and comparators, decision register, lint) | **Works** over pinned data | The spec is a Roam export pinned by hand; bindings live in a hand-written `mira/bindings.yaml` | Feed the workbench's Open decisions instead of a parallel register; move bindings into `study.yaml`; apply accepted binding requests automatically |
| Pull from Roam (spec, evidence, board) | **Mockup** | Pulled in an agent session with Roam access and saved as files; staleness checked by hand | A Roam client in the server (graph token) or a `pin` command; a scheduled staleness check |
| Push accepted records to Roam | **Designed, not built** | — | Write candidate blocks in the graph's node grammar, record their ids, handle conflicts |
| Evidence cards with figure panels | **Works** | Figures are downloaded PNGs in git-ignored `assets/`; Roam file URLs need a token | Decide where figures live (commit, LFS or fetch); check figure licensing |
| Support levels (untested · opposed · mixed · contested · solid · weak) | **Works** | — | One vocabulary with the workbench's `verdict` + `confidence` + `evidence_tier` |
| Canvas page (offline tldraw board + Roam canvas) | **Works** over pinned data | The `.tldraw` file is read once from one person's disk; images are cached locally | Decide which board is the source of truth and how it syncs |
| `addresses` relation (claim/hypothesis → question) | **Works** locally | Not in the Roam graph's relation configuration | Add it upstream, or write it as "Informs" on push |
| MIRA schema validation | **Partial** | Plain-Python checks on every write; full SHACL only at seed time; `pyshacl` is not a dependency; MIRA's draft-0.1 shapes reject some valid data | Add `pyshacl`; report or fix the shape defects; validate in CI |
| Re-check findings when the model changes | **Missing** (here and in the workbench) | — | See roadmap item 2 |

## What the workbench already has — and where this should land

The layer was built beside the workbench, not on top of it. The workbench has since grown the same ideas in its own form, so the real work is alignment, not a merge. The merge itself had two small conflicts.

- **On `main` (0.4.x):**
  - study `findings` with a status and an evidence tier
  - `expert_questions`, and an *Open decisions* section (`executive.decisions_needed`)
  - a claim–evidence map and an evidence register in the investigation report
  - `claims.yaml` mappings made when a paper is added
  - audit grading
  - `followup_proposals` that seed child studies
  - stale-run detection by generation id
  - Its "stale finding" check means only that a next action was named but no study was seeded.
- **On `feat/knowledge-step`:**
  - `KnowledgeStep` derives an investigation knowledge store (Concepts and canonical Verdicts) from the study files, read-only, through `viva_superpowers.knowledge_store`
  - Argument and Narrative views (RFC-0005)
  - RFC-0006, which consolidates study fields onto six formal objects: one canonical `verdict` with `confidence` and `evidence_tier`, and the authored argument as a thin overlay over derived claims

**Proposed principle:** the derived knowledge store is the system of record for what studies found. This layer becomes the proposal and review layer on top of it:
- agents propose candidate hypotheses, studies and results there
- people accept a few
- accepted records feed `study.yaml` and the upstream discourse graph

It should not become a second register.

## Roadmap (proposed)

### 0 · Align before building

| This layer | Workbench object | Proposal |
|---|---|---|
| RES (one past-tense observation per plot panel, with a verdict) | study `findings` | A finding carries its figure panel and a statement-versus-panel verdict; results are proposed from findings, not written separately |
| HYP / CLM, and `addresses` | derived Claims (RFC-0005/0006) and their question | Candidate hypotheses are proposals over derived claims; `addresses` maps to the formal claim → question relation |
| Decision register (decided / open, with what would settle each) | `decisions_needed`, `expert_questions` | One register; the Spec page reads and writes the workbench's |
| Support levels | `verdict` + `confidence` + `evidence_tier` | One vocabulary; keep *opposed* (only opposing evidence) as distinct from *contested* (a real split) |
| `mira/bindings.yaml` | `study.yaml` | Bindings move into `study.yaml` (design §8 step 7); a binding change is a request a person accepts |

### 1 · From the 2026-10-26 meeting

1. **Candidate hypotheses and candidate studies, with a human picking step.** Agents propose many; the researcher picks a few. Eran put it as "we have 100 hypotheses and you're like, no, these 3", and said seeding new studies needed "a new vocabulary". The workbench has follow-up proposals per study, but nothing for hypotheses.
   - **Starting point here:** the propose → shared candidate → accept/reject gate and its review queue.
   - **To build:** candidate hypothesis and candidate study as first-class proposals, generated from findings and open questions; a picking view; an accepted study candidate seeds a study the way a follow-up proposal does.
2. **Re-check findings when the model changes.** When a later study changes the model, findings from earlier studies can stop being true, so they have to be re-run. The workbench already flags a *run* as stale when the model has moved on since it ran. Nothing yet marks a *finding or claim* as needing a re-check when a study it builds on changes. We just hit this: Eran retracted `bm-v2`'s "7→11 Pa" result after correcting the model, and a spec binding note in this layer still cited it.
   - **To build:** each finding (and each result, claim or binding note that cites it) records the model generation it came from. When a parent study's model changes, those dependents are flagged for re-check — the same signal as a stale run, one level up. Re-checked or withdrawn findings propagate to the claims they support.
3. **Evidence checks fed back to agents.** Eran wants the evidence-candidates checks and the schema validator in the workbench's audit tools: past-tense findings, one observation per plot panel, source attached. The meeting's action item was to share them on GitHub, which [`skills/`](skills/README.md) now does.
   - **To build:** the mechanical checks (`lint_candidates.py`) as an audit check over study findings; the statement-versus-panel judgement as an agent step whose verdict is stored on the finding; MIRA SHACL validation (`lib/mira_validate.py`) in CI and on write.

### 2 · Make the stand-ins real

- **Identity:** sign-in through the workbench's GitHub login. Accept and reject only by a signed-in person; agents get their own accounts.
- **Store:** a backend that handles several writers and several servers, keeping the batch checks and the tamper-evident log.
- **Agent surface:** an MCP tool surface over search, read, propose and log, so workbench agents and outside agents use one contract.
- **Pull and push:** pin a Roam subtree and a board from inside the workbench, with a scheduled staleness check. Push accepted candidates back as candidate blocks.
- **Assets:** a home for figure panels and board images, with their licensing recorded.
- **Bindings:** apply an accepted binding request to `study.yaml` automatically.

### 3 · Pages

- The Spec page's decision register reads the workbench's Open decisions.
- Evidence cards join the claim–evidence map.
- The Graph page becomes the review queue for candidate hypotheses and studies (item 1).
- The Canvas page waits on deciding the board's source of truth.

## Known issues

- Spec lint L1 fires when a readout that calibrates the model (for example the remodelling time) is also used for a reproduction test. Comparing against the paper's own simulation is arguably not a validation; the rule may need a reproduction exception.
- The pinned specification and board are dated (pinned 2026-09-30); nothing re-checks them.
- `lint_candidates.py` false-fails internal sources whose titles contain spaces (see [`skills/README.md`](skills/README.md)).

## Trying it

The tests need no data:

```bash
pytest tests/test_knowledge_layer.py
```

The pages need a workspace with a `mira/` folder; without one they show an empty state. `scripts/seed_knowledge_demo.py --help` lists the inputs a store is built from (a MIRA JSON-LD export of a specification, a demo directory, and optionally a `.tldraw` board and a MIRA schema checkout). Those inputs are not in this repository.
