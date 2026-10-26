# Knowledge layer: discourse graph, model specification, canvas, and a shared MIRA store

**Status:** design + illustrative mockups, shared on a dedicated review branch (2026-10-26). Not for merge as is. What works, what is a stand-in, what only works locally, and the proposed roadmap: [`docs/knowledge-layer/README.md`](../../knowledge-layer/README.md), which supersedes §6 below where they differ. Revised 2026-10-02 after the first review: the store now has a write side (the *local discourse graph*, §4.8), evidence carries its data artifact (§5.6), and the board is filled from an offline tldraw file (§5.3).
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
  grammar.json              the source graph's node types (name, abbreviation, colour, MIRA class)
                            and relation types (which node types each may join)
  shapes/mira.shacl         pinned MIRA shapes
  graph/imported/<source>.jsonld            read-only mirror of one upstream graph at one pin
  graph/imported/<source>-grounding.jsonld  an overlay on that mirror: figures and context for evidence
  graph/imported/board-<name>.jsonld        node boxes read from a tldraw board
  graph/local.jsonld        the shared local graph: candidates and what people accepted
  graph/spaces/<account>.jsonld             one scratch space per account
  canvas/<board>.json       board structure: pages, shapes with node ids and positions, relations
  assets/                   charts; figures/ and boards/ hold figure crops and board images,
                            remote.json maps figure ids to remote URLs (all three git-ignored)
  bindings.yaml             spec item ↔ study field ↔ engine representation (hand-curated)
  pins.json                 for each source: what was pinned, when, content hash
  tx.jsonl                  append-only, hash-chained transaction log
  validation.json           last SHACL report on the mirror
