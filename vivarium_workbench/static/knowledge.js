// knowledge.js — Knowledge layer mockup: the Graph, Spec, Canvas and MIRA store pages.
//
// STATUS: illustrative mockup, not production code. Status and roadmap:
// docs/knowledge-layer/README.md. Lines marked "MOCKUP:" are stand-ins.
//
// Each page is a view of the workspace MIRA store (mira/), built server-side by
// lib/knowledge_views.py and fetched from /api/knowledge/* and /api/mira/*. The
// browser only renders; it derives nothing (tiers, lint and joins come from the
// server). The review queue's Accept / Reject are real writes (POST
// /api/mira/promote). MOCKUP: every other write button (Pull, Push, Re-read
// board, Scaffold study, Attach data, Import runs) carries data-kn-mock, is drawn
// dashed with a "mockup" tag, and only shows the route it would call.
//
// Design: docs/superpowers/specs/2026-10-02-knowledge-layer-design.md
// Exposed as window.Knowledge = { load(pageId), openNode(id) }.
(function (global) {
  'use strict';

  const BASE = () => global.__BASE_PATH__ || '';
  const PAGES = { 'kn-graph': 'graph', 'kn-spec': 'spec', 'kn-canvas': 'canvas', 'kn-store': 'store' };
  const TIERS = ['solid', 'mixed', 'weak', 'untested', 'contested', 'opposed'];
  const ABBR = { Question: 'QUE', Claim: 'CLM', Evidence: 'EVD', Request: 'REQ', SourceDocument: 'SRC',
                 Study: 'STUDY', Protocol: 'PROTOCOL', Result: 'RES', Decision: 'DECISION' };

  const state = {
    data: {},                       // view name → payload
    tab: { graph: 'claims', spec: 'inputs' },
    scope: 'graph',                 // Graph page: graph | board | all
    specMode: null,                 // draft | strict (client-side toggle over the stored mode)
    types: {},                      // node-type abbr → {name, color}
    cv: { page: null, mode: null, color: 'type', s: 1, tx: 0, ty: 0 },
    store: { cls: '', q: '' },
  };

  // ---- helpers ---------------------------------------------------------------
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const api = (path) => fetch(BASE() + path).then((r) => r.json());
  const apiPost = (path, body) => fetch(BASE() + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).then((r) => r.json().then((data) => ({ status: r.status, data })));
  const isImage = (path) => /\.(png|jpe?g|gif|webp|svg)$/i.test(String(path || ''));
  const asset = (path) => BASE() + '/' + String(path).split('/').map(encodeURIComponent).join('/');
  const when = (iso) => (iso ? String(iso).replace('T', ' ').replace(/(:\d\d)(\.\d+)?Z$/, '$1 UTC') : '—');
  const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
  const stripPrefix = (t) => String(t || '').replace(/^(CLM|EVD|QUE|REQ|RES|LOD|HYP|ISS|CON) - /, '');
  const short = (t, n) => (String(t).length > n ? String(t).slice(0, n - 1) + '…' : String(t));

  function inline(s) {
    let h = esc(s);
    h = h.replace(/`([^`]+)`/g, '<code>$1</code>');
    h = h.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    h = h.replace(/__([^_]+)__/g, '<em>$1</em>').replace(/\^\^([^^]+)\^\^/g, '<mark>$1</mark>');
    h = h.replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, (m, label, url) => {
      const roam = url.match(/roamresearch\.com\/#\/app\/[^/]+\/page\/([\w-]+)$/);
      return roam
        ? `<a class="kn-node" data-kn-node="roam:${roam[1]}" data-kn-url="${url}">${label}</a>`
        : `<a href="${url}" target="_blank" rel="noopener">${label}</a>`;
    });
    return h;
  }

  // Minimal Markdown: paragraphs, nested "- " lists, bold, code, links.
  function md(text) {
    if (!text) return '';
    let html = '', depth = 0, para = [];
    const flush = () => { if (para.length) { html += '<p>' + para.map(inline).join(' ') + '</p>'; para = []; } };
    const to = (d) => { while (depth < d) { html += '<ul>'; depth++; } while (depth > d) { html += '</ul>'; depth--; } };
    String(text).split('\n').forEach((raw) => {
      const m = raw.match(/^(\s*)- (.*)$/);
      if (m) { flush(); to(Math.floor(m[1].length / 2) + 1); html += '<li>' + inline(m[2]) + '</li>'; }
      else if (!raw.trim()) { flush(); to(0); }
      else { to(0); para.push(raw.trim()); }
    });
    flush(); to(0);
    return '<div class="kn-md">' + html + '</div>';
  }

  // Node-type chips use the source graph's own colours (state.types, from mira/grammar.json).
  const CLASS_ABBR = { Question: 'QUE', Claim: 'CLM', Evidence: 'EVD', Request: 'REQ', SourceDocument: 'SRC', Result: 'RES' };
  function inkOn(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
    if (!m) return '#fff';
    const n = parseInt(m[1], 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255;
    return (0.299 * r + 0.587 * g + 0.114 * b) > 150 ? '#1f2937' : '#fff';
  }
  const typeColor = (key) => {
    const t = state.types[key] || state.types[CLASS_ABBR[key]];
    return t ? t.color : null;
  };

  const chip = (cls, text, title) =>
    `<span class="kn-chip ${esc(cls)}"${title ? ` title="${esc(title)}"` : ''}>${esc(text)}</span>`;
  const tierChip = (tier) => (tier ? chip(tier, tier, 'support tier') : '');
  function typeChip(key, label) {
    if (!key) return '';
    const abbr = state.types[key] ? key : (CLASS_ABBR[key] || null);
    const color = typeColor(key);
    const text = label || abbr || ABBR[key] || key;
    return color
      ? `<span class="kn-type" style="background:${color};border-color:${color};color:${inkOn(color)}" title="${esc((state.types[abbr] || {}).name || '')}">${esc(text)}</span>`
      : `<span class="kn-type plain">${esc(text)}</span>`;
  }
  const candChip = (isCandidate) => (isCandidate ? chip('outline', 'candidate', 'not yet a formal node in the graph') : '');
  const demoChip = (isDemo) => (isDemo ? chip('demo', 'staged for the mockup', 'this record was written by hand to stage the mockup') : '');

  function nodeA(ref, max) {
    if (!ref) return '<span class="kn-muted">—</span>';
    const t = stripPrefix(ref.title);
    return `<a class="kn-node" data-kn-node="${esc(ref.id)}" title="${esc(t)}">${esc(max ? short(t, max) : t)}</a>`;
  }
  const refLine = (ref, max) => (ref ? `${typeChip(ref.ntype || ref.class)} ${nodeA(ref, max)} ${tierChip(ref.tier)} ${candChip(ref.candidate)}` : '');
  const figSrc = (f) => (f ? (f.path ? asset(f.path) : f.url) : null);

  // A block of text that starts clamped and opens on "more".
  const clamp = (html) => `<div class="kn-more">${html}</div><a class="kn-more-toggle" data-kn-act="more">more</a>`;

  function toast(html) {
    document.querySelectorAll('.kn-toast').forEach((n) => n.remove());
    const el = document.createElement('div');
    el.className = 'kn-toast';
    el.innerHTML = html;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 5200);
  }

  function pinBox(pin, extra) {
    const g = (pin && pin.graph) || {};
    const stale = g.staleness;
    return `<div class="kn-pin">
      <div class="kn-pin-row"><strong>${esc(g.source || 'no source pinned')}</strong>
        <span>subtree <code>${esc(g.root || '—')}</code></span></div>
      <div>pinned ${esc(when(g.pinned_at))} · ${esc(g.records || 0)} records · <code>${esc(g.sha256 || '')}</code></div>
      <div>${stale ? esc(stale.summary) + ' (checked ' + esc(when(stale.checked_at)) + ')' : 'staleness not checked'}</div>
      <div class="kn-pin-row">
        <button class="kn-btn" data-kn-mock="POST /api/mira/pin" data-kn-what="re-mirror the graph subtree at its current state and record a new pin">Pull from graph</button>
        ${extra || ''}
      </div></div>`;
  }

  // MOCKUP: what each page shows that is working code, what is illustrative (a stand-in or
  // not built), and what only works on the machine that pinned the data. Keep this in step
  // with docs/knowledge-layer/README.md, which is the full status and roadmap.
  const PAGE_STATUS = {
    graph: {
      works: ['claims, evidence and requests read from the store, with support levels computed from their supports / opposes relations',
              '*Accept* and *Reject* in the review queue write to the local graph and are logged'],
      mock: ['the graph content is one Roam subtree pinned by hand on a fixed date, not a live connection',
             'records chipped *staged for the mockup* were written by a script standing in for agents',
             '*Push to graph* only names the route it would call'],
      local: ['*Accept* is recorded under this machine\'s `git config user.name` (no sign-in)',
              'figures come from a git-ignored local cache'],
    },
    spec: {
      works: ['inputs, readouts, decisions, requests and stages read from the pinned specification',
              'each binding says whether its workspace study exists; the spec lint (L1–L9) runs on every load'],
      mock: ['bindings come from a hand-written `mira/bindings.yaml`, not from `study.yaml`',
             'the decision register runs beside the workbench\'s own Open decisions instead of feeding them',
             '*Scaffold study*, *Attach data* and *Import runs* only name the route they would call'],
      local: ['the specification is a Roam export pinned by hand; nothing re-checks it against the live graph'],
    },
    canvas: {
      works: ['pages, node boxes, arrows and nesting read as structure, each box joined to its store record and status'],
      mock: ['a Roam canvas is read through an MCP server in a separate agent session, not by the workbench',
             '*Re-read board* only names the route it would call'],
      local: ['the offline board is a `.tldraw` file read once from one person\'s disk',
              'board images come from a git-ignored local cache'],
    },
    store: {
      works: ['records listed by class, graph and text',
              'propose / submit / revise / promote validate a whole batch, write it, and append to a hash-chained log; a stale write is refused (409)'],
      mock: ['*Pin* and *Push* are designed, not built (see the API table)',
             'agent accounts are written by scripts, not by workbench agents',
             'full MIRA schema (SHACL) validation runs when the store is seeded, not on each write'],
      local: ['one file-backed store per workspace, serialised by a single server process',
              'accounts are self-declared; nothing authenticates who accepts a candidate'],
    },
  };

  function mockbar(view) {
    const s = PAGE_STATUS[view];
    if (!s) return '';
    const row = (label, cls, items) => `<div class="kn-mock-row ${cls}"><span class="kn-mock-label">${label}</span><ul>${
      items.map((t) => `<li>${inline(t.replace(/\*([^*]+)\*/g, '__$1__'))}</li>`).join('')}</ul></div>`;
    return `<div class="kn-mockbar" role="note">
      <div class="kn-mock-title"><strong>Illustrative mockup.</strong> Not production code. The full status and roadmap are in <code>docs/knowledge-layer/README.md</code>.</div>
      ${row('Works', 'works', s.works)}${row('Illustrative', 'mock', s.mock)}${row('Local only', 'local', s.local)}
    </div>`;
  }

  function shell(view, title, sub, pinHtml, body) {
    return `<div class="kn-head"><div><h2>${esc(title)}</h2><p class="kn-sub">${sub}</p></div>${pinHtml || ''}</div>
      ${mockbar(view)}
      ${body}`;
  }

  function tabs(view, items) {
    return `<div class="kn-tabs" role="tablist">${items.map(([id, label, n]) =>
      `<button class="kn-tab${state.tab[view] === id ? ' active' : ''}" data-kn-tab="${view}:${id}" role="tab">${esc(label)}${
        n == null ? '' : ` <span class="kn-count">${esc(n)}</span>`}</button>`).join('')}</div>`;
  }

  const root = (view) => document.getElementById('kn-' + view + '-root');

  // ---- Graph -----------------------------------------------------------------
  const isBoard = (row) => String(row.graph || '').startsWith('imported/board-');
  const isLocal = (row) => row.graph === 'local';
  // graph: the mirror plus what was accepted locally · board · local: the shared local graph,
  // candidates included · all. Rejected records are never listed.
  function inScope(row) {
    if (state.scope === 'board') return isBoard(row);
    if (state.scope === 'local') return isLocal(row);
    if (state.scope === 'all') return true;
    return !isBoard(row) && (!isLocal(row) || row.local_status === 'accepted');
  }
  const SCOPE_NOTE = { graph: 'the pinned graph and what was accepted locally', board: 'the board (not yet in the graph)',
                       local: 'the shared local graph, candidates included', all: 'every space but scratch' };

  function renderGraph() {
    const d = state.data.graph, el = root('graph');
    const claims = d.claims.filter(inScope);
    const n = claims.length;
    const tally = {};
    claims.forEach((c) => { tally[c.tier] = (tally[c.tier] || 0) + 1; });
    const health = TIERS.filter((t) => tally[t]).map((t) =>
      `<span class="${t}" style="flex:${tally[t]}" title="${tally[t]} ${t}"></span>`).join('');
    const legend = TIERS.map((t) => `<span>${chip(t, t)} <b>${tally[t] || 0}</b></span>`).join('');
    const rowsAll = d.claims.concat(d.evidence, d.questions, d.backlog);
    const opts = [['graph', 'Pinned graph']].concat(rowsAll.some(isBoard) ? [['board', 'Board']] : [],
      rowsAll.some(isLocal) ? [['local', 'Local']] : [], [['all', 'All']]);
    const scopeSeg = opts.length > 2 ? `<span class="kn-seg" style="float:right">${opts.map(([v, label]) =>
      `<button class="${state.scope === v ? 'active' : ''}" data-kn-act="scope:${v}">${label}</button>`).join('')}</span>` : '';
    const body = `
      <div class="kn-card">
        <h3>Assumption health <span class="kn-count">· ${plural(n, 'claim')} in ${SCOPE_NOTE[state.scope]}</span>${scopeSeg}</h3>
        <div class="kn-health">${health}</div>
        <div class="kn-legend">${legend}</div>
        <details class="kn-small" style="margin-top:8px"><summary class="kn-muted">How a tier is computed (rubric v0)</summary>
          <p class="kn-muted" style="margin:6px 0 0">Counts only, checked in this order. <b>untested</b>: nothing supports or opposes the claim.
          <b>opposed</b>: opposed and not supported at all; the evidence so far is against it.
          <b>mixed</b>: opposed, with support more than twice the opposition. <b>contested</b>: supported and opposed, neither side dominant; a two-sided split for a person to adjudicate.
          <b>solid</b>: supported from two or more distinct source documents, nothing opposing. <b>weak</b>: supported, but from one source document.
          A relation still waiting as a candidate counts; one in a scratch space or rejected does not.
          Evidence centrality is not in the export yet, so nothing is weighted.</p></details>
      </div>
      ${tabs('graph', [['claims', 'Claims', n], ['evidence', 'Evidence', d.evidence.filter(inScope).length],
                       ['questions', 'Questions', d.questions.filter(inScope).length], ['backlog', 'Backlog', d.backlog.filter(inScope).length],
                       ['queue', 'Write-back queue', d.queue.filter((q) => q.candidate_status === 'candidate').length],
                       ['local', 'Local graph', null]])}
      <div id="kn-graph-tab"></div>`;
    el.innerHTML = shell('graph', 'Graph',
      'The discourse graph as the model sees it: the claims it rests on, how well each is supported, what is still requested, and what the studies would send back.',
      pinBox(d.pin), body);
    renderGraphTab();
  }

  function renderGraphTab() {
    const d = state.data.graph, el = document.getElementById('kn-graph-tab');
    const t = state.tab.graph;
    if (t === 'claims') {
      el.innerHTML = `<div class="kn-card kn-scroll"><table>
        <tr><th>Tier</th><th>Claim</th><th class="kn-num">Evidence</th><th class="kn-num">Sources</th><th>Feeds model input</th><th>On the board</th></tr>
        ${d.claims.filter(inScope).map((c) => `<tr class="kn-row" data-kn-node="${esc(c.id)}">
          <td>${tierChip(c.tier)}</td>
          <td>${esc(stripPrefix(c.title))} ${candChip(c.candidate)}${c.local_status ? ' ' + chip(c.local_status === 'accepted' ? 'ok' : 'warning', c.local_status + ' locally') : ''}${c.status ? `<div class="kn-muted kn-small">${inline(c.status)}</div>` : ''}</td>
          <td class="kn-num">${c.n_supports}${c.n_opposes ? ` / <span title="opposing">${c.n_opposes}</span>` : ''}</td>
          <td class="kn-num">${c.n_sources}</td>
          <td>${c.inputs.map((i) => chip('info', i)).join(' ') || '<span class="kn-muted">—</span>'}</td>
          <td class="kn-small">${c.canvas_pages.map((p) => `<a class="kn-node" data-kn-canvas="${esc(p)}" data-kn-focus="${esc(c.id)}">${esc(short(p, 28))}</a>`).join('<br>') || '<span class="kn-muted">—</span>'}</td>
        </tr>`).join('')}</table></div>`;
    } else if (t === 'evidence') {
      el.innerHTML = `<div class="kn-card kn-scroll"><table>
        <tr><th>Data</th><th>Evidence</th><th>Source</th><th>Bears on</th></tr>
        ${d.evidence.filter(inScope).map((e) => `<tr class="kn-row" data-kn-node="${esc(e.id)}">
          <td class="kn-thumb-cell">${e.figure
            ? `<img class="kn-thumb" src="${esc(figSrc(e.figure))}" alt="" loading="lazy">`
            : `<span class="kn-thumb none" title="${esc(e.grounding_status || 'no grounding recorded')}">${esc(e.grounding_status || 'no figure')}</span>`}
            ${e.fig_ref ? `<div class="kn-figref">${esc(e.fig_ref)}</div>` : ''}</td>
          <td><div class="kn-clamp">${inline(stripPrefix(e.title).replace(/ - @[\w-]+$/, ''))}</div>${candChip(e.candidate)}</td>
          <td class="kn-small">${e.source ? nodeA(e.source, 40) : chip('warning', 'no source document')}</td>
          <td class="kn-small kn-stack">${e.bears_on.map((b) => `<div>${chip('outline', b.kind)} ${refLine(b.node, 60)}</div>`).join('') || '<span class="kn-muted">nothing yet</span>'}</td>
        </tr>`).join('')}</table></div>`;
    } else if (t === 'questions') {
      el.innerHTML = `<div class="kn-card kn-scroll"><table>
        <tr><th>Question or goal</th><th>Type</th><th class="kn-num">Informed by</th></tr>
        ${d.questions.filter(inScope).map((q) => `<tr class="kn-row" data-kn-node="${esc(q.id)}">
          <td>${esc(stripPrefix(q.title))}</td><td class="kn-small kn-muted">${esc(q.platform || '')}</td>
          <td class="kn-num">${q.informed_by}</td></tr>`).join('')}</table></div>`;
    } else if (t === 'backlog') {
      el.innerHTML = `<div class="kn-card kn-scroll"><table>
        <tr><th>Request</th><th>Would settle</th><th>Blocks model input</th><th>Kind</th></tr>
        ${d.backlog.filter(inScope).map((r) => `<tr class="kn-row" data-kn-node="${esc(r.id)}">
          <td>${esc(stripPrefix(r.title))} ${candChip(r.candidate)}</td>
          <td class="kn-small">${r.target ? refLine(r.target, 60) : '<span class="kn-muted">no target named</span>'}</td>
          <td>${r.blocks.map((b) => chip('waiting', b)).join(' ') || '<span class="kn-muted">—</span>'}</td>
          <td class="kn-small kn-muted">${esc(r.issue_type || '')}</td></tr>`).join('')}</table></div>`;
    } else if (t === 'queue') {
      el.innerHTML = `<p class="kn-sub" style="margin-bottom:10px">Candidates in the shared local graph: results, requests and claims that agents or people submitted. A person accepts or rejects each one here; an accepted candidate can be pushed to the upstream graph as a candidate block. Formalizing it there stays a human act.</p>
        <div class="kn-queue">${d.queue.map(queueItem).join('') || '<div class="kn-empty">Nothing submitted yet.</div>'}</div>`;
    } else {
      el.innerHTML = '<p class="kn-muted" style="font-style:italic">Loading…</p>';
      api('/api/knowledge/spaces').then((sp) => { state.data.spaces = sp; renderSpaces(); });
    }
  }

  // The local discourse graph by space: who is working where, and what is waiting.
  function renderSpaces() {
    const sp = state.data.spaces, el = document.getElementById('kn-graph-tab');
    if (!el || state.tab.graph !== 'local') return;
    const KIND = { scratch: 'info', shared: 'warning', board: 'outline', mirror: 'outline' };
    const nodeRow = (n) => `<tr class="kn-row" data-kn-node="${esc(n.id)}">
        <td>${typeChip(n.ntype)}</td>
        <td>${inline(stripPrefix(n.title).replace(/ - @[^@]+$/, ''))}
          ${n.bears_on.map((b) => `<div class="kn-small kn-muted">${esc(b.kind)} → ${nodeA(b.node, 70)}</div>`).join('')}</td>
        <td>${chip(n.status === 'accepted' ? 'ok' : n.status === 'rejected' ? 'error' : n.status === 'candidate' ? 'warning' : 'outline', n.status || '')}</td>
        <td class="kn-small kn-muted" style="white-space:nowrap">${esc(when(n.modified || n.created))}${n.modified ? ' · revised' : ''}</td></tr>`;
    const card = (x) => `<div class="kn-card">
        <h3>${x.kind === 'scratch' ? esc(x.owner) : x.kind === 'shared' ? 'Shared local graph' : esc(x.name.replace('imported/', ''))}
          ${chip(KIND[x.kind], x.kind)} <span class="kn-count">· ${plural(x.records, 'record')}</span></h3>
        <p class="kn-small kn-muted" style="margin:0 0 6px">${esc(x.note)} <code>mira/graph/${esc(x.name === 'local' ? 'local' : x.name)}.jsonld</code></p>
        ${x.nodes.length ? `<div class="kn-scroll"><table>${x.nodes.map(nodeRow).join('')}</table></div>`
          : (x.kind === 'scratch' || x.kind === 'shared' ? '<p class="kn-small kn-muted">No discourse nodes here yet.</p>' : '')}</div>`;
    const flow = `<div class="kn-flow">
        <div><b>Scratch</b><span>an agent drafts, reads the others, revises</span></div><i>submit →</i>
        <div><b>Shared</b><span>candidates, validated at the boundary</span></div><i>a person accepts →</i>
        <div><b>Accepted</b><span>counts in the local graph</span></div><i>push →</i>
        <div><b>Upstream graph</b><span>as candidate blocks; not built yet</span></div></div>`;
    const tx = sp.recent.map((t) => `<tr><td class="kn-small" style="white-space:nowrap">${esc(when(t.ts))}</td><td>${esc(t.actor_name || t.actor)}</td>
        <td>${chip(t.op === 'refused' ? 'error' : t.op === 'promote' ? 'ok' : 'outline', t.op)}</td>
        <td class="kn-small">${esc(t.summary)}</td><td class="kn-small"><code>${esc(t.id)}</code></td></tr>`).join('');
    el.innerHTML = `
      <p class="kn-sub" style="margin-bottom:10px">A discourse graph kept in this workspace, so agents and people can write and read freely without touching the upstream graph. Each account has a scratch space; what it submits waits in the shared graph for a person. You are <b>${esc(sp.me ? sp.me.name : 'unknown')}</b> here.</p>
      ${flow}
      <div class="kn-cols">${sp.spaces.filter((x) => x.kind === 'scratch' || x.kind === 'shared').map(card).join('')}</div>
      <div class="kn-grid" style="margin-top:14px">${sp.spaces.filter((x) => x.kind === 'board' || x.kind === 'mirror').map(card).join('')}</div>
      <div class="kn-card kn-scroll"><h3>Latest transactions <span class="kn-count">· chain ${sp.chain.ok ? 'verified' : 'BROKEN at ' + esc(sp.chain.broken_at)}, ${sp.chain.rows} rows, head <code>${esc(sp.head || 'none')}</code></span></h3>
        <table><tr><th>When</th><th>Who</th><th>Did</th><th>What</th><th>Id</th></tr>${tx || '<tr><td colspan="5" class="kn-muted">No transactions through the API yet.</td></tr>'}</table></div>`;
  }

  function queueItem(q) {
    const isResult = q.ntype === 'RES';
    const rels = q.bears_on.map((b) => `<div class="kn-qrel">proposed relation: ${chip('outline', b.kind)} ${refLine(b.node, 90)}</div>`).join('')
      + (q.target ? `<div class="kn-qrel">would settle: ${refLine(q.target, 90)}</div>` : '');
    // Evidence has to bear on something to be worth pushing; a claim, hypothesis or request stands on its own.
    const rel = rels || (q.class === 'Evidence'
      ? `<div class="kn-qrel none">No relation proposed. It cannot be pushed until it names the claim or question it bears on.</div>` : '');
    const from = q.workbench_study ? `study <code>${esc(q.workbench_study)}</code> · run <code>${esc(q.run || '—')}</code>`
      : q.study ? `${nodeA(q.study, 60)} · ${esc(q.run || '')}` : '';
    const st = q.candidate_status;
    const status = chip(st === 'accepted' ? 'ok' : st === 'rejected' ? 'error' : 'warning', st);
    const decided = st !== 'candidate' ? `<div class="kn-small kn-muted">${esc(st)} by <b>${esc(q.decided_by || '')}</b> · ${esc(when(q.decided_on))}${q.reason ? ' · ' + esc(q.reason) : ''}</div>` : '';
    const actions = st === 'candidate'
      ? `<button class="kn-btn primary" data-kn-act="decide:accept:${esc(q.id)}">Accept</button>
         <button class="kn-btn" data-kn-act="reject-ask:${esc(q.id)}">Reject</button>
         <button class="kn-btn" disabled title="Accept it first">Push to graph</button>`
      : st === 'accepted'
        ? `<button class="kn-btn" data-kn-mock="POST /api/mira/push" data-kn-what="write this accepted candidate to the upstream graph as a candidate block, and record the uid it gets">Push to graph</button>` : '';
    const chart = q.chart
      ? (isImage(q.chart) ? `<a href="${asset(q.chart)}" target="_blank" rel="noopener"><img src="${asset(q.chart)}" alt="chart for this result" loading="lazy"></a>`
        : `<div class="kn-empty kn-small"><a href="${asset(q.chart)}" target="_blank" rel="noopener">Open the chart</a><br>(not an image, so it is linked)</div>`)
      : (isResult ? '<div class="kn-empty kn-small">No chart attached. A result candidate needs its plot.</div>' : '');
    return `<div class="kn-card kn-qitem${chart ? '' : ' nochart'}"><div>
        <div class="kn-qmeta">${typeChip(q.ntype || q.class)} ${status} ${tierChip(q.tier)} ${demoChip(q.demo)}
          <span>proposed by <b>${esc(q.writer)}</b> · ${esc(when(q.created))}</span></div>
        <h4><a class="kn-node" data-kn-node="${esc(q.id)}">${inline(stripPrefix(q.title).replace(/ - @[^@]+$/, ''))}</a></h4>
        ${from ? `<div class="kn-small kn-muted">from ${from}</div>` : ''}
        ${rel}
        <div class="kn-small">${clamp(md(q.text))}</div>
        ${decided}
        <div class="kn-qactions">${actions}</div></div>
      ${chart ? `<div class="kn-qchart">${chart}</div>` : ''}</div>`;
  }

  // Rejecting asks for a reason in the page (native dialogs are suppressed in embedded browsers).
  function askReject(button, id) {
    button.closest('.kn-qactions').innerHTML = `<input class="kn-reason" type="text" placeholder="Reason (kept with the record)" style="flex:1;min-width:200px">
      <button class="kn-btn primary" data-kn-act="decide:reject:${esc(id)}">Confirm reject</button>
      <button class="kn-btn" data-kn-tab="graph:queue">Cancel</button>`;
  }

  function decide(decision, id, button) {
    const input = button && button.closest('.kn-qactions').querySelector('.kn-reason');
    const reason = input ? input.value.trim() : '';
    apiPost('/api/mira/promote', { ids: [id], decision, reason: reason || undefined }).then(({ status, data }) => {
      if (status !== 200) {
        toast(`Refused (${status}): ${esc(((data.errors || [])[0] || {}).message || data.message || data.reason || '')}`);
        return;
      }
      toast(`${decision === 'accept' ? 'Accepted' : 'Rejected'}. Logged as transaction <code>${esc(data.head)}</code> by ${esc(data.tx.actor_name)}.`);
      load('kn-graph');
    });
  }

  // ---- Spec ------------------------------------------------------------------
  const RULES = {
    L1: 'A readout used for calibration is not also a validation test',
    L2: 'A quantity declared as a readout is not also set as an input',
    L3: 'An input waiting on data names the request that would supply it',
    L4: 'An input has a role, and a grounding claim or an open choice',
    L5: 'Every grounding source has a pinned page and quote',
    L6: 'A value that depends on an open choice is provisional',
    L7: 'An input rests on a claim whose support is weak, untested or contested',
    L8: 'Every stage has a study that implements it',
    L9: 'Every reference resolves to a record in the pinned store',
  };

  function lintSeverity(l) {
    if (l.severity !== 'strict') return l.severity;
    return state.specMode === 'strict' ? 'error' : 'strict';
  }

  function renderSpec() {
    const d = state.data.spec, el = root('spec');
    if (!state.specMode) state.specMode = d.mode || 'draft';
    const sev = d.lint.map(lintSeverity);
    const count = (s) => sev.filter((x) => x === s).length;
    const strict = state.specMode === 'strict';
    const lintRows = d.lint.map((l, i) => `<li>${chip('outline', l.rule, RULES[l.rule])}
        ${chip(sev[i], sev[i] === 'strict' ? 'strict only' : sev[i])}<b>${esc(l.subject)}</b><span>${inline(l.message)}</span></li>`).join('');
    const body = `
      <div class="kn-card">
        <div class="kn-lint">
          <strong>Lint</strong>
          ${chip(count('error') ? 'error' : 'ok', plural(count('error'), 'error'))}
          ${chip('warning', plural(count('warning'), 'warning'))}
          ${strict ? '' : chip('strict', count('strict') + ' more in strict mode')}
          <span style="flex:1"></span>
          <span class="kn-small kn-muted">mode</span>
          <span class="kn-seg"><button class="${strict ? '' : 'active'}" data-kn-act="spec-mode:draft" title="Show gaps; block nothing">Draft</button><button class="${strict ? 'active' : ''}" data-kn-act="spec-mode:strict" title="A study cannot be marked final while an error stands">Strict</button></span>
        </div>
        <div class="kn-small kn-muted">${strict
          ? `Strict: a study in this investigation could not be marked final while ${plural(count('error'), 'error')} stand${count('error') === 1 ? 's' : ''}.`
          : 'Draft: gaps are shown and nothing is blocked. Right for exploratory studies.'}</div>
        <details><summary class="kn-small kn-muted" style="margin-top:6px;cursor:pointer">${plural(d.lint.length, 'finding')}</summary>
          <ul class="kn-lint-list">${lintRows}</ul></details>
      </div>
      ${tabs('spec', [['inputs', 'Inputs', d.inputs.length], ['readouts', 'Readouts', d.readouts.length],
                      ['decisions', 'Decisions', `${d.decided.length} decided · ${d.open.length} open`],
                      ['requests', 'Requests', d.requests.length], ['stages', 'Stages → studies', d.stages.length],
                      ['engines', 'Engines', null]])}
      <div id="kn-spec-tab"></div>`;
    const docLink = d.document ? `<button class="kn-btn" data-kn-node="${esc(d.document.id)}">Open the spec record</button>` : '';
    el.innerHTML = shell('spec', d.document ? d.document.title : d.title,
      `The model specification as commitments that can be checked: every input has a role and a source, every readout has a comparator, every choice is decided or openly pending. ${d.protocol ? 'Protocol: ' + nodeA(d.protocol, 90) + '.' : ''}`,
      pinBox(d.pin, docLink), body);
    renderSpecTab();
  }

  const lintFor = (name) => state.data.spec.lint.filter((l) => l.subject === name);
  const lintMarks = (name) => lintFor(name).map((l) => {
    const s = lintSeverity(l);
    return chip(s, l.rule, `${RULES[l.rule]} — ${l.message}`);
  }).join(' ');
  const choiceChip = (c) => `<a class="kn-node" data-kn-node="${esc(c.id)}">${chip(c.open ? 'open' : 'ok', (c.open ? 'open choice ' : 'decided ') + (c.number || ''), c.title)}</a>`;

  function renderSpecTab() {
    const d = state.data.spec, el = document.getElementById('kn-spec-tab'), t = state.tab.spec;
    if (t === 'inputs') {
      el.innerHTML = `<div class="kn-card kn-scroll"><table>
        <tr><th>Input</th><th>Role</th><th>Status</th><th>Rests on</th><th>Depends on</th><th>Set through</th><th>Lint</th></tr>
        ${d.inputs.map((i) => `<tr>
          <td style="min-width:200px"><div class="kn-val">${esc(i.name)}</div><div>${inline(i.value || '')}</div>
            <div class="kn-small kn-muted">${inline(i.description || '')}</div></td>
          <td>${i.role ? chip('outline', i.role, i.role_basis) : chip('error', 'no role')}</td>
          <td>${chip(i.status, { grounded: 'grounded', open: 'open choice', waiting: 'waiting on data', ungrounded: 'ungrounded' }[i.status])}</td>
          <td class="kn-small kn-stack" style="min-width:240px">${i.grounded_in.map((g) => g.missing
            ? `<div>${chip('warning', 'outside the pinned store')} ${g.url ? `<a href="${esc(g.url)}" target="_blank" rel="noopener"><code>${esc(g.id)}</code></a>` : `<code>${esc(g.id)}</code>`}</div>`
            : `<div>${refLine(g, 70)}
              <div class="kn-muted">${plural(g.provenance.length, 'evidence node')} · ${plural(new Set(g.provenance.map((p) => p.source && p.source.id).filter(Boolean)).size, 'source')}
              · ${g.provenance.some((p) => p.page) ? 'page pinned' : 'no page or quote pinned'}</div></div>`).join('')
            || '<span class="kn-muted">no grounding claim</span>'}</td>
          <td class="kn-small kn-stack" style="min-width:170px">${i.open_choices.map(choiceChip).join(' ')}
            ${i.pending_requests.map((r) => `<div>${typeChip('REQ')} ${nodeA(r, 46)}</div>`).join('')}
            ${!i.open_choices.length && !i.pending_requests.length ? '<span class="kn-muted">—</span>' : ''}</td>
          <td class="kn-small" style="min-width:210px">${i.binding
            ? `${chip(i.binding.state === 'bound' ? 'ok' : 'dashed', i.binding.state, i.binding.state === 'bound' ? 'the study exists' : 'proposed: the study is not built yet')}
               <div><code>${esc(i.binding.study)}</code></div><div class="kn-muted"><code>${esc(i.binding.field)}</code></div>`
            : '<span class="kn-muted">not bound: no field for it</span>'}</td>
          <td><div class="kn-inline">${lintMarks(i.name) || chip('ok', 'clean')}</div></td>
        </tr>`).join('')}</table></div>`;
    } else if (t === 'readouts') {
      el.innerHTML = `<div class="kn-card kn-scroll"><table>
        <tr><th>Readout</th><th>Role</th><th>Reportable</th><th>Compared against</th><th>Latest from a study</th><th>Lint</th></tr>
        ${d.readouts.map((r) => `<tr>
          <td style="min-width:180px"><div class="kn-val">${esc(r.name)}</div><div class="kn-small kn-muted">${esc(r.measures || '')}</div>
            ${r.description ? `<div class="kn-small">${inline(r.description)}</div>` : ''}</td>
          <td>${chip(r.role === 'calibration' ? 'warning' : 'outline', r.role, r.role_note)}</td>
          <td>${r.provisional ? chip('warning', 'provisional') : chip('ok', 'yes')}<div class="kn-inline" style="margin-top:4px">${r.open_choices.map(choiceChip).join(' ')}</div></td>
          <td class="kn-small kn-stack" style="min-width:260px">${r.comparators.map((c) => `<div>${inline(c.description || '')}
              ${c.evidence ? `<div>${typeChip('EVD')} ${nodeA(c.evidence, 60)}</div>` : ''}
              ${c.source ? `<div class="kn-muted">${typeChip('SRC')} ${nodeA(c.source, 50)}</div>` : (c.evidence ? '' : `<div>${chip('warning', 'no source in the graph')}</div>`)}</div>`).join('')}</td>
          <td class="kn-small kn-muted">no workbench run reports it yet</td>
          <td><div class="kn-inline">${lintMarks(r.name) || chip('ok', 'clean')}</div></td>
        </tr>`).join('')}</table></div>`;
    } else if (t === 'decisions') {
      const dep = (x) => x.dependents.length
        ? `<div class="kn-inline kn-small" style="margin-top:4px"><span class="kn-muted">depends on it:</span>${x.dependents.map((p) => chip('outline', p.kind + ': ' + p.name)).join(' ')}</div>` : '';
      el.innerHTML = `<div class="kn-cols">
        <div class="kn-card"><h3>Open <span class="kn-count">· ${d.open.length}</span></h3>
          ${d.open.map((o) => `<details class="kn-dec"><summary>${esc(o.title)}</summary>
            ${o.recommendation ? `<div class="kn-small"><b>Recommendation:</b> ${inline(o.recommendation)}</div>` : ''}
            ${o.settled_by ? `<div class="kn-small"><b>Settled by:</b> ${inline(o.settled_by)}</div>` : ''}
            ${dep(o)}${md(o.text)}
            <button class="kn-btn" data-kn-node="${esc(o.id)}">Open record</button></details>`).join('')}</div>
        <div><div class="kn-card"><h3>Decided <span class="kn-count">· ${d.decided.length}</span></h3>
          ${d.decided.map((o) => `<details class="kn-dec"><summary>${esc(o.title)}
              <span class="kn-muted kn-small" style="font-weight:400"> · ${esc(o.decided_on || '')}${o.decided_by ? ' · ' + esc(o.decided_by) : ''}</span></summary>
            ${dep(o)}${md(o.text)}<button class="kn-btn" data-kn-node="${esc(o.id)}">Open record</button></details>`).join('')}</div>
        <div class="kn-card"><h3>Questions for the model's authors <span class="kn-count">· ${d.author_questions.length}</span></h3>
          <ul class="kn-small" style="margin:0;padding-left:18px">${d.author_questions.map((q) => `<li>${nodeA(q)}</li>`).join('')}</ul></div></div>
      </div>`;
    } else if (t === 'requests') {
      el.innerHTML = `<div class="kn-card kn-scroll"><table>
        <tr><th>Request</th><th>Would settle</th><th>Blocks</th><th>Kind</th><th></th></tr>
        ${d.requests.map((r) => `<tr>
          <td>${nodeA(r)} ${candChip(r.candidate)}</td>
          <td class="kn-small">${r.target ? refLine(r.target, 60) : '<span class="kn-muted">no target named</span>'}</td>
          <td>${r.blocks.map((b) => chip('waiting', b)).join(' ') || '<span class="kn-muted">—</span>'}</td>
          <td class="kn-small kn-muted">${esc(r.issue_type || r.platform || '')}</td>
          <td><button class="kn-btn" data-kn-mock="POST /api/mira/propose" data-kn-what="attach an uploaded dataset to this request, mark it satisfiable, and flag the studies that depend on it as stale">Attach data</button></td>
        </tr>`).join('')}</table></div>`;
    } else if (t === 'stages') {
      el.innerHTML = `<div class="kn-stages">${d.stages.map((s) => `<div class="kn-stage">
          <h4>Stage ${esc(s.number)} <span style="float:right">${lintMarks('Stage ' + s.number)}</span></h4>
          <div class="kn-small">${md(s.text)}</div>
          ${s.bound.map((b) => `<div class="kn-bound">
            ${chip(b.kind === 'planned' ? 'dashed' : b.kind === 'analog' ? 'info' : 'outline', b.kind)}
            ${b.study ? `<code>${esc(b.study)}</code> ${b.exists ? chip('ok', 'exists') : ''}` : nodeA(b.record, 70)}
            ${b.note ? `<div class="kn-muted">${esc(b.note)}</div>` : ''}
            ${b.blocked_by ? `<div>${chip('waiting', 'blocked by a request')} <a class="kn-node" data-kn-node="${esc(b.blocked_by)}">open</a></div>` : ''}
            ${b.kind === 'planned' ? `<div style="margin-top:4px"><button class="kn-btn" data-kn-mock="POST /api/study-create" data-kn-what="scaffold this study with its inputs, readouts and tests bound to spec ids">Scaffold study</button></div>` : ''}
            ${b.kind === 'external' ? `<div style="margin-top:4px"><button class="kn-btn" data-kn-mock="POST /api/mira/propose" data-kn-what="import these runs as study runs with provenance">Import runs</button></div>` : ''}
          </div>`).join('')}</div>`).join('')}</div>`;
    } else {
      el.innerHTML = `<div class="kn-card kn-scroll"><p class="kn-sub" style="margin-bottom:8px">One specification, two engines. Each row is how an engine represents a spec item, or that it cannot.</p><table>
        <tr><th>Spec item</th><th>LAMMPS</th><th>Smoldyn</th></tr>
        ${d.engines.map((e) => `<tr><td class="kn-val">${esc(e.item)}</td><td class="kn-small">${inline(e.lammps || '')}</td><td class="kn-small">${inline(e.smoldyn || '')}</td></tr>`).join('')}
      </table></div>`;
    }
  }

  // ---- Canvas ----------------------------------------------------------------
  const BOARD_KIND = { ISS: 'REQ' };     // the offline board says ISS where the graph says REQ
  const TIER_COLOR = { solid: '#15803d', mixed: '#0f766e', weak: '#b45309', untested: '#6b7280', contested: '#b91c1c', opposed: '#6d28d9' };
  const FAINT = '#cbd5e1';
  const INVERSE = { supports: 'supported by', opposes: 'opposed by', informs: 'informed by', addresses: 'addressed by' };

  // A shape's node type: from its store record, else from what the board itself says it is.
  function shapeType(s) {
    if (s.decision) return null;
    if (s.ntype) return s.ntype;
    if (s.kind_abbr) return BOARD_KIND[s.kind_abbr] || s.kind_abbr;
    const byName = Object.keys(state.types).find((k) => state.types[k].name === s.type);
    return byName || null;
  }

  // A light wash of a node-type colour, for the body of a card.
  function tint(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
    if (!m) return '#fff';
    const n = parseInt(m[1], 16), mix = (c) => Math.round(c + (255 - c) * 0.88);
    return `rgb(${mix(n >> 16)}, ${mix((n >> 8) & 255)}, ${mix(n & 255)})`;
  }

  function shapeLook(s) {
    const mode = state.cv.color, nt = shapeType(s);
    const abbr = nt || (s.decision ? 'decision' : s.in_store === false ? 'not in store' : 'block');
    if (mode === 'tier') {
      if (s.tier) return { color: TIER_COLOR[s.tier], tag: s.tier };
      return { color: FAINT, tag: '' };
    }
    if (mode === 'binding') {
      if (s.inputs) return { color: '#1e40af', tag: s.inputs.map((i) => `${i.name} = ${i.value}`).join(' · ') };
      if (s.blocks_input) return { color: '#c2410c', tag: 'blocks an input' };
      return { color: FAINT, tag: '' };
    }
    return { color: typeColor(nt) || '#9ca3af', tag: abbr + (s.candidate ? ' candidate' : '') };
  }

  function renderCanvas() {
    const d = state.data.canvas, el = root('canvas'), cv = state.cv;
    if (!cv.page || !d.pages.some((p) => p.name === cv.page)) {
      cv.page = (d.pages.find((p) => p.backdrop) || d.pages.find((p) => p.n_shapes) || d.pages[0]).name;
    }
    const page = d.pages.find((p) => p.name === cv.page);
    if (!cv.mode || (cv.mode === 'diagram' && !page.backdrop)) cv.mode = page.backdrop ? 'diagram' : 'structure';
    // The trail of the current page, then its siblings and children: the tree is too wide for one row.
    const trail = page.trail.map((name) => d.pages.find((p) => p.name === name));
    const kids = d.pages.filter((p) => p.parent === page.name);
    const sibs = d.pages.filter((p) => p.parent === page.parent && p.name !== page.name);
    const btn = (p, cls) => `<button class="${cls || ''}${p.name === cv.page ? ' active' : ''}" data-kn-act="cv-page:${esc(p.name)}"
        title="${esc(p.trail.join(' ▸ '))} — ${p.n_shapes} shapes, ${p.n_graph} in the store; from ${p.origin === 'tldraw-offline' ? 'the offline tldraw board' : 'the Roam canvas'}">${esc(short(p.name, 34))}
        <span class="kn-muted">${p.n_graph}/${p.n_shapes}</span></button>`;
    const crumbs = trail.map((p) => btn(p)).join('<span class="kn-muted">▸</span>')
      + (kids.length ? `<span class="kn-cv-group"><span class="kn-muted kn-small">inside</span>${kids.map((p) => btn(p, 'child')).join('')}</span>` : '')
      + (sibs.length ? `<span class="kn-cv-group"><span class="kn-muted kn-small">beside</span>${sibs.map((p) => btn(p, 'child')).join('')}</span>` : '');
    const seg = (key, opts) => `<span class="kn-seg">${opts.map(([v, label, off]) =>
      `<button class="${cv[key] === v ? 'active' : ''}" ${off ? 'disabled title="No exported drawing is attached to this page"' : ''} data-kn-act="cv-${key}:${v}">${label}</button>`).join('')}</span>`;
    const body = `
      <div class="kn-cv-bar"><div class="kn-cv-crumbs">${crumbs}</div></div>
      <div class="kn-cv-bar">
        ${seg('mode', [['diagram', 'Diagram', !page.backdrop], ['structure', 'Structure']])}
        <span class="kn-small kn-muted">colour by</span>
        ${seg('color', [['type', 'Node type'], ['tier', 'Support tier'], ['binding', 'Spec binding']])}
        <span style="flex:1"></span>
        <span class="kn-seg"><button data-kn-act="cv-zoom:out" title="Zoom out">−</button><button data-kn-act="cv-zoom:fit">Fit</button><button data-kn-act="cv-zoom:in" title="Zoom in">+</button></span>
      </div>
      <div class="kn-cv-viewport" id="kn-cv-viewport"><div class="kn-cv-world" id="kn-cv-world"></div></div>
      <div class="kn-cv-foot" id="kn-cv-foot"></div>`;
    el.innerHTML = shell('canvas', d.board.title || 'Canvas',
      `The board read as structure: ${esc(page.trail.join(' ▸ '))}. Shapes that are graph nodes carry their live status; click one to open it. Drag to pan, scroll to zoom.`,
      pinBox(d.pin, `<button class="kn-btn" data-kn-mock="POST /api/mira/pin" data-kn-what="re-read the board through the Discourse Graphs MCP server">Re-read board</button>`), body);
    drawWorld();
    wireViewport();
    fitCanvas();
  }

  function drawWorld() {
    const d = state.data.canvas, cv = state.cv;
    const page = d.pages.find((p) => p.name === cv.page);
    const shapes = d.shapes.filter((s) => s.page === cv.page);
    const world = document.getElementById('kn-cv-world');
    const box = (s) => `left:${s.x}px;top:${s.y}px;width:${s.w}px;height:${s.h}px;`;
    let html = '';
    if (cv.mode === 'diagram' && page.backdrop) {
      const b = page.backdrop;
      html += `<img class="kn-cv-backdrop" src="${asset(b.path)}" style="left:${b.x}px;top:${b.y}px;width:${b.w}px;height:${b.h}px" alt="exported drawing of this board page">`;
      shapes.filter((s) => s.kind === 'node' || s.kind === 'block').forEach((s) => {
        const look = shapeLook(s);
        html += `<div class="kn-sh hot" data-kn-node="${esc(s.id || '')}" data-kn-shape="${esc(s.shape)}" style="${box(s)}border-color:${look.color}">
          ${look.tag ? `<span class="kn-sh-tag" style="background:${look.color};color:${inkOn(look.color)}">${esc(look.tag)}</span>` : ''}</div>`;
      });
    } else {
      const byId = {};
      shapes.forEach((s) => { byId[s.shape] = s; });
      const arrows = d.relations.filter((r) => byId[r.from] && byId[r.to]).map((r) => {
        const a = byId[r.from], b = byId[r.to];
        const x1 = a.x + a.w / 2, y1 = a.y + a.h / 2, x2 = b.x + b.w / 2, y2 = b.y + b.h / 2;
        const col = r.kind === 'supports' ? '#15803d' : r.kind === 'opposes' ? '#b91c1c' : '#7c3aed';
        return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${col}" stroke-width="5" marker-end="url(#kn-arrow-${r.kind})" opacity="0.7"/>
          <text x="${(x1 + x2) / 2}" y="${(y1 + y2) / 2 - 10}" fill="${col}" font-size="22" font-weight="700" text-anchor="middle">${esc(r.kind)}</text>`;
      }).join('');
      const marker = (k, c) => `<marker id="kn-arrow-${k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="${c}"/></marker>`;
      html += `<svg class="kn-cv-arrows" width="1" height="1"><defs>${marker('supports', '#15803d')}${marker('opposes', '#b91c1c')}${marker('informs', '#7c3aed')}</defs>${arrows}</svg>`;
      const TRIAGE = { candidate: '☐ candidate', marked: '✅ to formalize', synced: '🔗 in the graph' };
      const fromRoam = page.origin !== 'tldraw-offline';
      const order = { node: 0, block: 0, note: 1, image: 2, label: 3, portal: 4 };
      shapes.slice().sort((a, b) => order[a.kind] - order[b.kind]).forEach((s) => {
        if (s.kind === 'node' || s.kind === 'block') {
          const look = shapeLook(s);
          const text = String(s.text || '').replace(/\[\[(\w+)\]\] - /, '').replace(/^(CLM|EVD|HYP|ISS|REQ|QUE|RES) - /, '');
          // On a Roam canvas the node card itself shows the node's figure; an offline board keeps it as its own image shape.
          const fig = fromRoam && s.figure ? `<img class="kn-sh-fig" src="${esc(figSrc(s.figure))}" alt="" loading="lazy">` : '';
          html += `<div class="kn-sh card ${s.kind}${s.dashed || s.formalize === 'candidate' ? ' dashed' : ''}" data-kn-node="${esc(s.id || '')}" data-kn-shape="${esc(s.shape)}"
              style="${box(s)}border-color:${look.color};background:${tint(look.color)}">
            ${look.tag ? `<span class="kn-sh-tag" style="background:${look.color};color:${inkOn(look.color)}">${esc(look.tag)}</span>` : ''}
            ${s.formalize ? `<span class="kn-sh-triage">${TRIAGE[s.formalize]}</span>` : ''}<br>${inline(text)}${fig}</div>`;
        } else if (s.kind === 'note') {
          html += `<div class="kn-sh note" style="${box(s)}">${inline(s.text)}</div>`;
        } else if (s.kind === 'label') {
          html += `<div class="kn-sh label" style="left:${s.x}px;top:${s.y}px;font-size:${s.size || 24}px;${s.w ? `width:${s.w}px;white-space:normal;` : ''}">${esc(s.w ? s.text : short(s.text, 110))}</div>`;
        } else if (s.kind === 'image') {
          const src = s.path ? asset(s.path) : s.url;
          html += src ? `<img class="kn-sh picture" src="${esc(src)}" style="${box(s)}" alt="${esc(s.text || 'board image')}" loading="lazy">`
            : `<div class="kn-sh image" style="${box(s)}">image · ${esc(s.text || '')}</div>`;
        } else if (s.kind === 'portal') {
          html += `<div class="kn-sh portal" data-kn-act="cv-page:${esc(s.target)}" style="${box(s)}"><div>▸ ${esc(s.text)}${s.subtitle ? `<small>${esc(s.subtitle)}</small>` : ''}</div></div>`;
        }
      });
    }
    world.innerHTML = html || '<div class="kn-sh label" style="left:0;top:0">This page is empty.</div>';
    const inStore = shapes.filter((s) => s.in_store).length;
    const legend = cv.color === 'tier'
      ? TIERS.map((t) => `<span><i class="kn-sw" style="background:${TIER_COLOR[t]}"></i>${t}</span>`).join('')
      : cv.color === 'binding'
        ? `<span><i class="kn-sw" style="background:#1e40af"></i>grounds a model input</span><span><i class="kn-sw" style="background:#c2410c"></i>request that blocks an input</span>`
        : [...new Set(shapes.map(shapeType).filter(Boolean))].map((t) =>
          `<span><i class="kn-sw" style="background:${typeColor(t)}"></i>${esc(t)} ${esc((state.types[t] || {}).name || '')}</span>`).join('');
    document.getElementById('kn-cv-foot').innerHTML =
      `<span><b>${shapes.length}</b> shapes · <b>${inStore}</b> joined to store records</span>${legend}
       <span>${cv.mode === 'diagram' ? 'Diagram: live hotspots over the exported drawing.' : 'Structure: drawn from shape records.'}
         Page from ${page.origin === 'tldraw-offline' ? 'the offline tldraw board' : 'the Roam canvas'}.</span>
       ${page.unlinked_children.length ? `<span>Sub-pages with no portal here: ${page.unlinked_children.map((c) =>
          `<a class="kn-node" data-kn-act="cv-page:${esc(c)}">${esc(c)}</a>`).join(' · ')}</span>` : ''}`;
  }

  function pageBounds() {
    const d = state.data.canvas, cv = state.cv;
    const page = d.pages.find((p) => p.name === cv.page);
    if (cv.mode === 'diagram' && page.backdrop) return page.backdrop;
    const shapes = d.shapes.filter((s) => s.page === cv.page);
    if (!shapes.length) return { x: 0, y: 0, w: 800, h: 400 };
    const x0 = Math.min(...shapes.map((s) => s.x)), y0 = Math.min(...shapes.map((s) => s.y));
    const x1 = Math.max(...shapes.map((s) => s.x + (s.w || 320))), y1 = Math.max(...shapes.map((s) => s.y + (s.h || 40)));
    return { x: x0 - 60, y: y0 - 60, w: x1 - x0 + 120, h: y1 - y0 + 120 };
  }

  function applyView() {
    const world = document.getElementById('kn-cv-world');
    if (!world) return;
    const cv = state.cv;
    world.style.transform = `translate(${cv.tx}px, ${cv.ty}px) scale(${cv.s})`;
    // Hotspot chrome stays a constant size on screen whatever the zoom.
    world.querySelectorAll('.kn-sh.hot').forEach((n) => { n.style.borderWidth = (2.5 / cv.s) + 'px'; });
    world.querySelectorAll('.kn-sh.card .kn-sh-tag').forEach((n) => { n.style.fontSize = Math.max(14, 10.5 / cv.s) + 'px'; });
    world.querySelectorAll('.kn-sh.hot .kn-sh-tag').forEach((n) => {
      n.style.fontSize = (11.5 / cv.s) + 'px'; n.style.top = (-21 / cv.s) + 'px'; n.style.left = (-2.5 / cv.s) + 'px';
      n.style.padding = `${1 / cv.s}px ${6 / cv.s}px`; n.style.borderRadius = (4 / cv.s) + 'px';
    });
  }

  function fitCanvas(focusShape) {
    const vp = document.getElementById('kn-cv-viewport');
    if (!vp) return;
    const cv = state.cv, b = focusShape
      ? { x: focusShape.x - 500, y: focusShape.y - 300, w: (focusShape.w || 400) + 1000, h: (focusShape.h || 200) + 600 }
      : pageBounds();
    cv.s = Math.min(vp.clientWidth / b.w, vp.clientHeight / b.h);
    cv.tx = (vp.clientWidth - b.w * cv.s) / 2 - b.x * cv.s;
    cv.ty = (vp.clientHeight - b.h * cv.s) / 2 - b.y * cv.s;
    applyView();
  }

  function zoomAt(factor, px, py) {
    const cv = state.cv, s2 = Math.max(0.03, Math.min(4, cv.s * factor));
    cv.tx = px - (px - cv.tx) * (s2 / cv.s);
    cv.ty = py - (py - cv.ty) * (s2 / cv.s);
    cv.s = s2;
    applyView();
  }

  function wireViewport() {
    const vp = document.getElementById('kn-cv-viewport');
    let drag = null;
    vp.addEventListener('mousedown', (e) => { drag = { x: e.clientX, y: e.clientY, tx: state.cv.tx, ty: state.cv.ty, moved: false }; });
    vp.addEventListener('mousemove', (e) => {
      if (!drag) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 4) { drag.moved = true; vp.classList.add('dragging'); }
      state.cv.tx = drag.tx + dx; state.cv.ty = drag.ty + dy; applyView();
    });
    const end = () => { if (drag && drag.moved) vp.dataset.dragged = '1'; drag = null; vp.classList.remove('dragging'); };
    vp.addEventListener('mouseup', end);
    vp.addEventListener('mouseleave', end);
    vp.addEventListener('click', (e) => {            // a drag must not open the node under the cursor
      if (vp.dataset.dragged) { delete vp.dataset.dragged; e.stopPropagation(); e.preventDefault(); }
    }, true);
    vp.addEventListener('wheel', (e) => {
      e.preventDefault();
      const r = vp.getBoundingClientRect();
      zoomAt(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - r.left, e.clientY - r.top);
    }, { passive: false });
  }

  // ---- MIRA store --------------------------------------------------------------
  function renderStore() {
    const d = state.data.store, el = root('store');
    const v = d.validation || {};
    const max = Math.max(...Object.values(d.by_class));
    const agents = d.accounts.filter((a) => a.kind === 'agent').length;
    const body = `
      <div class="kn-tiles">
        <div class="kn-tile"><b>${d.totals.records}</b><span>records</span></div>
        <div class="kn-tile"><b>${d.totals.relations}</b><span>reified relations</span></div>
        <div class="kn-tile"><b>${d.graphs.length}</b><span>named graphs</span></div>
        <div class="kn-tile"><b>${d.accounts.length}</b><span>accounts · ${agents} agents</span></div>
        <div class="kn-tile"><b>${v.ran ? v.unexpected : '—'}</b><span>unexpected validation results</span></div>
      </div>
      <div class="kn-grid">
        <div class="kn-card"><h3>Records by kind</h3>
          <div class="kn-bars">${Object.entries(d.by_class).map(([k, n]) =>
            `<span>${esc(k)}</span><i style="width:${(100 * n / max).toFixed(1)}%"></i><span class="kn-num">${n}</span>`).join('')}</div></div>
        <div>
          <div class="kn-card"><h3>Named graphs</h3><table>
            <tr><th>Graph</th><th class="kn-num">Records</th><th>Written by</th></tr>
            ${d.graphs.map((g) => `<tr><td><code>${esc(d.root)}graph/${esc(g.name)}.jsonld</code></td><td class="kn-num">${g.records}</td>
              <td class="kn-small">${g.writable ? 'the workbench and its agents, through <code>propose</code>' : 'a pin only; never edited in place'}</td></tr>`).join('')}
          </table></div>
          <div class="kn-card"><h3>Validation <span class="kn-count">· ${esc(v.shapes || '')}</span></h3>
            ${v.ran ? `<p class="kn-small" style="margin:0 0 8px">${esc(v.graph)}: ${v.triples} triples, <b>${v.results}</b> SHACL results, <b>${v.unexpected}</b> unexpected.
                A write is refused only on an unexpected result. Checked ${esc(when(v.checked_at))}.</p>
              <table><tr><th>Bucket</th><th>Cause</th><th class="kn-num">Results</th></tr>
              ${v.buckets.map((b) => `<tr><td>${chip(b.bucket === 'unexpected' ? 'error' : b.bucket.startsWith('known') ? 'warning' : 'info', b.bucket)}</td>
                <td class="kn-small">${esc(b.cause)}</td><td class="kn-num">${b.results}</td></tr>`).join('')}</table>`
              : `<p class="kn-muted kn-small">Not run: ${esc(v.reason || 'no report')}.</p>`}</div>
        </div>
      </div>
      <div class="kn-card kn-scroll"><h3>Accounts <span class="kn-count">· who can write, and what they have written</span></h3><table>
        <tr><th>Account</th><th>Kind</th><th>Skill</th><th>Scope</th><th class="kn-num">Records written</th></tr>
        ${d.accounts.map((a) => `<tr><td>${esc(a.name)} ${demoChip(a.demo)}</td>
          <td>${chip(a.kind === 'person' ? 'ok' : a.kind === 'agent' ? 'info' : 'outline', a.kind)}</td>
          <td class="kn-small">${a.skill ? `<code>${esc(a.skill)}</code>` : '<span class="kn-muted">—</span>'}</td>
          <td class="kn-small">${esc(a.scope || (a.graph === 'local' ? '' : 'wrote in the source graph'))}</td>
          <td class="kn-num">${a.records}</td></tr>`).join('')}</table></div>
      <div class="kn-card kn-scroll"><h3>Transactions <span class="kn-count">· append-only, newest first · hash chain ${d.chain && d.chain.ok ? 'verified' : 'broken'} (${d.chain ? d.chain.rows : 0} chained rows)</span></h3><table>
        <tr><th>When</th><th>Who</th><th>Did</th><th>To</th><th>What</th><th>Validation</th></tr>
        ${d.tx.map((t) => `<tr><td class="kn-small" style="white-space:nowrap">${esc(when(t.ts))}</td>
          <td>${esc(t.actor_name || t.actor)}</td><td>${chip(t.op === 'refused' ? 'error' : 'outline', t.op)}</td><td class="kn-small"><code>${esc(t.target)}</code></td>
          <td class="kn-small">${esc(t.summary)} ${t.activity && /stand-in/.test(t.activity.skill || '') ? chip('demo', 'scripted agent', 'written through the API by a script standing in for an agent') : ''}</td>
          <td class="kn-small kn-muted">${t.validation && typeof t.validation === 'object'
            ? (t.validation.errors ? chip('error', plural(t.validation.errors, 'error')) : 'passed') + (t.validation.warnings ? ' · ' + plural(t.validation.warnings, 'warning') : '')
            : esc(t.validation || '')}</td></tr>`).join('')}</table></div>
      <div class="kn-card kn-scroll"><h3>API <span class="kn-count">· the only way in</span></h3><table>
        <tr><th>Route</th><th>Who</th><th>Does</th><th></th></tr>
        ${d.api.map((r) => `<tr><td><code>${esc(r.method)} ${esc(r.route)}</code></td><td class="kn-small">${esc(r.who)}</td>
          <td class="kn-small">${esc(r.does)}</td><td>${r.live ? chip('ok', 'live') : chip('dashed', 'designed, not built')}</td></tr>`).join('')}</table></div>
      <div class="kn-card"><h3>Records</h3>
        <div class="kn-filter">
          <select id="kn-store-cls"><option value="">every kind</option>${Object.keys(d.by_class).map((k) =>
            `<option value="${esc(k)}"${state.store.cls === k ? ' selected' : ''}>${esc(k)}</option>`).join('')}</select>
          <input id="kn-store-q" type="search" placeholder="Search titles and ids…" value="${esc(state.store.q)}">
        </div>
        <div id="kn-store-list" class="kn-scroll"></div></div>`;
    el.innerHTML = shell('store', 'MIRA store',
      'The typed record every agent and every person on this workspace reads from and writes to. Imported graphs are mirrors; everything asserted here goes to the local graph, one logged transaction at a time.',
      pinBox(d.pin), body);
    document.getElementById('kn-store-cls').addEventListener('change', (e) => { state.store.cls = e.target.value; loadRecords(); });
    let timer = null;
    document.getElementById('kn-store-q').addEventListener('input', (e) => {
      state.store.q = e.target.value; clearTimeout(timer); timer = setTimeout(loadRecords, 180);
    });
    loadRecords();
  }

  function loadRecords() {
    const list = document.getElementById('kn-store-list');
    if (!list) return;
    const qs = new URLSearchParams();
    if (state.store.cls) qs.set('cls', state.store.cls);
    if (state.store.q) qs.set('q', state.store.q);
    api('/api/mira/nodes?' + qs.toString()).then((d) => {
      list.innerHTML = `<p class="kn-small kn-muted" style="margin:0 0 4px">${d.total} record${d.total === 1 ? '' : 's'}${d.total > d.nodes.length ? `, first ${d.nodes.length} shown` : ''}</p>
        <table><tr><th>Kind</th><th>Title</th><th>Graph</th><th>Id</th></tr>
        ${d.nodes.map((n) => `<tr class="kn-row" data-kn-node="${esc(n.id)}"><td class="kn-small">${esc(n.class)} ${candChip(n.candidate)}</td>
          <td>${esc(short(n.title, 130))}</td><td class="kn-small kn-muted">${esc(n.graph)}</td>
          <td class="kn-small"><code>${esc(short(n.id, 34))}</code></td></tr>`).join('')}</table>`;
    });
  }

  // ---- node drawer -------------------------------------------------------------
  function drawer() {
    let el = document.getElementById('kn-drawer');
    if (!el) {
      el = document.createElement('aside');
      el.id = 'kn-drawer'; el.className = 'kn kn-drawer'; el.hidden = true;
      document.body.appendChild(el);
    }
    return el;
  }

  const GROUNDING_NOTE = {
    'not obtainable': 'No figure: the paper is paywalled and has no open-access copy.',
    'not pulled': 'No figure yet: the paper is free to read, but the panel has not been captured.',
    'text only': 'No figure: the value is stated in the text of the paper, not in a panel.',
    'panel not captured': 'No figure yet: the panel is named but was not captured.',
  };

  // The evidence card: the data artifact first, then the statement, then a short
  // context (take-home, method, where it sits in the paper, caveats).
  function evidenceCard(n) {
    const c = n.context, figs = c.figures || [];
    const src = n.source ? stripPrefix(n.source.title) : (n.raw && n.raw['wb:citekey']) || null;
    const where = [c.fig_ref, src, n.run ? 'run ' + n.run : null].filter(Boolean).join(' · ');
    const figure = figs.length
      ? figs.map((f) => `<a class="kn-evd-fig" href="${esc(figSrc(f))}" target="_blank" rel="noopener" title="Open the figure at full size">
            <img src="${esc(figSrc(f))}" alt="${esc(f.ref || 'figure')} for this evidence"></a>`).join('')
      : `<div class="kn-evd-fig none">${esc(GROUNDING_NOTE[c.status] || 'No figure is recorded for this evidence.')}</div>`;
    const row = (label, html, extra) => (html ? `<div class="kn-evd-row"><div class="kn-evd-label">${label}${extra || ''}</div><div>${html}</div></div>` : '');
    const paper = (c.grounding || []).filter((g) => g.text).map((g) =>
      `${g.ref ? `<b>${esc(g.ref)}.</b> ` : ''}${inline(g.text)}`).join('<br>');
    return `
      <div class="kn-evd-where">${esc(where)}</div>
      ${figure}
      <div class="kn-evd-statement">${inline(c.statement || stripPrefix(n.title))}</div>
      ${row('Take-home', c.take_home ? clamp(inline(c.take_home)) : '')}
      ${row('Method', c.method ? inline(c.method) : '', c.method_from_statement ? ' <span class="kn-evd-hint">from the statement</span>' : '')}
      ${row('System', c.system ? inline(c.system) : '')}
      ${row('In the paper', paper ? clamp(paper) : '')}
      ${(c.caveats || []).map((t) => `<div class="kn-evd-caveat">${inline(t)}</div>`).join('')}
      ${n.study ? row('From', `${refLine(n.study, 80)}`) : ''}`;
  }

  function openNode(id, fallbackUrl) {
    api('/api/mira/node?id=' + encodeURIComponent(id)).then((d) => {
      const n = d && d.node;
      if (!n) {
        if (fallbackUrl) global.open(fallbackUrl, '_blank', 'noopener');
        else toast(`<code>${esc(id)}</code> is not in the store. It is outside the pinned subtree.`);
        return;
      }
      if (n.types) state.types = n.types;
      const el = drawer();
      const isEvidence = !!n.context;
      const rel = (list, dir) => list.length ? `<ul>${list.map((r) =>
        `<li>${chip('outline', dir === 'in' ? (INVERSE[r.kind] || r.kind) : r.kind)} ${refLine(r.node, 110)}
          <span class="kn-muted kn-small">· stated by ${esc(r.stated_by === 'graph' ? 'a stored relation' : r.stated_by === 'structure' ? 'block structure' : r.stated_by === 'board' ? 'an arrow on the board' : 'the workbench')}</span></li>`).join('')}</ul>` : '';
      const notes = isEvidence && n.context.notes.length
        ? `<h4>Notes</h4>${n.context.notes.map((x) => `<details class="kn-dec"><summary>${esc(short(x.label, 90))}</summary><div class="kn-md">${inline(x.text)}</div></details>`).join('')}` : '';
      el.classList.toggle('wide', isEvidence);
      el.innerHTML = `
        <div class="kn-drawer-top">
          <div class="kn-inline">${n.decision ? typeChip('Decision', 'DECISION') : typeChip(n.ntype || n.class)} ${candChip(n.candidate)} ${n.tier ? tierChip(n.tier.tier) : ''} ${demoChip(n.raw && n.raw['wb:demo'])}</div>
          <button class="kn-btn" data-kn-act="drawer-close" aria-label="Close">Close</button></div>
        ${isEvidence ? evidenceCard(n) : `<h3>${esc(stripPrefix(n.title))}</h3>`}
        <div class="kn-small kn-muted" style="margin-top:8px">${esc(n.platform || n.class || 'record')} · graph <code>${esc(n.graph)}</code> · written by ${esc(n.writer)}${n.created ? ' · ' + esc(when(n.created)) : ''}</div>
        <div class="kn-inline" style="margin-top:8px">
          ${n.url ? `<a class="kn-btn" href="${esc(n.url)}" target="_blank" rel="noopener">Open in Roam</a>` : ''}
          ${n.canvas_pages.map((p) => `<button class="kn-btn" data-kn-canvas="${esc(p)}" data-kn-focus="${esc(n.id)}">On the board: ${esc(short(p, 26))}</button>`).join('')}
        </div>
        ${n.status ? `<h4>Status</h4><div>${inline(n.status)}</div>` : ''}
        ${n.inputs.length ? `<h4>Grounds model input</h4><div class="kn-inline">${n.inputs.map((i) => chip('info', i)).join(' ')}</div>` : ''}
        ${n.cited_by && n.cited_by.length ? `<h4>Comparator for readout</h4><div class="kn-inline">${n.cited_by.map((i) => chip('info', i)).join(' ')}</div>` : ''}
        ${n.tier ? `<h4>Support</h4><div>${tierChip(n.tier.tier)} ${plural(n.tier.supports.length, 'supporting node')}, ${n.tier.opposes.length} opposing, ${plural(n.tier.sources.length, 'distinct source')}</div>` : ''}
        ${n.relations_out.length ? `<h4>${isEvidence ? 'Bears on' : 'It points at'}</h4>${rel(n.relations_out, 'out')}` : ''}
        ${n.source ? `<h4>Source document</h4><div>${refLine(n.source, 110)}</div>` : ''}
        ${n.target ? `<h4>Would settle</h4><div>${refLine(n.target, 110)}</div>` : ''}
        ${n.relations_in.length ? `<h4>Pointing at it</h4>${rel(n.relations_in, 'in')}` : ''}
        ${notes}
        ${n.text && !isEvidence ? `<h4>Content</h4>${md(n.text)}` : ''}
        <h4>Record</h4><details><summary class="kn-small kn-muted">JSON-LD</summary><pre>${esc(JSON.stringify(n.raw, null, 1))}</pre></details>`;
      el.hidden = false;
      el.scrollTop = 0;
    });
  }

  function closeDrawer() { const el = document.getElementById('kn-drawer'); if (el) el.hidden = true; }

  // ---- loading + events ----------------------------------------------------------
  const RENDER = { graph: renderGraph, spec: renderSpec, canvas: renderCanvas, store: renderStore };
  const ROUTE = { graph: '/api/knowledge/graph', spec: '/api/knowledge/spec', canvas: '/api/knowledge/canvas', store: '/api/mira/summary' };

  function load(pageId, after) {
    const view = PAGES[pageId];
    if (!view) return;
    const el = root(view);
    if (!el) return;
    el.innerHTML = '<p class="kn-muted" style="font-style:italic">Loading…</p>';
    api(ROUTE[view]).then((d) => {
      if (!d || !d.available) {
        el.innerHTML = `<div class="kn-empty"><p><b>No knowledge store in this workspace.</b></p><p>${esc((d && d.hint) || '')}</p></div>`;
        return;
      }
      state.data[view] = d;
      if (d.types) state.types = d.types;
      RENDER[view]();
      if (after) after();
    }).catch((err) => {
      el.innerHTML = `<div class="kn-empty">Could not load: ${esc(String(err))}</div>`;
    });
  }

  function goCanvas(pageName, focusId) {
    state.cv.page = pageName;
    state.cv.mode = null;
    closeDrawer();
    const focus = () => {
      const s = state.data.canvas.shapes.find((x) => x.id === focusId && x.page === pageName);
      if (s) fitCanvas(s);
    };
    if (global.location.hash !== '#kn-canvas') {
      global.__knAfterCanvas = focus;
      global.location.hash = '#kn-canvas';
    } else { load('kn-canvas', focus); }
  }

  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-kn-mock],[data-kn-tab],[data-kn-act],[data-kn-canvas],[data-kn-node]');
    if (!t) return;
    if (t.dataset.knMock) {
      toast(`<strong>Mockup.</strong> This would call <code>${esc(t.dataset.knMock)}</code> to ${esc(t.dataset.knWhat || 'do this')}. The route is designed, not built.`);
    } else if (t.dataset.knTab) {
      const [view, id] = t.dataset.knTab.split(':');
      state.tab[view] = id;
      RENDER[view]();
    } else if (t.dataset.knAct) {
      const i = t.dataset.knAct.indexOf(':');
      const act = i < 0 ? t.dataset.knAct : t.dataset.knAct.slice(0, i), arg = i < 0 ? '' : t.dataset.knAct.slice(i + 1);
      if (act === 'drawer-close') closeDrawer();
      else if (act === 'more') { const open = t.previousElementSibling.classList.toggle('open'); t.textContent = open ? 'less' : 'more'; }
      else if (act === 'spec-mode') { state.specMode = arg; renderSpec(); }
      else if (act === 'scope') { state.scope = arg; renderGraph(); }
      else if (act === 'decide') { const j = arg.indexOf(':'); decide(arg.slice(0, j), arg.slice(j + 1), t); }
      else if (act === 'reject-ask') askReject(t, arg);
      else if (act === 'cv-page') { state.cv.page = arg; state.cv.mode = null; renderCanvas(); }
      else if (act === 'cv-mode') { state.cv.mode = arg; renderCanvas(); }
      else if (act === 'cv-color') { state.cv.color = arg; const v = { s: state.cv.s, tx: state.cv.tx, ty: state.cv.ty }; renderCanvas(); Object.assign(state.cv, v); applyView(); }
      else if (act === 'cv-zoom') {
        const vp = document.getElementById('kn-cv-viewport');
        if (arg === 'fit') fitCanvas(); else zoomAt(arg === 'in' ? 1.3 : 1 / 1.3, vp.clientWidth / 2, vp.clientHeight / 2);
      }
    } else if (t.dataset.knCanvas) {
      goCanvas(t.dataset.knCanvas, t.dataset.knFocus);
    } else if (t.dataset.knNode) {
      openNode(t.dataset.knNode, t.dataset.knUrl);
    } else if ('knNode' in t.dataset) {
      toast('This shape is a board note that is not a node in the pinned store.');
    }
    e.preventDefault();
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeDrawer(); });

  global.Knowledge = {
    load(pageId) {
      const after = pageId === 'kn-canvas' ? global.__knAfterCanvas : null;
      global.__knAfterCanvas = null;
      closeDrawer();
      load(pageId, after);
    },
    openNode,
    pages: Object.keys(PAGES),
  };
})(window);
