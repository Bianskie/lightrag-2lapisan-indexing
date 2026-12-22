#!/usr/bin/env python3
"""
generate_html_graph.py (Modular Multi-Page Lightweight Dashboard — LightRAG 2-Lapis & RAGAS)
============================================================================================
Menghasilkan rangkaian halaman HTML interaktif yang RINGAN dan CEPAT DIBUKA (tidak memuat
ribuan node sekaligus di halaman awal), terdiri dari 6 halaman terhubung:

  1. index.html                      : Portal dashboard ringkas & navigasi utama (super ringan)
  2. ragas_context_analysis.html     : Analisis Data Uji RAGAS M Arjun Dewana:
                                       (i) Rata-rata jumlah chunk (top-k)
                                       (ii) Rata-rata panjang token per chunk & total konteks
                                       (iii) Posisi top-k ditemukannya konteks relevan
                                       (iv) Perbandingan cakupan context window Gemma vs GPT vs Qwen
  3. graf_relasi_uu31_uu45.html      : Subgraf relasi antara UU 31/2004 dan UU 45/2009
  4. graf_pidana_kewenangan.html     : Subgraf daftar Tindak Pidana, Sanksi, & Kewenangan Lembaga
  5. demo_proses_lightrag_minirag.html: Visualisasi demo langkah-demi-langkah LightRAG vs MiniRAG
  6. graf_eksplorasi_terfilter.html  : Eksplorasi graf terfilter (default hanya Lapisan 1 / Top-150)

Pemakaian:
  python 7_query_dan_evaluasi/proses/generate_html_graph.py \
    --input 6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan/gabungan.graphml \
    --ragas-csv 7_query_dan_evaluasi/referensi_input_query_background_scenario/perikanan_federated_eval_gemma3judge.csv \
    --out-dir 7_query_dan_evaluasi/hasil/dashboard_html
"""

import argparse
import html
import json
import os
import re
import statistics
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

try:
    import tiktoken
    _ENC = tiktoken.get_encoding("cl100k_base")
except Exception:
    _ENC = None


COLOR_PALETTE = {
    "peraturan": {"bg": "#E11D48", "border": "#9F1239", "shape": "diamond", "size": 30},
    "putusanpengadilan": {"bg": "#7C3AED", "border": "#5B21B6", "shape": "star", "size": 24},
    "butiramar": {"bg": "#A855F7", "border": "#7E22CE", "shape": "dot", "size": 16},
    "pasal": {"bg": "#2563EB", "border": "#1D4ED8", "shape": "box", "size": 18},
    "versipasal": {"bg": "#0284C7", "border": "#0369A1", "shape": "ellipse", "size": 16},
    "peristiwaperubahan": {"bg": "#D97706", "border": "#B45309", "shape": "triangle", "size": 20},
    "konsep": {"bg": "#059669", "border": "#047857", "shape": "dot", "size": 14},
    "pihak": {"bg": "#0D9488", "border": "#0F766E", "shape": "dot", "size": 16},
    "kewajiban": {"bg": "#4F46E5", "border": "#3730A3", "shape": "dot", "size": 15},
    "hak": {"bg": "#DB2777", "border": "#9D174D", "shape": "dot", "size": 16},
    "sanksi": {"bg": "#DC2626", "border": "#991B1B", "shape": "triangleDown", "size": 18},
    "tindak_pidana": {"bg": "#B91C1C", "border": "#7F1D1D", "shape": "square", "size": 18},
    "dasar_hukum": {"bg": "#EA580C", "border": "#C2410C", "shape": "box", "size": 16},
    "unknown": {"bg": "#64748B", "border": "#475569", "shape": "dot", "size": 13},
}


def count_tokens(text: str) -> int:
    if not text:
        return 0
    if _ENC is not None:
        return len(_ENC.encode(text, disallowed_special=()))
    return max(1, int(len(text.split()) * 1.35))


# ==============================================================================
# 1. PARSER GRAPHML RINGAN
# ==============================================================================

