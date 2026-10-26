# Verification checks — catalog

Two tiers. **Mechanical** checks are deterministic — run the linter, never rely on attention. **Judgment** checks need the agent (or a human); each has a named verdict so reports are comparable across sessions.

## Mechanical — run `scripts/lint_candidates.py`

```
python3 scripts/lint_candidates.py STAGED.md --citekeys timpl1981network,alshaer2021probing,...
```

Pass the known-good citekeys (from the Zotero audit) whenever you have them. FAILs block hand-off; warns go to the platter as flags.

| ID | Check | Severity |
|---|---|---|
| L1 | `[[@citekey]]` in an **ancestor** block (auto-attach) | FAIL |
| L3 | Atomicity: multi-sentence, or "and" joining two findings | warn |
| L4 | Claim-shaped: no quantity + no "In {system}…" framing | warn |
| L5 | Citekey suspicious, or not in the known Zotero set | FAIL |
| L6 | Grounding child: image embedded, or explicit "pending — URL"; no placeholder URLs | FAIL |
| L7 | Unexpanded template variables / smartblock syntax in the statement | FAIL |
| L8 | Informs child present | warn |

The linter runs on a markdown draft **before writing to Roam** (cheapest) and/or on a `get_page` export before hand-off.

## Judgment — the agent does these, with named verdicts

- **J1 Statement↔artifact judge.** Read each grounding crop next to its statement and record one verdict per candidate: **confirmed** (the panel shows exactly this) · **rewritten** (statement corrected from the artifact — say what changed) · **falsified** (the panel contradicts the statement; do not promote; a real case: a staged ≈390 nm value against a histogram peaking at ≈125 nm) · **pending** (no artifact yet — verdict deferred, URL present). Verdicts go on the platter.
- **J2 Crop completeness.** Re-Read every crop before upload: panel letter, axis labels, legend intact.
- **J3 Informs-target existence.** `get_backlinks` on the target QUE/OBJ/LOD confirms the links landed on the real node (nested refs fumble into near-duplicate pages).
- **J4 Cross-candidate sanity.** Same value appearing under different papers/methods → one human-directed glance that they're independent measurements, not one number echoing.
- **J5 Dedupe.** New candidates against existing EVD nodes (`search_nodes` + semantic) before staging.
