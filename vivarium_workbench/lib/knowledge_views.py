"""View builders for the knowledge-layer pages (Graph, Spec, Canvas, MIRA store).

Each function is a pure projection of a loaded :class:`mira_store.Store` plus the
side files in ``mira/`` — no network, no writes. The browser renders what these
return; it derives nothing itself.

Design: docs/superpowers/specs/2026-10-02-knowledge-layer-design.md (§5).

STATUS — illustrative mockup (status and roadmap: docs/knowledge-layer/README.md)
  Works:       the Graph, Spec, Canvas and MIRA store payloads, the spec lint
               (L1–L9), canvas joins and the API table. Covered by
               tests/test_knowledge_layer.py.
  Stand-in:    MOCKUP — spec bindings are read from a hand-written
               ``mira/bindings.yaml`` (design §8 step 7 moves them into study.yaml);
               the decision register is the pinned spec's own, not the workbench's
               ``decisions_needed`` / ``expert_questions``; pins are recorded by hand
               in ``mira/pins.json``.
  Local only:  every payload is read from the workspace's ``mira/`` folder.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from vivarium_workbench.lib import mira_store as ms
from vivarium_workbench.lib import mira_writes as mw
from vivarium_workbench.lib.mira_store import Store, as_list, types_of

#: The store's API surface, as listed on the MIRA store page. ``live: False`` marks
#: a MOCKUP route: designed, named on the page, not built.
API_SURFACE = [
    {"method": "GET", "route": "/api/mira/summary", "who": "all", "live": True,
     "does": "counts, named graphs, pins, validation, transactions"},
    {"method": "GET", "route": "/api/mira/nodes", "who": "all", "live": True,
     "does": "list records by kind, graph or text"},
    {"method": "GET", "route": "/api/mira/node?id=", "who": "all", "live": True,
     "does": "one record with its relations, bindings and evidence context"},
    {"method": "GET", "route": "/api/dg/types", "who": "all", "live": True,
     "does": "the graph's grammar: node types, colours, relation types"},
    {"method": "GET", "route": "/api/dg/search?q=&type=&space=", "who": "all", "live": True,
     "does": "find discourse nodes across the mirror, the board, the shared graph and scratch spaces"},
    {"method": "GET", "route": "/api/dg/log?since=", "who": "all", "live": True,
     "does": "transactions after a given one: what changed since an agent last read"},
    {"method": "POST", "route": "/api/dg/write", "who": "agents, people", "live": True,
     "does": "write one node (type, text, what it bears on) into a scratch space or the shared graph"},
    {"method": "POST", "route": "/api/mira/propose", "who": "agents, people", "live": True,
     "does": "validate a batch of records and write it: candidates in the shared graph, or free in scratch"},
    {"method": "POST", "route": "/api/mira/revise", "who": "the writer", "live": True,
     "does": "change fields of a record you wrote (scratch, or your undecided candidate)"},
    {"method": "POST", "route": "/api/mira/submit", "who": "agents, people", "live": True,
     "does": "move records from your scratch space to the shared graph as candidates"},
    {"method": "POST", "route": "/api/mira/promote", "who": "people only", "live": True,
     "does": "accept or reject candidates in the shared graph"},
    {"method": "POST", "route": "/api/mira/pin", "who": "people, importer", "live": False,
     "does": "re-mirror a source graph or board at its current state"},
    {"method": "POST", "route": "/api/mira/push", "who": "people only", "live": False,
     "does": "write accepted candidates back to the source graph"},
]


def empty(view: str) -> dict:
    """Payload for a workspace that has no ``mira/`` store."""
    return {"view": view, "available": False,
            "hint": "No MIRA store in this workspace. Build one with "
                    "scripts/seed_knowledge_demo.py (see the knowledge-layer design doc)."}


# -- shared helpers -----------------------------------------------------------

def _text(rec: dict) -> str:
    """Long text of a record: its description Item's content, or its own content."""
    d = rec.get("description")
    if isinstance(d, dict):
        return str(d.get("content") or "")
    if isinstance(d, str):
        return d
    return str(rec.get("content") or "")


def _ref(store: Store, node_id: Optional[str]) -> Optional[dict]:
    """A compact reference to a node: enough to label it and open the drawer."""
    if not node_id:
        return None
    rec = store.nodes.get(node_id)
    if rec is None:
        return {"id": node_id, "title": node_id, "class": None, "missing": True,
                "url": store.url(node_id)}
    out = {"id": node_id, "title": store.title(node_id), "class": store.mira_class(rec),
           "ntype": store.node_type(rec), "candidate": store.is_candidate(rec)}
    if out["class"] == "Claim" and not _is_decision(rec):
        out["tier"] = ms.support_tier(store, node_id)["tier"]
    return out


def _is_decision(rec: dict) -> bool:
    return any(t in ("spec:DecidedChoice", "spec:OpenChoice", "spec:QuestionForAuthors")
               for t in types_of(rec))


def _model_card(store: Store) -> Optional[dict]:
    for rec in store.nodes.values():
        if "spec:ModelCard" in types_of(rec):
            return rec
    return None


