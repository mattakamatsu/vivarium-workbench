"""Knowledge-layer mockup: the MIRA store read side and the page views.

A small synthetic store is written under tmp_path; nothing here depends on any
real workspace's data. Design: docs/superpowers/specs/2026-10-02-knowledge-layer-design.md
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from vivarium_workbench.api.app import create_app, get_workspace
from vivarium_workbench.lib import knowledge_views as kv
from vivarium_workbench.lib import mira_store as ms

CTX = ["https://purl.org/mira-science/mira.jsonld",
       {"ex": "https://example.org/n/", "spec": "urn:test:spec#", "wb": "urn:vivarium-workbench:knowledge#"}]


def _rel(i: int, kind: str, src: str, dst: str) -> dict:
    return {"@id": f"ex:rel{i}", "@type": ["ex:Rel", kind], "source": src, "destination": dst}


def _graph() -> list[dict]:
    return [
        {"@id": "ex:ClaimType", "@type": "NodeSchema", "label": "Claim (CLM)", "subClassOf": "mira:Claim"},
        {"@id": "ex:CandType", "@type": "NodeSchema", "label": "Claim candidate", "subClassOf": "mira:Claim"},
        {"@id": "ex:acct", "@type": "UserAccount", "accountName": "Ada"},
        {"@id": "ex:solid", "@type": ["ex:ClaimType", "Claim"], "title": "CLM - two sources", "creator": "ex:acct"},
        {"@id": "ex:weak", "@type": ["ex:CandType", "Claim"], "title": "CLM - one source"},
        {"@id": "ex:bare", "@type": ["ex:ClaimType", "Claim"], "title": "CLM - nothing"},
        {"@id": "ex:fought", "@type": ["ex:ClaimType", "Claim"], "title": "CLM - both sides"},
        {"@id": "ex:mostly", "@type": ["ex:ClaimType", "Claim"], "title": "CLM - mostly for"},
        {"@id": "ex:e1", "@type": ["Evidence"], "title": "EVD - one", "sourceDocument": "ex:paperA"},
        {"@id": "ex:e2", "@type": ["Evidence"], "title": "EVD - two", "sourceDocument": "ex:paperB"},
        {"@id": "ex:e3", "@type": ["Evidence"], "title": "EVD - three", "sourceDocument": "ex:paperA"},
        {"@id": "ex:paperA", "@type": ["SourceDocument"], "title": "@a2020"},
        {"@id": "ex:paperB", "@type": ["SourceDocument"], "title": "@b2021"},
        {"@id": "ex:req", "@type": ["Request"], "title": "REQ - measure it", "request_target": "ex:weak"},
        {"@id": "ex:open", "@type": ["spec:OpenChoice", "Question"], "title": "4 · scale", "spec:registerNumber": 4},
        {"@id": "ex:stage1", "@type": ["Item", "spec:Stage"], "spec:stageNumber": 1, "content": "**Stage 1** — do it"},
        _rel(1, "supports", "ex:e1", "ex:solid"), _rel(2, "supports", "ex:e2", "ex:solid"),
        _rel(3, "supports", "ex:e1", "ex:weak"), _rel(4, "supports", "ex:e3", "ex:weak"),
        _rel(5, "supports", "ex:e1", "ex:fought"), _rel(6, "opposes", "ex:e2", "ex:fought"),
        _rel(7, "supports", "ex:e1", "ex:mostly"), _rel(8, "supports", "ex:e2", "ex:mostly"),
        _rel(9, "supports", "ex:e3", "ex:mostly"), _rel(10, "opposes", "ex:e2", "ex:mostly"),
        {"@id": "ex:card", "@type": "spec:ModelCard", "title": "card",
         "spec:input": [
             {"schema:name": "Length", "schema:value": "376 nm", "spec:groundedIn": ["ex:solid"]},
             {"schema:name": "Stiffness", "schema:value": "40 nm", "spec:groundedIn": ["ex:weak", "ex:gone"]},
             {"schema:name": "Rate", "schema:value": "swept", "spec:openChoice": ["ex:open"],
              "spec:pendingRequest": ["ex:req"]},
             {"schema:name": "Orphan", "schema:value": "1"},
         ],
         "spec:readout": [
             {"schema:name": "Relaxation time", "spec:role": "calibration: sets the knob",
              "spec:comparator": [{"schema:description": "20 h", "spec:evidence": "ex:e1"}]},
             {"schema:name": "Modulus", "spec:openChoice": ["ex:open"],
              "spec:comparator": [{"schema:description": "1 kPa"}]},
         ]},
    ]


@pytest.fixture
def ws(tmp_path: Path) -> Path:
    root = tmp_path / "mira"
    (root / "graph" / "imported").mkdir(parents=True)
    (root / "canvas").mkdir()
    (root / "graph" / "imported" / "demo.jsonld").write_text(json.dumps({"@context": CTX, "@graph": _graph()}))
    (root / "graph" / "local.jsonld").write_text(json.dumps({"@context": CTX, "@graph": [
        {"@id": "wb:res/1", "@type": ["Evidence"], "title": "RES - a result", "wb:candidateStatus": "candidate",
         "wb:study": "s1", "wb:run": "r1"},
        {"@id": "wb:rel/1", "@type": ["wb:Informs"], "source": "wb:res/1", "destination": "ex:open"},
    ]}))
    (root / "bindings.yaml").write_text(yaml.safe_dump({
        "mode": "draft",
        "inputs": {"Length": {"role": "input", "study": "s1", "field": "a.b"},
                   "Stiffness": {"role": "input"}, "Rate": {"role": "swept"}},
        "study_tests": [{"study": "s1", "name": "t_value", "readout": "Relaxation time", "classification": "primary"},
                        {"study": "s1", "name": "t_cal", "readout": "Relaxation time", "classification": "calibration"}],
        "stages": {1: [{"study": "s1", "kind": "analog"}]},
    }))
    (root / "canvas" / "board.json").write_text(json.dumps({
        "title": "Canvas/Test", "pageUid": "abc",
        "pages": [{"id": "p1", "name": "Top"}, {"id": "p2", "name": "Sub", "parentPageId": "p1"}],
        "nodes": [{"shapeId": "s:1", "uid": "x", "title": "[[CLM]] - nope", "nodeTypeText": "Claim",
                   "x": 0, "y": 0, "w": 400, "h": 100, "page": "Sub"}],
        "blocks": [], "geos": [], "texts": [], "images": [],
        "subpages": [{"shapeId": "s:2", "targetPageName": "Sub", "title": "Sub", "x": 0, "y": 0, "page": "Top"}],
        "relations": [],
    }))
    return tmp_path


def test_no_store_is_reported_not_raised(tmp_path: Path) -> None:
    assert ms.load_store(tmp_path) is None
    assert kv.build(tmp_path, "graph") == {**kv.empty("graph")}
    assert kv.build(tmp_path, "spec")["available"] is False


def test_layout_map_relocates_the_store(tmp_path: Path) -> None:
    (tmp_path / "workspace.yaml").write_text("layout:\n  mira: knowledge/mira\n")
    assert ms.mira_dir(tmp_path) == tmp_path / "knowledge" / "mira"


def test_relations_are_indexed_with_kind_and_origin(ws: Path) -> None:
    store = ms.load_store(ws)
    assert store.graphs == {"imported/demo": 27, "local": 2}
    assert len(store.relations) == 11
    local = [r for r in store.relations if r.graph == "local"]
    assert [(r.kind, r.stated_by) for r in local] == [("informs", "workbench")]


def test_opposed_is_its_own_tier(ws: Path) -> None:
    """Opposed and never supported is not 'contested' (which means a two-sided split)."""
    root = ws / "mira" / "graph" / "imported" / "demo.jsonld"
    doc = json.loads(root.read_text())
    doc["@graph"].append(_rel(99, "opposes", "ex:e1", "ex:bare"))
    root.write_text(json.dumps(doc))
    assert ms.support_tier(ms.load_store(ws), "ex:bare")["tier"] == "opposed"


@pytest.mark.parametrize("claim, tier", [
    ("ex:bare", "untested"),      # nothing points at it
    ("ex:weak", "weak"),          # two evidence nodes, one source document
    ("ex:solid", "solid"),        # two distinct source documents
    ("ex:fought", "contested"),   # 1 for, 1 against
    ("ex:mostly", "mixed"),       # 3 for, 1 against
])
def test_support_tier_rubric(ws: Path, claim: str, tier: str) -> None:
    assert ms.support_tier(ms.load_store(ws), claim)["tier"] == tier


def test_graph_view_health_backlog_and_queue(ws: Path) -> None:
    g = kv.build(ws, "graph")
    assert g["health"] == {"solid": 1, "mixed": 1, "weak": 1, "untested": 1, "contested": 1, "opposed": 0}
    assert g["claims"][0]["tier"] == "contested"          # worst first
    weak = next(c for c in g["claims"] if c["id"] == "ex:weak")
    assert weak["candidate"] is True and weak["inputs"] == ["Stiffness"]
    assert g["backlog"][0]["blocks"] == ["Rate"] and g["backlog"][0]["target"]["id"] == "ex:weak"
    assert [q["id"] for q in g["queue"]] == ["wb:res/1"]   # local evidence only
    assert g["queue"][0]["bears_on"][0]["kind"] == "informs"
    assert next(e for e in g["evidence"] if e["id"] == "wb:res/1")["local_status"] == "candidate"


def test_spec_view_roles_status_and_bindings(ws: Path) -> None:
    s = kv.spec_view(ms.load_store(ws), {"s1"})
    by = {i["name"]: i for i in s["inputs"]}
    assert by["Length"]["status"] == "grounded" and by["Length"]["binding"]["state"] == "bound"
    assert by["Rate"]["status"] == "waiting" and by["Rate"]["open_choices"][0]["number"] == 4
    assert by["Orphan"]["status"] == "ungrounded" and by["Orphan"]["role"] is None
    ro = {r["name"]: r for r in s["readouts"]}
    assert ro["Relaxation time"]["role"] == "calibration" and ro["Modulus"]["provisional"] is True
    assert s["open"][0]["dependents"] == [{"kind": "input", "name": "Rate"}, {"kind": "readout", "name": "Modulus"}]


def test_lint_rules_fire_where_expected(ws: Path) -> None:
    lint = kv.spec_view(ms.load_store(ws), {"s1"})["lint"]
    hits = {(l["rule"], l["subject"]) for l in lint}
    assert ("L1", "Relaxation time") in hits        # calibration readout used as a primary test
    assert sum(1 for l in lint if l["rule"] == "L1") == 1   # ...but not by the calibration test
    assert ("L4", "Orphan") in hits                 # no grounding, no open choice, no role
    assert ("L5", "Length") in hits                 # no page or quote pinned
    assert ("L6", "Modulus") in hits and ("L6", "Rate") in hits
    assert ("L7", "Stiffness") in hits              # rests on a weak claim
    assert ("L8", "Stage 1") in hits                # only an analog is bound
    assert ("L9", "Stiffness") in hits              # ex:gone is not in the store
    assert ("L7", "Length") not in hits and ("L3", "Rate") not in hits
    assert {l["severity"] for l in lint if l["rule"] == "L5"} == {"strict"}


def test_canvas_view_pages_and_joins(ws: Path) -> None:
    c = kv.build(ws, "canvas")
    sub = next(p for p in c["pages"] if p["name"] == "Sub")
    assert sub["trail"] == ["Top", "Sub"] and sub["n_shapes"] == 1 and sub["n_graph"] == 0
    node = next(s for s in c["shapes"] if s["kind"] == "node")
    assert node["id"] == "roam:x" and node["in_store"] is False
    assert next(s for s in c["shapes"] if s["kind"] == "portal")["target"] == "Sub"


def test_canvas_images_prefer_the_cached_file(ws: Path) -> None:
    """A Roam-canvas image cached under assets/boards/<board>/<shape id>.* is served
    from the workspace; one that is not cached keeps its (tokenised) remote URL."""
    root = ws / "mira"
    board = json.loads((root / "canvas" / "board.json").read_text())
    board["images"] = [
        {"shapeId": "shape:cached", "name": "sketch.png", "x": 0, "y": 0, "w": 10, "h": 10, "page": "Top"},
        {"shapeId": "shape:remote", "name": "tldrawFile", "x": 0, "y": 0, "w": 10, "h": 10, "page": "Top"},
    ]
    (root / "canvas" / "board.json").write_text(json.dumps(board))
    (root / "assets" / "boards" / "board").mkdir(parents=True)
    (root / "assets" / "boards" / "board" / "cached.png").write_bytes(b"\x89PNG")
    (root / "assets" / "remote.json").write_text(json.dumps({"shape:remote": "https://files.example/r?token=x"}))
    images = {s["shape"]: s for s in kv.build(ws, "canvas")["shapes"] if s["kind"] == "image"}
    assert images["shape:cached"]["path"] == "mira/assets/boards/board/cached.png"
    assert images["shape:cached"]["url"] is None
    assert images["shape:remote"]["path"] is None
    assert images["shape:remote"]["url"] == "https://files.example/r?token=x"


def test_routes_serve_the_views(ws: Path, tmp_path: Path) -> None:
    app = create_app()
    app.dependency_overrides[get_workspace] = lambda: ws
    client = TestClient(app)
    assert client.get("/api/knowledge/graph").json()["available"] is True
    assert client.get("/api/knowledge/spec").json()["mode"] == "draft"
    assert client.get("/api/knowledge/canvas").json()["board"]["id"] == "board"
    summary = client.get("/api/mira/summary").json()
    assert summary["totals"] == {"records": 29, "relations": 11}
    assert client.get("/api/mira/nodes", params={"cls": "Claim"}).json()["total"] == 5
    node = client.get("/api/mira/node", params={"id": "ex:solid"}).json()["node"]
    assert node["tier"]["tier"] == "solid" and node["url"] == "https://example.org/n/solid"
    assert client.get("/api/mira/node", params={"id": "ex:nope"}).status_code == 404


# -- node grammar, overlays and evidence context -------------------------------

GRAMMAR = {"nodeTypes": [
    {"id": "EvdType", "name": "Evidence", "abbr": "EVD", "color": "#fb1313", "mira": "Evidence"},
    {"id": "ResType", "name": "Result", "abbr": "RES", "color": "#d92020", "mira": "Evidence"},
    {"id": "ClaimType", "name": "Claim", "abbr": "CLM", "color": "#7da13e", "mira": "Claim"},
    {"id": "HypType", "name": "Hypothesis", "abbr": "HYP", "color": "#1dd743", "mira": "Claim"},
    {"id": "QueType", "name": "Question", "abbr": "QUE", "color": "#ecc609", "mira": "Question"},
    {"id": "IssType", "name": "Issue", "abbr": "REQ", "color": "#006eff", "mira": "Request"},
]}


@pytest.fixture
def ws_grounded(ws: Path) -> Path:
    root = ws / "mira"
    (root / "grammar.json").write_text(json.dumps(GRAMMAR))
    (root / "graph" / "imported" / "demo-grounding.jsonld").write_text(json.dumps({"@context": CTX, "@graph": [
        {"@id": "ex:e1", "title": "IGNORED: the base graph's title wins", "observationBase": ["wb:fig/abc"],
         "wb:statement": "it measured **39 nm**", "wb:takeHome": "use 39 nm", "wb:methodFromStatement": "By AFM",
         "wb:grounding": [{"wb:ref": "Fig. 2C", "wb:text": "the panel", "wb:status": "figure", "wb:figure": ["wb:fig/abc"]}],
         "wb:caveat": ["measured in air"]},
        {"@id": "ex:e2", "wb:grounding": [{"wb:text": "paywalled", "wb:status": "not obtainable"}]},
        {"@id": "wb:fig/abc", "@type": "schema:ImageObject", "schema:name": "Fig. 2C"},
    ]}))
    (root / "assets").mkdir()
    (root / "assets" / "remote.json").write_text(json.dumps({"wb:fig/abc": "https://files.example/abc.png"}))
    return ws


def test_overlay_adds_statements_without_replacing_the_record(ws_grounded: Path) -> None:
    store = ms.load_store(ws_grounded)
    assert list(store.graphs)[:2] == ["imported/demo", "imported/demo-grounding"]   # base before its overlay
    e1 = store.nodes["ex:e1"]
    assert e1["title"] == "EVD - one" and e1["wb:takeHome"] == "use 39 nm"
    assert store.graph_of["ex:e1"] == "imported/demo"


def test_node_type_follows_the_graph_grammar(ws_grounded: Path) -> None:
    store = ms.load_store(ws_grounded)
    nt = lambda i: store.node_type(store.nodes[i])
    assert nt("ex:solid") == "CLM"          # by platform type id
    assert nt("ex:weak") == "CLM"           # "Claim candidate" → Claim, by label
    assert nt("ex:e1") == "EVD" and nt("ex:req") == "REQ"   # by MIRA class
    assert nt("ex:open") is None            # a decision is not a graph node type
    assert nt("ex:rel1") is None
    assert kv.build(ws_grounded, "graph")["types"]["CLM"] == {"name": "Claim", "color": "#7da13e"}


def test_evidence_context_carries_the_data_artifact(ws_grounded: Path) -> None:
    store = ms.load_store(ws_grounded)
    ctx = kv.node_view(store, "ex:e1")["context"]
    assert ctx["figures"] == [{"id": "wb:fig/abc", "ref": "Fig. 2C", "caption": None, "path": None,
                               "url": "https://files.example/abc.png", "cached": False}]
    assert (ctx["fig_ref"], ctx["status"], ctx["take_home"]) == ("Fig. 2C", "figure", "use 39 nm")
    assert ctx["method"] == "By AFM" and ctx["method_from_statement"] is True
    assert ctx["caveats"] == ["measured in air"]
    assert kv.node_view(store, "ex:e1")["cited_by"] == ["Relaxation time"]   # a readout's comparator
    # a cached copy under assets/figures/ takes precedence over the remote URL
    fdir = ws_grounded / "mira" / "assets" / "figures"
    fdir.mkdir()
    (fdir / "abc.png").write_bytes(b"png")
    fig = kv.node_view(ms.load_store(ws_grounded), "ex:e1")["context"]["figures"][0]
    assert fig["path"] == "mira/assets/figures/abc.png" and fig["url"] is None and fig["cached"] is True
    # evidence with no figure says why
    row = next(e for e in kv.build(ws_grounded, "graph")["evidence"] if e["id"] == "ex:e2")
    assert row["figure"] is None and row["grounding_status"] == "not obtainable"


# -- offline tldraw board ---------------------------------------------------------

def _rt(text: str) -> dict:
    return {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}]}


def _tldraw(path: Path) -> Path:
    """A minimal .tldraw file: a zip around a SQLite table of tldraw records."""
    import base64, sqlite3, zipfile
    png = base64.b64encode(b"\x89PNG fake").decode()
    recs = [
        {"id": "page:top", "typeName": "page", "name": "Top", "index": "a1", "meta": {}},
        {"id": "page:cells", "typeName": "page", "name": "Cells", "index": "a2",
         "meta": {"dgNested": {"parentPageId": "page:top"}}},
        {"id": "page:orphan", "typeName": "page", "name": "Elsewhere", "index": "a3",
         "meta": {"dgNested": {"parentPageId": "page:gone"}}},
        {"id": "asset:fig-smith2020thing", "typeName": "asset", "type": "image",
         "props": {"name": "smith2020thing.png", "src": f"data:image/png;base64,{png}"}},
        {"id": "shape:clm", "typeName": "shape", "type": "geo", "parentId": "page:cells", "x": 0, "y": 0,
         "meta": {"dgKind": "CLM"}, "props": {"w": 300, "h": 80, "growY": 20, "dash": "dashed", "richText": _rt("☐ CLM - cells jam")}},
        {"id": "shape:evd", "typeName": "shape", "type": "geo", "parentId": "page:cells", "x": 400, "y": 0,
         "meta": {"dgKind": "EVD"}, "props": {"w": 500, "h": 600, "url": "https://roamresearch.com/#/app/G/page/abcdefghi",
                                              "richText": _rt("EVD - shape index fell  @smith2020thing")}},
        {"id": "shape:gap", "typeName": "shape", "type": "geo", "parentId": "page:cells", "x": 0, "y": 300,
         "meta": {"dgKind": "GAP"}, "props": {"w": 300, "h": 80, "richText": _rt("🔲 no claim yet")}},
        {"id": "shape:img", "typeName": "shape", "type": "image", "parentId": "page:cells", "x": 420, "y": 200,
         "meta": {}, "props": {"w": 400, "h": 300, "assetId": "asset:fig-smith2020thing"}},
        {"id": "shape:arrow", "typeName": "shape", "type": "arrow", "parentId": "page:cells", "x": 0, "y": 0,
         "meta": {}, "props": {"richText": _rt("supports")}},
        {"id": "binding:1", "typeName": "binding", "type": "arrow", "fromId": "shape:arrow", "toId": "shape:evd",
         "props": {"terminal": "start"}},
        {"id": "binding:2", "typeName": "binding", "type": "arrow", "fromId": "shape:arrow", "toId": "shape:clm",
         "props": {"terminal": "end"}},
        {"id": "shape:portal", "typeName": "shape", "type": "dg-subpage", "parentId": "page:top", "x": 0, "y": 0,
         "meta": {}, "props": {"w": 380, "h": 260, "title": "Cells", "targetPageId": "page:cells"}},
        {"id": "shape:title", "typeName": "shape", "type": "text", "parentId": "page:top", "x": 0, "y": -100,
         "meta": {}, "props": {"size": "l", "richText": _rt("Top")}},
    ]
    db = path.with_suffix(".sqlite")
    con = sqlite3.connect(db)
    con.execute("create table documents (id text primary key, state blob not null, lastChangedClock integer not null)")
    con.executemany("insert into documents values (?,?,0)", [(r["id"], json.dumps(r)) for r in recs])
    con.commit(); con.close()
    with zipfile.ZipFile(path, "w") as z:
        z.write(db, "db.sqlite")
    return path


def test_tldraw_board_is_read_as_structure(tmp_path: Path) -> None:
    from vivarium_workbench.lib import tldraw_board as tb
    board, assets = tb.read_board(_tldraw(tmp_path / "b.tldraw"))
    assert [p["name"] for p in board["pages"]] == ["Top", "Cells", "Elsewhere"]
    assert board["pages"][1]["parentPageId"] == "page:top"
    by = {n["shapeId"]: n for n in board["nodes"]}
    assert by["shape:clm"]["formalize"] == "candidate" and by["shape:clm"]["title"] == "CLM - cells jam"
    assert by["shape:clm"]["h"] == 100                      # growY is part of the box
    assert by["shape:evd"]["uid"] == "abcdefghi" and by["shape:evd"]["formalize"] == "synced"
    assert board["relations"] == [{"shapeId": "shape:arrow", "label": "supports", "page": "Cells",
                                   "fromShapeId": "shape:evd", "toShapeId": "shape:clm"}]
    assert board["subpages"][0]["targetPageName"] == "Cells"
    assert board["texts"][0]["size"] == 36
    assert assets["asset:fig-smith2020thing"]["mime"] == "image/png"


def test_merge_takes_empty_pages_from_the_offline_board(tmp_path: Path) -> None:
    from vivarium_workbench.lib import tldraw_board as tb
    offline, _ = tb.read_board(_tldraw(tmp_path / "b.tldraw"))
    roam = {"format": "roam-canvas", "title": "Canvas/T",
            "pages": [{"id": "r1", "name": "Top"}, {"id": "r2", "name": "Cells", "parentPageId": "r1"}],
            "texts": [{"shapeId": "s:t", "text": "kept", "x": 0, "y": 0, "page": "Top"}]}
    merged = tb.merge_boards(roam, offline)
    origin = {p["name"]: p["origin"] for p in merged["pages"]}
    assert origin == {"Top": "roam-canvas", "Cells": "tldraw-offline"}   # "Elsewhere" hangs off nothing kept
    assert [t["text"] for t in merged["texts"]] == ["kept"]              # Top stays the Roam page
    assert {n["shapeId"] for n in merged["nodes"]} == {"shape:clm", "shape:evd", "shape:gap"}
    assert merged["subpages"] == []                                       # the offline Top page was not taken


def test_board_nodes_become_store_records(tmp_path: Path) -> None:
    from vivarium_workbench.lib import tldraw_board as tb
    board, _ = tb.read_board(_tldraw(tmp_path / "b.tldraw"))
    g = tb.board_graph(board, "b", "https://roamresearch.com/#/app/G/page/",
                       {"shape:img": "wb:fig/board-smith2020thing"})["@graph"]
    by = {r["@id"]: r for r in g}
    assert by["board:clm"]["@type"] == ["wb:BoardClaim", "Claim"] and by["board:clm"]["wb:formalize"] == "candidate"
    evd = by["roam:abcdefghi"]                              # a stub of the graph node, by its own id
    assert evd["wb:stub"] is True and evd["wb:citekey"] == "@smith2020thing"
    assert evd["wb:statement"] == "shape index fell"
    assert evd["observationBase"] == ["wb:fig/board-smith2020thing"]    # the image sits inside the card
    assert "board:gap" not in by                            # gaps stay board-only shapes
    rel = by["board:rel-arrow"]
    assert (rel["source"], rel["destination"]) == ("roam:abcdefghi", "board:clm") and "supports" in rel["@type"]


# -- the local discourse graph: writes ---------------------------------------------

from vivarium_workbench.lib import mira_writes as mw  # noqa: E402

RELATIONS = [
    {"label": "Supports", "kind": "supports", "from": ["Evidence", "Result"], "to": ["Claim"]},
    {"label": "Opposes", "kind": "opposes", "from": ["Evidence", "Result"], "to": ["Claim"]},
    {"label": "Informs", "kind": "informs", "from": ["Evidence", "Result"], "to": ["Question"]},
    {"label": "Addresses", "kind": "addresses", "from": ["Claim", "Hypothesis"], "to": ["Question"], "local": True},
]
BOT, BOT2, PAT = "wb:account/bot", "wb:account/bot2", "wb:account/pat"


@pytest.fixture
def ws_rw(ws_grounded: Path) -> Path:
    root = ws_grounded / "mira"
    (root / "grammar.json").write_text(json.dumps({**GRAMMAR, "relationTypes": RELATIONS}))
    local = json.loads((root / "graph" / "local.jsonld").read_text())
    local["@graph"] = [
        {"@id": "wb:Informs", "@type": "RelationDef", "label": "Informs"},
        {"@id": BOT, "@type": "UserAccount", "accountName": "bot"},
        {"@id": "wb:agent/bot", "@type": "Agent", "name": "bot", "account": BOT, "wb:kind": "agent"},
        {"@id": BOT2, "@type": "UserAccount", "accountName": "bot2"},
        {"@id": "wb:agent/bot2", "@type": "Agent", "name": "bot2", "account": BOT2, "wb:kind": "agent"},
        {"@id": PAT, "@type": "UserAccount", "accountName": "Pat"},
        {"@id": "wb:agent/pat", "@type": "Agent", "name": "Pat", "account": PAT, "wb:kind": "person"},
        {"@id": "wb:study/s1", "@type": ["Study"], "title": "study s1"},
    ]
    (root / "graph" / "local.jsonld").write_text(json.dumps(local))
    return ws_grounded


def _res(rid: str = "wb:res/r1", **kw) -> dict:
    return {"actor": BOT, "space": "scratch", "type": "RES", "id": rid, "text": "tau was twice the published value",
            "study": "wb:study/s1", "run": "run-7", "chart": "charts/tau.png", **kw}


def _refused(fn, ws: Path, body: dict) -> mw.Refused:
    with pytest.raises(mw.Refused) as e:
        fn(ws, body)
    return e.value


def test_scratch_write_then_submit_then_accept(ws_rw: Path) -> None:
    out = mw.write_node(ws_rw, _res(bears_on=[{"kind": "opposes", "to": "ex:solid"}]))
    assert out["written"] == ["wb:res/r1", "wb:res/r1/rel1"] and out["warnings"] == []
    store = ms.load_store(ws_rw)
    rec = store.nodes["wb:res/r1"]
    assert store.graph_of["wb:res/r1"] == "spaces/bot" and rec["wb:space"] == "scratch/bot"
    assert rec["creator"] == BOT and rec["prov:wasGeneratedBy"] == f"wb:activity/{out['head']}"
    assert "wb:candidateStatus" not in rec and rec["observationOriginActivity"] == "wb:study/s1"
    # a draft in a scratch space does not touch the claim it points at, and is not in the queue
    assert ms.support_tier(store, "ex:solid")["tier"] == "solid"
    assert kv.graph_view(store)["queue"] == []
    assert kv.spaces_view(store)["spaces"][0]["nodes"][0]["status"] == "draft"

    mw.submit(ws_rw, {"actor": BOT, "ids": ["wb:res/r1"]})
    store = ms.load_store(ws_rw)
    assert store.graph_of["wb:res/r1"] == "local" and store.graph_of["wb:res/r1/rel1"] == "local"
    assert store.nodes["wb:res/r1"]["wb:candidateStatus"] == "candidate"
    g = kv.graph_view(store)
    assert [q["id"] for q in g["queue"]] == ["wb:res/r1"]
    assert next(e for e in g["evidence"] if e["id"] == "wb:res/r1")["local_status"] == "candidate"
    # as a candidate it counts (2 for, 1 against: not more than twice, so contested),
    # unless only accepted relations are asked for
    assert ms.support_tier(store, "ex:solid")["tier"] == "contested"
    assert ms.support_tier(store, "ex:solid", accepted_only=True)["tier"] == "solid"

    assert _refused(mw.promote, ws_rw, {"actor": BOT, "ids": ["wb:res/r1"], "decision": "accept"}).status == 403
    done = mw.promote(ws_rw, {"actor": PAT, "ids": ["wb:res/r1"], "decision": "accept"})
    assert done["written"] == ["wb:res/r1", "wb:res/r1/rel1"]              # its relation is decided with it
    store = ms.load_store(ws_rw)
    assert store.nodes["wb:res/r1"]["wb:candidateStatus"] == "accepted"
    assert store.nodes["wb:res/r1"]["wb:decidedBy"] == PAT
    assert ms.support_tier(store, "ex:solid", accepted_only=True)["tier"] == "contested"
    assert mw.verify_chain(ws_rw / "mira") == {"ok": True, "rows": 3, "head": done["head"]}


def test_tier_rubric_with_one_opposition(ws_rw: Path) -> None:
    # 2 supports and 1 opposition: not more than twice → contested
    mw.write_node(ws_rw, _res(space="shared", bears_on=[{"kind": "opposes", "to": "ex:solid"}]))
    store = ms.load_store(ws_rw)
    assert ms.support_tier(store, "ex:solid")["tier"] == "contested"
    # opposed only, never supported → its own tier
    mw.write_node(ws_rw, _res("wb:res/r2", space="shared", bears_on=[{"kind": "opposes", "to": "ex:bare"}]))
    assert ms.support_tier(ms.load_store(ws_rw), "ex:bare")["tier"] == "opposed"
    # a rejected candidate stops counting
    mw.promote(ws_rw, {"actor": PAT, "ids": ["wb:res/r2"], "decision": "reject", "reason": "wrong run"})
    store = ms.load_store(ws_rw)
    assert ms.support_tier(store, "ex:bare")["tier"] == "untested"
    assert store.nodes["wb:res/r2"]["wb:decisionReason"] == "wrong run"


def test_the_boundary_refuses_a_bad_batch_whole(ws_rw: Path) -> None:
    # supports must run to a claim; this runs to a question
    r = _refused(mw.write_node, ws_rw, _res(bears_on=[{"kind": "supports", "to": "ex:open"}]))
    assert r.status == 422 and r.payload["errors"][0]["rule"] == "V5"
    assert "wb:res/r1" not in ms.load_store(ws_rw).nodes                  # nothing of the batch was written
    assert mw.tx_rows(ws_rw / "mira")[-1]["op"] == "refused"              # but the refusal is on the log
    # informs to an open choice (a Question with no graph node type) is allowed
    assert mw.write_node(ws_rw, _res(bears_on=[{"kind": "informs", "to": "ex:open"}]))["ok"]
    # a hypothesis may address a question (MIRA's own relation, local to this store)
    hyp = {"actor": BOT, "space": "scratch", "type": "HYP", "id": "wb:hyp/h1", "text": "the network is sub-percolated",
           "bears_on": [{"kind": "addresses", "to": "ex:open"}]}
    assert mw.write_node(ws_rw, hyp)["written"] == ["wb:hyp/h1", "wb:hyp/h1/rel1"]
    assert _refused(mw.write_node, ws_rw, {**hyp, "id": "wb:hyp/h2", "bears_on": [{"kind": "addresses", "to": "ex:solid"}]}).payload["errors"][0]["rule"] == "V5"
    # a result in the shared graph names its study and run
    r = _refused(mw.write_node, ws_rw, {"actor": BOT, "space": "shared", "type": "RES", "id": "wb:res/bare", "text": "x"})
    assert {e["rule"] for e in r.payload["errors"]} == {"V6"}
    # ...but a scratch draft need not, yet; it is warned that a result needs its plot
    out = mw.write_node(ws_rw, {"actor": BOT, "space": "scratch", "type": "RES", "id": "wb:res/bare", "text": "x"})
    assert [w["rule"] for w in out["warnings"]] == ["W1"]
    # unknown actor, taken id, dangling relation, stamped field
    assert _refused(mw.write_node, ws_rw, _res("wb:res/z", actor="wb:account/nobody")).payload["errors"][0]["rule"] == "V2"
    assert _refused(mw.write_node, ws_rw, _res("ex:solid")).payload["errors"][0]["rule"] == "V3"
    bad = {"actor": BOT, "space": "scratch", "records": [
        {"@id": "wb:rel/x", "@type": ["wb:Informs"], "source": "wb:res/nope", "destination": "ex:open"},
        {"@id": "wb:n/y", "@type": ["Claim"], "wb:nodeType": "CLM", "title": "CLM - y", "creator": PAT}]}
    assert {e["rule"] for e in _refused(mw.propose, ws_rw, bad).payload["errors"]} == {"V4", "V2"}


def test_revise_is_for_the_writer_and_only_before_a_decision(ws_rw: Path) -> None:
    mw.write_node(ws_rw, _res())
    assert _refused(mw.revise, ws_rw, {"actor": BOT2, "id": "wb:res/r1", "set": {"wb:run": "run-8"}}).status == 422
    assert _refused(mw.revise, ws_rw, {"actor": BOT, "id": "wb:res/r1", "set": {"@type": ["Claim"]}}).status == 422
    assert _refused(mw.revise, ws_rw, {"actor": BOT, "id": "ex:solid", "set": {"title": "x"}}).status == 422
    mw.revise(ws_rw, {"actor": BOT, "id": "wb:res/r1", "set": {"wb:run": "run-8"}})
    rec = ms.load_store(ws_rw).nodes["wb:res/r1"]
    assert rec["wb:run"] == "run-8" and rec["wb:revisedBy"] == BOT and "modified" in rec
    mw.submit(ws_rw, {"actor": BOT, "ids": ["wb:res/r1"]})
    mw.revise(ws_rw, {"actor": BOT, "id": "wb:res/r1", "set": {"wb:chart": "charts/tau2.png"}})   # still a candidate
    mw.promote(ws_rw, {"actor": PAT, "ids": ["wb:res/r1"], "decision": "accept"})
    assert _refused(mw.revise, ws_rw, {"actor": BOT, "id": "wb:res/r1", "set": {"wb:run": "run-9"}}).status == 422
    assert _refused(mw.promote, ws_rw, {"actor": PAT, "ids": ["wb:res/r1"], "decision": "reject"}).status == 422


def test_a_stale_writer_is_told_to_reread(ws_rw: Path) -> None:
    first = mw.write_node(ws_rw, _res())["head"]
    mw.write_node(ws_rw, _res("wb:res/r2", actor=BOT2))
    r = _refused(mw.write_node, ws_rw, _res("wb:res/r3", expected_head=first))
    assert r.status == 409 and r.payload["head"] == mw.head(ws_rw / "mira") != first
    assert mw.write_node(ws_rw, _res("wb:res/r3", expected_head=r.payload["head"]))["ok"]
    # tampering with a logged row breaks the chain
    path = ws_rw / "mira" / "tx.jsonl"
    rows = [json.loads(l) for l in path.read_text().splitlines()]
    rows[0]["summary"] = "edited after the fact"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert mw.verify_chain(ws_rw / "mira")["ok"] is False


def test_write_routes_and_the_agent_surface(ws_rw: Path) -> None:
    app = create_app()
    app.dependency_overrides[get_workspace] = lambda: ws_rw
    client = TestClient(app)
    assert client.post("/api/dg/write", json=_res(bears_on=[{"kind": "supports", "to": "ex:open"}])).status_code == 422
    r = client.post("/api/dg/write", json=_res(bears_on=[{"kind": "informs", "to": "ex:open"}]))
    assert r.status_code == 200 and r.json()["written"][0] == "wb:res/r1"
    found = client.get("/api/dg/search", params={"q": "tau twice", "space": "scratch"}).json()
    assert [n["id"] for n in found["nodes"]] == ["wb:res/r1"] and found["nodes"][0]["type"] == "RES"
    assert client.get("/api/dg/search", params={"type": "CLM", "space": "upstream"}).json()["total"] == 5
    assert client.post("/api/mira/submit", json={"actor": BOT, "ids": ["wb:res/r1"]}).status_code == 200
    assert client.post("/api/mira/promote", json={"actor": BOT, "ids": ["wb:res/r1"], "decision": "accept"}).status_code == 403
    assert client.post("/api/mira/promote", json={"actor": PAT, "ids": ["wb:res/r1"], "decision": "accept"}).status_code == 200
    log = client.get("/api/dg/log").json()
    # (a forbidden promote is turned away before anything is logged)
    assert [t["op"] for t in log["transactions"]] == ["refused", "propose", "submit", "promote"]
    since = client.get("/api/dg/log", params={"since": log["transactions"][1]["id"]}).json()
    assert [t["op"] for t in since["transactions"]] == ["submit", "promote"]
    spaces = client.get("/api/knowledge/spaces").json()
    assert spaces["chain"]["ok"] and [s["kind"] for s in spaces["spaces"]][:2] == ["scratch", "shared"]
    assert client.get("/api/dg/types").json()["grammar"]["relationTypes"][0]["kind"] == "supports"


def test_in_app_assistant_cannot_accept_candidates():
    """Accepting or rejecting a candidate is the human gate: the model never sees the route."""
    ai_tools = pytest.importorskip("vivarium_workbench.lib.ai_tools", exc_type=ImportError)
    tags = ["Knowledge layer (mockup)"]
    app = create_app()
    paths = ai_tools.excluded_paths(app)      # the core's list plus what backend providers declare
    assert ai_tools.is_excluded("/api/mira/promote", tags, "post", paths=paths)
    assert not ai_tools.is_excluded("/api/mira/propose", tags, "post", paths=paths)   # proposing stays approval-gated
    # ...and the same holds for the index the assistant's tools are actually built from
    routes = {op["path"] for op in ai_tools.build_index(app).values()}
    assert "/api/mira/promote" not in routes and "/api/mira/propose" in routes
