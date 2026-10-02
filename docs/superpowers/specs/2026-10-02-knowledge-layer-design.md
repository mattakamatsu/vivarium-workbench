# Knowledge layer: discourse graph, model specification, canvas, and a shared MIRA store

**Status:** design + clickable mockups on branch `akamatsu/knowledge-layer-mockups`. Not for merge as is.
**Author:** Matt Akamatsu (with Claude Code), 2026-10-02.
**Worked example throughout:** the v1 basement-membrane model of the AICS lumenoid collaboration (investigation `basement-membrane` in the `viva-smoldyn` workspace).

## 1. Problem

The workbench is built around studies: a question, a composite, runs, a verdict. Four things a model is built *from* live outside it, and today they reach it only as uploaded files and free-text strings:

| asset | where it lives | what the workbench sees today |
|---|---|---|
| **Discourse graph**: questions, claims, evidence, requests, and the typed relations between them | Roam graph AICS-Lumenoids; readable through the Discourse Graphs MCP server or its database API | nothing; `key_assumptions` and `hypothesis` are strings |
| **Model specification**: inputs with values and sources, readouts with comparators, a decision register, stages | block `7sTl8u5Ay` in the same graph; exported as Markdown and as MIRA JSON-LD | a Markdown file under Resources that expert search cannot read |
| **Canvas**: the tldraw board where the diagram and the graph nodes sit together | `Canvas/Lumenoid modeling`; six nested pages | a flat 8.6 MB SVG stored as a "dataset" |
| **A shared record of what agents learned** | nowhere | each agent re-reads files; the finding → evidence → decision → conclusion chain stays inside one study |

Consequences we hit while running the basement-membrane spec through the workbench: a parameter has a value but no role (input, calibrated, swept, readout), so nothing stops a calibration target being reused as a validation test; a result that rests on an undecided choice looks final; a request to the experimental team is an "expert question" string that blocks nothing; and a study verdict never returns to the graph that motivated it.

## 2. Design in one paragraph

Add one new store and three views of it. The store is a **MIRA graph kept in the workspace** (`mira/`), written only through an API, validated at the boundary, and logged per transaction, so that every agent and every person working on the workspace reads and writes the same typed record. The **Graph**, **Spec** and **Canvas** pages are views over that store. The discourse graph is mirrored into it by an explicit pin; workbench findings are proposed into it as candidates; a person promotes candidates; promoted records are pushed back to the graph. Studies stop holding strings and start holding ids.

```
  Roam discourse graph ──pin/pull──▶ ┌──────────────────────────┐ ◀──propose── workbench agents
  (MCP or DG database API)           │  MIRA store (workspace)  │              (viva-* skills)
  tldraw board ─────────pin────────▶ │  imported · local · tx   │ ◀──promote── people
  Zotero / PDFs ────────cite───────▶ └───────────┬──────────────┘
                 ◀──push promoted candidates──── │
                                   ┌─────────────┼─────────────┐
                                 Graph          Spec         Canvas        (+ MIRA store page)
```

## 3. Approaches considered

**A. Reference only.** Studies cite Roam uids (`cites: [roam:1MZ6CzCXM]`); the workbench resolves them live through the MCP server at render time. Cheapest. But it does not work offline or in the published read-only bundle, gives agents nothing shared to write to, validates nothing, and leaves no record of which graph state a run rested on.

**B. Workspace-local MIRA store as the hub (recommended).** The graph is mirrored into the workspace at a pinned state; local records sit beside it; pages are views; sync is explicit. Git already versions the workspace, so the audit trail and the published bundle come for free. Agents share through one API. Cost: a mirror can go stale, so staleness has to be shown (§5.1).

**C. External shared database first.** The Discourse Graphs team's database or a MIRA KOI node as the only store. This is the right home once several workspaces share one graph, but it depends on infrastructure outside this repo and on write throughput that has not been shown at agent scale. Kept as a later backend behind B's API (§4.6).