def _writer(store: Store, rec: dict) -> str:
    return store.title(str(rec.get("creator"))) if rec.get("creator") else "unknown"


def _input_index(store: Store, bindings: dict) -> dict[str, list[str]]:
    """node id → names of the model inputs grounded in it."""
    out: dict[str, list[str]] = {}
    card = _model_card(store) or {}
    for item in as_list(card.get("spec:input")):
        for nid in as_list(item.get("spec:groundedIn")):
            out.setdefault(nid, []).append(str(item.get("schema:name")))
    return out


def _canvas_index(root: Path) -> dict[str, list[str]]:
    """node id → names of the board pages it sits on."""
    out: dict[str, list[str]] = {}
    for path in sorted((root / "canvas").glob("*.json")) if (root / "canvas").is_dir() else []:
        board = ms.read_json(path, {})
        for key, uid_key in (("nodes", "uid"), ("blocks", "blockUid")):
            for shape in board.get(key, []):
                uid = shape.get(uid_key)
                nid = f"roam:{uid}" if uid else _board_id(shape)
                if nid:
                    out.setdefault(nid, []).append(shape.get("page") or "")
    return out


def _types(store: Store) -> dict:
    """abbr → {name, color}: the source graph's own colour scheme for node types."""
    return {abbr: {"name": t.get("name"), "color": t.get("color")}
            for abbr, t in store.node_types().items()}


def _figures(store: Store, rec: dict) -> list[dict]:
    """The data artifacts behind a piece of evidence: its observationBase figures,
    or the chart a workbench result candidate carries."""
    out = [f for f in (store.figure(fid) for fid in as_list(rec.get("observationBase"))
                       if isinstance(fid, str)) if f]
    if rec.get("wb:chart"):
        out.append({"id": None, "ref": "chart", "caption": None, "path": rec["wb:chart"],
                    "url": None, "cached": True})
    return out


def evidence_context(store: Store, rec: dict) -> dict:
    """What the drawer shows beside an evidence statement: the figure it is read
    from, where that sits in the paper, the take-home for the model, the method,
    and caveats. All of it is carried by the record; nothing is inferred here."""
    grounding = [{"ref": g.get("wb:ref"), "text": g.get("wb:text"), "status": g.get("wb:status")}
                 for g in as_list(rec.get("wb:grounding")) if isinstance(g, dict)]
    method, derived = rec.get("wb:method"), False
    if not method and rec.get("wb:methodFromStatement"):
        method, derived = rec["wb:methodFromStatement"], True
    return {
        "statement": rec.get("wb:statementFull") or rec.get("wb:statement"),
        "figures": _figures(store, rec),
        "fig_ref": next((g["ref"] for g in grounding if g["ref"]), None),
        "status": next((g["status"] for g in grounding), None),
        "grounding": grounding,
        "take_home": rec.get("wb:takeHome"),
        "method": method, "method_from_statement": derived,
        "system": rec.get("wb:system"),
        "caveats": as_list(rec.get("wb:caveat")),
        "notes": [{"label": n.get("wb:label"), "text": n.get("wb:text")}
                  for n in as_list(rec.get("wb:note")) if isinstance(n, dict)],
    }


def _board_id(shape: dict) -> Optional[str]:
    """Store id of a board-only node box (one with a board kind and no graph uid)."""
    if shape.get("kind") and shape.get("shapeId"):
        return "board:" + str(shape["shapeId"]).split(":", 1)[-1]
    return None


def _pin(root: Path) -> dict:
    # MOCKUP: pins.json is written by the seed script from a pull made outside the
    # workbench (an agent session with Roam access); there is no Pull route yet.
    pins = ms.read_json(root / "pins.json", {})
    return pins if isinstance(pins, dict) else {}


# -- Graph page ----------------------------------------------------------------

def _queue_item(store: Store, nid: str, rec: dict) -> dict:
    """A candidate in the shared local graph, as the write-back queue shows it."""
    decider = rec.get("wb:decidedBy")
    return {
        "id": nid, "title": store.title(nid), "ntype": store.node_type(rec), "class": store.mira_class(rec),
        "candidate_status": rec.get("wb:candidateStatus"),
        "bears_on": [{"kind": r.kind, "node": _ref(store, r.destination)} for r in store.rel_out(nid)],
        "target": _ref(store, rec.get("request_target")),
        "figure": (_figures(store, rec) or [None])[0],
        "chart": rec.get("wb:chart"),
        "study": _ref(store, rec.get("observationOriginActivity")),
        "workbench_study": rec.get("wb:study"), "run": rec.get("wb:run"),
        "writer": _writer(store, rec), "created": rec.get("created"),
        "decided_by": store.title(str(decider)) if decider else None,
        "decided_on": rec.get("wb:decidedOn"), "reason": rec.get("wb:decisionReason"),
        "text": _text(rec), "demo": bool(rec.get("wb:demo")),
        "tier": (ms.support_tier(store, nid)["tier"]
                 if store.mira_class(rec) == "Claim" and not _is_decision(rec) else None),
    }


