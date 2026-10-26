"""SHACL validation of a MIRA JSON-LD graph, with results sorted into buckets.

MIRA's generated shapes (draft 0.1) reject valid data in a few known ways, and a
workspace store deliberately extends MIRA with local terms. A raw ``conforms``
flag is therefore always False and says nothing. This module runs the shapes and
sorts every result into *known MIRA defect*, *declared extension* or
*unexpected*; only *unexpected* should fail a write.

``rdflib`` and ``pyshacl`` are optional: without them :func:`validate` returns a
report with ``ran: False``.

Design: docs/superpowers/specs/2026-10-02-knowledge-layer-design.md (§4.5).

STATUS — illustrative mockup (status and roadmap: docs/knowledge-layer/README.md)
  Works:       runs MIRA's shapes and buckets each result when pyshacl is present.
  Stand-in:    MOCKUP — called only by scripts/seed_knowledge_demo.py at seed time.
               Writes get the plain-Python profile checks in lib/mira_writes.py
               instead; pyshacl is not a workbench dependency, and the known-defect
               list tracks MIRA draft 0.1.
"""
from __future__ import annotations

import collections
import copy
import json
from pathlib import Path
from typing import Iterable

MIRA_NS = "http://purl.org/mira-science/mira#"
PO = "http://www.essepuntato.it/2008/12/pattern#"
DGB = "https://discoursegraphs.com/schema/dg_base#"
SH = "http://www.w3.org/ns/shacl#"
CONTEXT_URLS = {
    "https://purl.org/mira-science/mira.jsonld",
    "http://purl.org/mira-science/mira.jsonld",
    "https://mira.science/mira.jsonld",
}

DEFECT_SH_IN = ("known MIRA defect", "relation slot carries a spurious sh:in, so no value can pass")
DEFECT_ACTIVITY = ("known MIRA defect", "prov:Activity shape is closed and empty, so a Study cannot carry a title")
DEFECT_ITEM = ("known MIRA defect", "closed Item shape omits po:contains and dgb:textRefersToNode")
DEFECT_SAMEAS = ("known MIRA defect", "the context defines sameAs, but closed shapes reject owl:sameAs")
DEFECT_DESCRIBES = ("known MIRA defect", "describesActivity rejected on a document that is also an Item")
EXTENSION = "declared extension"
UNEXPECTED = "unexpected"


def with_local_context(doc: dict, context_file: Path) -> dict:
    """Swap the remote MIRA context URL for a pinned local copy (no network)."""
    local = json.loads(Path(context_file).read_text())["@context"]
    out = copy.deepcopy(doc)
    ctx = out["@context"] if isinstance(out["@context"], list) else [out["@context"]]
    out["@context"] = [local if isinstance(c, str) and c in CONTEXT_URLS else c for c in ctx]
    return out


def _bucket(shape: str, path: str, message: str, shape_has_in: bool,
            extension_prefixes: Iterable[str]) -> tuple[str, str]:
    if shape_has_in or "not in list" in message:
        return DEFECT_SH_IN
    if shape == "http://www.w3.org/ns/prov#Activity":
        return DEFECT_ACTIVITY
    if path in (PO + "contains", DGB + "textRefersToNode"):
        return DEFECT_ITEM
    if path == MIRA_NS + "describesActivity":
        return DEFECT_DESCRIBES
    if path == "http://www.w3.org/2002/07/owl#sameAs":
        return DEFECT_SAMEAS
    for prefix in extension_prefixes:
        if path.startswith(prefix):
            return (EXTENSION, f"local term under {prefix} on a closed MIRA shape")
    return (UNEXPECTED, message[:200])


def validate(doc: dict, shapes_file: Path, ontology_file: Path, context_file: Path,
             extension_prefixes: Iterable[str] = ()) -> dict:
    """Validate *doc* against the MIRA shapes; return a bucketed report."""
    try:
        from pyshacl import validate as shacl_validate
        from rdflib import RDF, Graph, Namespace
    except ImportError:
        return {"ran": False, "reason": "rdflib and pyshacl are not installed"}

    sh = Namespace(SH)
    data = Graph().parse(data=json.dumps(with_local_context(doc, context_file)), format="json-ld")
    shapes = Graph().parse(str(shapes_file), format="turtle")
    ontology = Graph().parse(str(ontology_file), format="turtle")
    _, results, _ = shacl_validate(data, shacl_graph=shapes, ont_graph=ontology,
                                   inference="none", allow_warnings=True)
    buckets: dict[tuple[str, str], int] = collections.Counter()
    examples: dict[tuple[str, str], str] = {}
    for r in results.subjects(RDF.type, sh.ValidationResult):
        shape = results.value(r, sh.sourceShape)
        path = str(results.value(r, sh.resultPath))
        message = str(results.value(r, sh.resultMessage))
        key = _bucket(str(shape), path, message, (shape, sh["in"], None) in shapes,
                      extension_prefixes)
        if key[0] == EXTENSION:        # one row per kind, not per prefix
            key = (EXTENSION, "local terms on closed MIRA shapes")
        buckets[key] += 1
        examples.setdefault(key, path)
    rows = [{"bucket": k[0], "cause": k[1], "results": n, "example_path": examples[k]}
            for k, n in sorted(buckets.items(), key=lambda kv: (kv[0][0] == UNEXPECTED, -kv[1]))]
    return {
        "ran": True, "triples": len(data), "results": sum(buckets.values()),
        "unexpected": sum(n for k, n in buckets.items() if k[0] == UNEXPECTED),
        "buckets": rows,
    }