```

The directory resolves through the workspace `layout:` map (key `mira`) like every other workspace directory; that key needs adding to `viva-workspace`'s `LAYOUT_KEYS`. Until then the store reads `layout.mira` itself and defaults to `mira/`.

`imported/` is never edited in place: a pull replaces the file and records a new pin. Graphs that describe the same record merge by `@id`: an overlay adds statements to a mirrored node and the mirror's own values win a conflict. Everything the workbench or its agents assert goes to `local.jsonld` or a scratch space. That split is what makes "what did we add, and what did we take from the graph" a one-line question.

### 4.3 API (the only way in)

| route | who | does | built |
|---|---|---|---|
| `GET /api/mira/summary`, `/nodes`, `/node?id=` | all | counts, pins, validation, transactions; list records; one record with relations, bindings and evidence context | yes |
| `GET /api/dg/types` | all | the grammar: node types, colours, relation types | yes |
| `GET /api/dg/search?q=&type=&space=` | all | find discourse nodes across the mirror, the board, the shared graph and scratch spaces | yes |
| `GET /api/dg/log?since=` | all | transactions after a given one: what changed since an agent last read | yes |
| `POST /api/dg/write` | agents, people | write one node the way an agent thinks of it: type, text, source, study and run, what it bears on | yes |
| `POST /api/mira/propose` | agents, people | validate a batch of MIRA records and write it: as candidates in the shared graph, or freely in the actor's scratch space | yes |
| `POST /api/mira/revise` | the writer | change fields of a record you wrote: anything in your scratch space, or your undecided candidate | yes |
| `POST /api/mira/submit` | agents, people | move records from your scratch space into the shared graph as candidates | yes |
| `POST /api/mira/promote` | people only | accept or reject candidates | yes |
| `POST /api/mira/pin` | people, importer agent | pull a source at its current state, replace its mirror, record the pin | no |
| `POST /api/mira/push` | people only | write accepted candidates to the source graph as candidate nodes; record the returned uids | no |

A write body is `{actor, activity: {skill, session, study, run}, space, records, expected_head}`. The server stamps `creator`, `created`, `prov:wasGeneratedBy` (an activity record it writes alongside), `wb:space` and, in the shared graph, `wb:candidateStatus`; a writer that sends any of those is refused. Responses: 200 with the new head and the transaction; 409 `stale` with the current head; 422 `invalid` with one entry per failed check; 403 when an agent tries to decide.

Views have their own read routes (`/api/knowledge/graph`, `/spec`, `/canvas`, `/spaces`) so page logic stays in `lib/`, not in the browser.

### 4.4 The contract between agents

"Kept between workbench agents" means the store is how agents hand work to each other, instead of each one re-reading files and re-deriving context:

1. **Read before acting.** An agent asks the store, not the prose: "which claims does `MP` rest on, and what tier are they" is one `GET`. `GET /api/dg/log?since=<head>` tells it what others wrote since it last looked.
2. **Draft freely in your own space.** Each account has a scratch space. Writes and revisions there need no approval, are visible to every other agent, and do not count toward any claim's support.
3. **Submit what is ready.** `submit` moves records into the shared graph, where they are candidates. A direct `propose` to the shared graph does the same in one step.
4. **Every write is attributed.** Each record carries `creator` (a `UserAccount`: one per agent role, one per person) and `prov:wasGeneratedBy` (an activity record naming the skill, session, study and run).
5. **Agents propose; people dispose.** Accepting or rejecting a candidate is a person's transaction. This is the same candidate → formal gate the graph already uses, moved one step upstream.
6. **Reject at the boundary.** A batch that fails validation is refused whole, with the failing checks returned, so a bad record never needs cleaning up later. The refusal is logged.

Agent roles assumed by the mockup (one account each): `spec-importer` (pin and mirror), `study-author` (binds spec items to study fields, writes requests), `run-reporter` (turns a study verdict into a result candidate), `citation-checker` (checks sources and support). These map onto existing `viva-*` skills; none is new machinery.

### 4.5 Validation

Two layers.

- **Profile checks**, in plain Python, on every write (`lib/mira_writes.validate_batch`). They are what the workbench itself requires:

  | id | check |
  |---|---|
  | V1 | every record has an `@id` and an `@type`; the batch is not empty |
  | V2 | the actor is an account in the store; no stamped field is sent; only the writer revises, and only before a decision |
  | V3 | an id is not already taken |
  | V4 | a relation's source and destination, and a node's study, source and request target, resolve in the store or the batch |
  | V5 | a relation is one the graph's grammar allows between those two node types (`supports` runs from evidence or a result to a claim, not to a question) |
  | V6 | in the shared graph, a result names its study and run, and evidence names its source |
  | V7 | a node has a title and a type from the grammar |
  | W1 | (warning) a result should carry its plot |

- **MIRA shapes** (`mira.shacl`), on a pin and on demand. Draft 0.1's generated shapes reject valid data in known ways (closed `sioc:Item` without `po:contains`; a spurious `sh:in` on `sourceDocument`, `supports`, `opposes`, `addresses` and others; a closed, empty `prov:Activity` so no Study can carry a title; `describesActivity` on a document that is also an Item; `owl:sameAs` on closed shapes although the context defines it). The validator buckets results into *known MIRA defect*, *declared extension* and *unexpected*, and fails only on *unexpected*. When SHACL is run inside a write, the batch has to be validated together with the store, not alone: class checks on references (`follows` → a Protocol that lives in the mirror) otherwise fail.

### 4.6 Concurrency and backends

The server is the single writer; a lock serialises writes within it. Each transaction row carries `prev` and an `id` that is the hash of `prev` plus the row, so the log is a chain: `head` is the last id, a writer can pass `expected_head` and gets 409 when someone else wrote first, and an edited or dropped row is detectable (`verify_chain`). The order of assertions is recoverable from the log alone.

The store sits behind a small interface (`load`, `propose`, `revise`, `submit`, `promote`, `log`). The workspace-file backend is what exists. A remote backend (the Discourse Graphs database, or a MIRA KOI node) can replace it when several workspaces need one store; the API and the pages do not change.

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

### 4.8 The local discourse graph

We have no access to a discourse-graph database or a MIRA node from the workbench, so the store is its own: a discourse graph kept in the workspace. That turned out to be worth having on its own terms. An agent harness that can only read the upstream graph, and must ask a person before anything is written to it, cannot iterate; one with a local graph can draft, read what the others drafted, revise, and submit, with nothing reaching the shared scientific record until a person says so.

**Spaces.** Four kinds, by who writes and what a write means:

| space | file | who writes | what a record there means |
|---|---|---|---|
| mirror | `graph/imported/<source>*.jsonld` | a pin only | "the upstream graph said this at the pin" |
| board | `graph/imported/board-<name>.jsonld` | a pin only | "this box is on the board; it is not in the graph yet" |
| scratch | `graph/spaces/<account>.jsonld` | that account, freely | "a draft; do not rely on it" |
| shared | `graph/local.jsonld` | anyone, through validation | candidate → accepted or rejected by a person |

**Lifecycle.** `draft (scratch) → submit → candidate (shared) → accept | reject → push upstream`. Only the last step leaves the workspace, and it is not built.

**What reads see.** A search or a node read sees all four kinds and says which space a record is in. A claim's support tier counts relations in the mirror, the board and the shared graph (candidates included, rejected ones not), and ignores scratch spaces; `accepted_only` leaves candidates out, so "what would this claim's tier be if we accepted what the agents proposed" is the difference between two reads.

**The same grammar as upstream, plus one local relation.** `grammar.json` is copied from the upstream graph's configuration at pin time: node types with their title formats and colours, and which node types each relation may join. A node written locally is therefore already shaped for the graph it may be pushed to, and the relation check (V5) refuses locally what the graph would not accept. One entry is marked `local`: `addresses` (MIRA's own Claim → Question relation; here from a claim or hypothesis to a question, Lodestar goal or roadmap target). The upstream configuration has no stored relation for it; the graph writes it as an "Informs:" child block under the claim, which is how a push would write it. Added 2026-10-02 at Matt's decision, so a hypothesis a study proposes can say which question it answers.

**Demonstration.** `scripts/replay_agent_script.py` replays a scripted session of three agent accounts against the running API: a reporter drafts three results in its scratch space; an author reads them and drafts the request that would settle one; a checker's `supports` relation to a question is refused by the grammar; the reporter revises its draft and submits two results; the author submits its request; the checker writes against a stale head, is told to re-read, and writes again. Nine chained transactions result, one of them a refusal. The agents are a script; the calls, the validation and the log are real.

**Not yet.** An MCP surface over the same routes, so agents use the local graph with the tools they already use for the upstream one. Real identity for people (the mockup takes `git config user.name`). Deleting a draft. `pin` and `push`.

## 5. The pages

A new rail section, **Knowledge**, with four pages. All four share one node drawer: click any node anywhere and see its type, text, relations in both directions, sources, what it is bound to, who wrote it, and a link to open it in Roam. Node types are shown in the upstream graph's own colours, read from `grammar.json`.

### 5.1 Graph

The discourse graph as the model sees it.

- **Source bar.** Which graph, the pin time, and whether the graph has changed since the pin. *Pull* re-mirrors.
- **Assumption health.** Every claim gets an ordinal support tier computed from the relations: `solid`, `mixed`, `weak`, `untested`, `contested`, `opposed`. The bar shows the distribution, e.g. "of 13 claims: 3 solid, 5 weak, 5 untested". The rubric is deliberately simple and owned by people (§7).
- **Claims, Evidence, Questions.** Tables with tier, formal-or-candidate, evidence counts, distinct sources, and what each is bound to (which spec input, which study).
- **Backlog.** Requests, ranked by what they block.
- **Write-back queue.** Candidates in the shared local graph (results, requests, claims), each with its proposed relation, the run it came from, and its chart. *Accept* and *Reject* decide it locally; *Push to graph* would write an accepted one to Roam as a candidate block. Formalizing it there stays a human act.

**Tier rubric v0** (counts only; evidence centrality is not in the export yet). Checked in this order:

| tier | rule |
|---|---|
| untested | no supporting or opposing relation |
| opposed | opposed and not supported at all: the evidence so far is against the claim |
| mixed | opposed, with support more than twice the opposition |
| contested | supported and opposed, neither dominant: a two-sided split, flagged for a person, never averaged |
| solid | supported from two or more distinct source documents, nothing opposing |
| weak | supported from one source document only |

`opposed` was added on 2026-10-02 (Matt's decision): before it, a claim with only opposing evidence read as `contested`, which should mean a real split.

- **Scope.** A switch between the pinned graph (with what was accepted locally), the board, the shared local graph (candidates included), and all of them, so the health of the specification's own claims is not mixed with board candidates or with what agents have proposed.
- **Local graph.** The spaces of §4.8: who is drafting what, what is waiting, and the latest transactions with the state of the chain. *Accept* and *Reject* in the write-back queue are real writes by the person at the workbench; *Push to graph* is not built.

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

**Two sources for one board.** A Roam canvas is read through the Discourse Graphs MCP server (`canvas_read`); an offline tldraw file is read directly (`lib/tldraw_board.py`: a `.tldraw` file is a zip around a SQLite table of tldraw records). They are merged page by page: a page comes from the Roam canvas when it has shapes there, and pages the canvas leaves empty, or does not have, come from the offline file, keeping their nesting. Each page says where it came from. On the lumenoid board that fills 14 pages (Cells and its seven aspects, lumen and its two, three aspects of the whole lumenoid) and their images.

**Images.** Roam file URLs carry access tokens, so the images on the Roam canvas pages are downloaded once (Matt's go-ahead, 2026-10-03) and cached under `assets/boards/<board>/`, named by shape id, as figures are under `assets/figures/`; the canvas view serves the cached file and falls back to the remote URL only when there is none. The offline board's embedded images are written to the same place. Both directories and `remote.json` are git-ignored.

**Board nodes join the local graph.** A node box on the offline board carries its kind and a triage glyph (☐ candidate, ✅ to formalize, 🔗 already in the graph). Claim, hypothesis and issue boxes become candidate records; an evidence card already in the graph becomes a stub of that node, keyed by its graph uid, with the figure that sits inside the card; labelled `supports` arrows become reified relations. So a board claim has a support tier before it is ever formalized. Gap and warning boxes stay board-only shapes.

### 5.4 MIRA store

The store itself, for trust and debugging: counts by class and by writer; the named graphs and their pins; the validation buckets; the transaction log (who wrote what, when, from which activity); the agent accounts; a record browser that shows the raw JSON-LD; and the API surface.

### 5.5 Touchpoints on existing pages (designed, not mocked)

- **Study page.** A *Grounding* strip: the claims this study rests on with their tiers, the open choices it depends on (which make its verdict provisional), and a *Propose result* action that fills the write-back queue.
- **Resources.** References resolve to `SourceDocument` records; uploading a dataset tagged to a request marks the request satisfiable and flags dependent studies stale.
- **Investigation graph.** Study nodes gain edges to the questions and claims they address.
- **Published bundle.** The four pages render from exported JSON like the rest; write actions are hidden.

### 5.6 The evidence card

Opening a piece of evidence shows its **data artifact first**: the figure panel it was read from, or the chart of the run that produced it. Under it, the statement, and a short context:

| slot | from | example |
|---|---|---|
| where | figure reference and source | `Fig. 2 C–D · @alshaer2021sequence` |
| take-home | the node's "For the model" block | what the number does to the model |
| method | an explicit method block, else the leading clause of the statement (marked as such) | "By single-molecule AFM of mouse EHS collagen IV" |
| in the paper | what the panel shows | the caption-level description |
| caveats | blocks flagged as warnings | "measured in air, on mica" |

When there is no figure the card says why (paywalled with no open copy; free to read but not captured; the value is in the text, not a panel). In MIRA terms the figure is the evidence's `observationBase`: a `schema:ImageObject` that is part of the source document. The context fields are local (`wb:takeHome`, `wb:grounding`, `wb:caveat`); they come from an overlay graph built from the evidence nodes' own blocks, so nothing is written by hand. The evidence table shows the same figure as a thumbnail. Validation and attribution of evidence (who checked it, who made the panel) are out of scope here.

## 6. What is real, what is staged, and what we could not reach

| | real in this branch | staged or missing |
|---|---|---|
| store, read side | loads `mira/` JSON-LD; merges overlays; indexes nodes and reified relations; computes tiers, lint, bindings, canvas joins | |
| store, write side | `propose`, `revise`, `submit`, `promote`, `dg/write`; batch validation; hash-chained log; stale-write detection | `pin`, `push` |
| data | the basement-membrane MIRA export (231 records); 19 evidence nodes pulled from the graph with their blocks (12 have a figure, 13 figures); the Roam canvas read through the MCP server, its four images cached; the offline tldraw board (19 pages, 68 node boxes, 17 images); a SHACL run (229 results, 0 unexpected) | |
| agents | accounts in the store; every scripted call goes through the real API | the agents themselves are a script; their records are marked `wb:demo` |
| people | accept and reject are real writes | identity is `git config user.name` |
| graph sync | pin time read from the export; one staleness check run by hand (a single datalog query for blocks under the root edited after the pin: 0 on 2026-10-02) | the *Pull* and *Re-read board* buttons |
| provenance | figure reference and panel description per evidence node | page and quote pins: none exist yet, so L5 fires honestly |
| studies | the existing `collagen-iv-assembly` study is bound to stage 1 as an analog | the four stage studies are not built |

**What the workbench cannot reach, and the stand-in used.**

| not available | stand-in | consequence |
|---|---|---|
| a discourse-graph database or its API | the local discourse graph (§4.8), filled by pins | reads are as of the pin; nothing is written upstream |
| a MIRA database or KOI node | JSON-LD files in the workspace, validated with MIRA's own shapes | one workspace, one store |
| the upstream graph from inside the server | pulls made in a Claude Code session through the Roam and Discourse Graphs MCP servers, saved as files the seed script reads | a pin is a manual step |
| the figure files | downloaded once from the graph's file URLs (Matt's go-ahead, 2026-10-02) into `assets/figures/`, which wins over the remote URL in `assets/remote.json` (both git-ignored) | works offline; a new pin needs a new download |
| an agent harness | a replayed script of API calls | shows the contract, not agent behaviour |
| the papers' PDFs | none | no page or quote pins |
| `rdflib` / `pyshacl` in the workbench environment | profile checks in plain Python on every write; SHACL at seed time | MIRA shapes are not checked on each write |

Demo data stays in the workspace, not in this repository. `scripts/seed_knowledge_demo.py` builds `mira/` from files kept elsewhere; `scripts/replay_agent_script.py` then drives the write side.

## 7. Human gates

Unchanged in spirit from the graph's own practice; the store makes each one a recorded transaction: promoting a candidate; setting or revising the tier rubric; adjudicating a `contested` claim; binding a claim to a model input; deciding an open choice; pushing to the graph; marking a study final in strict mode.

## 8. Build order

1. **Store, read side.** Loader, index, tiers, read routes, pages. *Done.*
2. **Evidence with its data artifact; the graph's colours.** *Done.*
3. **Board from two sources; board nodes as records.** *Done.*
4. **Local discourse graph.** Scratch spaces, propose / revise / submit / promote, validation at the boundary, chained log. *Done.*
5. **An MCP surface over the local graph**, mirroring the tools agents already use upstream (search, get node, relations, write), so the harness can switch between local and upstream by configuration.
6. **Pin.** Import from the graph and the board from inside the workbench; staleness check on a schedule.
7. **Bind studies.** `study.yaml` fields accept ids; the study page gets the Grounding strip; lint runs on save; strict mode gates "final".
8. **Push.** Accepted candidates written to the graph as candidate blocks; uids recorded.
9. **Remote backend.** When a second workspace needs the same store.

## 9. Testing

`tests/test_knowledge_layer.py` (28 tests): the tier rubric, each lint rule, relation indexing, overlay merge, grammar resolution, the evidence context, the tldraw reader and merge (against a `.tldraw` file built in the test), every write operation and its refusals, the chain, the routes through FastAPI's test client, and that the in-app assistant cannot reach the accept/reject route. Everything runs against a small synthetic store in a temporary directory; no test depends on the basement-membrane data.

## 10. Open questions

- **For the workbench:** should `mira/` be one file per record, for cleaner merges when two branches both add candidates? Should `investigation-contracts` own the `wb:` vocabulary, since it already owns the chain's node types? Should a forbidden or stale write be logged as well as an invalid one?
- **For the harness:** is one scratch space per agent role right, or one per session? Should an agent be able to read another agent's scratch space by default (it can now)?
- **For the graph side:** can the Discourse Graphs database take agent-scale writes? ("Changed since" is cheap against Roam itself: one datalog query over `:block/parents` and `:edit/time`.) Evidence centrality is not exported; with it the rubric can weight.
- **For MIRA:** the shape defects above; no term for a decision, a model input, a comparator, a candidate status, or a figure panel as distinct from the dataset behind it; `Protocol` is labelled "Request".
- **Scope:** one store per workspace now. A model that spans workspaces (a LAMMPS workspace and a Smoldyn one for the same spec) needs either a shared remote store or one store importing another's graph by pin.
