# Zotero recipe — team group library → Roam citekeys

Goal: every paper you cite in-graph has a stable BetterBibTeX citekey, so `[[@citekey]]` in Roam resolves to a real `@source` page once the user runs ZoteroRoam. Tools are the `mcp__zotero__*` set.

## 1. Point at the right library

Team libraries are **groups**, not the personal library.
- `zotero_list_libraries` → find the team group (e.g. an "…LumenoidProgram" group). For known projects the group id and the relevant collection keys are in **auto-memory** — check there first to skip the lookup.
- `zotero_switch_library(library_id="<groupID>", library_type="group")` — every later call hits that library until you switch again. (Switching is global to the session.)

## 2. Audit before adding

Don't create duplicates, and surface papers the user already has (so you don't "flag as missing" something that's present).
- **Semantic search is usually NOT enabled** on these libraries — `zotero_semantic_search` returns an install error. Fall back to:
  - `zotero_search_items(query="Author Year")` — substring match over title/creator/year. Keep queries SHORT: an author, or "author year". Extra topic words make it *stricter*, not broader. Zero hits for a distinctive author name is a reliable "absent" signal.
  - `zotero_get_collections` → then `zotero_get_collection_items(collection_key, detail="summary")` to enumerate the relevant collection(s) and see what's really in them.

## 3. Add missing papers by DOI

- `zotero_add_by_doi(doi="…", collections=["<collectionKey>"])` — fetches CrossRef metadata, attaches an open-access PDF when it can (via Unpaywall), files it in the collection, and returns the new **item key**. Confirm the returned **title matches** what you intended — a wrong DOI silently fetches the wrong paper.
- Writes to a shared group library affect the whole team — **confirm before bulk-adding** unless the user has clearly authorized it.

## 4. Read the citekey (Extra field)

Citekeys live in each item's **Extra** field as a line `Citation Key: xxx`.
- `zotero_get_item_metadata(item_key, format="markdown")` shows the Extra / Citation Key (and, with `include_abstract=true`, the abstract for grounding statements).
- `format="bibtex"` frequently returns **empty** on group libraries — don't rely on it for the key; use the markdown Extra instead.
- Convention in these libraries: `{firstauthorlastname}{year}{firstsignificanttitleword}`, all lowercase, skipping a leading article — e.g. `ranft2010fluidization`, `petridou2021rigidity`, `demarzio2025epithelial`.

## 5. Pin a citekey on new / keyless items

Freshly DOI-added items (and old webpage bookmarks) have an empty Extra — no key yet, and BetterBibTeX won't assign one until the user's desktop syncs. Pin one yourself so ZoteroRoam mints exactly the key you referenced in Roam:
- `zotero_update_item(item_key, extra="Citation Key: <yourkey>")`, following the convention above.
- Choosing the key yourself removes ambiguity for **compound surnames** where autogeneration is unpredictable — "De Marzio" → `demarzio…`, "Bocanegra-Moreno" → `bocanegramoreno…`.
- `extra` **replaces** the whole field. Newly CrossRef-added items usually have empty Extra (safe to set directly); if an item already has Extra content (e.g. a PMID line), read it first and append the `Citation Key:` line rather than clobbering it.

## 6. Handoff — the pull is the user's step

Adding to Zotero and pinning a key does **not** create the Roam `@source` page. That's **ZoteroRoam**, a Roam-client action the user runs. Until they pull, the `[[@citekey]]` you wrote is a **red-link** — which is fine; you've set it up so it resolves the instant they pull, and promotion then auto-attaches the source. Tell the user which items still need pulling, and which are already in-graph.

## Notes

- To return to the personal library later: `zotero_switch_library(library_id="0", library_type="default")` (or the user id in web mode).
- `zotero_add_by_doi` reports the PDF status; a "no open-access PDF" note is normal for paywalled journals and doesn't block citing.
