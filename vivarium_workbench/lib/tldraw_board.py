"""Read an offline tldraw board (a ``.tldraw`` file) as structure.

A ``.tldraw`` file is a zip around a SQLite database of tldraw records. This
module turns one into the board dictionary the knowledge layer's Canvas page
reads (the same shape the Discourse Graphs MCP server's ``canvas_read`` returns
for a Roam canvas): pages with their nesting, node boxes, free text, notes,
images, sub-page portals and labelled arrows. It also yields the image assets,
which a ``.tldraw`` file embeds as data URIs, so a caller can write them out.

Board conventions understood (those of the Lumenoid boards):
  * a node box is a ``geo`` shape with ``meta.dgKind`` (CLM, EVD, HYP, ISS, GAP,
    WARN); a leading glyph in its text marks triage: ☐ candidate, ✅ to be
    formalized, 🔗 already in the graph (``props.url`` then points at the node);
  * a ``dg-subpage`` shape is a portal to ``props.targetPageId``;
  * page nesting is ``page.meta.dgNested.parentPageId``;
  * an arrow bound at both ends, with a label, is a relation between two boxes.

Design: docs/superpowers/specs/2026-10-02-knowledge-layer-design.md (§5.3).

STATUS — illustrative mockup (status and roadmap: docs/knowledge-layer/README.md)
  Works:       reads a ``.tldraw`` file into board structure plus its images;
               tested against a board built in tests/test_knowledge_layer.py.
  Stand-in:    MOCKUP — the conventions above are one team's (the Lumenoid boards);
               the board is read once by the seed script, with no sync back.
  Local only:  the ``.tldraw`` file is whatever path the seed script is given.
"""
from __future__ import annotations

import base64
import json
import re
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Optional

GLYPH = {"☐": "candidate", "✅": "marked", "🔗": "synced"}
TEXT_PX = {"s": 18, "m": 24, "l": 36, "xl": 44}
ROAM_UID = re.compile(r"roamresearch\.com/#/app/[^/]+/page/([\w-]{9})")


def _records(path: Path) -> list[dict]:
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as tmp:
        db = Path(z.extract("db.sqlite", tmp))
        con = sqlite3.connect(db)
        try:
            return [json.loads(state) for (state,) in con.execute("select state from documents")]
        finally:
            con.close()


def rich_text(doc: Optional[dict]) -> str:
    """Plain text of a tldraw rich-text document: paragraphs joined by newlines."""
    if not isinstance(doc, dict):
        return ""

    def walk(node: dict) -> str:
        if node.get("type") == "text":
            return str(node.get("text", ""))
        return "".join(walk(c) for c in node.get("content", []) or [])

    return "\n".join(walk(p) for p in doc.get("content", []) or []).strip()


def _triage(text: str) -> tuple[Optional[str], str]:
    for glyph, state in GLYPH.items():
        if text.startswith(glyph):
            return state, text[len(glyph):].strip()
    return None, text