def spaces_view(store: Store, ws: Optional[Path] = None) -> dict:
    """The local discourse graph by space: mirrors, the board, the shared graph,
    and each account's scratch space, with what is in the writable ones."""
    def rows(graph: str) -> list[dict]:
        out = []
        for nid, rec in store.nodes.items():
            if store.graph_of[nid] != graph or ms._is_relation(rec):
                continue
            if store.mira_class(rec) not in ("Claim", "Evidence", "Question", "Request"):
                continue
            out.append({"id": nid, "title": store.title(nid), "ntype": store.node_type(rec),
                        "status": rec.get("wb:candidateStatus") or ("draft" if graph.startswith("spaces/") else None),
                        "writer": _writer(store, rec), "created": rec.get("created"),
                        "modified": rec.get("modified"),
                        "bears_on": [{"kind": r.kind, "node": _ref(store, r.destination)} for r in store.rel_out(nid)]})
        return sorted(out, key=lambda r: r.get("created") or "", reverse=True)

    spaces = []
    for name, count in store.graphs.items():
        if name.startswith("spaces/"):
            kind, note = "scratch", "one account's working space: free writes and revisions, no gate"
        elif name == "local":
            kind, note = "shared", "candidates wait here for a person; accepted ones can be pushed upstream"
        elif name.startswith("imported/board-"):
            kind, note = "board", "node boxes read from a tldraw board; not yet in the upstream graph"
        else:
            kind, note = "mirror", "a pinned copy of an upstream graph; never written here"
        spaces.append({"name": name, "kind": kind, "note": note, "records": count,
                       "owner": name.split("/", 1)[1] if kind == "scratch" else None,
                       "nodes": rows(name) if kind in ("scratch", "shared") else []})
    order = {"scratch": 0, "shared": 1, "board": 2, "mirror": 3}
    spaces.sort(key=lambda sp: (order[sp["kind"]], sp["name"]))
    return {"view": "spaces", "available": True, "types": _types(store), "spaces": spaces,
            "head": mw.head(store.root), "chain": mw.verify_chain(store.root),
            "me": mw.local_person(ws) if ws else None,
            "recent": [t for t in reversed(mw.tx_rows(store.root)) if t.get("id")][:12]}


def search_view(store: Store, q: Optional[str] = None, ntype: Optional[str] = None,
                space: Optional[str] = None, limit: int = 50) -> dict:
    """Discourse nodes matching every word of *q*, optionally of one type and in
    one space (a graph name, or ``shared`` / ``scratch`` / ``upstream``)."""
    words = (q or "").lower().split()
    out = []
    for nid, rec in store.nodes.items():
        abbr = store.node_type(rec)
        if abbr is None or ms._is_relation(rec):
            continue
        graph = store.graph_of[nid]
        if ntype and abbr != ntype.upper():
            continue
        if space and not (graph == space or (space == "shared" and graph == "local")
                          or (space == "scratch" and graph.startswith("spaces/"))
                          or (space == "upstream" and graph.startswith("imported/"))):
            continue
        hay = (store.title(nid) + " " + _text(rec)).lower()
        if all(w in hay for w in words):
            row = {"id": nid, "type": abbr, "title": store.title(nid), "space": graph,
                   "status": rec.get("wb:candidateStatus"), "candidate": store.is_candidate(rec)}
            if store.mira_class(rec) == "Claim" and not _is_decision(rec):
                row["tier"] = ms.support_tier(store, nid)["tier"]
            out.append(row)
    return {"total": len(out), "nodes": out[:limit]}



