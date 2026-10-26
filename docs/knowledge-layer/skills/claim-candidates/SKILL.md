---
name: claim-candidates
description: Use when staging claim (CLM) candidates for a model specification — "make/stage claim candidates", turning staged evidence into the claim layer of a spec, drafting model parameters or structural assumptions as claims, adding evidence-status chips, or when drafted claims read like paper conclusions or implementation decisions. Works across the user's discourse-graph Roam graphs (aics-lumenoids, AllenCell, matsulab, …); sibling of evidence-candidates.
---

# Claim Candidates

## Overview

A claim candidate is **one settable model knob or one structural assumption about the biology**, stated in present tense, staged so the team can consolidate it at a meeting. The test for every candidate: *could you set this value, or choose this structure, in the model's config?* A paper finding is evidence, not a claim; an implementation decision is a discussion point, not a claim. The founding correction (verbatim): "review your claim candidates and refine them so we only have claim candidates that map cleanly onto potential model parameters or assumptions."

Orient first: `get_graph_guidelines` for the target graph (grammar, candidate tags, and whether requests are REQ or ISS differ per graph — never hardcode), and know the QUE/LOD/OBJ the claims Inform.

## The shape of one candidate

```
- {biological knob or assumption, present tense, one per block} #clm-candidate
  - Status:: {✅ literature-constrained | 🟡 analogue-only | 🔴 needs measuring}
  - Supported by:
    - {ONE evidence reference per child — a real [[EVD]] page or an aliased block ref [evd](((uid))) — one child per future Supports edge}
  - Data request: {observable + system + suggested modern method} #req-candidate   ← REQUIRED when Status is 🟡 or 🔴
  - Informs:: {the QUE / LOD / OBJ node}
```

Worked pair, from a real session:
- **Knob claim:** `Collagen-IV inter-crosslink spacing is ≈ 125 nm` — Status ✅ (two independent methods: 1981 rotary-shadowing EM + 2021 single-molecule AFM). Settable: it is the mesh-scale parameter.
- **Not a claim:** "Collagen IV network formation is a percolation transition controlled by crosslinker ratio" — a finding wearing claim clothes, and adopting percolation as the network-integrity *criterion* is a modeling choice. Route the finding to evidence; route the choice to the discussion list below.

## Route every drafted statement into one of three bins

| The statement is… | It becomes | Required children |
|---|---|---|
| A biological parameter value or structural assumption (settable) | `#clm-candidate` | Status · Supported-by · Data request (if 🟡/🔴) · Informs |
| A modeling/implementation decision — "can be modeled as…", engine adoption, criterion choice, representation, version pinning | a bullet under **"Modeling choices for team discussion"** — untagged; the team decides (G3): "real scientific considerations that we need the rest of the team to decide" | one-line options + what would settle it |
| A simulation/validation outcome from our own runs | `#res-candidate` with its plot as a child (see log-experiment conventions) — never CLM | plot child · source run |

## Status rules

- **✅ literature-constrained** — ≥ 1 solid EVD child from the target system; two independent methods is the gold standard.
- **🟡 analogue-only** — evidence exists but from an analogue system (e.g. MDCK when the model is hiPSC) or an indirect readout. A prose caveat is not enough: the chip carries the state.
- **🔴 needs measuring** — no adequate measurement found.
- **🟡/🔴 ⇒ a `Data request` child is required**, written as a request candidate (observable + system + suggested method, e.g. cryo-ET, AFM, laser ablation *in our system*). Intentions in prose ("candidate experiment: …", "propose a literature-mining pass") don't route anywhere — the tagged request is what reaches the experimental team.

## Sources

Reference only citekeys read from Zotero or found in-graph. When Zotero can't be checked, write the source as plain text (`Timpl 1981`) — a minted `[[@placeholder]]` becomes a red-link page and breaks source auto-attach downstream.

## Hand-off

Present a platter grouped by model module: each claim's one-line statement + status chip, the **Modeling choices for team discussion** list, and the request drafts. Then stop — formalization and consolidation are the team's (gate G3); don't create formal `[[CLM]]` pages and don't arbitrate the discussion list. On team-facing pages, block refs are always aliased (`[link](((uid)))`), never bare.

## Common mistakes (each from a real run)

- "The BM **can be modeled as** a thin spherical shell…" staged as a claim → it's the module's design decision; discussion list.
- "The in-house Smoldyn implementation reproduces Fig 2 and **is validated as the engine**" as CLM → the reproduction is a `#res-candidate`; adopting the engine is a discussion point.
- Mechanism + value + provenance packed in one statement ("inflation **is driven by** ≈65 Pa **measured in MDCK**") → knob claim `luminal pressure ≈ 65 Pa` with Status 🟡 analogue-only + a measure-it-in-our-system request; the driving-mechanism hypothesis is its own candidate.
- Hedges written as prose caveats with no chip → the chip is the machine-readable state; keep the caveat too.
- Follow-ups proposed but not tagged → no request ever gets routed (0/19 REQ candidates were consumed when routing was ad hoc).
