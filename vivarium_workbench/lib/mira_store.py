"""Workspace MIRA store — read side (knowledge-layer mockup).

The store is a set of JSON-LD files under ``<workspace>/mira/`` in the MIRA
vocabulary (http://purl.org/mira-science/mira#). This module loads them into an
index and answers the questions the knowledge pages ask: what class is this
record, which relations touch it, and how well supported is this claim.

Design: docs/superpowers/specs/2026-10-02-knowledge-layer-design.md (§4).
The write side (propose / submit / revise / promote) is lib/mira_writes.py;
``pin`` and ``push`` are designed there and not implemented.

STATUS — illustrative mockup (status and roadmap: docs/knowledge-layer/README.md)
  Works:       loads the store, merges overlays by @id, indexes nodes and reified
               relations, resolves node types from the copied grammar, computes
               support tiers. Covered by tests/test_knowledge_layer.py.
  Stand-in:    MOCKUP — JSON-LD files on disk stand in for a discourse-graph / MIRA
               database; the imported graphs are hand-made pins of an upstream graph.
  Local only:  the store is the workspace's ``mira/`` folder; figures and board
               images it points at are cached in git-ignored ``assets/``.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

import yaml

#: MIRA classes a record can be an instance of, in display order.
MIRA_CLASSES = (
    "Question", "Claim", "Evidence", "Request", "SourceDocument",
    "Study", "Protocol",
)
#: MIRA relation predicates that appear as reified relation types.
MIRA_RELATIONS = ("supports", "opposes", "addresses")
TIERS = ("solid", "mixed", "weak", "untested", "contested", "opposed")


def mira_dir(ws: Path) -> Path:
    """The store directory: ``layout.mira`` in workspace.yaml, else ``mira/``.

    ``mira`` is not yet one of viva-workspace's ``LAYOUT_KEYS``, so the layout
    map is read here directly.
    """
    ws = Path(ws)
    cfg = ws / "workspace.yaml"
    if cfg.is_file():
        try:
            layout = (yaml.safe_load(cfg.read_text()) or {}).get("layout") or {}
            if isinstance(layout, dict) and layout.get("mira"):
                return ws / str(layout["mira"])
        except yaml.YAMLError:
            pass
    return ws / "mira"


def as_list(value: Any) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def types_of(rec: dict) -> list[str]:
    return [t for t in as_list(rec.get("@type")) if isinstance(t, str)]


@dataclass(frozen=True)
class Relation:
    id: str
    kind: str            # supports | opposes | addresses | informs | <label>
    source: str
    destination: str
    stated_by: str       # "graph" (a stored relation) | "structure" | "workbench"
    graph: str


@dataclass
class Store:
    root: Path
    nodes: dict[str, dict] = field(default_factory=dict)
    graph_of: dict[str, str] = field(default_factory=dict)
    graphs: dict[str, int] = field(default_factory=dict)
    relations: list[Relation] = field(default_factory=list)
    context: list = field(default_factory=list)
    prefixes: dict[str, str] = field(default_factory=dict)
    grammar: dict = field(default_factory=dict)

    # -- node grammar (the source graph's own node types and colours) --------
    def node_types(self) -> dict[str, dict]:
        """abbr → {name, color, mira}, from ``mira/grammar.json``."""
        out = {t["abbr"]: t for t in self.grammar.get("nodeTypes", [])}
        out.update({t["abbr"]: t for t in self.grammar.get("boardKinds", [])})
        return out

    def node_type(self, rec: dict) -> Optional[str]:
        """The graph node type of a record, as its abbreviation (EVD, CLM, RES, ...).

        Resolution order: an explicit ``wb:nodeType``; the platform type id; the
        platform type's label (so "Claim candidate" is a Claim); the MIRA class.
        None for records that are not graph nodes (decisions, outline items).
        """
        types = self.grammar.get("nodeTypes", [])
        if not types or _is_relation(rec):
            return None
        by_abbr = {t["abbr"]: t for t in self.node_types().values()}
        if rec.get("wb:nodeType") in by_abbr:
            return rec["wb:nodeType"]
        ts = types_of(rec)
        if any(t.startswith("spec:") for t in ts):
            return None
        by_id = {t["id"]: t["abbr"] for t in types}
        for t in ts:
            if t.split(":", 1)[-1] in by_id:
                return by_id[t.split(":", 1)[-1]]
        pt = self.platform_type(rec)
        if pt:
            label = str(pt["label"]).lower()
            for t in sorted(types, key=lambda t: -len(t["name"])):
                if label.startswith(t["name"].lower()):
                    return t["abbr"]
        cls = self.mira_class(rec)
        for t in types:                      # first grammar type of that MIRA class
            if t.get("mira") == cls:
                return t["abbr"]
        return None

    def figure(self, fig_id: str) -> Optional[dict]:
        """A figure record resolved to something a browser can load: a file under
        ``mira/assets/figures/`` when it has been cached, else its remote URL."""
        rec = self.nodes.get(fig_id) or {}
        name = fig_id.rsplit("/", 1)[-1]
        fdir = self.root / "assets" / "figures"
        local = next(iter(sorted(fdir.glob(name + ".*"))), None) if fdir.is_dir() else None
        remote = read_json(self.root / "assets" / "remote.json", {}).get(fig_id)
        if local is None and not remote:
            return None
        return {"id": fig_id, "ref": rec.get("schema:name"), "caption": rec.get("schema:caption"),
                "path": str(local.relative_to(self.root.parent)) if local else None,
                "url": None if local else remote, "cached": local is not None}

    # -- record typing -----------------------------------------------------
    def schemas(self) -> dict[str, dict]:
        """Platform node types: NodeSchema records keyed by id."""
        return {i: r for i, r in self.nodes.items() if "NodeSchema" in types_of(r)}

    def mira_class(self, rec: dict) -> Optional[str]:
        ts = types_of(rec)
        for c in MIRA_CLASSES:
            if c in ts:
                return c
        return None

    def platform_type(self, rec: dict) -> Optional[dict]:
        """The platform NodeSchema a record is typed by, as {id, label}."""
        schemas = self.schemas()
        for t in types_of(rec):
            if t in schemas:
                return {"id": t, "label": schemas[t].get("label") or t}
        return None

    def is_candidate(self, rec: dict) -> bool:
        pt = self.platform_type(rec)
        if pt and "candidate" in str(pt["label"]).lower():
            return True
        return rec.get("wb:candidateStatus") == "candidate"

    def title(self, node_id: str) -> str:
        rec = self.nodes.get(node_id) or {}
        text = (rec.get("title") or rec.get("label") or rec.get("name")
                or rec.get("accountName"))
        if not text and isinstance(rec.get("content"), str):   # an outline Item: its first line
            first = rec["content"].strip().splitlines()[0] if rec["content"].strip() else ""
            text = first.replace("**", "")[:140]
        return str(text or node_id)

    def url(self, node_id: str) -> Optional[str]:
        """Expand a compact id to a dereferenceable URL when its prefix is one."""
        if ":" not in node_id:
            return None
        prefix, local = node_id.split(":", 1)
        base = self.prefixes.get(prefix)
        if base and base.startswith("http"):
            return base + local
        return node_id if node_id.startswith("http") else None

    # -- relations ----------------------------------------------------------
    def rel_out(self, node_id: str) -> list[Relation]:
        return [r for r in self.relations if r.source == node_id]

    def rel_in(self, node_id: str) -> list[Relation]:
        return [r for r in self.relations if r.destination == node_id]

    def by_class(self, cls: str) -> list[dict]:
        return [r for r in self.nodes.values() if self.mira_class(r) == cls
                and not _is_relation(r)]


def _is_relation(rec: dict) -> bool:
    return isinstance(rec.get("source"), str) and isinstance(rec.get("destination"), str)


def _relation_kind(rec: dict, nodes: dict[str, dict]) -> str:
    ts = types_of(rec)
    for k in MIRA_RELATIONS:
        if k in ts:
            return k
    for t in ts:
        local = t.split(":", 1)[-1]
        if local.lower().startswith("informs"):
            return "informs"
        definition = nodes.get(t)
        if definition and definition.get("label"):
            return str(definition["label"]).strip().lower()
    return "related"


def _stated_by(rec: dict, graph: str) -> str:
    if graph == "local" or graph.startswith("spaces/"):
        return "workbench"
    if graph.startswith("imported/board-"):
        return "board"
    if any("ByStructure" in t for t in types_of(rec)):
        return "structure"
    return "graph"


def _read_graph(path: Path) -> tuple[list, list]:
    doc = json.loads(path.read_text())
    ctx = doc.get("@context")
    return as_list(ctx), as_list(doc.get("@graph"))


def load_store(ws: Path) -> Optional[Store]:
    """Load every graph under ``mira/graph/``; None when the workspace has no store."""
    root = mira_dir(ws)
    files: list[tuple[str, Path]] = []
    imported = root / "graph" / "imported"
    if imported.is_dir():
        # by stem, so "<source>" loads before its overlay "<source>-grounding"
        files += [(f"imported/{p.stem}", p)
                  for p in sorted(imported.glob("*.jsonld"), key=lambda p: p.stem)]
    local = root / "graph" / "local.jsonld"
    if local.is_file():
        files.append(("local", local))
    spaces = root / "graph" / "spaces"
    if spaces.is_dir():
        files += [(f"spaces/{p.stem}", p) for p in sorted(spaces.glob("*.jsonld"))]
    if not files:
        return None

    store = Store(root=root, grammar=read_json(root / "grammar.json", {}))
    for name, path in files:
        ctx, records = _read_graph(path)
        store.context += [c for c in ctx if c not in store.context]
        for c in ctx:
            if isinstance(c, dict):
                store.prefixes.update(
                    {k: v for k, v in c.items() if isinstance(v, str) and v.endswith(("/", "#"))})
        kept = 0
        for rec in records:
            rid = rec.get("@id")
            if not isinstance(rid, str):
                continue
            if rid in store.nodes:
                # The same subject described in a later graph (an overlay): its
                # statements are added; the first graph's values win a conflict.
                for key, value in rec.items():
                    store.nodes[rid].setdefault(key, value)
            else:
                store.nodes[rid] = rec
                store.graph_of[rid] = name
            kept += 1
        store.graphs[name] = kept

    for rid, rec in store.nodes.items():
        if _is_relation(rec):
            g = store.graph_of[rid]
            store.relations.append(Relation(
                id=rid, kind=_relation_kind(rec, store.nodes), source=rec["source"],
                destination=rec["destination"], stated_by=_stated_by(rec, g), graph=g))
    return store


# -- support tier ------------------------------------------------------------

def _counts(store: Store, rel: Relation, accepted_only: bool) -> bool:
    status = (store.nodes.get(rel.id) or {}).get("wb:candidateStatus")
    if status == "rejected" or rel.graph.startswith("spaces/"):
        return False                         # rejected, or still in someone's scratch space
    return not (accepted_only and status == "candidate")


def support_tier(store: Store, claim_id: str, accepted_only: bool = False) -> dict:
    """Ordinal support tier of a claim, from the relations that point at it.

    Rubric v0 (design §5.1) — counts only, no centrality weighting:
      untested   nothing supports or opposes it
      weak       supported, but from at most one distinct source document
      solid      supported from two or more distinct source documents, unopposed
      mixed      opposed, with support more than twice the opposition
      contested  supported and opposed, and neither side dominant
      opposed    opposed and not supported at all

    ``accepted_only`` leaves out relations that are still candidates in the
    local graph, so a tier can be read with and without what agents proposed.
    """
    incoming = [r for r in store.rel_in(claim_id) if _counts(store, r, accepted_only)]
    supports = [r for r in incoming if r.kind == "supports"]
    opposes = [r for r in incoming if r.kind == "opposes"]
    sources = set()
    for r in supports:
        rec = store.nodes.get(r.source) or {}
        src = rec.get("sourceDocument") or rec.get("wb:citekey")   # a board stub knows only its citekey
        if isinstance(src, str):
            sources.add(src)
    if not supports and not opposes:
        tier = "untested"
    elif opposes and not supports:
        tier = "opposed"
    elif opposes:
        tier = "mixed" if len(supports) > 2 * len(opposes) else "contested"
    elif len(sources) >= 2:
        tier = "solid"
    else:
        tier = "weak"
    return {
        "tier": tier,
        "supports": [r.source for r in supports],
        "opposes": [r.source for r in opposes],
        "sources": sorted(sources),
    }


def tier_distribution(tiers: Iterable[str]) -> dict[str, int]:
    out = {t: 0 for t in TIERS}
    for t in tiers:
        out[t] = out.get(t, 0) + 1
    return out


# -- side files ---------------------------------------------------------------

def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def read_jsonl(path: Path) -> list[dict]:
    out: list[dict] = []
    try:
        for line in path.read_text().splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
    except (OSError, ValueError):
        pass
    return out


def read_bindings(root: Path) -> dict:
    try:
        return yaml.safe_load((root / "bindings.yaml").read_text()) or {}
    except (OSError, yaml.YAMLError):
        return {}
