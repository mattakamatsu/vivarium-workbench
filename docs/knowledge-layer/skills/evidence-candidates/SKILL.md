---
name: evidence-candidates
description: Turn papers or a literature search into Evidence (EVD) candidate nodes staged in a Discourse Graph Roam graph, backed by the team's Zotero library — written so the human can formalize the good ones in one click with the citation auto-attached. Use whenever the user wants to capture a finding from a paper as evidence, "make / stage evd candidates", mine the literature for a question / goal / aim and wire the results into the graph, collect literature evidence for a model or claim, add papers to the team Zotero group and cite them in-graph, sharpen vague evidence statements into specific observations, or screenshot the figure panel / table that grounds an evidence statement into the graph — even if they don't say "skill". Enforces the three things that are easy to get wrong: writing Evidence as atomic, past-tense observations that name the model system AND the observable (not vague claims), placing the `[[@source]]` citekey in a PARENT block so the Discourse Graph plugin auto-attaches it on promotion, and grounding each candidate with a screenshot of its figure panel / table as a child block. Works across any of the user's discourse-graph Roam graphs (aics-lumenoids, matsulab, dg-team, …) by fetching node grammar at runtime via `mcp__roam__get_graph_guidelines`; reads project-specific Zotero IDs from auto-memory. Default is suggest-then-select: stage candidates, let the human choose which to promote.
---

# evidence-candidates

## Why this skill exists

A discourse graph is only as good as its Evidence, and Evidence is easy to do badly. A weak node ("matrix stiffness controls lumen formation") is really a *Claim*; a strong one is a *specific, past-tense observation you could look up and check*. This skill moves findings out of the literature and into the graph as **Evidence (EVD) candidates** — sourced from the team's Zotero, phrased tightly, and structured so a human can formalize the good ones in one click with the citation attached automatically.

Three things are easy to get wrong, and getting them right is the whole point of this skill:
1. **Writing Evidence as observations, not claims** — naming the system it came from and the thing that was measured.
2. **Placing the `@source` citekey where the plugin will auto-attach it** — in a *parent* block of the candidate.
3. **Grounding each candidate in the data artifact itself** — a screenshot of the figure panel or table that substantiates the statement, pasted as a child block, so the human judges the evidence against the actual data rather than your paraphrase.

## When this triggers

- The user points at a paper (or several) and wants the finding(s) captured as evidence in a graph.
- "Make evd candidates", "stage evidence", "add this as evidence", "capture this finding", "collect the literature evidence for [question / goal]".
- A literature search whose hits should land in the graph as evidence feeding a QUE / OBJ / LOD / ROA.
- "Add these papers to our Zotero and cite them in the graph."
- Sharpening or rewriting existing evidence statements to be specific and grounded.

## The contract: you suggest, the human selects

Default to **read-only proposing**. You stage `#evd-candidate` blocks; the human reviews and chooses which to promote to full `[[EVD]]` nodes. Do **not** auto-promote to formal nodes unless explicitly asked. The graph is curated by people — your job is to make formalization trivial, not to make the decision. When you're done, hand back a scannable list and let them pick.

## Workflow

### 1. Orient

- **`mcp__roam__get_graph_guidelines`** for the target graph, once. The node grammar (the `[[EVD]] - {content} - [[@source]]` title format, the candidate tag, the relation types) differs per graph and the user may have overridden defaults — never hardcode it.
- **Find the strategy node** the evidence should feed. Evidence *Informs* a Question or a goal; know the target (a `[[QUE]]` / `[[OBJ]]` / `[[LOD]]` / `[[ROA]]`) before you write, so each candidate can link to it.
- **Check auto-memory** for project-specific IDs (the team Zotero group id, collection keys, an existing candidate page). These live in memory, not in this skill, because they are per-project.

### 2. Write Evidence statements that are observations, not claims (the heart)

An EVD statement is **the critical experimental or simulation outcome, in past tense**, written so a reader can identify:
- the **model system** — what it was measured in (MDCK monolayer, zebrafish blastoderm, a 2D vertex model, an hiPSC lumenoid…),
- the **observable** — what was actually measured (shear modulus, self-diffusivity, luminal pressure, spindle angle…), and
- the **outcome** — what happened to it (vanished at p₀ ≈ 3.81; ≈ 65 Pa; oriented < 90°…).