def graph_view(store: Store) -> dict:
    bindings = ms.read_bindings(store.root)
    grounded = _input_index(store, bindings)
    on_canvas = _canvas_index(store.root)

    claims, evidence, questions, backlog, queue = [], [], [], [], []
    for nid, rec in store.nodes.items():
        cls = store.mira_class(rec)
        if cls is None or ms._is_relation(rec) or cls not in ("Claim", "Evidence", "Question", "Request"):
            continue
        graph = store.graph_of[nid]
        if graph.startswith("spaces/"):
            continue                         # someone's scratch space; see spaces_view
        if graph == "local" and rec.get("wb:candidateStatus"):
            queue.append(_queue_item(store, nid, rec))
            if rec.get("wb:candidateStatus") == "rejected":
                continue
        base = {
            "id": nid, "title": store.title(nid), "ntype": store.node_type(rec),
            "platform": (store.platform_type(rec) or {}).get("label"),
            "candidate": store.is_candidate(rec),
            "graph": store.graph_of[nid],
            "local_status": rec.get("wb:candidateStatus") if graph == "local" else None,
            "canvas_pages": sorted(set(on_canvas.get(nid, []))),
            "status": rec.get("attr_Status"),
        }
        if cls == "Claim" and not _is_decision(rec):
            t = ms.support_tier(store, nid)
            claims.append({**base, "tier": t["tier"], "n_supports": len(t["supports"]),
                           "n_opposes": len(t["opposes"]), "n_sources": len(t["sources"]),
                           "inputs": grounded.get(nid, [])})
        elif cls == "Evidence":
            ctx = evidence_context(store, rec)
            row = {**base,
                   "figure": (ctx["figures"] or [None])[0], "fig_ref": ctx["fig_ref"],
                   "grounding_status": ctx["status"],
                   "source": _ref(store, rec.get("sourceDocument")),
                   "bears_on": [{"kind": r.kind, "node": _ref(store, r.destination)}
                                for r in store.rel_out(nid)]}
            evidence.append(row)
        elif cls == "Question" and not _is_decision(rec):
            questions.append({**base, "informed_by": len(store.rel_in(nid))})
        elif cls == "Request":
            blocks = [str(i.get("schema:name"))
                      for i in as_list((_model_card(store) or {}).get("spec:input"))
                      if nid in as_list(i.get("spec:pendingRequest"))]
            backlog.append({**base, "target": _ref(store, rec.get("request_target")),
                            "blocks": blocks, "issue_type": rec.get("attr_Issue_type")})

    tier_rank = {t: i for i, t in enumerate(("contested", "opposed", "untested", "weak", "mixed", "solid"))}
    claims.sort(key=lambda c: (tier_rank[c["tier"]], -len(c["inputs"]), c["title"]))
    backlog.sort(key=lambda r: (-len(r["blocks"]), r["target"] is None, r["title"]))
    queue.sort(key=lambda q: q.get("created") or "", reverse=True)
    return {
        "view": "graph", "available": True, "pin": _pin(store.root), "types": _types(store),
        "health": ms.tier_distribution(c["tier"] for c in claims if c["local_status"] in (None, "accepted")),
        "claims": claims, "evidence": evidence, "questions": questions,
        "backlog": backlog, "queue": queue,
        "counts": {"relations": len(store.relations),
                   "sources": len(store.by_class("SourceDocument"))},
    }


# -- Spec page -----------------------------------------------------------------

def _choice(store: Store, nid: str) -> dict:
    rec = store.nodes.get(nid) or {}
    return {"id": nid, "title": store.title(nid), "number": rec.get("spec:registerNumber"),
            "open": "spec:OpenChoice" in types_of(rec)}


def _input_status(item: dict) -> str:
    if as_list(item.get("spec:pendingRequest")):
        return "waiting"
    if as_list(item.get("spec:openChoice")):
        return "open"
    return "grounded" if as_list(item.get("spec:groundedIn")) else "ungrounded"