def parse_graphml(graphml_path: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    tree = ET.parse(str(graphml_path))
    root = tree.getroot()
    ns = {"g": "http://graphml.graphdrawing.org/xmlns"} if "}" in root.tag else {}

    key_map = {}
    for k in root.findall(".//g:key" if ns else ".//key", ns):
        key_map[k.attrib["id"]] = k.attrib.get("attr.name", k.attrib["id"])

    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []

    for n in root.findall(".//g:node" if ns else ".//node", ns):
        nid = n.attrib["id"].strip('"')
        data: Dict[str, str] = {}
        for d in n.findall("g:data" if ns else "data", ns):
            k_name = key_map.get(d.attrib.get("key", ""), d.attrib.get("key", ""))
            data[k_name] = (d.text or "").strip()

        etype = data.get("entity_type", data.get("kelas", "konsep")).lower().strip() or "unknown"
        lapisan = str(data.get("lapisan", "2")).strip()
        desc = data.get("description", "").strip()
        if len(desc) > 280:
            desc = desc[:277] + "..."
        eli_id = data.get("eli_id", "").strip()
        versi_id = data.get("versi_id", "").strip()

        style = COLOR_PALETTE.get(etype, COLOR_PALETTE["unknown"])
        short_label = nid if len(nid) <= 26 else nid[:24] + "..."

        nodes.append(
            {
                "id": nid,
                "label": short_label,
                "group": etype,
                "lapisan": lapisan,
                "full_name": nid,
                "description": desc,
                "eli_id": eli_id,
                "versi_id": versi_id,
                "color": {"background": style["bg"], "border": style["border"]},
                "shape": style["shape"],
                "size": style["size"],
            }
        )

    for e in root.findall(".//g:edge" if ns else ".//edge", ns):
        src = e.attrib["source"].strip('"')
        tgt = e.attrib["target"].strip('"')
        data = {}
        for d in e.findall("g:data" if ns else "data", ns):
            k_name = key_map.get(d.attrib.get("key", ""), d.attrib.get("key", ""))
            data[k_name] = (d.text or "").strip()
        rel = data.get("relasi") or data.get("keywords") or "terkait"
        lapisan = str(data.get("lapisan", "2")).strip()
        edges.append(
            {
                "from": src,
                "to": tgt,
                "label": rel[:24],
                "relasi": rel,
                "lapisan": lapisan,
            }
        )

    return nodes, edges


# ==============================================================================
# 2. ANALISIS DATA UJI RAGAS (M ARJUN DEWANA — 4 PERTANYAAN PEMBIMBING)
# ==============================================================================

def _extract_chunks_from_context(ctx: str) -> List[Tuple[str, str]]:
    """Mengekstrak daftar `(chunk_id, text)` dari kolom Context format Federated/MiniRAG."""
    if not ctx or not ctx.strip():
        return []
    if "-----Sources-----" in ctx:
        _, sources = ctx.split("-----Sources-----", 1)
    else:
        sources = ctx

    pieces = re.split(r"(?=chunk-[a-f0-9]+,doc-[a-f0-9]+)", sources)
    chunks: List[Tuple[str, str]] = []
    for p in pieces:
        p = p.strip()
        m = re.match(r"^(chunk-[a-f0-9]+),doc-[a-f0-9]+,\d+,(.*)$", p, re.DOTALL)
        if m:
            chunks.append((m.group(1), m.group(2).strip().strip('"')))
    if not chunks and ctx.strip():
        # Fallback Naive RAG format `[UU ...pdf] ...`
        parts = re.split(r"(?=\[[^\]]+\.pdf\])", ctx)
        for idx, p in enumerate(parts, start=1):
            p = p.strip()
            if p:
                chunks.append((f"chunk-{idx}", p))
    return chunks


def _find_first_relevant_rank(chunks: List[Tuple[str, str]], ground_truth: str, question: str) -> Optional[int]:
    """
    Menentukan urutan top-k (1-based) pertama kali konteks yang relevan ditemukan
    berdasarkan kecocokan nomor Pasal pada Ground Truth (prioritas utama) atau
    irisan kata kunci substantif Ground Truth (>= 35% token penting).
    """
    if not chunks:
        return None
    gt_low = (ground_truth or "").lower()
    pasal_refs = list(dict.fromkeys(re.findall(r"pasal\s+\d+[a-z]?", gt_low)))

    stop = {
        "yang", "dan", "atau", "dengan", "untuk", "pada", "dalam", "dari", "oleh", "atas",
        "sebagai", "adalah", "dapat", "harus", "wajib", "tidak", "jika", "apabila", "bahwa",
        "tentang", "nomor", "tahun", "undang", "pasal", "ayat", "huruf", "anda", "saya",
    }
    gt_words = {
        w for w in re.findall(r"[a-z]{4,}", gt_low) if w not in stop
    }

    for rank, (_, ctext) in enumerate(chunks, start=1):
        clow = ctext.lower()
        if pasal_refs and any(p in clow for p in pasal_refs):
            return rank
        if gt_words:
            hits = sum(1 for w in gt_words if w in clow)
            if hits / max(1, len(gt_words)) >= 0.35:
                return rank
    return None


def analyze_ragas_dataset(csv_path: Path) -> Dict[str, Any]:
    """Menghitung metrik (i), (ii), (iii), (iv) dari data uji RAGAS M Arjun Dewana."""
    df = pd.read_csv(csv_path)
    row_stats: List[Dict[str, Any]] = []
    all_chunk_tokens: List[int] = []
    chunk_counts: List[int] = []
    total_ctx_tokens: List[int] = []
    rel_ranks: List[int] = []

    for idx, r in df.iterrows():
        q = str(r.get("Question") or "").strip()
        gt = str(r.get("Ground_Truth") or "").strip()
        ctx = str(r.get("Context") or "").strip()

        chunks = _extract_chunks_from_context(ctx)
        c_toks = [count_tokens(ct) for _, ct in chunks]
        tot_tok = count_tokens(ctx)
        rank = _find_first_relevant_rank(chunks, gt, q)

        chunk_counts.append(len(chunks))
        total_ctx_tokens.append(tot_tok)
        all_chunk_tokens.extend(c_toks)
        if rank is not None:
            rel_ranks.append(rank)

        row_stats.append(
            {
                "id": int(idx),
                "question": q[:110] + ("..." if len(q) > 110 else ""),
                "n_chunks": len(chunks),
                "avg_chunk_tok": round(statistics.mean(c_toks), 1) if c_toks else 0.0,
                "total_ctx_tok": tot_tok,
                "first_rel_rank": rank if rank is not None else -1,
                "faithfulness_old": round(float(r.get("Faithfulness_Score", 0) or 0), 3) if "Faithfulness_Score" in df.columns else None,
                "recall_old": round(float(r.get("Context_Recall_Score", 0) or 0), 3) if "Context_Recall_Score" in df.columns else None,
            }
        )

    # (iv) Cakupan batas panjang token model Gemma vs GPT vs Qwen
    # Asumsi 2.000 token dicadangkan untuk system prompt + pertanyaan + output JSON
    PROMPT_RESERVE = 2000
    model_windows = [
        {"model": "Gemma 3:12B / 4 (Setting HPC 8K)", "family": "Gemma", "ctx_limit": 8192},
        {"model": "Gemma 3/4 (Setting HPC 16K)", "family": "Gemma", "ctx_limit": 16384},
        {"model": "Gemma 4:26B / 31B (Setting HPC 32K)", "family": "Gemma", "ctx_limit": 32768},
        {"model": "Qwen 4 Lokal (Setting 32K)", "family": "Qwen", "ctx_limit": 32768},
        {"model": "Gemma 4 / Qwen 4 (Native Max 128K)", "family": "Gemma/Qwen", "ctx_limit": 131072},
        {"model": "OpenAI GPT-4o (API 128K)", "family": "GPT", "ctx_limit": 128000},
    ]
    coverage_table = []
    n_total = max(1, len(total_ctx_tokens))
    for mw in model_windows:
        eff_budget = mw["ctx_limit"] - PROMPT_RESERVE
        full_fit = sum(1 for t in total_ctx_tokens if t <= eff_budget)
        # Cek berapa baris yang konteks relevannya (sampai rank temuan pertama) masih masuk budget
        rel_fit = 0
        for rs in row_stats:
            rk = rs["first_rel_rank"]
            if rk > 0:
                est_tok_to_rel = int(rs["avg_chunk_tok"] * rk + 3500)  # + ~3500 token blok Entities di awal
                if est_tok_to_rel <= eff_budget:
                    rel_fit += 1
        coverage_table.append(
            {
                "model": mw["model"],
                "family": mw["family"],
                "ctx_limit": mw["ctx_limit"],
                "eff_budget": eff_budget,
                "full_fit_count": full_fit,
                "full_fit_pct": round(100.0 * full_fit / n_total, 1),
                "rel_fit_count": rel_fit,
                "rel_fit_pct": round(100.0 * rel_fit / n_total, 1),
            }
        )

    return {
        "csv_name": csv_path.name,
        "n_rows": len(row_stats),
        "avg_chunks": round(statistics.mean(chunk_counts), 2) if chunk_counts else 0.0,
        "min_chunks": min(chunk_counts) if chunk_counts else 0,
        "max_chunks": max(chunk_counts) if chunk_counts else 0,
        "avg_chunk_tokens": round(statistics.mean(all_chunk_tokens), 1) if all_chunk_tokens else 0.0,
        "median_chunk_tokens": round(statistics.median(all_chunk_tokens), 1) if all_chunk_tokens else 0.0,
        "avg_total_ctx_tokens": round(statistics.mean(total_ctx_tokens), 1) if total_ctx_tokens else 0.0,
        "min_total_ctx_tokens": min(total_ctx_tokens) if total_ctx_tokens else 0,
        "max_total_ctx_tokens": max(total_ctx_tokens) if total_ctx_tokens else 0,
        "found_rel_count": len(rel_ranks),
        "avg_first_rel_rank": round(statistics.mean(rel_ranks), 2) if rel_ranks else 0.0,
        "median_first_rel_rank": round(statistics.median(rel_ranks), 1) if rel_ranks else 0.0,
        "top5_rel_pct": round(100.0 * sum(1 for x in rel_ranks if x <= 5) / n_total, 1),
        "top10_rel_pct": round(100.0 * sum(1 for x in rel_ranks if x <= 10) / n_total, 1),
        "rank_distribution": dict(sorted(Counter(rel_ranks).items())),
        "coverage_table": coverage_table,
        "rows": row_stats,
    }


# ==============================================================================
# 3. TEMPLATE CSS & NAVBAR BERSAMA (RINGAN, MODERN, RESPONSIF)
# ==============================================================================

COMMON_HEAD = """<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
  :root {{ --bg:#0f172a; --card:#1e293b; --border:#334155; --text:#f1f5f9; --muted:#94a3b8; --accent:#38bdf8; --ok:#10b981; --warn:#f59e0b; --err:#ef4444; }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }}
  nav {{ display:flex; flex-wrap:wrap; align-items:center; gap:8px; padding:12px 20px; background:#020617; border-bottom:1px solid var(--border); position:sticky; top:0; z-index:50; }}
  nav .brand {{ font-weight:700; color:var(--accent); margin-right:16px; font-size:15px; }}
  nav a {{ color:var(--muted); text-decoration:none; padding:6px 11px; border-radius:6px; font-size:13px; transition:.15s; }}
  nav a:hover, nav a.active {{ background:var(--card); color:#fff; }}
  nav a.active {{ border:1px solid var(--accent); color:var(--accent); }}
  .container {{ max-width:1360px; margin:0 auto; padding:22px; }}
  h1 {{ font-size:22px; margin-bottom:6px; }}
  h2 {{ font-size:17px; margin:18px 0 10px; color:var(--accent); }}
  p.sub {{ color:var(--muted); font-size:14px; margin-bottom:18px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(230px, 1fr)); gap:14px; margin-bottom:20px; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:16px; }}
  .card .val {{ font-size:26px; font-weight:700; color:#fff; margin:4px 0; }}
  .card .lbl {{ font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:.04em; }}
  .card a.btn {{ display:inline-block; margin-top:10px; padding:7px 12px; background:var(--accent); color:#020617; font-weight:600; border-radius:6px; text-decoration:none; font-size:13px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; background:var(--card); border-radius:8px; overflow:hidden; }}
  th, td {{ padding:9px 11px; border-bottom:1px solid var(--border); text-align:left; vertical-align:top; }}
  th {{ background:#0f172a; color:var(--accent); font-weight:600; }}
  tr:hover td {{ background:#26354d; }}
  .badge {{ display:inline-block; padding:2px 8px; border-radius:99px; font-size:11px; font-weight:600; }}
  .b-ok {{ background:#064e3b; color:#6ee7b7; }}
  .b-warn {{ background:#78350f; color:#fcd34d; }}
  .b-err {{ background:#7f1d1d; color:#fca5a5; }}
  .b-info {{ background:#1e3a8a; color:#93c5fd; }}
  .toolbar {{ display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin-bottom:12px; background:var(--card); padding:10px 14px; border-radius:8px; border:1px solid var(--border); }}
  .toolbar input, .toolbar select, .toolbar button {{ padding:6px 10px; border-radius:6px; border:1px solid var(--border); background:#0f172a; color:#fff; font-size:13px; }}
  .toolbar button {{ background:var(--accent); color:#020617; font-weight:600; cursor:pointer; border:none; }}
  .toolbar button.sec {{ background:#334155; color:#fff; }}
  #network, .net-box {{ width:100%; height:640px; background:#0b1220; border:1px solid var(--border); border-radius:10px; }}
  .detail-box {{ margin-top:12px; background:var(--card); border:1px solid var(--border); border-radius:8px; padding:12px 14px; font-size:13px; }}
  .bar-wrap {{ background:#0f172a; border-radius:6px; height:14px; width:100%; overflow:hidden; }}
  .bar-fill {{ height:100%; border-radius:6px; }}
  .split {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; }}
  @media (max-width:900px) {{ .split {{ grid-template-columns:1fr; }} }}
</style>
{extra_head}
</head>
<body>
<nav>
  <span class="brand">LightRAG 2-Lapis &amp; RAGAS Dashboard</span>
  <a href="index.html" class="{a_idx}">Beranda</a>
  <a href="ragas_context_analysis.html" class="{a_rag}">Analisis Konteks RAGAS</a>
  <a href="graf_relasi_uu31_uu45.html" class="{a_uu}">Relasi UU 31/2004 &amp; UU 45/2009</a>
  <a href="graf_pidana_kewenangan.html" class="{a_pid}">Tindak Pidana &amp; Kewenangan</a>
  <a href="demo_proses_lightrag_minirag.html" class="{a_demo}">Demo LightRAG vs MiniRAG</a>
  <a href="graf_eksplorasi_terfilter.html" class="{a_exp}">Eksplorasi Terfilter</a>
</nav>
<div class="container">
"""

COMMON_FOOT = """</div></body></html>"""


def _nav_head(title: str, active: str, need_vis: bool = False) -> str:
    vis_tag = (
        '<script src="https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"></script>'
        if need_vis
        else ""
    )
    return COMMON_HEAD.format(
        title=title,
        extra_head=vis_tag,
        a_idx="active" if active == "idx" else "",
        a_rag="active" if active == "rag" else "",
        a_uu="active" if active == "uu" else "",
        a_pid="active" if active == "pid" else "",
        a_demo="active" if active == "demo" else "",
        a_exp="active" if active == "exp" else "",
    )


def _vis_graph_page(
    title: str,
    subtitle: str,
    active_key: str,
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    extra_controls_html: str = "",
    extra_table_html: str = "",
) -> str:
    body = f"""
<h1>{html.escape(title)}</h1>
<p class="sub">{subtitle}</p>
<div class="toolbar">
  <span class="badge b-info">Node: <b id="cntN">{len(nodes)}</b></span>
  <span class="badge b-ok">Edge: <b id="cntE">{len(edges)}</b></span>
  <input id="searchBox" type="text" placeholder="Cari nama node / pasal..." style="min-width:240px;">
  <button onclick="filterGraph()">Cari</button>
  <button class="sec" onclick="resetGraph()">Reset</button>
  {extra_controls_html}
</div>
<div id="network"></div>
<div class="detail-box" id="detailBox">Klik salah satu node atau edge pada graf di atas untuk melihat detail deskripsi &amp; metadata ELI.</div>
{extra_table_html}
<script>
const ALL_NODES = {json.dumps(nodes, ensure_ascii=False)};
const ALL_EDGES = {json.dumps(edges, ensure_ascii=False)};
let nodesDS = new vis.DataSet(ALL_NODES);
let edgesDS = new vis.DataSet(ALL_EDGES);
const network = new vis.Network(document.getElementById('network'), {{ nodes: nodesDS, edges: edgesDS }}, {{
  physics: {{
    stabilization: {{ iterations: 120, fit: true }},
    barnesHut: {{ gravitationalConstant: -3200, springLength: 130, damping: 0.25 }}
  }},
  interaction: {{ hover: true, navigationButtons: true, tooltipDelay: 120 }},
  edges: {{ arrows: 'to', font: {{ size: 10, color: '#cbd5e1', strokeWidth: 0 }}, color: {{ color: '#64748b', highlight: '#38bdf8' }}, smooth: {{ type: 'continuous' }} }},
  nodes: {{ font: {{ color: '#f8fafc', size: 12 }} }}
}});
network.once('stabilizationIterationsDone', () => network.setOptions({{ physics: false }}));
network.on('click', (p) => {{
  const box = document.getElementById('detailBox');
  if (p.nodes.length) {{
    const n = nodesDS.get(p.nodes[0]);
    box.innerHTML = `<b>${{n.full_name}}</b> <span class="badge b-info">${{n.group}}</span> <span class="badge b-ok">Lapisan ${{n.lapisan}}</span><br><small style="color:#94a3b8">ELI: ${{n.eli_id || '-'}} | Versi: ${{n.versi_id || '-'}}</small><p style="margin-top:6px;">${{n.description || '(Tidak ada deskripsi tambahan)'}}</p>`;
  }} else if (p.edges.length) {{
    const e = edgesDS.get(p.edges[0]);
    box.innerHTML = `<b>Relasi:</b> ${{e.from}} &rarr; <i>${{e.relasi}}</i> &rarr; ${{e.to}} <span class="badge b-ok">Lapisan ${{e.lapisan}}</span>`;
  }}
}});
function applySubset(fn) {{
  const keepN = ALL_NODES.filter(fn);
  const ids = new Set(keepN.map(x => x.id));
  const keepE = ALL_EDGES.filter(e => ids.has(e.from) && ids.has(e.to));
  nodesDS.clear(); edgesDS.clear();
  nodesDS.add(keepN); edgesDS.add(keepE);
  document.getElementById('cntN').textContent = keepN.length;
  document.getElementById('cntE').textContent = keepE.length;
  network.fit();
}}
function filterGraph() {{
  const q = document.getElementById('searchBox').value.trim().toLowerCase();
  if (!q) return resetGraph();
  const direct = new Set(ALL_NODES.filter(n => n.full_name.toLowerCase().includes(q) || (n.description||'').toLowerCase().includes(q)).map(n => n.id));
  ALL_EDGES.forEach(e => {{ if (direct.has(e.from)) direct.add(e.to); else if (direct.has(e.to)) direct.add(e.from); }});
  applySubset(n => direct.has(n.id));
}}
function resetGraph() {{
  document.getElementById('searchBox').value = '';
  applySubset(() => true);
}}
</script>
"""
    return _nav_head(title, active_key, need_vis=True) + body + COMMON_FOOT


# ==============================================================================
# 4. GENERATOR 6 HALAMAN HTML RINGAN
# ==============================================================================

def build_index_html(nodes: List[Dict], edges: List[Dict], ragas_info: Optional[Dict]) -> str:
    l1_n = sum(1 for n in nodes if n["lapisan"] == "1")
    l2_n = len(nodes) - l1_n
    type_counts = Counter(n["group"] for n in nodes)
    ragas_summary = ""
    if ragas_info:
        ragas_summary = (
            f"Rata-rata <b>{ragas_info['avg_chunks']} chunk/pertanyaan</b> "
            f"(~<b>{ragas_info['avg_total_ctx_tokens']:,.0f} token</b>/baris), "
            f"konteks relevan rata-rata di urutan <b>top-k #{ragas_info['avg_first_rel_rank']}</b>."
        )
    body = f"""
<h1>Dashboard Visualisasi Graf Pengetahuan 2-Lapis &amp; Analisis Data Uji RAGAS</h1>
<p class="sub">Halaman beranda ini sengaja dibuat <b>super ringan</b> (tanpa merender seluruh {len(nodes):,} node sekaligus). Pilih modul visualisasi spesifik di bawah ini sesuai kebutuhan audit &amp; demo.</p>

<div class="grid">
  <div class="card"><div class="lbl">Total Node Graf Gabungan</div><div class="val">{len(nodes):,}</div><div class="lbl">Lapisan 1: {l1_n:,} | Lapisan 2: {l2_n:,}</div></div>
  <div class="card"><div class="lbl">Total Edge / Relasi</div><div class="val">{len(edges):,}</div><div class="lbl">Multi-Regulasi 2-Lapis Hirarki</div></div>
  <div class="card"><div class="lbl">Tindak Pidana &amp; Sanksi</div><div class="val">{type_counts.get('tindak_pidana', 0) + type_counts.get('sanksi', 0):,}</div><div class="lbl">Pidana: {type_counts.get('tindak_pidana', 0)} | Sanksi: {type_counts.get('sanksi', 0)}</div></div>
  <div class="card"><div class="lbl">Kewenangan &amp; Pihak</div><div class="val">{type_counts.get('hak', 0) + type_counts.get('pihak', 0):,}</div><div class="lbl">Hak/Wewenang: {type_counts.get('hak', 0)} | Pihak: {type_counts.get('pihak', 0)}</div></div>
</div>

<h2>Menu Modul Visualisasi Ringan</h2>
<div class="grid">
  <div class="card">
    <div class="lbl">Modul 1 — Audit Data Uji RAGAS</div>
    <p style="margin-top:6px;font-size:13px;">Menjawab 4 pertanyaan pembimbing: rata-rata top-k chunk, rata-rata token chunk, posisi top-k konteks relevan, dan cakupan context window <b>Gemma vs GPT vs Qwen</b>.<br><br>{ragas_summary}</p>
    <a class="btn" href="ragas_context_analysis.html">Buka Analisis RAGAS &rarr;</a>
  </div>
  <div class="card">
    <div class="lbl">Modul 2 — Relasi UU 31/2004 &amp; UU 45/2009</div>
    <p style="margin-top:6px;font-size:13px;">Subgraf ringan khusus memperlihatkan silsilah perubahan, peristiwa perubahan, dan versi pasal antara <b>UU Nomor 31 Tahun 2004</b> dan <b>UU Nomor 45 Tahun 2009</b>.</p>
    <a class="btn" href="graf_relasi_uu31_uu45.html">Buka Relasi UU &rarr;</a>
  </div>
  <div class="card">
    <div class="lbl">Modul 3 — Tindak Pidana &amp; Kewenangan Lembaga</div>
    <p style="margin-top:6px;font-size:13px;">Subgraf terfokus daftar <b>Tindak Pidana, Ancaman Sanksi</b>, dan <b>Kewenangan Lembaga/Aparat</b> lengkap dengan tabel ringkasan &amp; tombol filter kategori.</p>
    <a class="btn" href="graf_pidana_kewenangan.html">Buka Pidana &amp; Kewenangan &rarr;</a>
  </div>
  <div class="card">
    <div class="lbl">Modul 4 — Demo Proses LightRAG vs MiniRAG</div>
    <p style="margin-top:6px;font-size:13px;">Visualisasi langkah-demi-langkah cara kerja <b>LightRAG 2-Lapis</b> vs <b>MiniRAG</b> saat menerima pertanyaan skenario hukum perikanan hingga menghasilkan jawaban.</p>
    <a class="btn" href="demo_proses_lightrag_minirag.html">Buka Demo Proses &rarr;</a>
  </div>
  <div class="card">
    <div class="lbl">Modul 5 — Eksplorasi Graf Terfilter</div>
    <p style="margin-top:6px;font-size:13px;">Penjelajahan graf penuh dengan <b>filter awal ringan</b> (default hanya Lapisan 1 / Top-150 node) agar browser tidak pernah macet.</p>
    <a class="btn" href="graf_eksplorasi_terfilter.html">Buka Eksplorasi &rarr;</a>
  </div>
</div>
"""
    return _nav_head("Dashboard LightRAG 2-Lapis & RAGAS", "idx", need_vis=False) + body + COMMON_FOOT


def build_ragas_analysis_html(info: Dict[str, Any]) -> str:
    cov_rows = []
    for c in info["coverage_table"]:
        cls = "b-ok" if c["full_fit_pct"] >= 80 else ("b-warn" if c["rel_fit_pct"] >= 50 else "b-err")
        cov_rows.append(
            f"<tr>"
            f"<td><b>{html.escape(c['model'])}</b></td>"
            f"<td>{html.escape(c['family'])}</td>"
            f"<td>{c['ctx_limit']:,} tok (efektif {c['eff_budget']:,})</td>"
            f"<td><span class='badge {cls}'>{c['full_fit_count']}/{info['n_rows']} ({c['full_fit_pct']}%)</span>"
            f"<div class='bar-wrap' style='margin-top:4px;'><div class='bar-fill' style='width:{c['full_fit_pct']}%;background:#38bdf8;'></div></div></td>"
            f"<td><span class='badge b-info'>{c['rel_fit_count']}/{info['n_rows']} ({c['rel_fit_pct']}%)</span>"
            f"<div class='bar-wrap' style='margin-top:4px;'><div class='bar-fill' style='width:{c['rel_fit_pct']}%;background:#10b981;'></div></div></td>"
            f"</tr>"
        )

    rank_bars = []
    max_rc = max(info["rank_distribution"].values()) if info["rank_distribution"] else 1
    for rk, cnt in list(info["rank_distribution"].items())[:20]:
        pct = round(100.0 * cnt / max_rc, 1)
        rank_bars.append(
            f"<tr><td>Top-k #{rk}</td><td><b>{cnt}</b> soal</td>"
            f"<td style='width:65%;'><div class='bar-wrap'><div class='bar-fill' style='width:{pct}%;background:#38bdf8;'></div></div></td></tr>"
        )

    body = f"""
<h1>Analisis Data Uji RAGAS M Arjun Dewana ({html.escape(info['csv_name'])})</h1>
<p class="sub">Menjawab 4 poin evaluasi pembimbing terkait struktur chunk konteks, panjang token, urutan top-k konteks relevan, dan cakupan panjang token model <b>Gemma vs GPT vs Qwen</b> pada {info['n_rows']} pertanyaan skenario.</p>

<div class="grid">
  <div class="card"><div class="lbl">(i) Rata-rata Jumlah Chunk (Top-k)</div><div class="val">{info['avg_chunks']} chunk</div><div class="lbl">Min: {info['min_chunks']} | Maks: {info['max_chunks']} chunk/soal</div></div>
  <div class="card"><div class="lbl">(ii) Rata-rata Token per Chunk</div><div class="val">{info['avg_chunk_tokens']:,.1f} tok</div><div class="lbl">Median: {info['median_chunk_tokens']:,.1f} tok | Total/Soal: {info['avg_total_ctx_tokens']:,.0f} tok</div></div>
  <div class="card"><div class="lbl">(iii) Urutan Top-k Konteks Relevan</div><div class="val">Rank #{info['avg_first_rel_rank']}</div><div class="lbl">Median: #{info['median_first_rel_rank']} | Di Top-5: {info['top5_rel_pct']}% | Di Top-10: {info['top10_rel_pct']}%</div></div>
  <div class="card"><div class="lbl">Rentang Total Token Konteks / Soal</div><div class="val">{info['min_total_ctx_tokens']:,}–{info['max_total_ctx_tokens']:,}</div><div class="lbl">Token (cl100k_base) per pertanyaan</div></div>
</div>

<h2>(iv) Perbandingan Cakupan Panjang Token Konteks: Gemma vs GPT vs Qwen</h2>
<table>
  <thead>
    <tr>
      <th>Model / Konfigurasi Context Window</th>
      <th>Keluarga</th>
      <th>Batas Token</th>
      <th>Konteks Penuh Muat 100% (Tanpa Pemotongan)</th>
      <th>Konteks Relevan (s/d Rank Pertama) Tercakup</th>
    </tr>
  </thead>
  <tbody>
    {''.join(cov_rows)}
  </tbody>
</table>
<div class="detail-box">
  <b>Kesimpulan Teknis (iv):</b> Rata-rata total konteks pada data uji Federated M Arjun Dewana mencapai <b>{info['avg_total_ctx_tokens']:,.0f} token</b> (maks. {info['max_total_ctx_tokens']:,} token).
  Oleh karena itu, pada jendela konteks terbatas (8K–32K di GPU lokal untuk Gemma/Qwen), konteks penuh <b>tidak akan muat sekali kirim</b> dan berisiko memotong pasal relevan yang berada di tengah/akhir. Solusi <b>Context-Budgeting / Hybrid Verbatim &amp; Map-Reduce</b> pada `ragas_eval` memastikan 100% potongan konteks tetap dapat dinilai adil oleh Gemma, Qwen, maupun GPT-4o.
</div>

<h2>(iii) Distribusi Posisi Top-k Ditemukannya Konteks Relevan Pertama</h2>
<table>
  <thead><tr><th>Posisi Urutan Chunk</th><th>Jumlah Pertanyaan</th><th>Distribusi</th></tr></thead>
  <tbody>{''.join(rank_bars)}</tbody>
</table>

<h2>Rincian Per Baris Pertanyaan (100 Baris Uji)</h2>
<div class="toolbar">
  <input id="qFilter" type="text" placeholder="Filter pertanyaan..." style="min-width:260px;" oninput="renderRows()">
  <select id="rankFilter" onchange="renderRows()">
    <option value="all">Semua Posisi Top-k</option>
    <option value="top5">Relevan di Top-1 s/d Top-5</option>
    <option value="mid">Relevan di Top-6 s/d Top-15</option>
    <option value="late">Relevan di > Top-15 atau Tidak Ketemu</option>
  </select>
</div>
<table>
  <thead>
    <tr><th>ID</th><th>Pertanyaan</th><th>Jml Chunk</th><th>Avg Tok/Chunk</th><th>Total Tok Konteks</th><th>Top-k Relevan #1</th></tr>
  </thead>
  <tbody id="rowsBody"></tbody>
</table>
<script>
const ROWS = {json.dumps(info['rows'], ensure_ascii=False)};
function renderRows() {{
  const q = document.getElementById('qFilter').value.trim().toLowerCase();
  const rf = document.getElementById('rankFilter').value;
  const out = [];
  for (const r of ROWS) {{
    if (q && !r.question.toLowerCase().includes(q)) continue;
    if (rf === 'top5' && !(r.first_rel_rank >= 1 && r.first_rel_rank <= 5)) continue;
    if (rf === 'mid' && !(r.first_rel_rank >= 6 && r.first_rel_rank <= 15)) continue;
    if (rf === 'late' && (r.first_rel_rank >= 1 && r.first_rel_rank <= 15)) continue;
    const rkBadge = r.first_rel_rank < 0
      ? '<span class="badge b-err">Tidak terdeteksi</span>'
      : (r.first_rel_rank <= 5 ? `<span class="badge b-ok">#${{r.first_rel_rank}}</span>` : `<span class="badge b-warn">#${{r.first_rel_rank}}</span>`);
    out.push(`<tr><td>${{r.id}}</td><td>${{r.question}}</td><td>${{r.n_chunks}}</td><td>${{r.avg_chunk_tok}}</td><td>${{r.total_ctx_tok.toLocaleString()}}</td><td>${{rkBadge}}</td></tr>`);
  }}
  document.getElementById('rowsBody').innerHTML = out.join('');
}}
renderRows();
</script>
"""
    return _nav_head("Analisis Konteks RAGAS — Gemma vs GPT vs Qwen", "rag", need_vis=False) + body + COMMON_FOOT


def build_uu31_uu45_html(nodes: List[Dict], edges: List[Dict]) -> str:
    """Subgraf ringan khusus relasi antara UU 31/2004 dan UU 45/2009 (Lapisan 1)."""
    keep_ids = set()
    for n in nodes:
        nid_low = n["full_name"].lower()
        eli_low = n["eli_id"].lower()
        if n["lapisan"] == "1" and (
            "uu/2004/31" in eli_low
            or "uu/2009/45" in eli_low
            or "31 tahun 2004" in nid_low
            or "45 tahun 2009" in nid_low
            or "uu perikanan" in nid_low
        ):
            # Prioritaskan Peraturan, PeristiwaPerubahan, dan Pasal tingkat utama (tanpa ratusan sub-ayat agar super ringan)
            if n["group"] in ("peraturan", "peristiwaperubahan") or (
                n["group"] in ("pasal", "versipasal") and "/ayat/" not in eli_low and "/angka/" not in eli_low
            ):
                keep_ids.add(n["id"])

    sub_nodes = [n for n in nodes if n["id"] in keep_ids][:220]
    sub_ids = {n["id"] for n in sub_nodes}
    sub_edges = [e for e in edges if e["from"] in sub_ids and e["to"] in sub_ids]

    return _vis_graph_page(
        title="Visualisasi Graf Relasi: UU Nomor 31 Tahun 2004 vs UU Nomor 45 Tahun 2009",
        subtitle="Menampilkan silsilah formal Lapisan 1 (Peraturan, Peristiwa Perubahan, Pasal Induk, dan VersiPasal) antara UU 31/2004 dan UU 45/2009 secara ringan.",
        active_key="uu",
        nodes=sub_nodes,
        edges=sub_edges,
    )


def build_pidana_kewenangan_html(nodes: List[Dict], edges: List[Dict]) -> str:
    """Subgraf ringan khusus Daftar Tindak Pidana, Sanksi, dan Kewenangan Lembaga."""
    target_types = {"tindak_pidana", "sanksi", "hak"}
    core_ids = {n["id"] for n in nodes if n["group"] in target_types}
    # Tambahkan tetangga langsung bertipe pihak / versipasal / pasal (maks 260 node agar super ringan)
    adj_ids = set(core_ids)
    for e in edges:
        if e["from"] in core_ids:
            adj_ids.add(e["to"])
        elif e["to"] in core_ids:
            adj_ids.add(e["from"])

    # Urutkan agar tindak_pidana, sanksi, hak masuk terlebih dahulu
    priority_nodes = [n for n in nodes if n["id"] in core_ids]
    neighbor_nodes = [n for n in nodes if n["id"] in adj_ids and n["id"] not in core_ids]
    sub_nodes = (priority_nodes + neighbor_nodes)[:260]
    sub_ids = {n["id"] for n in sub_nodes}
    sub_edges = [e for e in edges if e["from"] in sub_ids and e["to"] in sub_ids]

    # Tabel ringkasan daftar Tindak Pidana & Kewenangan
    pidana_rows = [
        f"<tr><td><span class='badge b-err'>Tindak Pidana</span></td><td><b>{html.escape(n['full_name'])}</b></td><td>{html.escape(n['description'])}</td></tr>"
        for n in priority_nodes if n["group"] == "tindak_pidana"
    ][:40]
    hak_rows = [
        f"<tr><td><span class='badge b-info'>Kewenangan / Hak</span></td><td><b>{html.escape(n['full_name'])}</b></td><td>{html.escape(n['description'])}</td></tr>"
        for n in priority_nodes if n["group"] == "hak"
    ][:40]

    extra_controls = """
    <button class="sec" onclick="applySubset(n => ['tindak_pidana','sanksi','versipasal','pasal'].includes(n.group))">Fokus Tindak Pidana &amp; Sanksi</button>
    <button class="sec" onclick="applySubset(n => ['hak','pihak','versipasal','pasal'].includes(n.group))">Fokus Kewenangan Lembaga</button>
    """
    extra_table = f"""
    <h2>Daftar Sampel Tindak Pidana &amp; Kewenangan Lembaga di Regulasi</h2>
    <table>
      <thead><tr><th>Kategori</th><th>Nama Entitas</th><th>Deskripsi</th></tr></thead>
      <tbody>{''.join(pidana_rows + hak_rows)}</tbody>
    </table>
    """
    return _vis_graph_page(
        title="Visualisasi Graf: Daftar Tindak Pidana, Sanksi, & Kewenangan Lembaga",
        subtitle="Menampilkan entitas tindak pidana, ancaman sanksi pidana, serta hak/kewenangan aparat & lembaga penegak hukum perikanan secara interaktif dan ringan.",
        active_key="pid",
        nodes=sub_nodes,
        edges=sub_edges,
        extra_controls_html=extra_controls,
        extra_table_html=extra_table,
    )


def build_demo_lightrag_minirag_html() -> str:
    """Visualisasi demo interaktif perbandingan alur proses LightRAG 2-Lapis vs MiniRAG saat diberi pertanyaan."""
    lr_nodes = [
        {"id": "Q", "label": "Pertanyaan Skenario\n(Kapal Asing ZEEI tanpa SIPI)", "shape": "box", "color": "#0284c7"},
        {"id": "KW", "label": "Ekstraksi Keyword\n(Local + Global)", "shape": "ellipse", "color": "#4f46e5"},
        {"id": "L1_UU", "label": "Lapisan 1: UU 31/2004\n--diubah--> UU 45/2009", "shape": "diamond", "color": "#e11d48"},
        {"id": "L1_P93", "label": "Lapisan 1: Pasal 93 ayat (2)\nversi UU 45/2009", "shape": "box", "color": "#2563eb"},
        {"id": "L2_TP", "label": "Lapisan 2: Tindak Pidana\nTanpa SIPI di ZEEI", "shape": "square", "color": "#b91c1c"},
        {"id": "L2_SK", "label": "Lapisan 2: Sanksi Kumulatif\n6 Thn & Rp20 Miliar", "shape": "triangleDown", "color": "#dc2626"},
        {"id": "CHK", "label": "6 Vector Chunks Terpilih\n(Token Terjaga <= 7.000)", "shape": "box", "color": "#059669"},
        {"id": "ANS", "label": "Jawaban Chatbot Akurat\n(Pasal 93(2) jo 27(2) UU 45/2009)", "shape": "box", "color": "#10b981"},
    ]
    lr_edges = [
        {"from": "Q", "to": "KW", "label": "1. Query"},
        {"from": "KW", "to": "L1_UU", "label": "2a. Silsilah L1"},
        {"from": "L1_UU", "to": "L1_P93", "label": "2b. Versi Berlaku"},
        {"from": "L1_P93", "to": "L2_TP", "label": "3a. rumusan pidana"},
        {"from": "L2_TP", "to": "L2_SK", "label": "3b. ancaman pidana"},
        {"from": "KW", "to": "CHK", "label": "4. Mix Vector"},
        {"from": "L2_SK", "to": "ANS", "label": "5a. Bukti Graf"},
        {"from": "CHK", "to": "ANS", "label": "5b. Bukti Teks"},
    ]

    mr_nodes = [
        {"id": "MQ", "label": "Pertanyaan Skenario\n(Kapal Asing ZEEI tanpa SIPI)", "shape": "box", "color": "#0284c7"},
        {"id": "MKW", "label": "Query2Kwd\n(Entity Pool Flat)", "shape": "ellipse", "color": "#64748b"},
        {"id": "MG", "label": "Graf 1-Lapis Flat\n(Banyak Node Terisolasi / Noise)", "shape": "dot", "color": "#d97706"},
        {"id": "MC", "label": "Puluhan Chunk Panjang\n(~152K Karakter / ~38K Token)", "shape": "box", "color": "#dc2626"},
        {"id": "MA", "label": "Jawaban LLM\n(Rawan Noise Lintas UU / Versi)", "shape": "box", "color": "#f59e0b"},
    ]
    mr_edges = [
        {"from": "MQ", "to": "MKW", "label": "1. Extract Kwd"},
        {"from": "MKW", "to": "MG", "label": "2. Graph Hop"},
        {"from": "MG", "to": "MC", "label": "3. Tarik Semua Chunk"},
        {"from": "MC", "to": "MA", "label": "4. Generate"},
    ]

    body = f"""
<h1>Demo Proses Interaktif: LightRAG 2-Lapis vs MiniRAG</h1>
<p class="sub">Simulasi visual alur kerja ketika sistem menerima pertanyaan skenario: <i>"Kalau saya nakhoda kapal asing dan beroperasi di ZEEI tanpa SIPI, dari pasal mana saja saya bisa dikenai pidana?"</i></p>

<div class="split">
  <div class="card">
    <h2 style="margin-top:0;">Alur LightRAG 2-Lapis Hirarki (Gemma 4:12B + BGE-M3)</h2>
    <div id="netLR" class="net-box" style="height:430px;"></div>
    <p style="margin-top:10px;font-size:13px;color:#cbd5e1;">
      <b>Keunggulan:</b> Pencarian <code>mode="mix"</code> langsung mengunci versi pasal yang berlaku lewat <b>Lapisan 1</b> (<code>UU 31/2004 &rarr; UU 45/2009</code>), menelusuri relasi kausal <b>Lapisan 2</b> (<code>rumusan tindak pidana &rarr; ancaman pidana</code>), dan membatasi konteks padat <b>&le; 7.000 token</b> (6 chunk terpilih).
    </p>
  </div>
  <div class="card">
    <h2 style="margin-top:0;color:#fbbf24;">Alur MiniRAG Baseline (1-Lapis / Federated)</h2>
    <div id="netMR" class="net-box" style="height:430px;"></div>
    <p style="margin-top:10px;font-size:13px;color:#cbd5e1;">
      <b>Tantangan:</b> Graf 1-lapis tanpa hierarki versi pasal menarik konteks sangat panjang (rata-rata <b>~152.000 karakter / ~38K token</b>), sehingga lebih rentan *noise* lintas UU dan membutuhkan *context-budgeting* saat dievaluasi RAGAS.
    </p>
  </div>
</div>

<h2>Perbandingan Langkah demi Langkah</h2>
<table>
  <thead><tr><th>Tahap Proses</th><th>LightRAG 2-Lapis Hirarki</th><th>MiniRAG Baseline (1-Lapis)</th></tr></thead>
  <tbody>
    <tr><td><b>1. Input &amp; Keyword</b></td><td>Menggabungkan Skenario + Pertanyaan; ekstraksi keyword <i>local</i> (entitas) &amp; <i>global</i> (tema hukum).</td><td>Ekstraksi keyword flat (<code>query2kwd</code>) dari pool entitas tanpa pemisahan versi regulasi.</td></tr>
    <tr><td><b>2. Penelusuran Graf</b></td><td>Menelusuri Lapisan 1 (silsilah UU 31/2004 &rarr; UU 45/2009) lalu melompat ke norma &amp; sanksi Lapisan 2.</td><td>Menelusuri graf tunggal 1-lapis; hubungan perubahan antar-UU sering tidak terpisah tegas.</td></tr>
    <tr><td><b>3. Ukuran Konteks</b></td><td>Terkendali ketat (<code>max_total_tokens=7000</code>, ~6 chunk + 15 entitas + 19 relasi).</td><td>Sangat panjang (~152K karakter), melampaui context window 8K–32K model lokal.</td></tr>
    <tr><td><b>4. Hasil Jawaban</b></td><td>Presisi menyebutkan <b>Pasal 93 ayat (2) jo Pasal 27 ayat (2) UU 45/2009</b> (penjara 6 thn &amp; denda Rp20 M).</td><td>Cenderung tercampur rujukan pasal dari regulasi/versi lain bila tidak difilter ketat.</td></tr>
  </tbody>
</table>
<script>
const opts = {{
  layout: {{ hierarchical: {{ direction: 'UD', sortMethod: 'directed', levelSeparation: 75, nodeSpacing: 145 }} }},
  physics: false,
  edges: {{ arrows: 'to', color: '#94a3b8', font: {{ size: 10, color: '#cbd5e1', strokeWidth: 0 }} }},
  nodes: {{ font: {{ color: '#ffffff', size: 11 }}, margin: 8 }}
}};
new vis.Network(document.getElementById('netLR'), {{ nodes: new vis.DataSet({json.dumps(lr_nodes)}), edges: new vis.DataSet({json.dumps(lr_edges)}) }}, opts);
new vis.Network(document.getElementById('netMR'), {{ nodes: new vis.DataSet({json.dumps(mr_nodes)}), edges: new vis.DataSet({json.dumps(mr_edges)}) }}, opts);
</script>
"""
    return _nav_head("Demo Proses LightRAG vs MiniRAG", "demo", need_vis=True) + body + COMMON_FOOT


def build_filtered_explorer_html(nodes: List[Dict], edges: List[Dict]) -> str:
    """Eksplorasi graf penuh dengan tampilan awal ringan (default: Lapisan 1 saja / Top-150 node)."""
    deg = Counter()
    for e in edges:
        deg[e["from"]] += 1
        deg[e["to"]] += 1
    top_nodes = sorted(nodes, key=lambda x: (0 if x["lapisan"] == "1" else 1, -deg[x["id"]]))[:350]
    top_ids = {n["id"] for n in top_nodes}
    top_edges = [e for e in edges if e["from"] in top_ids and e["to"] in top_ids]

    extra_controls = """
    <select id="layerSel" onchange="applyFilterCustom()">
      <option value="1">Tampilkan Lapisan 1 Saja (Paling Ringan)</option>
      <option value="top150">Tampilkan Top-150 Node Berderajat Tertinggi</option>
      <option value="all350">Tampilkan Seluruh Sampel 350 Node</option>
    </select>
    <script>
    function applyFilterCustom() {
      const v = document.getElementById('layerSel').value;
      if (v === '1') applySubset(n => n.lapisan === '1');
      else if (v === 'top150') applySubset((n, i) => i < 150);
      else applySubset(() => true);
    }
    setTimeout(() => applySubset(n => n.lapisan === '1'), 50);
    </script>
    """
    return _vis_graph_page(
        title="Eksplorasi Graf Terfilter (Mode Ringan)",
        subtitle=f"Dari total {len(nodes):,} node & {len(edges):,} edge, halaman ini memuat 350 node terpenting dan secara default hanya merender Lapisan 1 agar ringan dibuka di browser.",
        active_key="exp",
        nodes=top_nodes,
        edges=top_edges,
        extra_controls_html=extra_controls,
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Generator Dashboard HTML Multi-Halaman Ringan (LightRAG 2-Lapis & RAGAS)")
    ap.add_argument(
        "--input",
        default="../../6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan/gabungan.graphml",
        help="Path ke file gabungan.graphml",
    )
    ap.add_argument(
        "--ragas-csv",
        default="../referensi_input_query_background_scenario/perikanan_federated_eval_gemma3judge.csv",
        help="Path ke CSV data uji RAGAS M Arjun Dewana untuk halaman analisis konteks",
    )
    ap.add_argument(
        "--out-dir",
        default="../hasil/dashboard_html",
        help="Folder output kumpulan halaman HTML ringan",
    )
    args = ap.parse_args()

    script_dir = Path(__file__).resolve().parent

    def _res(p_str: str) -> Path:
        p = Path(p_str)
        if p.is_absolute():
            return p
        return p.resolve() if p.exists() else (script_dir / p).resolve()

    graphml_path = _res(args.input)
    ragas_csv_path = _res(args.ragas_csv)
    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = (script_dir / out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[INFO] Membaca GraphML: {graphml_path}")
    nodes, edges = parse_graphml(graphml_path)
    print(f"[OK] Terbaca {len(nodes):,} node dan {len(edges):,} edge.")

    ragas_info = None
    if ragas_csv_path.exists():
        print(f"[INFO] Menganalisis data uji RAGAS: {ragas_csv_path}")
        ragas_info = analyze_ragas_dataset(ragas_csv_path)
        (out_dir / "ragas_context_analysis.html").write_text(
            build_ragas_analysis_html(ragas_info), encoding="utf-8"
        )
        print(
            f"[OK] ragas_context_analysis.html | avg_chunks={ragas_info['avg_chunks']}, "
            f"avg_tok/chunk={ragas_info['avg_chunk_tokens']}, avg_rank=#{ragas_info['avg_first_rel_rank']}"
        )
    else:
        print(f"[SKIP] CSV RAGAS tidak ditemukan di {ragas_csv_path}, halaman ragas_context_analysis.html dilewati.")

    pages = {
        "index.html": build_index_html(nodes, edges, ragas_info),
        "graf_relasi_uu31_uu45.html": build_uu31_uu45_html(nodes, edges),
        "graf_pidana_kewenangan.html": build_pidana_kewenangan_html(nodes, edges),
        "demo_proses_lightrag_minirag.html": build_demo_lightrag_minirag_html(),
        "graf_eksplorasi_terfilter.html": build_filtered_explorer_html(nodes, edges),
    }
    for fname, content in pages.items():
        fpath = out_dir / fname
        fpath.write_text(content, encoding="utf-8")
        print(f"[OK] {fname:<36} -> {fpath.stat().st_size / 1024:>6.1f} KB")

    print(f"\n[SUKSES] Dashboard HTML ringan siap dibuka di browser: {out_dir / 'index.html'}")


if __name__ == "__main__":
    main()
