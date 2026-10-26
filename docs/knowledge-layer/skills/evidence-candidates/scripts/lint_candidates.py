#!/usr/bin/env python3
"""Mechanical linter for staged evidence candidates.

Part of the `evidence-candidates` skill. Runs the deterministic subset of the
verification checks over a markdown export/draft of staged candidates, so
structure problems never depend on agent attention. Judgment checks (the
statement<->panel judge, crop completeness) stay with the agent — see
references/checks.md.

Usage:
  lint_candidates.py STAGED.md [--tag evd-candidate]
                     [--citekeys key1,key2 | --citekeys-file FILE]

Exit 1 if any candidate FAILs. WARNs don't fail the run but are listed.
"""
import argparse
import pathlib
import re
import sys

CITEKEY_RE = re.compile(r"\[\[@([^\]\s]+)\]\]")
SUSPICIOUS_KEY_RE = re.compile(r"placeholder|fake|citekey|example|xxx", re.I)
UNEXPANDED_RE = re.compile(r"Variable\s+\w+\s+not\s+SET|-->\s*Variable|\{\{[^}]*\}\}")
PLACEHOLDER_URL_RE = re.compile(r"doi\.org/10\.\d+/example|example\.(com|org)")
CLAIM_VERB_RE = re.compile(r"\b(controls?|regulates?|drives?|is required|is necessary|promotes?|causes?)\b", re.I)


def indent_of(line):
    return len(line) - len(line.lstrip(" "))


def parse_bullets(text):
    """Return list of (indent, content, lineno) for markdown bullet lines."""
    out = []
    for i, raw in enumerate(text.splitlines(), 1):
        m = re.match(r"^(\s*)-\s+(.*)$", raw)
        if m:
            out.append((len(m.group(1)), m.group(2).strip(), i))
    return out


def ancestors(bullets, idx):
    """Bullets that are ancestors of bullets[idx] (nearest first)."""
    ind = bullets[idx][0]
    out = []
    for j in range(idx - 1, -1, -1):
        if bullets[j][0] < ind:
            out.append(bullets[j])
            ind = bullets[j][0]
    return out


def children(bullets, idx):
    ind = bullets[idx][0]
    out = []
    for j in range(idx + 1, len(bullets)):
        if bullets[j][0] <= ind:
            break
        out.append(bullets[j])
    return out


def lint_candidate(bullets, idx, tag, known_keys):
    _, stmt, lineno = bullets[idx]
    fails, warns = [], []
    stmt_body = stmt.replace(f"#{tag}", "").strip()

    # L1 source-parent: a [[@citekey]] must sit in an ANCESTOR block
    anc_keys = [k for _, a, _ in ancestors(bullets, idx) for k in CITEKEY_RE.findall(a)]
    child_keys = [k for _, c, _ in children(bullets, idx) for k in CITEKEY_RE.findall(c)]
    if not anc_keys:
        if child_keys:
            fails.append("source citekey sits in a CHILD block — auto-attach needs it in an ancestor (invert with two move_blocks)")
        else:
            fails.append("no [[@citekey]] in any ancestor block")

    # L5 citekey validity
    for k in anc_keys + child_keys:
        if SUSPICIOUS_KEY_RE.search(k):
            fails.append(f"suspicious citekey [[@{k}]]")
        if known_keys is not None and k not in known_keys:
            fails.append(f"citekey [[@{k}]] not in the known Zotero set — audit/import before staging")

    # L7 unexpanded template variables / smartblock syntax in the statement
    if UNEXPANDED_RE.search(stmt_body):
        fails.append("unexpanded template variable or smartblock syntax in the statement")

    # L3 atomicity heuristics
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", stmt_body) if s]
    if len(sentences) > 1:
        warns.append("multiple sentences — probably not atomic")
    for part in re.split(r"\band\b", stmt_body):
        pass
    halves = re.split(r"\s+and\s+", stmt_body)
    if len(halves) >= 2 and sum(bool(re.search(r"\d", h)) for h in halves) >= 2:
        warns.append("'and' joins two quantified clauses — likely compound; split into two candidates")
    elif len(halves) >= 2 and re.search(r"\b(behaved|showed|exhibited|measured|was|were)\b", halves[-1]):
        warns.append("'and' joins two findings — likely compound; split into two candidates")

    # L4 claim-shaped statement: no digits, no past-tense measurement shape
    if not re.search(r"\d", stmt_body) and (CLAIM_VERB_RE.search(stmt_body) or not re.match(r"^In\b", stmt_body)):
        warns.append("claim-shaped: no quantitative outcome and no 'In {system}…' framing — sharpen or reroute to a claim candidate")

    # L6 grounding child
    kids = children(bullets, idx)
    grounding = [c for _, c, _ in kids if re.search(r"grounding", c, re.I)]
    if grounding:
        g = grounding[0]
        if "![](" not in g and not re.search(r"pending", g, re.I):
            fails.append("Grounding child has neither an embedded image nor an explicit 'pending'")
        if re.search(r"pending", g, re.I) and not re.search(r"https?://", g):
            warns.append("grounding 'pending' without a URL — include the link so the human can look quickly")
        if PLACEHOLDER_URL_RE.search(g):
            fails.append("placeholder URL in grounding")
    else:
        fails.append("no Grounding child (attach the panel crop, or an explicit 'pending — URL')")

    # L8 Informs link
    if not any(re.search(r"informs", c, re.I) for _, c, _ in kids):
        warns.append("no Informs child — link the QUE/OBJ/LOD this evidence feeds")

    return stmt_body[:70], lineno, fails, warns


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--tag", default="evd-candidate")
    ap.add_argument("--citekeys", help="comma-separated known-good citekeys (no @)")
    ap.add_argument("--citekeys-file", help="file with one citekey per line")
    args = ap.parse_args()

    known = None
    if args.citekeys:
        known = {k.strip().lstrip("@") for k in args.citekeys.split(",") if k.strip()}
    if args.citekeys_file:
        known = (known or set()) | {
            l.strip().lstrip("@") for l in pathlib.Path(args.citekeys_file).read_text().splitlines() if l.strip()
        }

    text = pathlib.Path(args.file).read_text()
    bullets = parse_bullets(text)
    cand_idx = [i for i, (_, c, _) in enumerate(bullets) if f"#{args.tag}" in c]
    if not cand_idx:
        print(f"no #{args.tag} blocks found in {args.file}")
        sys.exit(2)

    any_fail = False
    for i in cand_idx:
        label, lineno, fails, warns = lint_candidate(bullets, i, args.tag, known)
        status = "FAIL" if fails else ("WARN" if warns else "PASS")
        any_fail |= bool(fails)
        print(f"\n[{status}] line {lineno}: {label}")
        for f in fails:
            print(f"   FAIL: {f}")
        for w in warns:
            print(f"   warn: {w}")

    print(f"\n{len(cand_idx)} candidates; "
          f"{sum(1 for i in cand_idx if lint_candidate(bullets, i, args.tag, known)[2])} with FAILs. "
          f"Judgment checks (statement<->panel verdicts, crop completeness) still required — see references/checks.md.")
    sys.exit(1 if any_fail else 0)


if __name__ == "__main__":
    main()