## 4. The MIRA store

### 4.1 Vocabulary

Records are JSON-LD in the [MIRA](https://mira.science/schema/) vocabulary (`http://purl.org/mira-science/mira#`, draft 0.1), following the instance pattern of MIRA's `sampleData.json`:

- a platform node type is a `NodeSchema` that is `subClassOf` a MIRA class; a node is typed by both (`["roam:J6i-TzAHI", "Claim"]`), so a Roam claim candidate and a formal claim stay distinguishable while both remain plain MIRA Claims;
- relations are reified: a relation is its own record with `source`, `destination`, creator and timestamps;
- long text is a `description` holding a sioc `Item` with `format` and `content`.

Three namespaces sit on top of MIRA:

| prefix | IRI | holds |
|---|---|---|
| `roam:` | the graph's page URL prefix | every mirrored page and block; each id opens in Roam |
| `spec:` | `urn:aics-lumenoids:bm-spec#` | what a model specification needs and MIRA lacks: `ModelCard`, `ModelInput`, `Readout`, `Comparator`, `Stage`, `DecidedChoice`, `OpenChoice` (already used by our JSON-LD export) |
| `wb:` | `urn:vivarium-workbench:knowledge#` | workbench-side terms: `supportTier`, `role`, `boundTo`, `candidateStatus`, `Agent` activity records, `demo` |

`spec:` should become a workbench-owned profile (`wb:`) once a second model uses it. Scoring terms (`supportTier`, per-relation weight) are extensions beyond MIRA and stay local.

### 4.2 Layout on disk

```
<workspace>/mira/
  context.jsonld            pinned copy of the MIRA context + local terms
  shapes/mira.shacl         pinned MIRA shapes;  shapes/profile.shacl  local shapes
  graph/imported/<source>.jsonld   read-only mirror of one external graph at one pin
  graph/local.jsonld        records created in the workbench (candidates, relations, requests)
  canvas/<board>.json       board structure: pages, shapes with node ids and positions, relations
  bindings.yaml             spec item ↔ study field ↔ engine representation (hand-curated)
  pins.json                 for each source: what was pinned, when, by whom, content hash
  tx.jsonl                  append-only transaction log
  validation.json           last validation report
```

The directory resolves through the workspace `layout:` map (key `mira`) like every other workspace directory; that key needs adding to `viva-workspace`'s `LAYOUT_KEYS`. Until then the mockup reads `layout.mira` itself and defaults to `mira/`.

`imported/` is never edited in place: a pull replaces the file and records a new pin. Everything the workbench or its agents assert goes to `local.jsonld`. That split is what makes "what did we add, and what did we take from the graph" a one-line question.

### 4.3 API (the only way in)

| route | who | does |
|---|---|---|
| `GET /api/mira/summary` | all | counts by class and by writer, named graphs, pins, validation buckets |
| `GET /api/mira/nodes?class=&q=&graph=` | all | list records |
| `GET /api/mira/node?id=` | all | one record, its relations in both directions, its bindings |
| `GET /api/mira/tx?since=` | all | transaction log |
| `POST /api/mira/propose` | agents, people | validate a batch of records, write them to `local.jsonld` as **candidates**, append a transaction, commit |
| `POST /api/mira/promote` | people only | candidate → accepted (or rejected); recorded as a transaction by a human account |
| `POST /api/mira/pin` | people, importer agent | pull a source at its current state, replace its mirror, record the pin |
| `POST /api/mira/push` | people only | write promoted candidates to the source graph as candidate nodes; record the returned uids |

Views get their own read routes (`/api/knowledge/graph`, `/spec`, `/canvas`) so page logic stays in `lib/`, not in the browser.

### 4.4 The contract between agents

"Kept between workbench agents" means the store is how agents hand work to each other, instead of each one re-reading files and re-deriving context:

1. **Read before acting.** An agent asks the store, not the prose: "which claims does `MP` rest on, and what tier are they" is one `GET`.
2. **Write through `propose` only.** No agent edits `mira/` files. A proposal is a batch of MIRA records.
3. **Every write is attributed.** Each record carries `creator` (a `UserAccount`: one per agent role, one per person) and `prov:wasGeneratedBy` (an activity record naming the skill, session, study and run). The transaction row repeats these and adds a hash of the inputs the agent read.
4. **Agents propose; people dispose.** Agent records land as candidates. Promotion is a human transaction. This is the same candidate → formal gate the graph already uses, moved one step upstream.
5. **Reject at the boundary.** A batch that fails validation is refused whole, with the failing shapes returned, so a bad record never needs cleaning up later.

Agent roles assumed by the mockup (one account each): `spec-importer` (pin and mirror), `study-author` (binds spec items to study fields), `run-reporter` (turns a study verdict into a result candidate), `citation-checker` (pins a page and quote to a source). These map onto existing `viva-*` skills; none is new machinery.

### 4.5 Validation

Two layers, run on every `propose` and on demand:

- **MIRA shapes** (`mira.shacl`). Draft 0.1's generated shapes reject valid data in four known ways (closed `sioc:Item` without `po:contains`; a spurious `sh:in` on `sourceDocument`, `supports`, `opposes`, `addresses` and others; a closed, empty `prov:Activity` so no Study can carry a title; `describesActivity` on a document that is also an Item). The validator buckets results into *known MIRA defect*, *declared extension* and *unexpected*, and fails only on *unexpected*. The buckets shrink as MIRA fixes land.
- **Profile shapes** (`profile.shacl`). What the workbench itself requires: a relation has exactly one source and one destination that resolve; a result candidate names its study and its run; a model input names a role.

### 4.6 Concurrency and backends

The server is the single writer. `propose` carries `expected_head` (the hash of the last transaction it saw); a mismatch returns 409 and the agent re-reads. The log is append-only, so two agents never overwrite each other and the order of assertions is recoverable.

The store sits behind a small interface (`load`, `propose`, `promote`, `log`). The workspace-file backend is the default. A remote backend (the Discourse Graphs database, or a MIRA KOI node) can replace it when several workspaces need one store; the API and the pages do not change.

### 4.7 How workbench objects map to MIRA

| workbench | MIRA | note |
|---|---|---|
| investigation | `Question` | its question text |
| study | `Study` | `follows` a `Protocol` (the composite and variant design) |
| run (a row of `runs.db`) | dataset entity | the `observationBase` of the result |
| finding | `Evidence` (result candidate) | `observationOriginActivity` → the study |
| evidence (accepted / rejected) | reified `supports` / `opposes` | status on the relation |
| decision | the human transaction that promotes the relation | who, when |
| conclusion | `Claim` with a status | publish gate unchanged |
| `hypothesis` (string) | `Claim` | the claim the study tests |
| `key_assumptions[]` (strings) | ids of `Claim`s | the claims the study rests on |
| `model_settings[]` | `spec:ModelInput`, grounded in `Claim`s | adds role and provenance |
| `readouts[]`, `behavior_tests[]` | `spec:Readout` + `spec:Comparator` | adds reportability |
| `implementation_requirements[]`, `expert_questions[]` | `Request`, `Question` | become blockers |
| `inputs.references` | `SourceDocument` | |

The existing finding → evidence → decision → conclusion chain is kept. It gains ids at both ends: what a study rests on, and where its verdict goes.

## 5. The pages

A new rail section, **Knowledge**, with four pages. All four share one node drawer: click any node anywhere and see its type, text, relations in both directions, sources, what it is bound to, who wrote it, and a link to open it in Roam.

### 5.1 Graph

The discourse graph as the model sees it.

- **Source bar.** Which graph, the pin time, and whether the graph has changed since the pin. *Pull* re-mirrors.
- **Assumption health.** Every claim gets an ordinal support tier computed from the relations: `solid`, `mixed`, `weak`, `untested`, `contested`. The bar shows the distribution, e.g. "of 13 claims: 3 solid, 5 weak, 5 untested". The rubric is deliberately simple and owned by people (§7).
- **Claims, Evidence, Questions.** Tables with tier, formal-or-candidate, evidence counts, distinct sources, and what each is bound to (which spec input, which study).
- **Backlog.** Requests, ranked by what they block.
- **Write-back queue.** Result candidates produced by studies, each with its proposed `supports` / `opposes` / `informs` relation, the run it came from, and its chart. *Promote* accepts it locally; *Push to graph* writes it to Roam as a `#res-candidate` block. Formalizing it there stays a human act.

**Tier rubric v0** (counts only; evidence centrality is not in the export yet):

| tier | rule |
|---|---|
| untested | no supporting or opposing relation |
| weak | supported from one source document only |
| solid | supported from two or more distinct source documents, nothing opposing |
| mixed | support outweighs opposition by more than two to one |
| contested | support and opposition both present, neither dominant; flagged for a person, never averaged |

### 5.2 Spec

The model specification as a set of commitments that can be checked.

- **Inputs ledger.** One row per model input: value, **role** (input, calibrated, swept), status (grounded / open choice / waiting on a request), the claims it rests on with their tiers, the evidence and sources behind those, and the study field it is bound to.
- **Readouts.** What is measured, the comparator(s) with their evidence and source, the readout's **role** (validation or calibration), and whether it is **reportable** yet (the modulus is not reportable in pascals until the energy scale is decided).
- **Decisions.** The register: decided choices (date, who, basis) and open ones (what would settle them, the recommendation), each listing the inputs, readouts and studies that depend on it.
- **Requests.** Build and data requests, what each would settle, and what each blocks.
- **Stages → studies.** Each stage of the build, the study or studies that implement it, their status, and the gate between stages.
- **Engines.** How each engine represents the same spec item, and what each cannot represent.

**Lint.** Rules taken from the basement-membrane spec, each a pure function of the store:

| id | rule | severity |
|---|---|---|
| L1 | a readout used for calibration is not also a validation test | error |
| L2 | a quantity declared as a readout is not also set as an input | error |
| L3 | an input waiting on data names the request that would supply it | error |
| L4 | an input has at least one grounding claim or an open choice explaining why not | error |
| L5 | every grounding source has a pinned page and quote | strict only |
| L6 | a readout that depends on an open choice is marked provisional | warning |
| L7 | an input rests on a claim whose tier is `weak` or `untested` | warning |
| L8 | a stage has a study bound to it | warning |
| L9 | every reference resolves to a record in the pinned store | warning |

**Draft and strict.** In *draft* mode lint shows gaps and blocks nothing; that is right for an exploratory study such as the particle-assembly analog. In *strict* mode a study cannot be marked final while an error stands. The mode is per investigation.

### 5.3 Canvas

The board, read as structure instead of a picture.

- **Pages.** The tldraw board's nested pages become a breadcrumb (`Whole Lumenoid ▸ Basement membrane ▸ has: geometrical structure (porosity)`); a portal shape opens its sub-page.
- **Two renderings of one page.** *Diagram* lays live hotspots over the exported drawing, so the hand-drawn sketch stays the picture. *Structure* draws the same page from shape records alone: node cards, candidate blocks, annotation boxes, section labels, and typed relation arrows. Both use the board's own coordinates, so they register exactly.
- **Live status.** Colour by node type, by support tier, or by spec binding. A claim on the board shows its tier; a request shows what it blocks; a node bound to a model input shows the input's value.
- **Click through.** Any shape opens the shared node drawer; from there, the spec row or the study.

A board is pinned like a graph source: `canvas/<board>.json` records shapes, positions, node ids and relations. Board-only notes (text and boxes that are not graph nodes) are kept, because on this board they carry proposals and answers.

### 5.4 MIRA store

The store itself, for trust and debugging: counts by class and by writer; the named graphs and their pins; the validation buckets; the transaction log (who wrote what, when, from which activity); the agent accounts; a record browser that shows the raw JSON-LD; and the API surface.

### 5.5 Touchpoints on existing pages (designed, not mocked)

- **Study page.** A *Grounding* strip: the claims this study rests on with their tiers, the open choices it depends on (which make its verdict provisional), and a *Propose result* action that fills the write-back queue.
- **Resources.** References resolve to `SourceDocument` records; uploading a dataset tagged to a request marks the request satisfiable and flags dependent studies stale.
- **Investigation graph.** Study nodes gain edges to the questions and claims they address.
- **Published bundle.** The four pages render from exported JSON like the rest; write actions are hidden.

## 6. What the mockups do, and what they fake

| | real in this branch | faked |
|---|---|---|
| store | loads `mira/` JSON-LD; indexes nodes and reified relations; computes tiers, lint, bindings, canvas joins | no `propose`, `promote`, `pin`, `push` routes; buttons say what they would call |
| data | the basement-membrane MIRA export (231 records), the board read through the Discourse Graphs MCP server (6 pages, 23 graph nodes, 35 blocks), a real SHACL run (229 results, 0 unexpected) | the transaction log, the agent accounts, the result candidates in the write-back queue (marked `wb:demo`) |
| graph sync | pin time read from the export; one staleness check run by hand (a single datalog query for blocks under the root edited after the pin: 0 on 2026-10-02) | the *Pull* and *Re-read board* buttons |
| provenance | evidence and source documents from the graph | page and quote pins: none exist yet, so L5 fires honestly |
| studies | the existing `collagen-iv-assembly` study is bound to stage 1 as an analog | the four stage studies are not built |

Demo data stays in the workspace, not in this repository. `scripts/seed_knowledge_demo.py` builds `mira/` from the export, the board read and the validator.

## 7. Human gates

Unchanged in spirit from the graph's own practice; the store makes each one a recorded transaction: promoting a candidate; setting or revising the tier rubric; adjudicating a `contested` claim; binding a claim to a model input; deciding an open choice; pushing to the graph; marking a study final in strict mode.

## 8. Build order

1. **Store, read side.** Loader, index, tiers, the four read routes, the pages. (This branch, as mockups.)
2. **Pin.** Import from the graph through the MCP server or the database API; the board through `canvas_read`. Staleness check.
3. **Propose and promote.** The write routes, SHACL at the boundary, the transaction log, agent accounts.
4. **Bind studies.** `study.yaml` fields accept ids; the study page gets the Grounding strip; lint runs on save; strict mode gates "final".
5. **Push.** Promoted result candidates written to the graph; uids recorded.
6. **Remote backend.** When a second workspace needs the same store.

## 9. Testing

`tests/test_knowledge_layer.py`: unit tests on the pure functions (tier rubric, each lint rule, relation indexing, canvas join) against a small synthetic store written to a temporary directory, and route tests through FastAPI's test client with the workspace dependency overridden. No test depends on the basement-membrane data.

## 10. Open questions

- **For the workbench:** should `mira/` be one file per record, for cleaner merges when two branches both add candidates? Should `investigation-contracts` own the `wb:` vocabulary, since it already owns the chain's node types?
- **For the graph side:** can the Discourse Graphs database take agent-scale writes? ("Changed since" is cheap against Roam itself: one datalog query over `:block/parents` and `:edit/time`.) Evidence centrality is not exported; with it the rubric can weight.
- **For MIRA:** the four shape defects above; no term for a decision, a model input, a comparator, or a candidate status; `Protocol` is labelled "Request".
- **Scope:** one store per workspace now. A model that spans workspaces (a LAMMPS workspace and a Smoldyn one for the same spec) needs either a shared remote store or one store importing another's graph by pin.