Keep it **atomic**: one observation per statement. If you're joining two different findings with "and", split them into two candidates. Phrase it so it becomes the node title almost verbatim — the statement is everything that will sit between the `[[EVD]] -` prefix and the `- [[@source]]` suffix.

**Evidence vs Claim.** A Claim is the general answer; Evidence is the specific observation bearing on it. If your sentence names no system and no measured quantity, it's a claim — sharpen it or route it to `[[CLM]]`.

**Example — sharpening a vague line into evidence:**
- Too general (a claim): *"Curvature makes tissue more fluid."*
- Evidence: *"In a vertex model of epithelium on a spherical surface (N = 36–360 cells), increasing curvature lowered the T1-rearrangement energy barrier and raised cell self-diffusivity, unjamming small curved shells while larger, flatter ones stayed rigid."*

### 3. Ground every statement in the actual paper — don't write from memory

Your recollection of even a landmark paper is often subtly wrong — a threshold, the model organism, the exact observable. Pull the **abstract** (cheapest; usually states the key quantitative result) before you commit a number or mechanism; reach for fulltext when the abstract is thin. In these graphs the `@source` page has an `Abstract::` block; the Zotero item exposes its abstract via `get_item_metadata`, and fulltext via `zotero_get_item_fulltext`; a web fetch of the DOI/PMC page also works. This isn't optional diligence — it's the line between evidence and a plausible-sounding error that a `[[CVT]]` caveat later has to walk back. (Real example: "critical connectivity ≈ ⅔ of contacts" was a memory artifact; the abstract said only "below a critical value" in the *zebrafish blastoderm".)

### 4. Stage each candidate with the citekey as the PARENT block (the structural rule)

This is the non-obvious mechanic. The Discourse Graph plugin auto-appends the source to an EVD title **when a `[[@citekey]]` sits in an ancestor block of the block being promoted.** So build each candidate source-on-top:

```
- **Source:** [[@citekey]] — {authors year, venue} — DOI … — Zotero {itemKey}
  - {atomic past-tense observation} #evd-candidate
    - **Grounding:** Fig. {N}{panel} — ![]({firebase url})   ← the screenshot, step 6
    - **For the model:** {the number / parameter this pins for our model}
    - **Informs:** [[[[QUE]] - … or [[OBJ]] / [[LOD]] / [[ROA]] …]]
```

The source is the **parent**; the `#evd-candidate` statement is its **child**; the supporting context (the quantitative handle, the goal it Informs, method notes) are grandchildren that carry into the node's template sections on promotion. When the human promotes the statement, the citation attaches itself — no retyping.

If you built the candidates the other way up (source as a child of the statement), **invert** them with `mcp__roam__move_block`: first lift the source block out to the section header, then nest the statement block (which brings its own children) under the source. Two moves per candidate; distinct target parents are safe to batch.

Only ever reference a **real** citekey — one you've read from Zotero or pinned yourself (step 5). A fabricated `[[@key]]` is a dead link that silently breaks the auto-attach.

### 5. Zotero: audit, add, key

A paper needs a stable citekey before it can be cited in-graph. Full tool-by-tool recipe in **`references/zotero.md`** — read it when you touch Zotero. The shape:
- Switch to the team **group** library (not the personal one).
- **Audit before adding** — semantic search is usually disabled; use substring `zotero_search_items` ("Author Year") and collection enumeration. Surface what's already there.
- Add missing papers by **DOI** into the right collection.
- Read each item's citekey from its **Extra** field (`Citation Key: …`).
- For freshly-added / keyless items, **pin** a citekey (`{firstauthor}{year}{firsttitleword}`) via `zotero_update_item` so ZoteroRoam later mints exactly the key you referenced — this removes the guesswork on compound surnames.

The `[[@citekey]]` stays a **red-link until the human runs the ZoteroRoam pull** in their Roam client — that's expected; you've set it up so it resolves the moment they do. Say which items still need pulling.

### 6. Attach the grounding artifact — screenshot the figure panel or table

Every candidate whose paper has a PDF in Zotero gets a **screenshot of the specific data artifact** — the figure panel or table the statement reports — pasted as a child block under the `#evd-candidate` statement. Full verified recipe in **`references/grounding-screenshots.md`** — read it when you do this. The shape:
- Find the PDF on disk: `zotero_get_item_children` → attachment key → `~/Zotero/storage/<key>/…pdf` (group libraries sync here too).
- Locate the figure's page by searching the PDF for its caption (`"Figure 4."`), render the page at 2×, and identify the **one panel** that substantiates the statement.
- Crop by **clip re-render at 4×** — keep the panel letter, axis labels, and legend intact — and **`Read` the crop to verify it's complete before uploading**.
- `mcp__roam__file_upload` the crop, then embed it as the statement's first child: `**Grounding:** Fig. 4D — ![](url)`.

Batch by paper (open the PDF once, crop all needed panels). If the PDF isn't local yet — fresh DOI adds sync later — stage the candidate anyway and tell the user which grounding shots are pending.

### 7. Verify and hand off for selection

- **Run the mechanical linter first.** `python3 scripts/lint_candidates.py <staged.md> --citekeys <known keys from the Zotero audit>` — deterministic checks (source-parent placement, citekey validity, grounding presence, unexpanded template variables, atomicity/claim-shape flags; full catalog in `references/checks.md`). Fix every FAIL before anything else; carry warns onto the platter. Run it on the draft before writing to Roam, and/or on a page export before hand-off.
- **Judge each statement against its grounding artifact** — one verdict per candidate, on the platter: **confirmed / rewritten / falsified / pending**. A panel that contradicts its statement is a finding, not an embarrassment (a real staged ≈390 nm value fell to its own panel peaking at ≈125 nm); falsified candidates are withdrawn, not presented.
- **Verify the write.** `get_page` to confirm the structure (source parent / statement child / tag present, grounding image embedded, TODOs cleared). `get_backlinks` on the target QUE/OBJ/LOD to confirm the *Informs* links landed on the **real** node — nested `[[[[TYPE]] - …]]` refs are easy to fumble into a near-duplicate page.
- **Present for selection.** Hand back a grouped, scannable list — each candidate as its one-line observation plus citekey — and let the human choose which to formalize. Offer to promote the chosen ones or import/wire any stragglers; don't do it unasked.

## Anti-patterns

- **Claims dressed as evidence** — no system, no measured quantity. Sharpen or reclassify as `[[CLM]]`.
- **Compound statements** — two findings joined by "and". Split into two candidates.
- **Numbers from memory** — always confirm the value/mechanism against the abstract or fulltext.
- **Citekey in a child, or missing** — breaks auto-attach; the source won't follow the node.
- **Paraphrase-only candidates** — the paper's PDF is in Zotero but no figure/table screenshot grounds the statement. Attach the artifact (step 6).
- **Whole-figure or chopped crops** — screenshot the one panel the statement reports, keep its panel letter / axes / legend, and look at the crop before uploading.
- **Fabricated citekeys** — only reference keys read from Zotero or pinned yourself.
- **Auto-promoting to `[[EVD]]`** — the human's call. Stage candidates and stop.
- **Dumping every hit** — curate the model-relevant few; say what you left out.
- **Hardcoding graph or project specifics** — node grammar comes from `get_graph_guidelines`; Zotero group / collection ids come from auto-memory.

## Citation rules (in chat, back to the user)

Link every Roam node or block you mention as a clickable URL (per the graph's guidelines) and name the Zotero item key when relevant, so the user can jump straight to it. Distinguish vetted nodes from the candidates you just staged.

## Reference files (read on demand)

- `references/zotero.md` — team-group Zotero recipe: switch library, audit collections, add by DOI, read & pin citekeys, and the ZoteroRoam-pull handoff.
- `references/grounding-screenshots.md` — verified figure-screenshot pipeline: local Zotero PDF → PyMuPDF caption search + clip render → crop verification → `file_upload` → `![](url)` child block.
- `references/checks.md` — the verification-check catalog: mechanical checks (run `scripts/lint_candidates.py`) vs judgment checks with named verdicts (confirmed / rewritten / falsified / pending). Eval fixtures in `evals/fixtures/`.