def spec_view(store: Store, study_slugs: Optional[set[str]] = None) -> dict:
    card = _model_card(store)
    if card is None:
        return {**empty("spec"), "hint": "The store holds no spec:ModelCard record."}
    bindings = ms.read_bindings(store.root)
    b_inputs = bindings.get("inputs") or {}
    b_readouts = bindings.get("readouts") or {}
    study_slugs = study_slugs or set()

    inputs = []
    for item in as_list(card.get("spec:input")):
        name = str(item.get("schema:name"))
        b = b_inputs.get(name) or {}
        grounding = []
        for nid in as_list(item.get("spec:groundedIn")):
            ref = _ref(store, nid) or {}
            rec = store.nodes.get(nid) or {}
            evidence_ids = ([nid] if ref.get("class") == "Evidence"
                            else ms.support_tier(store, nid)["supports"])
            ref["provenance"] = [{
                "evidence": _ref(store, eid),
                "source": _ref(store, (store.nodes.get(eid) or {}).get("sourceDocument")),
                # No page or quote is pinned anywhere yet; lint L5 reports that.
                "page": (store.nodes.get(eid) or {}).get("wb:page"),
                "quote": (store.nodes.get(eid) or {}).get("wb:quote"),
            } for eid in evidence_ids]
            ref["status"] = rec.get("attr_Status")
            grounding.append(ref)
        inputs.append({
            "name": name, "value": item.get("schema:value"), "unit": item.get("schema:unitText"),
            "description": item.get("schema:description"),
            "role": b.get("role"), "role_basis": b.get("role_basis"),
            "status": _input_status(item),
            "grounded_in": grounding,
            "open_choices": [_choice(store, c) for c in as_list(item.get("spec:openChoice"))],
            "pending_requests": [_ref(store, r) for r in as_list(item.get("spec:pendingRequest"))],
            "derived_from": item.get("wasDerivedFrom"),
            "binding": ({"study": b.get("study"), "field": b.get("field"),
                         "state": "bound" if b.get("study") in study_slugs else "proposed"}
                        if b.get("study") else None),
        })

    readouts = []
    for item in as_list(card.get("spec:readout")):
        name = str(item.get("schema:name"))
        role_text = str(item.get("spec:role") or "")
        role = (b_readouts.get(name) or {}).get("role") or (
            "calibration" if role_text.lower().startswith("calibration") else "validation")
        choices = [_choice(store, c) for c in as_list(item.get("spec:openChoice"))]
        readouts.append({
            "name": name, "measures": item.get("spec:measures"),
            "description": item.get("schema:description"),
            "role": role, "role_note": role_text or None,
            "comparators": [{"description": c.get("schema:description"),
                             "evidence": _ref(store, c.get("spec:evidence")),
                             "source": _ref(store, c.get("spec:sourceDocument"))}
                            for c in as_list(item.get("spec:comparator"))],
            "open_choices": choices,
            "provisional": any(c["open"] for c in choices),
            "derived_from": item.get("wasDerivedFrom"),
        })

    def dependents(nid: str) -> list[dict]:
        out = [{"kind": "input", "name": i["name"]} for i in inputs
               if any(c["id"] == nid for c in i["open_choices"])]
        out += [{"kind": "readout", "name": r["name"]} for r in readouts
                if any(c["id"] == nid for c in r["open_choices"])]
        return out

    decided, open_choices, author_questions = [], [], []
    for nid, rec in store.nodes.items():
        ts = types_of(rec)
        row = {"id": nid, "title": store.title(nid), "number": rec.get("spec:registerNumber"),
               "text": _text(rec), "dependents": dependents(nid)}
        if "spec:DecidedChoice" in ts:
            decided.append({**row, "decided_on": rec.get("spec:decidedOn"),
                            "decided_by": store.title(rec["spec:decidedBy"])
                            if rec.get("spec:decidedBy") else None})
        elif "spec:OpenChoice" in ts:
            open_choices.append({**row, "settled_by": rec.get("spec:settledBy"),
                                 "recommendation": rec.get("spec:recommendation")})
        elif "spec:QuestionForAuthors" in ts:
            author_questions.append({"id": nid, "title": store.title(nid)})
    decided.sort(key=lambda d: (d["decided_on"] or "", d["title"]), reverse=True)
    open_choices.sort(key=lambda d: d["number"] or 99)

    requests = []
    for rec in store.by_class("Request"):
        nid = rec["@id"]
        requests.append({
            "id": nid, "title": store.title(nid),
            "platform": (store.platform_type(rec) or {}).get("label"),
            "candidate": store.is_candidate(rec),
            "target": _ref(store, rec.get("request_target")),
            "blocks": [i["name"] for i in inputs
                       if any((r or {}).get("id") == nid for r in i["pending_requests"])],
            "issue_type": rec.get("attr_Issue_type"),
        })
    requests.sort(key=lambda r: (-len(r["blocks"]), r["target"] is None, r["title"]))

    b_stages = bindings.get("stages") or {}
    stages = []
    for nid, rec in store.nodes.items():
        if "spec:Stage" not in types_of(rec):
            continue
        n = rec.get("spec:stageNumber")
        bound = []
        for s in as_list(b_stages.get(n) or b_stages.get(str(n))):
            entry = dict(s)
            if entry.get("study"):
                entry["exists"] = entry["study"] in study_slugs
            if entry.get("mira"):
                entry["record"] = _ref(store, entry["mira"])
            bound.append(entry)
        stages.append({"id": nid, "number": n, "text": _text(rec), "bound": bound})
    stages.sort(key=lambda s: s["number"] or 99)

    view = {
        "view": "spec", "available": True, "pin": _pin(store.root), "types": _types(store),
        "title": store.title(card["@id"]),
        "document": next(({"id": i, "title": store.title(i)} for i, r in store.nodes.items()
                          if "schema:CreativeWork" in types_of(r)), None),
        "protocol": _ref(store, card.get("spec:forProtocol")),
        "mode": bindings.get("mode") or "draft",
        "inputs": inputs, "readouts": readouts,
        "decided": decided, "open": open_choices, "author_questions": author_questions,
        "requests": requests, "stages": stages,
        "engines": bindings.get("engines") or [],
    }
    view["lint"] = lint(view, study_tests=bindings.get("study_tests") or [])
    return view


