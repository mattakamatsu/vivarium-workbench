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
    assert g["health"] == {"solid": 1, "mixed": 1, "weak": 1, "untested": 1, "contested": 1}
    assert g["claims"][0]["tier"] == "contested"          # worst first
    weak = next(c for c in g["claims"] if c["id"] == "ex:weak")
    assert weak["candidate"] is True and weak["inputs"] == ["Stiffness"]
    assert g["backlog"][0]["blocks"] == ["Rate"] and g["backlog"][0]["target"]["id"] == "ex:weak"
    assert [q["id"] for q in g["queue"]] == ["wb:res/1"]   # local evidence only
    assert g["queue"][0]["bears_on"][0]["kind"] == "informs"
    assert all(e["id"] != "wb:res/1" for e in g["evidence"])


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
