# Grounding screenshots — figure panel / table from the Zotero PDF into Roam

Goal: each `#evd-candidate` carries, as a **child block**, a screenshot of the data artifact — the figure panel or table — that substantiates the statement, so the human judges the candidate against the actual data rather than your paraphrase of it. Verified pipeline: Zotero local storage → PyMuPDF clip render → `mcp__roam__file_upload` → `![](url)` child block.

## 1. Find the PDF on disk

Zotero attachments live at `~/Zotero/storage/<attachmentKey>/<filename>.pdf` — group-library items included.
- `zotero_get_item_children(item_key)` → the `application/pdf` attachment's **Key** (items often also carry standalone `.jpg` figure attachments — if one *is* the panel you need, skip straight to step 5 with it).
- `ls ~/Zotero/storage/<Key>/` → the PDF path. Quote it everywhere; these filenames have spaces.
- **Not there?** Items added this session exist only server-side until the user's desktop Zotero syncs. Fall back to fetching the open-access PDF by DOI into the scratchpad; if there is no OA copy, stage the candidate without the artifact and tell the user which grounding shots are pending.

## 2. Locate the page that holds the figure

Don't page through blindly — search for the caption string:

```bash
python3 - <<'EOF'
import fitz  # PyMuPDF
pdf = fitz.open("/Users/.../Zotero/storage/XXXX/Paper.pdf")
for i, page in enumerate(pdf):
    hits = page.search_for("Figure 4.")
    if hits:
        print(f"page {i}: {[tuple(round(v,1) for v in h) for h in hits[:2]]}, page size {tuple(page.rect.br)}")
EOF
```

- The trailing period skips most in-text references ("Figure 4A shows…") and figure-supplement captions; if several pages still hit, the caption page holds the figure, and the figure sits **above** the caption's y-coordinate.
- Tables: same recipe with `search_for("Table 2")`.
- No PyMuPDF on the machine? `pdftoppm -png -r 144 -f <page> -l <page> file.pdf out` renders a page; you lose text search, so find the page via `zotero_get_pdf_outline` or the fulltext instead.

## 3. Render the page, pick the panel

```python
page = pdf[10]
page.get_pixmap(matrix=fitz.Matrix(2, 2)).save("page.png")   # 144 dpi
```

`Read` the PNG and identify the **one panel that substantiates the statement** — the panel whose quantity/curve/micrograph the statement actually reports. Crop the panel, not the whole figure, unless the statement genuinely rests on more than one panel. Coordinate conversion: rendered-image pixels ÷ 2 = PDF points.

## 4. Crop by clip re-render — not by cropping the bitmap

```python
clip = fitz.Rect(x0, y0, x1, y1)                 # PDF points, from step 3
page.get_pixmap(matrix=fitz.Matrix(4, 4), clip=clip).save("citekey_fig4D.png")  # 288 dpi, crisp
```

- Include the **panel letter, both axis labels, and the legend/colorbar** — a crop that chops the legend cannot be judged.
- **`Read` the crop before uploading.** First-pass rectangles are routinely off by a margin; adjust and re-render until the panel is complete. This check is the step that makes the artifact trustworthy.
- In multi-panel rows expect **slivers of the neighboring panel** (its legend digits, axis fragments) to bleed into a first-pass crop — tighten the shared edge to fall between the neighbor's text and your panel's, and re-verify.
- Save to the scratchpad as `{citekey}_fig{N}{panel}.png` — the filename travels to Roam and keeps its storage legible.

## 5. Upload and embed as the candidate's child

- `mcp__roam__file_upload(filePath=<crop>, graph=<graph nickname, e.g. "matsulab">)` → a Firebase URL. The roam server requires `get_graph_guidelines` for the graph earlier in the session before any tool call, uploads included — normally already done in workflow step 1; if you jumped straight here, call it first.
- First child block under the `#evd-candidate` statement:

  ```
  **Grounding:** Fig. 4D — ![](<url>)
  ```

  Name the figure/panel (or table) in the text so provenance survives even if the embed ever breaks. On promotion this child carries into the node's template sections like any other.
- Uploaded the wrong image? `mcp__roam__file_delete(url)` removes it; then upload the right one.

## Cost discipline

Batch by paper: open the PDF once, locate and crop all the panels its candidates need, then upload. One page render at 2× plus one clip at 4× per panel is the whole budget — don't render whole pages at 4×, and don't screenshot figures no candidate cites.