def lint(view: dict, study_tests: Optional[list[dict]] = None) -> list[dict]:
    """Spec lint (design §5.2). Each finding: rule, severity, subject, message.

    ``study_tests`` is the list of behaviour tests bound studies declare, each
    ``{readout, classification}``; L1 checks them against readout roles.
    """
    out: list[dict] = []

    def add(rule: str, severity: str, subject: str, message: str) -> None:
        out.append({"rule": rule, "severity": severity, "subject": subject, "message": message})

    calibration = {r["name"] for r in view["readouts"] if r["role"] == "calibration"}
    for t in study_tests or []:
        if t.get("readout") in calibration and t.get("classification") != "calibration":
            add("L1", "error", t["readout"],
                f"calibrates the model, but `{t.get('name')}` in study {t.get('study')} uses it "
                f"as a {t.get('classification')} test")
    input_names = {i["name"].lower() for i in view["inputs"]}
    for r in view["readouts"]:
        if r["name"].lower() in input_names:
            add("L2", "error", r["name"], "declared as a readout and also set as an input")
        if r["provisional"]:
            nums = ", ".join(str(c["number"]) for c in r["open_choices"] if c["open"])
            add("L6", "warning", r["name"], f"provisional: depends on open choice {nums}")
    for i in view["inputs"]:
        if i["status"] == "waiting" and not i["pending_requests"]:
            add("L3", "error", i["name"], "waiting on data, but names no request")
        if not i["grounded_in"] and not i["open_choices"]:
            add("L4", "error", i["name"], "no grounding claim and no open choice explaining why")
        if not i["role"]:
            add("L4", "error", i["name"], "no role (input, calibrated or swept)")
        missing = sum(1 for g in i["grounded_in"] for p in g["provenance"]
                      if not (p["page"] and p["quote"]))
        if missing:
            add("L5", "strict", i["name"],
                f"{missing} grounding source{'s' if missing != 1 else ''} without a pinned page and quote")
        for g in i["grounded_in"]:
            if g.get("missing"):
                add("L9", "warning", i["name"],
                    f"grounded in `{g['id']}`, which is outside the pinned store")
            if g.get("tier") in ("weak", "untested", "contested", "opposed"):
                add("L7", "warning", i["name"], f"rests on a {g['tier']} claim: {g['title'][:90]}")
        if any(c["open"] for c in i["open_choices"]):
            nums = ", ".join(str(c["number"]) for c in i["open_choices"] if c["open"])
            add("L6", "warning", i["name"], f"provisional: depends on open choice {nums}")
    for s in view["stages"]:
        if not any(b.get("study") and b.get("exists") and b.get("kind") != "analog"
                   for b in s["bound"]):
            partial = [b.get("kind") for b in s["bound"] if b.get("exists") or b.get("mira")]
            add("L8", "warning", f"Stage {s['number']}",
                ("bound only to " + " and ".join(f"an {k} run" if k == "external" else f"an {k}"
                                                  for k in partial) + "; no workbench study yet")
                if partial else "no study implements this stage yet")
    return out


# -- Canvas page -----------------------------------------------------------------

def _board_image(store: ms.Store, board: str, shape_id: str) -> Optional[str]:
    """A Roam-canvas image cached under ``assets/boards/<board>/<shape id>.*``
    (downloaded once; the Roam URL carries a token), workspace-relative — or None."""
    bdir = store.root / "assets" / "boards" / board
    name = str(shape_id).split(":", 1)[-1]
    local = next(iter(sorted(bdir.glob(name + ".*"))), None) if bdir.is_dir() else None
    return str(local.relative_to(store.root.parent)) if local else None


def canvas_view(store: Store, board: Optional[str] = None) -> dict:
    cdir = store.root / "canvas"
    files = sorted(cdir.glob("*.json")) if cdir.is_dir() else []
    if not files:
        return {**empty("canvas"), "hint": "No board pinned under mira/canvas/."}
    path = next((p for p in files if p.stem == board), files[0])
    data = ms.read_json(path, {})
    grounded = _input_index(store, ms.read_bindings(store.root))
    card = _model_card(store) or {}
    values = {str(i.get("schema:name")): i.get("schema:value") for i in as_list(card.get("spec:input"))}
    blockers = {nid: True for i in as_list(card.get("spec:input"))
                for nid in as_list(i.get("spec:pendingRequest"))}

    remote = ms.read_json(store.root / "assets" / "remote.json", {})
    origin = {p["name"]: p.get("origin") or data.get("format") or "roam-canvas"
              for p in data.get("pages", [])}

    def join(nid: Optional[str]) -> dict:
        rec = store.nodes.get(nid) if nid else None
        if rec is None:
            return {"id": nid, "in_store": False}
        cls = store.mira_class(rec)
        out = {"id": nid, "in_store": True, "class": cls, "ntype": store.node_type(rec),
               "candidate": store.is_candidate(rec), "decision": _is_decision(rec)}
        if cls == "Evidence":
            out["figure"] = (_figures(store, rec) or [None])[0]
        if cls == "Claim" and not _is_decision(rec):
            out["tier"] = ms.support_tier(store, nid)["tier"]
        names = grounded.get(nid, [])
        if names:
            out["inputs"] = [{"name": n, "value": values.get(n)} for n in names]
        if cls == "Request":
            out["blocks_input"] = bool(blockers.get(nid))
        return out

    shapes = []
    for n in data.get("nodes", []):
        nid = f"roam:{n['uid']}" if n.get("uid") else _board_id(n)
        shapes.append({"kind": "node", "shape": n["shapeId"], "page": n.get("page"),
                       "x": n["x"], "y": n["y"], "w": n.get("w", 400), "h": n.get("h", 120),
                       "text": n.get("title"), "type": n.get("nodeTypeText"),
                       "kind_abbr": n.get("kind"), "formalize": n.get("formalize"),
                       "dashed": n.get("dash") == "dashed", **join(nid)})
    for b in data.get("blocks", []):
        shapes.append({"kind": "block", "shape": b["shapeId"], "page": b.get("page"),
                       "x": b["x"], "y": b["y"], "w": b.get("w", 400), "h": b.get("h", 180),
                       "text": b.get("text"), **join(f"roam:{b['blockUid']}" if b.get("blockUid") else None)})
    for g in data.get("geos", []):
        if (g.get("text") or "").strip():
            shapes.append({"kind": "note", "shape": g["shapeId"], "page": g.get("page"),
                           "x": g["x"], "y": g["y"], "w": g.get("w", 400), "h": g.get("h", 120),
                           "text": g.get("text")})
    for t in data.get("texts", []):
        shapes.append({"kind": "label", "shape": t["shapeId"], "page": t.get("page"),
                       "x": t["x"], "y": t["y"], "text": t.get("text"), "size": t.get("size"),
                       "w": None if t.get("autoSize", True) else t.get("w")})
    for i in data.get("images", []):
        src = i.get("src") or _board_image(store, path.stem, i["shapeId"])
        shapes.append({"kind": "image", "shape": i["shapeId"], "page": i.get("page"),
                       "x": i["x"], "y": i["y"], "w": i["w"], "h": i["h"], "text": i.get("name"),
                       "path": src, "url": None if src else remote.get(i["shapeId"])})
    for sp in data.get("subpages", []):
        shapes.append({"kind": "portal", "shape": sp["shapeId"], "page": sp.get("page"),
                       "x": sp["x"], "y": sp["y"], "w": sp.get("w", 380), "h": sp.get("h", 260),
                       "text": sp.get("title"), "subtitle": sp.get("subtitle"),
                       "target": sp.get("targetPageName")})

    by_id = {p["id"]: p for p in data.get("pages", [])}
    children: dict[Optional[str], list[dict]] = {}
    for p in data.get("pages", []):
        parent = p.get("parentPageId") if p.get("parentPageId") in by_id else None
        children.setdefault(parent, []).append(p)
    ordered: list[tuple[dict, list[str]]] = []

    def visit(p: dict, trail: list[str]) -> None:
        ordered.append((p, trail + [p["name"]]))
        for c in children.get(p["id"], []):
            visit(c, trail + [p["name"]])

    for root_page in children.get(None, []):
        visit(root_page, [])
    pages = []
    for p, trail in ordered:
        mine = [s for s in shapes if s.get("page") == p["name"]]
        portals = {s.get("target") for s in mine if s["kind"] == "portal"}
        pages.append({"name": p["name"], "trail": trail,
                      "parent": trail[-2] if len(trail) > 1 else None,
                      "origin": origin.get(p["name"]),
                      "n_shapes": len(mine),
                      "n_graph": sum(1 for s in mine if s.get("in_store")),
                      "unlinked_children": [c["name"] for c in children.get(p["id"], [])
                                            if c["name"] not in portals],
                      "backdrop": (data.get("backdrops") or {}).get(p["name"])})
    return {
        "view": "canvas", "available": True, "pin": _pin(store.root), "types": _types(store),
        "board": {"id": path.stem, "title": data.get("title"), "uid": data.get("pageUid")},
        "boards": [p.stem for p in files],
        "pages": pages, "shapes": shapes,
        "relations": [{"kind": str(r.get("label") or "").strip().lower(), "from": r.get("fromShapeId"),
                       "to": r.get("toShapeId")} for r in data.get("relations", [])],
    }


