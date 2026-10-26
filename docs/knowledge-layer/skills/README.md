# Evidence and claim skills

Two Claude Code skills from Matt Akamatsu's setup, copied here verbatim on 2026-10-26 so the workbench's agents and audit tools can read them. This answers the 2026-10-26 meeting's action item to share the evidence checks on GitHub. They were written for a Roam discourse graph, so their tool calls name the Roam and Zotero MCP servers; the rules they enforce do not depend on Roam.

| Skill | What it enforces | Files |
|---|---|---|
| [`evidence-candidates`](evidence-candidates/SKILL.md) | An evidence (or result) statement is one past-tense observation that names the model system, the observable and the outcome. The source sits above it so it travels with the node. Each statement is grounded in the single figure panel or table that shows it, and judged against that panel: confirmed, rewritten, falsified or pending. | `SKILL.md`; `references/checks.md` (the check catalogue); `references/grounding-screenshots.md`; `references/zotero.md`; `scripts/lint_candidates.py` (the mechanical checks) |
| [`claim-candidates`](claim-candidates/SKILL.md) | A claim is one settable model parameter or one structural assumption, in present tense. It carries a status (✅ literature-constrained · 🟡 analogue-only · 🔴 needs measuring) and its supporting evidence. 🟡 and 🔴 claims also carry a data request. Paper findings become evidence and modelling choices go to a team-discussion list; neither becomes a claim. | `SKILL.md` |

## How they map onto the workbench

- **Simulation results follow the evidence rules.** On the viva-lumenoid stage-1 study, each result was written as one observation per plot panel, with the panel crop attached and a statement-versus-panel verdict recorded. Two of the first drafts were wrong against their own panels, which is what the panel check is for. In workbench terms, that is a study `finding` with its figure panel and a verdict.
- **The mechanical checks are a candidate audit.** `lint_candidates.py` runs the deterministic subset of `references/checks.md` over a Markdown draft:
  - the source is in a parent block
  - the citekey is valid
  - a grounding image (or an explicit "pending" with a link) is present
  - no unexpanded template variables
  - flags for compound or claim-shaped statements

  The judgement checks (statement against panel, crop completeness) stay with an agent or a person.
- **Claim status maps to verdict qualifiers.** A claim's status is close to the workbench's `confidence` / `evidence_tier` qualifiers, and its data request is close to a follow-up proposal.

## Known issues

- `lint_candidates.py` rejects internal sources whose titles contain spaces (for example `[[@simulation/Multi-agent vivarium simulations of basement membrane]]`): its citekey pattern excludes whitespace. A run reporting simulation results gets a false L1/L5 failure for that reason.
- The skills read project-specific Zotero group and collection ids from the agent's memory, not from these files.
