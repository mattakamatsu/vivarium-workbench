#!/usr/bin/env python3
"""Build a workspace's ``mira/`` store for the knowledge-layer mockups.

STATUS: MOCKUP tooling (status and roadmap: docs/knowledge-layer/README.md). This
script is the stand-in for the designed Pin route: a person pulls the upstream
graph and board in an agent session that has Roam access, saves the pulls as files,
and seeds the store from them. Nothing in the workbench re-pins.

Assembles, from files kept outside this repository:
  * a MIRA JSON-LD export of a model specification  → graph/imported/<source>.jsonld
  * a demo directory holding
      local-records.jsonld          → graph/local.jsonld   (accounts and other records the
                                      local graph starts with; results arrive through the API)
      bindings.yaml                 → bindings.yaml
      tx.jsonl                      → tx.jsonl
      canvas-<board>.json           → canvas/<board>.json  (a board read as structure)
      grammar.json                  → grammar.json         (node types, colours, relation types)
      grounding.jsonld (optional)   → graph/imported/<source>-grounding.jsonld  (an overlay:
                                      figures and context for evidence nodes)
      remote-figures.json (optional)→ assets/remote.json   (figure id → URL; git-ignored,
                                      because those URLs carry access tokens)
      figures/ (optional)           → assets/figures/      (cached figure files; a cached
                                      file wins over the remote URL)
      boards/<board>/ (optional)    → assets/boards/<board>/ (cached images of the Roam
                                      canvas pages, named by shape id; a cached file wins
                                      over the remote URL in remote-board-images.json)
  * a clone of MIRA-science/schema  → context.jsonld, shapes/mira.shacl, and a
    SHACL run written to validation.json (needs rdflib + pyshacl; skipped without)

Nothing here talks to a graph or a network: pins are recorded from what the
inputs say about themselves. Design:
docs/superpowers/specs/2026-10-02-knowledge-layer-design.md

usage:
  seed_knowledge_demo.py --workspace WS --spec-jsonld FILE --demo-dir DIR
                         [--mira-schema DIR] [--source NAME]
                         [--backdrop "PAGE NAME=workspace/relative/file.svg"]...
                         [--tldraw FILE.tldraw]

``--tldraw`` fills the board from an offline tldraw file: pages the pinned board
leaves empty, or does not have, come from the file (lib/tldraw_board.py). Its
embedded images are written under assets/, and its node boxes become the graph
``graph/imported/board-<name>.jsonld``.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vivarium_workbench.lib import mira_store, mira_validate, tldraw_board  # noqa: E402

EXT = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp", "image/svg+xml": "svg"}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _viewbox(svg: Path) -> dict:
    head = svg.open("r", errors="ignore").read(4000)
    m = re.search(r'viewBox="([-\d.eE]+)[ ,]+([-\d.eE]+)[ ,]+([-\d.eE]+)[ ,]+([-\d.eE]+)"', head)
    if not m:
        raise SystemExit(f"no viewBox in {svg}")
    x, y, w, h = (float(v) for v in m.groups())
    return {"x": x, "y": y, "w": w, "h": h}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", required=True, type=Path)
    ap.add_argument("--spec-jsonld", required=True, type=Path)
    ap.add_argument("--demo-dir", required=True, type=Path)
    ap.add_argument("--mira-schema", type=Path)
    ap.add_argument("--source", default="aics-lumenoids")
    ap.add_argument("--backdrop", action="append", default=[])
    ap.add_argument("--tldraw", type=Path)
    ap.add_argument("--asset", action="append", default=[], type=Path,
                    help="a file to copy into mira/assets/ (e.g. a chart a result will cite)")
    ap.add_argument("--keep-writes", action="store_true",
                    help="keep graph/local.jsonld, graph/spaces/ and the chained transactions")
    a = ap.parse_args()

    ws = a.workspace.expanduser().resolve()
    demo = a.demo_dir.expanduser().resolve()
    root = mira_store.mira_dir(ws)
    for sub in ("graph/imported", "canvas", "shapes", "assets"):
        (root / sub).mkdir(parents=True, exist_ok=True)

    # 1. imported mirror — copied byte for byte; never edited in place
    spec = a.spec_jsonld.expanduser().resolve()
    mirror = root / "graph" / "imported" / f"{a.source}.jsonld"
    shutil.copyfile(spec, mirror)
    doc = json.loads(mirror.read_text())
    dataset = next((r for r in doc["@graph"] if r.get("@type") == "schema:Dataset"), {})

    for src in a.asset:
        shutil.copyfile(src.expanduser(), root / "assets" / src.name)
    # figure files cached beside the demo inputs (downloaded once from the graph)
    if (demo / "figures").is_dir():
        (root / "assets" / "figures").mkdir(parents=True, exist_ok=True)
        for src in sorted((demo / "figures").iterdir()):
            if src.is_file():
                shutil.copyfile(src, root / "assets" / "figures" / src.name)
    # images of the Roam canvas pages, cached by shape id (downloaded once from the graph)
    if (demo / "boards").is_dir():
        for bdir in sorted(p for p in (demo / "boards").iterdir() if p.is_dir()):
            (root / "assets" / "boards" / bdir.name).mkdir(parents=True, exist_ok=True)
            for src in sorted(bdir.iterdir()):
                if src.is_file():
                    shutil.copyfile(src, root / "assets" / "boards" / bdir.name / src.name)

    # 2. local graph; charts that live outside the workspace are copied in.
    #    A reseed starts the writable side over unless --keep-writes is given.
    kept_tx = [t for t in mira_store.read_jsonl(root / "tx.jsonl") if t.get("id")] if a.keep_writes else []
    if not a.keep_writes and (root / "graph" / "spaces").is_dir():
        shutil.rmtree(root / "graph" / "spaces")
    local = json.loads((demo / "local-records.jsonld").read_text())
    for rec in local["@graph"]:
        chart = rec.get("wb:chart")
        if chart and not (ws / chart).is_file():
            src = demo.parent / chart
            if src.is_file():
                dest = root / "assets" / src.name
                shutil.copyfile(src, dest)
                rec["wb:chart"] = str(dest.relative_to(ws))
            else:
                print(f"WARN chart not found, dropped: {chart}")
                rec.pop("wb:chart")
    if not (a.keep_writes and (root / "graph" / "local.jsonld").is_file()):
        (root / "graph" / "local.jsonld").write_text(json.dumps(local, ensure_ascii=False, indent=1))

    # 3. side files
    shutil.copyfile(demo / "bindings.yaml", root / "bindings.yaml")
    shutil.copyfile(demo / "tx.jsonl", root / "tx.jsonl")
    with (root / "tx.jsonl").open("a") as f:
        for t in kept_tx:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    if (demo / "grammar.json").is_file():
        shutil.copyfile(demo / "grammar.json", root / "grammar.json")
    if (demo / "grounding.jsonld").is_file():
        shutil.copyfile(demo / "grounding.jsonld",
                        root / "graph" / "imported" / f"{a.source}-grounding.jsonld")
    remote: dict = {}
    for src in sorted(demo.glob("remote-*.json")):       # figure id or shape id → URL
        remote.update(json.loads(src.read_text()))
    (root / "assets" / "remote.json").write_text(json.dumps(remote, indent=1))
    # Figures are crops of published papers, board images are working sketches,
    # and remote URLs carry tokens: none of it belongs in the workspace's git history.
    (root / "assets" / ".gitignore").write_text("remote.json\nfigures/\nboards/\n")

    # 4. boards
    boards = []
    backdrops = dict(b.split("=", 1) for b in a.backdrop)
    for src in sorted(demo.glob("canvas-*.json")):
        board = json.loads(src.read_text())
        board["format"] = "roam-canvas"       # what canvas_read calls "snapshot"
        name = src.stem.removeprefix("canvas-")
        if a.tldraw:
            offline, assets = tldraw_board.read_board(a.tldraw.expanduser())
            board = tldraw_board.merge_boards(board, offline)
            offline_pages = {p["name"] for p in board["pages"] if p.get("origin") == "tldraw-offline"}
            # embedded images → files; an image named after a figure asset is a paper figure
            figure_of: dict[str, str] = {}
            (root / "assets" / "figures").mkdir(exist_ok=True)
            (root / "assets" / "boards" / name).mkdir(parents=True, exist_ok=True)
            written: dict[str, str] = {}
            for img in board["images"]:
                asset = assets.get(img.get("asset"))
                if asset is None or img.get("page") not in offline_pages:
                    continue
                aid = str(img["asset"]).split(":", 1)[-1]
                ext = EXT.get(asset["mime"], "bin")
                if aid.startswith("fig-"):
                    dest = root / "assets" / "figures" / f"board-{aid[4:]}.{ext}"
                    figure_of[img["shapeId"]] = f"wb:fig/board-{aid[4:]}"
                else:
                    dest = root / "assets" / "boards" / name / f"{aid.lstrip('-')}.{ext}"
                if aid not in written:
                    dest.write_bytes(asset["data"])
                    written[aid] = str(dest.relative_to(ws))
                img["src"] = written[aid]
            prefix = next((c["roam"] for c in doc["@context"] if isinstance(c, dict) and "roam" in c), "")
            bgraph = tldraw_board.board_graph(board, name, prefix, figure_of, pages=offline_pages)
            (root / "graph" / "imported" / f"board-{name}.jsonld").write_text(
                json.dumps(bgraph, ensure_ascii=False, indent=1))
            print(f"board {name}: {len(offline_pages)} pages from {a.tldraw.name}, "
                  f"{len(written)} images, {len(bgraph['@graph'])} board records")
        board["backdrops"] = {}
        for page, rel in backdrops.items():
            svg = ws / rel
            if any(p["name"] == page for p in board.get("pages", [])) and svg.is_file():
                board["backdrops"][page] = {"path": rel, **_viewbox(svg)}
            else:
                print(f"WARN backdrop skipped: {page!r} -> {rel}")
        (root / "canvas" / f"{name}.json").write_text(json.dumps(board, ensure_ascii=False))
        boards.append({"board": name, "title": board.get("title"), "uid": board.get("pageUid"),
                       "pages": len(board.get("pages", [])), "sha256": _sha(src),
                       "offline": ({"file": a.tldraw.name, "sha256": _sha(a.tldraw.expanduser())}
                                   if a.tldraw else None)})

    # 5. MIRA context + shapes, and a validation run
    report: dict = {"ran": False, "reason": "no --mira-schema given"}
    if a.mira_schema:
        schema = a.mira_schema.expanduser().resolve()
        shutil.copyfile(schema / "mira.jsonld", root / "context.jsonld")
        shutil.copyfile(schema / "mira.shacl", root / "shapes" / "mira.shacl")
        prefixes = [v for c in doc["@context"] if isinstance(c, dict)
                    for k, v in c.items() if k in ("roam", "spec", "wb") and isinstance(v, str)]
        prefixes.append("http://schema.org/position")
        report = mira_validate.validate(doc, schema / "mira.shacl", schema / "mira.ttl",
                                        schema / "mira.jsonld", extension_prefixes=prefixes)
        report["graph"] = f"imported/{a.source}"
        report["shapes"] = "MIRA draft 0.1 (mira.shacl)"
    report["checked_at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (root / "validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))

    # 6. pins
    last_check = next((t for t in reversed(mira_store.read_jsonl(root / "tx.jsonl"))
                       if t.get("op") == "check"), None)
    pins = {
        "graph": {
            "source": a.source, "root": dataset.get("wasDerivedFrom"),
            "pinned_at": dataset.get("schema:dateCreated"),
            "records": len(doc["@graph"]), "sha256": _sha(mirror),
            "via": "MIRA JSON-LD export of a Roam subtree",
            "staleness": ({"checked_at": last_check["ts"], "summary": last_check["summary"]}
                          if last_check else None),
        },
        "boards": boards,
    }
    (root / "pins.json").write_text(json.dumps(pins, ensure_ascii=False, indent=1))

    store = mira_store.load_store(ws)
    assert store is not None
    print(f"{root}: {len(store.nodes)} records in {len(store.graphs)} graphs, "
          f"{len(store.relations)} relations, {len(boards)} board(s)")
    if report.get("ran"):
        print(f"SHACL: {report['results']} results, {report['unexpected']} unexpected")
        return 1 if report["unexpected"] else 0
    print(f"SHACL: not run ({report.get('reason')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