# -- MIRA store page ---------------------------------------------------------------

def _record_kind(store: Store, rec: dict) -> str:
    if ms._is_relation(rec):
        return "relation"
    cls = store.mira_class(rec)
    if cls:
        return cls
    ts = types_of(rec)
    for t, label in (("Item", "outline item"), ("NodeSchema", "node type"),
                     ("RelationDef", "relation type"), ("UserAccount", "account"),
                     ("Agent", "agent"), ("rdf:Property", "vocabulary term"),
                     ("rdfs:Class", "vocabulary term")):
        if t in ts:
            return label
    return "other"


def _tx_newest_first(root: Path) -> list[dict]:
    """Chained rows in chain (append) order, hand-staged rows before them by time."""
    rows = ms.read_jsonl(root / "tx.jsonl")
    legacy = sorted((r for r in rows if not r.get("id")), key=lambda r: r.get("ts") or "")
    return list(reversed(legacy + [r for r in rows if r.get("id")]))


def store_view(store: Store) -> dict:
    by_class: dict[str, int] = {}
    written: dict[str, int] = {}
    for rec in store.nodes.values():
        key = _record_kind(store, rec)
        by_class[key] = by_class.get(key, 0) + 1
        if rec.get("creator"):
            written[str(rec["creator"])] = written.get(str(rec["creator"]), 0) + 1
    agents = {a.get("account"): a for a in store.nodes.values() if "Agent" in types_of(a)}
    accounts = []
    for nid, rec in store.nodes.items():
        if "UserAccount" not in types_of(rec):
            continue
        agent = agents.get(nid) or {}
        name = str(agent.get("name") or rec.get("accountName") or nid)
        kind = agent.get("wb:kind") or (
            "system" if not agent else "agent" if name.lower().startswith("ai agent") else "person")
        accounts.append({"id": nid, "account": rec.get("accountName"), "name": name, "kind": kind,
                         "skill": agent.get("wb:skill"), "scope": agent.get("wb:scope"),
                         "records": written.get(nid, 0), "graph": store.graph_of[nid],
                         "demo": bool(agent.get("wb:demo"))})
    accounts.sort(key=lambda a: -a["records"])
    return {
        "view": "store", "available": True, "pin": _pin(store.root), "types": _types(store),
        "root": str(store.root.name) + "/",
        "totals": {"records": len(store.nodes), "relations": len(store.relations)},
        "by_class": dict(sorted(by_class.items(), key=lambda kv: -kv[1])),
        "graphs": [{"name": n, "records": c, "writable": n == "local"}
                   for n, c in store.graphs.items()],
        "accounts": accounts,
        "validation": ms.read_json(store.root / "validation.json", None),
        "tx": _tx_newest_first(store.root),
        "chain": mw.verify_chain(store.root),
        "api": API_SURFACE,
    }


