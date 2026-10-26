"""Workspace MIRA store — write side: the local discourse graph.

Agents and people write here instead of into the shared upstream graph. Three
kinds of space, all under ``mira/graph/``:

  imported/*.jsonld   mirrors of upstream sources; never written by these routes
  spaces/<name>.jsonld  one **scratch** space per account: free writes and
                      revisions, no gate, readable by everyone
  local.jsonld        the **shared** local graph: what a scratch space submits,
                      or what is proposed directly, lands here as a candidate and
                      waits for a person to accept or reject it

Every operation validates its whole batch first and refuses it whole on any
error, then appends one row to ``mira/tx.jsonl``. Rows are hash-chained
(``id`` = sha256 of ``prev`` + the row), and a writer can pass ``expected_head``
to be told (409) when someone else wrote first. A refusal is logged too.

Design: docs/superpowers/specs/2026-10-02-knowledge-layer-design.md (§4).

STATUS — illustrative mockup (status and roadmap: docs/knowledge-layer/README.md)
  Works:       propose / submit / revise / promote / write_node, batch checks
               V1–V7, the hash-chained log, 409 on a stale ``expected_head``.
               Covered by tests/test_knowledge_layer.py.
  Stand-in:    MOCKUP — a single-process, file-backed stand-in for a real
               discourse-graph or MIRA database: the lock below serialises writers
               within one server only, and accounts are self-declared records (see
               ``account`` and ``local_person``), so nothing authenticates who writes
               or who accepts. ``pin`` and ``push`` are not built.
  Local only:  writes land in the workspace's ``mira/graph/`` files.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import subprocess
import threading
from pathlib import Path
from typing import Any, Optional

from vivarium_workbench.lib import mira_store as ms
from vivarium_workbench.lib.mira_store import Store, as_list, types_of

# MOCKUP: serialises writers within this process only. Two servers on one workspace
# are kept apart solely by ``expected_head``; a real store needs its own concurrency.
_LOCK = threading.Lock()
MIRA_CONTEXT = "https://purl.org/mira-science/mira.jsonld"
WB = "urn:vivarium-workbench:knowledge#"
#: Fields the server stamps; a writer may neither send nor revise them.
STAMPED = ("creator", "created", "prov:wasGeneratedBy", "wb:space", "wb:candidateStatus",
           "wb:decidedBy", "wb:decidedOn", "wb:decisionReason", "wb:revisedBy", "modified")
NODE_CLASSES = ("Claim", "Evidence", "Question", "Request")


class Refused(Exception):
    """A write that must not happen: (http status, payload)."""

    def __init__(self, status: int, payload: dict):
        super().__init__(payload.get("reason"))
        self.status, self.payload = status, payload


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# -- transaction log ------------------------------------------------------------

def tx_rows(root: Path) -> list[dict]:
    return ms.read_jsonl(root / "tx.jsonl")


def head(root: Path) -> Optional[str]:
    """Id of the last chained transaction (rows staged by hand have no id)."""
    return next((r["id"] for r in reversed(tx_rows(root)) if r.get("id")), None)


def _append_tx(root: Path, row: dict) -> dict:
    row = {"prev": head(root), **row}
    body = json.dumps(row, sort_keys=True, ensure_ascii=False)
    row = {"id": hashlib.sha256(((row["prev"] or "") + body).encode()).hexdigest()[:16], **row}
    with (root / "tx.jsonl").open("a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def verify_chain(root: Path) -> dict:
    """Recompute every chained row's id; report the first break, if any."""
    prev, n = None, 0
    for row in tx_rows(root):
        if not row.get("id"):
            continue
        body = {k: v for k, v in row.items() if k != "id"}
        want = hashlib.sha256(((prev or "") + json.dumps(body, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()[:16]
        if row.get("prev") != prev or row["id"] != want:
            return {"ok": False, "rows": n, "broken_at": row["id"]}
        prev, n = row["id"], n + 1
    return {"ok": True, "rows": n, "head": prev}


# -- graph files -------------------------------------------------------------------

def _space_file(root: Path, space: str) -> Path:
    if space == "shared":
        return root / "graph" / "local.jsonld"
    return root / "graph" / "spaces" / (space.split("/", 1)[1] + ".jsonld")


def _read(path: Path, store: Store) -> dict:
    if path.is_file():
        return json.loads(path.read_text())
    prefixes = {k: v for k, v in store.prefixes.items() if k in ("roam", "spec", "board", "schema")}
    return {"@context": [MIRA_CONTEXT, {**prefixes, "wb": WB, "prov": "http://www.w3.org/ns/prov#"}], "@graph": []}


def _write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)                       # atomic: a reader never sees half a file


# -- accounts ------------------------------------------------------------------------

def account(store: Store, account_id: Optional[str]) -> Optional[dict]:
    """{id, name, kind} of a UserAccount; kind is person | agent | system."""
    rec = store.nodes.get(account_id or "")
    if rec is None or "UserAccount" not in types_of(rec):
        return None
    agent = next((a for a in store.nodes.values() if "Agent" in types_of(a) and a.get("account") == account_id), {})
    name = str(agent.get("name") or rec.get("accountName") or account_id)
    # MOCKUP: kind comes from the record itself (or a name heuristic), not from a
    # sign-in — any caller can name any account as its actor.
    kind = agent.get("wb:kind") or ("system" if not agent else "agent" if name.lower().startswith("ai agent") else "person")
    return {"id": account_id, "name": name, "account_name": str(rec.get("accountName") or name), "kind": kind}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "x"


def local_person(ws: Path) -> dict:
    """The person at this workbench: ``git config user.name`` of the workspace.

    MOCKUP: a stand-in for real identity (the workbench's GitHub login); the
    account is created in the shared local graph the first time it is needed.
    """
    try:
        name = subprocess.run(["git", "-C", str(ws), "config", "user.name"], capture_output=True,
                              text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        name = ""
    name = name or "local user"
    return {"id": f"wb:account/{_slug(name)}", "name": name}


def _ensure_person(store: Store, root: Path, person: dict) -> None:
    if person["id"] in store.nodes:
        return
    path = _space_file(root, "shared")
    doc = _read(path, store)
    doc["@graph"] += [
        {"@id": person["id"], "@type": "UserAccount", "accountName": person["name"]},
        {"@id": person["id"].replace("wb:account/", "wb:agent/"), "@type": "Agent", "name": person["name"],
         "account": person["id"], "wb:kind": "person"},
    ]
    _write(path, doc)


# -- validation ----------------------------------------------------------------------

def _type_name(store: Store, rec: dict) -> Optional[str]:
    abbr = store.node_type(rec)
    return (store.node_types().get(abbr) or {}).get("name") if abbr else None


def validate_batch(store: Store, records: list[dict], space: str) -> tuple[list[dict], list[dict]]:
    """Profile checks on a batch against the store it would join. Returns
    ``(errors, warnings)``, each ``{record, rule, message}``."""
    errors: list[dict] = []
    warnings: list[dict] = []

    def err(rec: Any, rule: str, message: str) -> None:
        errors.append({"record": rec.get("@id") if isinstance(rec, dict) else None, "rule": rule, "message": message})

    batch = {r["@id"]: r for r in records if isinstance(r, dict) and isinstance(r.get("@id"), str)}
    resolve = lambda i: batch.get(i) or store.nodes.get(i)        # noqa: E731
    grammar = {str(t.get("kind")): t for t in store.grammar.get("relationTypes", [])}
    for rec in records:
        if not isinstance(rec, dict) or not isinstance(rec.get("@id"), str) or not rec.get("@type"):
            err(rec, "V1", "every record needs an @id and an @type")
            continue
        if rec["@id"] in store.nodes:
            err(rec, "V3", "this id already exists in the store; revise it instead")
        for key in STAMPED:
            if key in rec and key != "created":
                err(rec, "V2", f"`{key}` is stamped by the server")
        if ms._is_relation(rec):
            src, dst = resolve(rec["source"]), resolve(rec["destination"])
            if src is None or dst is None:
                err(rec, "V4", "a relation's source and destination must resolve in the store or the batch")
                continue
            kind = ms._relation_kind(rec, {**store.nodes, **batch})
            rule = grammar.get(kind)
            if grammar and rule is None:
                err(rec, "V5", f"`{kind}` is not a relation in this graph's grammar")
            elif rule:
                s_name, d_name = _type_name(store, src), _type_name(store, dst)
                by_name = {t.get("name"): t for t in store.grammar.get("nodeTypes", [])}
                d_ok = d_name in rule["to"] or (d_name is None and store.mira_class(dst) in
                                                {by_name.get(n, {}).get("mira") for n in rule["to"]})
                if s_name not in rule["from"] or not d_ok:
                    err(rec, "V5", f"`{kind}` runs from {' or '.join(rule['from'])} to {' or '.join(rule['to'])}; "
                                   f"this one runs from {s_name or store.mira_class(src) or 'an untyped record'} "
                                   f"to {d_name or store.mira_class(dst) or 'an untyped record'}")
            continue
        cls = store.mira_class(rec)
        if cls in NODE_CLASSES:
            abbr = store.node_type(rec)
            if store.grammar.get("nodeTypes") and abbr is None:
                err(rec, "V7", "a node needs a type from this graph's grammar (wb:nodeType)")
            if not str(rec.get("title") or "").strip():
                err(rec, "V7", "a node needs a title")
            if space == "shared":
                if abbr == "RES" and not ((rec.get("observationOriginActivity") or rec.get("wb:study")) and rec.get("wb:run")):
                    err(rec, "V6", "a result names the study and the run it comes from")
                if abbr == "EVD" and not (rec.get("sourceDocument") or rec.get("wb:citekey")):
                    err(rec, "V6", "evidence names its source document")
            if abbr == "RES" and not rec.get("wb:chart"):
                warnings.append({"record": rec["@id"], "rule": "W1", "message": "a result candidate should carry its plot"})
            for key in ("observationOriginActivity", "sourceDocument", "request_target"):
                if isinstance(rec.get(key), str) and resolve(rec[key]) is None:
                    err(rec, "V4", f"`{key}` points at {rec[key]}, which is not in the store")
    return errors, warnings


# -- operations ------------------------------------------------------------------------

def _begin(ws: Path, body: dict, need_person: bool = False) -> tuple[Store, Path, dict]:
    store = ms.load_store(ws)
    if store is None:
        raise Refused(404, {"ok": False, "reason": "no store", "message": "this workspace has no mira/ store"})
    root = store.root
    if need_person and not body.get("actor"):
        person = local_person(ws)
        _ensure_person(store, root, person)
        store = ms.load_store(ws)
        body["actor"] = person["id"]
    actor = account(store, body.get("actor"))
    if actor is None:
        raise Refused(422, {"ok": False, "reason": "invalid", "errors": [
            {"record": None, "rule": "V2", "message": f"actor {body.get('actor')!r} is not an account in the store"}]})
    if need_person and actor["kind"] != "person":
        raise Refused(403, {"ok": False, "reason": "forbidden", "message": "only a person can accept or reject a candidate"})
    expected = body.get("expected_head")
    if expected is not None and expected != head(root):
        raise Refused(409, {"ok": False, "reason": "stale", "head": head(root)})
    return store, root, actor


def _tx(root: Path, actor: dict, op: str, target: str, records: list[str], summary: str,
        activity: Optional[dict] = None, errors: int = 0, warnings: int = 0, detail: Optional[list] = None) -> dict:
    row = {"ts": now(), "actor": actor["id"], "actor_name": actor["name"], "kind": actor["kind"], "op": op,
           "target": target, "records": records, "summary": summary, "activity": activity or None,
           "validation": {"errors": errors, "warnings": warnings}}
    if detail:
        row["detail"] = detail
    return _append_tx(root, row)


def _refuse(root: Path, actor: dict, target: str, errors: list[dict], activity: Optional[dict]) -> None:
    _tx(root, actor, "refused", target, [e["record"] for e in errors if e.get("record")],
        f"batch refused: {errors[0]['rule']} — {errors[0]['message']}", activity, errors=len(errors), detail=errors)
    raise Refused(422, {"ok": False, "reason": "invalid", "errors": errors})


def propose(ws: Path, body: dict) -> dict:
    """Write a batch of records into the shared graph (as candidates) or the
    actor's scratch space. See the module docstring; body:
    ``{actor, activity?, space: "shared"|"scratch", records: [...], expected_head?}``."""
    with _LOCK:
        store, root, actor = _begin(ws, body)
        records = [dict(r) for r in as_list(body.get("records"))]
        space = "shared" if body.get("space", "shared") == "shared" else f"scratch/{_slug(actor['account_name'])}"
        target = "graph/local" if space == "shared" else f"graph/spaces/{space.split('/', 1)[1]}"
        activity = body.get("activity") or {}
        errors, warnings = validate_batch(store, records, space)
        if not records:
            errors.append({"record": None, "rule": "V1", "message": "an empty batch"})
        if errors:
            _refuse(root, actor, target, errors, activity)
        nodes = [r for r in records if not ms._is_relation(r)]
        summary = body.get("summary") or (
            f"{len(nodes)} record{'s' if len(nodes) != 1 else ''}"
            + (f" and {len(records) - len(nodes)} relation{'s' if len(records) - len(nodes) != 1 else ''}" if len(records) > len(nodes) else ""))
        row = _tx(root, actor, "propose", target, [r["@id"] for r in records], summary, activity, warnings=len(warnings),
                  detail=warnings or None)
        act_id = f"wb:activity/{row['id']}"
        for r in records:
            r.update({"creator": actor["id"], "prov:wasGeneratedBy": act_id, "wb:space": space})
            r.setdefault("created", row["ts"])
            if space == "shared":
                r["wb:candidateStatus"] = "candidate"
        path = _space_file(root, space)
        doc = _read(path, store)
        doc["@graph"] += records + [{
            "@id": act_id, "@type": "prov:Activity", "prov:wasAssociatedWith": actor["id"], "created": row["ts"],
            **{f"wb:{k}": v for k, v in activity.items() if k in ("skill", "session", "study", "run") and v}}]
        _write(path, doc)
        return {"ok": True, "head": row["id"], "tx": row, "written": [r["@id"] for r in records], "warnings": warnings}


def submit(ws: Path, body: dict) -> dict:
    """Move records from the actor's scratch space into the shared graph, where
    they become candidates. Relations the actor drew between or from them come
    along. Body: ``{actor, ids: [...], expected_head?}``."""
    with _LOCK:
        store, root, actor = _begin(ws, body)
        space = f"scratch/{_slug(actor['account_name'])}"
        path = _space_file(root, space)
        doc = _read(path, store)
        ids = set(as_list(body.get("ids")))
        mine = {r.get("@id"): r for r in doc["@graph"]}
        missing = sorted(ids - set(mine))
        if missing or not ids:
            _refuse(root, actor, "graph/local", [{"record": m, "rule": "V4", "message": "not in your scratch space"}
                                                 for m in missing] or [{"record": None, "rule": "V1", "message": "nothing to submit"}], None)
        moving = [r for r in doc["@graph"] if r.get("@id") in ids
                  or (ms._is_relation(r) and r.get("source") in ids)]
        move_ids = {r["@id"] for r in moving}
        # validate as a shared batch, against the store without the records being moved
        rest = ms.Store(root=store.root, nodes={k: v for k, v in store.nodes.items() if k not in move_ids},
                        graph_of=store.graph_of, graphs=store.graphs, relations=store.relations,
                        context=store.context, prefixes=store.prefixes, grammar=store.grammar)
        bare = [{k: v for k, v in r.items() if k not in STAMPED or k == "created"} for r in moving]
        errors, warnings = validate_batch(rest, bare, "shared")
        if errors:
            _refuse(root, actor, "graph/local", errors, None)
        row = _tx(root, actor, "submit", "graph/local", sorted(move_ids),
                  f"{len(ids)} record{'s' if len(ids) != 1 else ''} from {space} to the shared graph", warnings=len(warnings),
                  detail=warnings or None)
        for r in moving:
            r.update({"wb:space": "shared", "wb:candidateStatus": "candidate", "wb:submittedOn": row["ts"]})
        doc["@graph"] = [r for r in doc["@graph"] if r.get("@id") not in move_ids]
        shared_path = _space_file(root, "shared")
        shared = _read(shared_path, store)
        shared["@graph"] += moving
        _write(shared_path, shared)
        _write(path, doc)
        return {"ok": True, "head": row["id"], "tx": row, "written": sorted(move_ids), "warnings": warnings}


def revise(ws: Path, body: dict) -> dict:
    """Change fields of a record the actor wrote: anything in its scratch space,
    or one of its candidates in the shared graph. Not its @id, @type or stamped
    fields. Body: ``{actor, id, set: {...}, expected_head?}``."""
    with _LOCK:
        store, root, actor = _begin(ws, body)
        rid, changes = body.get("id"), dict(body.get("set") or {})
        rec = store.nodes.get(rid or "")
        graph = store.graph_of.get(rid or "", "")
        target = "graph/local" if graph == "local" else f"graph/{graph}"
        errors = []
        if rec is None or not (graph == "local" or graph.startswith("spaces/")):
            errors.append({"record": rid, "rule": "V4", "message": "only records in the local graph can be revised"})
        elif rec.get("creator") != actor["id"]:
            errors.append({"record": rid, "rule": "V2", "message": "only the account that wrote a record can revise it"})
        elif graph == "local" and rec.get("wb:candidateStatus") != "candidate":
            errors.append({"record": rid, "rule": "V2", "message": "a decided candidate can no longer be revised"})
        errors += [{"record": rid, "rule": "V2", "message": f"`{k}` cannot be revised"}
                   for k in changes if k in STAMPED or k in ("@id", "@type")]
        if not changes:
            errors.append({"record": rid, "rule": "V1", "message": "nothing to change"})
        if errors:
            _refuse(root, actor, target, errors, body.get("activity"))
        path = _space_file(root, "shared" if graph == "local" else "scratch/" + graph.split("/", 1)[1])
        doc = _read(path, store)
        row = _tx(root, actor, "revise", target, [rid], body.get("summary") or f"changed {', '.join(sorted(changes))}",
                  body.get("activity"))
        for r in doc["@graph"]:
            if r.get("@id") == rid:
                r.update(changes)
                r.update({"modified": row["ts"], "wb:revisedBy": actor["id"]})
        _write(path, doc)
        return {"ok": True, "head": row["id"], "tx": row, "written": [rid]}


def promote(ws: Path, body: dict) -> dict:
    """A person accepts or rejects candidates in the shared graph. Body:
    ``{actor?, ids: [...], decision: "accept"|"reject", reason?, expected_head?}``;
    without ``actor`` the person at this workbench is used."""
    with _LOCK:
        store, root, actor = _begin(ws, body, need_person=True)
        decision = body.get("decision")
        ids = set(as_list(body.get("ids")))
        errors = [] if decision in ("accept", "reject") else [
            {"record": None, "rule": "V1", "message": "decision is accept or reject"}]
        for rid in sorted(ids):
            rec = store.nodes.get(rid)
            if rec is None or store.graph_of.get(rid) != "local":
                errors.append({"record": rid, "rule": "V4", "message": "not a record of the shared local graph"})
            elif rec.get("wb:candidateStatus") != "candidate":
                errors.append({"record": rid, "rule": "V2", "message": f"already {rec.get('wb:candidateStatus')}"})
        if errors or not ids:
            _refuse(root, actor, "graph/local", errors or [{"record": None, "rule": "V1", "message": "nothing to decide"}], None)
        status = "accepted" if decision == "accept" else "rejected"
        path = _space_file(root, "shared")
        doc = _read(path, store)
        touched = [r for r in doc["@graph"] if r.get("@id") in ids
                   or (ms._is_relation(r) and r.get("source") in ids and r.get("wb:candidateStatus") == "candidate")]
        row = _tx(root, actor, "promote" if decision == "accept" else "reject", "graph/local",
                  sorted(r["@id"] for r in touched),
                  f"{status} {len(ids)} candidate{'s' if len(ids) != 1 else ''}"
                  + (f": {body['reason']}" if body.get("reason") else ""))
        for r in touched:
            r.update({"wb:candidateStatus": status, "wb:decidedBy": actor["id"], "wb:decidedOn": row["ts"]})
            if body.get("reason"):
                r["wb:decisionReason"] = body["reason"]
        _write(path, doc)
        return {"ok": True, "head": row["id"], "tx": row, "written": sorted(r["@id"] for r in touched)}


# -- the discourse-graph surface: write a node the way an agent thinks of one ----------------

def node_records(store: Store, body: dict) -> list[dict]:
    """Turn ``{type, text, id?, source?, study?, run?, chart?, target?, notes?,
    bears_on: [{kind, to}]}`` into MIRA records: the node, plus one reified
    relation per ``bears_on`` entry."""
    types = store.node_types()
    t = types.get(str(body.get("type") or "").upper())
    if t is None or not t.get("mira"):
        raise Refused(422, {"ok": False, "reason": "invalid", "errors": [{
            "record": None, "rule": "V7", "message": f"type must be one of {', '.join(a for a, x in types.items() if x.get('mira'))}"}]})
    text = " ".join(str(body.get("text") or "").split())
    rid = body.get("id") or f"wb:n/{t['abbr'].lower()}-{hashlib.sha256(text.encode()).hexdigest()[:10]}"
    source = body.get("source")
    tail = f" - {source}" if t.get("needsSource") and isinstance(source, str) and source.startswith("@") else ""
    rec: dict[str, Any] = {"@id": rid, "@type": [t["mira"]], "wb:nodeType": t["abbr"],
                           "title": f"{t['abbr']} - {text}{tail}", "wb:statement": text}
    if isinstance(source, str):
        rec["wb:citekey" if source.startswith("@") else "sourceDocument"] = source
    if body.get("study"):
        key = "observationOriginActivity" if str(body["study"]) in store.nodes else "wb:study"
        rec[key] = body["study"]
    for key, field in (("run", "wb:run"), ("chart", "wb:chart"), ("target", "request_target"), ("demo", "wb:demo")):
        if body.get(key):
            rec[field] = body[key]
    if body.get("notes"):
        rec["description"] = {"@type": "Item", "format": "text/markdown", "content": str(body["notes"])}
    out = [rec]
    for i, b in enumerate(as_list(body.get("bears_on"))):
        kind = str(b.get("kind") or "").lower()
        mira_kind = [kind] if kind in ms.MIRA_RELATIONS else []
        out.append({"@id": f"{rid}/rel{i + 1}", "@type": [f"wb:{kind.capitalize()}", *mira_kind],
                    "title": f"{rec['title'][:60]} -{kind}-> {store.title(str(b.get('to')))[:60]}",
                    "source": rid, "destination": b.get("to"),
                    **({"wb:demo": True} if body.get("demo") else {})})
    return out


def write_node(ws: Path, body: dict) -> dict:
    store = ms.load_store(ws)
    if store is None:
        raise Refused(404, {"ok": False, "reason": "no store"})
    return propose(ws, {"actor": body.get("actor"), "activity": body.get("activity"), "space": body.get("space", "scratch"),
                        "records": node_records(store, body), "expected_head": body.get("expected_head"),
                        "summary": body.get("summary")})
