#!/usr/bin/env python3
"""Replay a scripted multi-agent session against a running workbench.

STATUS: MOCKUP tooling (status and roadmap: docs/knowledge-layer/README.md). No
workbench agent calls the knowledge routes yet; this script plays them.

Stands in for a multi-agent harness: each step of the script is one real HTTP
call to the workbench's local discourse-graph API, made as one of the store's
agent accounts. The transactions, validation results and refusals that land in
``mira/tx.jsonl`` are therefore genuine; only the "agents" are a script.

Script format (JSON): ``{"activity": {...}, "steps": [step, ...]}`` where a step is
  {"as": "<accountName>", "get": "<path>"}                       a read
  {"as": "<accountName>", "post": "<path>", "body": {...}, "expect": 200}   a write
In a body, "$HEAD" is replaced by the current head of the transaction log and
"$FIRST_HEAD" by the head after the script's first write (a deliberately stale
value, to show the 409).

usage: replay_agent_script.py SCRIPT.json [--url http://localhost:8790]
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request


def call(url: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    target = url.rstrip("/") + urllib.parse.quote(path, safe="/?=&:%")
    req = urllib.request.Request(target, method="POST" if body is not None else "GET",
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("script")
    ap.add_argument("--url", default="http://localhost:8790")
    a = ap.parse_args()
    script = json.loads(open(a.script).read())
    first_head, failures = None, 0
    for n, step in enumerate(script["steps"], 1):
        who, note = step["as"], step.get("note", "")
        if "get" in step:
            status, out = call(a.url, step["get"])
            seen = out.get("total", len(out.get("nodes", []))) if "nodes" in out else (out.get("node") or {}).get("title", "")[:60]
            print(f"{n:2d}. {who:17s} GET  {step['get'][:52]:54s} {status}  {seen}   {note}")
            continue
        _, log = call(a.url, "/api/dg/log")
        body = json.loads(json.dumps(step["body"]).replace("$FIRST_HEAD", str(first_head)).replace("$HEAD", str(log.get("head"))))
        body.setdefault("actor", f"wb:account/{who}")
        body.setdefault("activity", script.get("activity"))
        status, out = call(a.url, step["post"], body)
        if first_head is None and status == 200:
            first_head = out.get("head")
        ok = status == step.get("expect", 200)
        failures += not ok
        detail = (out.get("tx") or {}).get("summary") or (out.get("errors") or [{}])[0].get("message") or out.get("reason") or ""
        print(f"{n:2d}. {who:17s} POST {step['post']:54s} {status}{'' if ok else ' (expected ' + str(step.get('expect', 200)) + ')'}  {detail[:90]}   {note}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