def read_board(path: Path, title: Optional[str] = None) -> tuple[dict, dict[str, dict]]:
    """Return ``(board, assets)``.

    *board* has the keys of a ``canvas_read`` result. *assets* maps an asset id to
    ``{name, mime, data}`` (bytes) for every embedded image.
    """
    path = Path(path)
    recs = _records(path)
    pages = sorted((r for r in recs if r.get("typeName") == "page"), key=lambda r: r.get("index", ""))
    page_name = {p["id"]: p["name"] for p in pages}
    shapes = {r["id"]: r for r in recs if r.get("typeName") == "shape"}

    def place(shape: dict) -> tuple[float, float, Optional[str]]:
        """Absolute position and page of a shape (parents may be groups or frames)."""
        x, y, parent = float(shape.get("x", 0)), float(shape.get("y", 0)), shape.get("parentId")
        while parent in shapes:
            x += float(shapes[parent].get("x", 0))
            y += float(shapes[parent].get("y", 0))
            parent = shapes[parent].get("parentId")
        return x, y, page_name.get(parent)

    assets: dict[str, dict] = {}
    for r in recs:
        if r.get("typeName") != "asset":
            continue
        src = str((r.get("props") or {}).get("src") or "")
        m = re.match(r"data:([\w/+.-]+);base64,(.*)$", src, re.S)
        if m:
            assets[r["id"]] = {"name": r["props"].get("name") or r["id"], "mime": m.group(1),
                               "data": base64.b64decode(m.group(2))}

    board: dict[str, Any] = {
        "pageUid": None, "title": title or path.stem, "format": "tldraw-offline",
        "pages": [{"id": p["id"], "name": p["name"], "index": p.get("index"),
                   **({"parentPageId": ((p.get("meta") or {}).get("dgNested") or {}).get("parentPageId")}
                      if ((p.get("meta") or {}).get("dgNested") or {}).get("parentPageId") else {})}
                  for p in pages],
        "nodes": [], "blocks": [], "relations": [], "texts": [], "frames": [],
        "images": [], "otherShapes": [], "geos": [], "subpages": [],
    }

    ends: dict[str, dict[str, str]] = {}
    for r in recs:
        if r.get("typeName") == "binding" and r.get("type") == "arrow":
            ends.setdefault(r["fromId"], {})[(r.get("props") or {}).get("terminal", "")] = r["toId"]

    for sid, s in shapes.items():
        props, meta = s.get("props") or {}, s.get("meta") or {}
        x, y, page = place(s)
        base = {"shapeId": sid, "x": x, "y": y, "page": page}
        kind = s.get("type")
        if kind == "geo":
            text = rich_text(props.get("richText")) or str(props.get("text") or "")
            box = {**base, "w": props.get("w", 0), "h": props.get("h", 0) + props.get("growY", 0)}
            if meta.get("dgKind"):
                state, clean = _triage(text)
                uid = meta.get("dgRoamUid") or (ROAM_UID.search(str(props.get("url") or "")) or [None, None])[1]
                board["nodes"].append({**box, "kind": meta["dgKind"], "title": clean, "uid": uid,
                                       "formalize": "synced" if uid and not state else state,
                                       "dash": props.get("dash"), "added": meta.get("dgNew")})
            else:
                board["geos"].append({**box, "geo": props.get("geo"), "text": text})
        elif kind == "text":
            board["texts"].append({**base, "text": rich_text(props.get("richText")) or str(props.get("text") or ""),
                                   "w": props.get("w"), "size": TEXT_PX.get(props.get("size"), 24),
                                   "autoSize": props.get("autoSize", True)})
        elif kind == "image":
            asset = assets.get(props.get("assetId"), {})
            board["images"].append({**base, "w": props.get("w", 0), "h": props.get("h", 0),
                                    "name": asset.get("name"), "asset": props.get("assetId")})
        elif kind == "dg-subpage":
            board["subpages"].append({**base, "w": props.get("w", 380), "h": props.get("h", 260),
                                      "title": props.get("title"), "subtitle": props.get("subtitle"),
                                      "targetPageId": props.get("targetPageId"),
                                      "targetPageName": page_name.get(props.get("targetPageId"))})
        elif kind == "arrow":
            e = ends.get(sid, {})
            label = rich_text(props.get("richText")) or str(props.get("text") or "")
            if e.get("start") in shapes and e.get("end") in shapes:
                board["relations"].append({"shapeId": sid, "label": label, "page": page,
                                           "fromShapeId": e["start"], "toShapeId": e["end"]})
            else:
                board["otherShapes"].append({"shapeId": sid, "type": "arrow", "page": page})
        else:
            board["otherShapes"].append({"shapeId": sid, "type": kind, "page": page})
    return board, assets


def merge_boards(primary: dict, secondary: dict) -> dict:
    """Fill a board from a second one, page by page.

    A page comes from *primary* when it has shapes there. Pages that *primary*
    leaves empty, or does not have, come from *secondary*, keeping their nesting
    (parents are matched by page name). Every page records its ``origin``.
    """
    lists = ("nodes", "blocks", "relations", "texts", "frames", "images", "otherShapes", "geos", "subpages")
    filled = {it.get("page") for key in lists for it in primary.get(key, [])}
    out = {**primary, "pages": [], **{key: [] for key in lists}}
    names = {p["id"]: p["name"] for p in primary.get("pages", [])}
    names2 = {p["id"]: p["name"] for p in secondary.get("pages", [])}
    parent: dict[str, Optional[str]] = {}
    origin: dict[str, str] = {}
    for p in primary.get("pages", []):
        parent[p["name"]] = names.get(p.get("parentPageId"))
        origin[p["name"]] = primary.get("format") or "primary"
    for p in secondary.get("pages", []):
        if p["name"] in filled:
            continue
        if p["name"] not in parent:
            parent[p["name"]] = names2.get(p.get("parentPageId"))
        origin[p["name"]] = secondary.get("format") or "secondary"
    # a secondary page only joins if its chain of parents reaches a kept page
    known = set(parent)
    keep = [n for n in parent if n in filled or origin[n] != (secondary.get("format") or "secondary")
            or parent[n] in known]
    for name in keep:
        out["pages"].append({"id": f"page:{name}", "name": name, "origin": origin[name],
                             **({"parentPageId": f"page:{parent[name]}"} if parent[name] in keep else {})})
    for key in lists:
        for it in primary.get(key, []):
            out[key].append(it)
        for it in secondary.get(key, []):
            if it.get("page") in keep and origin.get(it.get("page")) == (secondary.get("format") or "secondary"):
                out[key].append(it)
    return out