def nodes_view(store: Store, cls: Optional[str] = None, q: Optional[str] = None,
               graph: Optional[str] = None, limit: int = 300) -> dict:
    ql = (q or "").strip().lower()
    rows = []
    for nid, rec in store.nodes.items():
        is_rel = ms._is_relation(rec)
        c = _record_kind(store, rec)
        if cls and c != cls:
            continue
        if graph and store.graph_of[nid] != graph:
            continue
        title = store.title(nid)
        if ql and ql not in title.lower() and ql not in nid.lower():
            continue
        rows.append({"id": nid, "title": title, "class": c, "ntype": store.node_type(rec),
                     "graph": store.graph_of[nid],
                     "candidate": (not is_rel) and store.is_candidate(rec)})
    return {"total": len(rows), "nodes": rows[:limit]}


def node_view(store: Store, node_id: str) -> Optional[dict]:
    rec = store.nodes.get(node_id)
    if rec is None:
        return None
    cls = store.mira_class(rec)
    out: dict[str, Any] = {
        "id": node_id, "title": store.title(node_id), "class": cls,
        "ntype": store.node_type(rec), "types": _types(store),
        "platform": (store.platform_type(rec) or {}).get("label"),
        "candidate": store.is_candidate(rec), "decision": _is_decision(rec),
        "graph": store.graph_of[node_id], "url": store.url(node_id),
        "text": _text(rec), "status": rec.get("attr_Status"),
        "created": rec.get("created"), "modified": rec.get("modified"),
        "writer": _writer(store, rec),
        "source": _ref(store, rec.get("sourceDocument")),
        "target": _ref(store, rec.get("request_target")),
        "relations_in": [{"kind": r.kind, "stated_by": r.stated_by, "node": _ref(store, r.source)}
                         for r in store.rel_in(node_id)],
        "relations_out": [{"kind": r.kind, "stated_by": r.stated_by,
                           "node": _ref(store, r.destination)} for r in store.rel_out(node_id)],
        "inputs": _input_index(store, {}).get(node_id, []),
        "canvas_pages": sorted(set(_canvas_index(store.root).get(node_id, []))),
        "raw": rec,
    }
    if cls == "Claim" and not out["decision"]:
        out["tier"] = ms.support_tier(store, node_id)
    if cls == "Evidence":
        out["context"] = evidence_context(store, rec)
        out["study"] = _ref(store, rec.get("observationOriginActivity"))
        out["run"] = rec.get("wb:run")
        out["cited_by"] = [str(r.get("schema:name")) for r in as_list((_model_card(store) or {}).get("spec:readout"))
                           if any(c.get("spec:evidence") == node_id
                                  for c in as_list(r.get("spec:comparator")))]
    return out


# -- route entry points -----------------------------------------------------------

def study_slugs(ws: Path) -> set[str]:
    """Slugs of the studies that exist in the workspace."""
    try:
        from vivarium_workbench.lib.workspace_paths import WorkspacePaths
        return {p.name for p in WorkspacePaths.load(Path(ws)).iter_study_dirs()}
    except Exception:  # noqa: BLE001 — a mockup view must not 500 on an odd workspace
        return set()


def build(ws: Path, view: str, **kw: Any) -> dict:
    """Build one page's payload for workspace *ws*; an ``available: False`` stub
    when the workspace has no store."""
    store = ms.load_store(Path(ws))
    if store is None:
        return empty(view)
    if view == "graph":
        return graph_view(store)
    if view == "spec":
        return spec_view(store, study_slugs(ws))
    if view == "canvas":
        return canvas_view(store, kw.get("board"))
    if view == "store":
        return store_view(store)
    if view == "spaces":
        return spaces_view(store, Path(ws))
    if view == "search":
        return {"available": True, **search_view(store, kw.get("q"), kw.get("ntype"), kw.get("space"))}
    if view == "types":
        return {"available": True, "grammar": store.grammar}
    if view == "log":
        rows = [t for t in mw.tx_rows(store.root) if t.get("id")]
        since = kw.get("since")
        if since:
            ids = [t["id"] for t in rows]
            rows = rows[ids.index(since) + 1:] if since in ids else rows
        return {"available": True, "head": mw.head(store.root), "transactions": rows}
    if view == "nodes":
        return {"available": True, **nodes_view(store, kw.get("cls"), kw.get("q"), kw.get("graph"))}
    if view == "node":
        node = node_view(store, str(kw.get("node_id")))
        return {"available": True, "node": node}
    raise ValueError(view)