# -- board nodes as store records ------------------------------------------------

#: board kind → (platform schema id, MIRA class, graph node-type abbreviation)
KIND = {
    "CLM": ("wb:BoardClaim", "Claim", "CLM"),
    "HYP": ("wb:BoardClaim", "Claim", "HYP"),
    "ISS": ("wb:BoardRequest", "Request", "REQ"),
    "EVD": ("wb:BoardEvidence", "Evidence", "EVD"),
}
SCHEMAS = [
    {"@id": "wb:BoardClaim", "@type": "NodeSchema", "label": "Claim candidate (on the board)", "subClassOf": "mira:Claim"},
    {"@id": "wb:BoardRequest", "@type": "NodeSchema", "label": "Issue candidate (on the board)", "subClassOf": "mira:Request"},
    {"@id": "wb:BoardEvidence", "@type": "NodeSchema", "label": "Evidence (known from the board)", "subClassOf": "mira:Evidence"},
    {"@id": "wb:BoardSupports", "@type": "RelationDef", "label": "Supports (drawn on the board)", "subClassOf": "mira:supports"},
]


def record_id(node: dict) -> str:
    """Store id of a board node: the graph node it is synced to, else a board id."""
    if node.get("uid"):
        return f"roam:{node['uid']}"
    return "board:" + str(node["shapeId"]).split(":", 1)[-1]


def board_graph(board: dict, board_id: str, roam_prefix: str, figure_of: dict[str, str],
                pages: Optional[set[str]] = None) -> dict:
    """The board's node boxes as a MIRA JSON-LD graph.

    Claims, hypotheses and issues that exist only on the board become candidate
    records; an evidence card already in the graph becomes a stub of that node
    (its statement, citekey and figure), so it opens in the workbench even when
    the pinned mirror does not reach it. Labelled ``supports`` arrows become
    reified relations. Gaps and warnings stay board-only shapes.

    *figure_of* maps an image shape id to a figure id; an image whose centre lies
    inside an evidence card is that evidence's figure. *pages* limits the export.
    """
    nodes = [n for n in board.get("nodes", []) if n.get("kind") in KIND
             and (pages is None or n.get("page") in pages)]
    images = [i for i in board.get("images", []) if i["shapeId"] in figure_of]
    graph: list[dict] = list(SCHEMAS)
    ids: dict[str, str] = {}
    for n in nodes:
        schema, mira, abbr = KIND[n["kind"]]
        rid = record_id(n)
        ids[n["shapeId"]] = rid
        text = " ".join(str(n.get("title") or "").split())
        rec = {"@id": rid, "@type": [schema, mira], "title": text, "wb:nodeType": abbr,
               "wb:boardPage": n.get("page"), "wb:board": board_id}
        if n.get("formalize"):
            rec["wb:formalize"] = n["formalize"]
        if n.get("added"):
            rec["wb:addedOn"] = n["added"]
        if n["kind"] == "EVD":
            cite = re.search(r"@[\w-]+$", text)
            rec["wb:statement"] = re.sub(r"^EVD - |\s*@[\w-]+$", "", text)
            rec["wb:stub"] = True
            if cite:
                rec["wb:citekey"] = cite.group(0)
            figs = [figure_of[i["shapeId"]] for i in images if i.get("page") == n.get("page")
                    and n["x"] <= i["x"] + i["w"] / 2 <= n["x"] + n["w"]
                    and n["y"] <= i["y"] + i["h"] / 2 <= n["y"] + n["h"]]
            if figs:
                rec["observationBase"] = figs
        graph.append(rec)
    for fid in sorted(set(figure_of.values())):
        graph.append({"@id": fid, "@type": "schema:ImageObject", "wb:board": board_id})
    for r in board.get("relations", []):
        if str(r.get("label", "")).strip().lower() == "supports" and r["fromShapeId"] in ids and r["toShapeId"] in ids:
            graph.append({"@id": "board:rel-" + str(r["shapeId"]).split(":", 1)[-1],
                          "@type": ["wb:BoardSupports", "supports"],
                          "source": ids[r["fromShapeId"]], "destination": ids[r["toShapeId"]],
                          "wb:board": board_id})
    return {
        "@context": ["https://purl.org/mira-science/mira.jsonld",
                     {"roam": roam_prefix, "board": f"urn:tldraw-board:{board_id}#",
                      "wb": "urn:vivarium-workbench:knowledge#", "schema": "http://schema.org/"}],
        "@graph": graph,
    }
