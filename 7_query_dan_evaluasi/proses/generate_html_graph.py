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
  <a href="ragas_context_analysis.html" class="{a_rag}">Analisis RAGAS</a>
  <a href="graf_relasi_uu31_uu45.html" class="{a_uu}">Graf Regulasi (Per-UU)</a>
  <a href="demo_proses_lightrag_minirag.html" class="{a_demo}">Demo Proses</a>
  <a href="perbandingan_2lapis_vs_flat.html" class="{a_cmp}">2-Lapis vs Flat</a>
  <a href="graf_eksplorasi_terfilter.html" class="{a_exp}">Eksplorasi</a>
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
        a_demo="active" if active == "demo" else "",
        a_cmp="active" if active == "cmp" else "",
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
    <div class="lbl">Modul 2 — Graf Regulasi Interaktif (Per-UU &amp; Toggle Kategori)</div>
    <p style="margin-top:6px;font-size:13px;">Satu halaman ringan untuk memilih <b>setiap UU/Permen via dropdown</b> sekaligus <b>buka/tutup kategori</b> (Peraturan, Pasal, Tindak Pidana, Sanksi, Kewajiban, Hak/Wewenang, Pihak, Putusan) dengan <i>lazy-load</i> per regulasi.</p>
    <a class="btn" href="graf_relasi_uu31_uu45.html">Buka Graf Regulasi &rarr;</a>
  </div>
  <div class="card">
    <div class="lbl">Modul 3 — Demo Proses LightRAG vs MiniRAG</div>
    <p style="margin-top:6px;font-size:13px;">Penjelasan ringkas, padat, dan visual cara kerja <b>LightRAG 2-Lapis</b> vs <b>MiniRAG</b> saat menjawab pertanyaan hukum.</p>
    <a class="btn" href="demo_proses_lightrag_minirag.html">Buka Demo Proses &rarr;</a>
  </div>
  <div class="card">
    <div class="lbl">Modul 4 — Perbandingan LightRAG 2-Lapis vs Flat</div>
    <p style="margin-top:6px;font-size:13px;">Tabel skor RAGAS 4 model judge lokal (<b>2-Lapis menang 12/12 sel</b>), tabel Win/Tie/Loss 100 soal, dan workflow visual perbandingan arsitektur.</p>
    <a class="btn" href="perbandingan_2lapis_vs_flat.html">Buka 2-Lapis vs Flat &rarr;</a>
  </div>
  <div class="card">
    <div class="lbl">Modul 5 — Eksplorasi Graf Terfilter</div>
    <p style="margin-top:6px;font-size:13px;">Penjelajahan graf dengan <b>filter awal ringan</b> (default hanya Lapisan 1 / Top-150 node) agar browser tidak pernah macet.</p>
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
            f"<td>{c['ctx_limit']:,} token (efektif {c['eff_budget']:,})</td>"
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
  <div class="card"><div class="lbl">(ii) Rata-rata Token per Chunk</div><div class="val">{info['avg_chunk_tokens']:,.1f} token</div><div class="lbl">Median: {info['median_chunk_tokens']:,.1f} token | Total/Soal: {info['avg_total_ctx_tokens']:,.0f} token</div></div>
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
    <tr><th>ID</th><th>Pertanyaan</th><th>Jml Chunk</th><th>Avg Token/Chunk</th><th>Total Token Konteks</th><th>Top-k Relevan #1</th></tr>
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


def export_per_uu_graph_datasets(nodes: List[Dict], edges: List[Dict], out_dir: Path) -> List[Dict[str, Any]]:
    """
    Memecah graf gabungan menjadi file JS kecil per-UU (lazy-load), masing-masing memuat
    Lapisan 1 (Peraturan, Perubahan, Putusan, Pasal/VersiPasal) + norma Lapisan 2 terkait
    (tindak_pidana, sanksi, hak, kewajiban, pihak, larangan, pengecualian, konsep) agar
    halaman HTML tetap super ringan (< 30 KB) namun setiap kategori bisa dibuka/tutup instan!
    """
    node_map = {n["id"]: n for n in nodes}
    adj: Dict[str, List[str]] = defaultdict(list)
    for e in edges:
        adj[e["from"]].append(e["to"])
        adj[e["to"]].append(e["from"])

    reg_nodes = sorted(
        [n for n in nodes if n["group"] == "peraturan" and n.get("eli_id")],
        key=lambda x: (x["eli_id"].split("/")[0], x["eli_id"]),
    )

    def _slug(s: str) -> str:
        return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")

    def _matches_reg(nd: Dict, reg_id: str, reg_label: str) -> bool:
        eid = (nd.get("eli_id") or "").lower()
        nm = (nd.get("full_name") or "").lower()
        rk = reg_id.lower()
        if eid == rk or eid.startswith(rk + "/") or ("@" + rk) in eid:
            return True
        if reg_label.lower() in nm:
            return True
        if rk == "uu/2004/31" and "uu perikanan" in nm:
            return True
        return False

    def _collect_subgraph(reg_pairs: List[Tuple[str, str]], max_l2_per_group: int = 45) -> Dict[str, Any]:
        # 1. Kumpulkan node Lapisan 1 utama untuk regulasi terpilih (tanpa ledakan ratusan sub-ayat)
        core_l1 = set()
        for n in nodes:
            if n["lapisan"] != "1":
                continue
            eid_low = (n.get("eli_id") or "").lower()
            if not any(_matches_reg(n, rid, rlbl) for rid, rlbl in reg_pairs):
                continue
            if n["group"] in ("peraturan", "peristiwaperubahan", "putusanpengadilan", "butiramar") or (
                n["group"] in ("pasal", "versipasal") and "/ayat/" not in eid_low and "/angka/" not in eid_low
            ):
                core_l1.add(n["id"])

        # Sertakan juga semua node L1 (termasuk sub-ayat) hanya sebagai jembatan 1-hop mencari norma L2
        bridge_l1 = set(core_l1)
        for n in nodes:
            if n["lapisan"] == "1" and any(_matches_reg(n, rid, rlbl) for rid, rlbl in reg_pairs):
                bridge_l1.add(n["id"])

        # 2. Kumpulkan norma Lapisan 2 yang bertetangga langsung dengan bridge_l1 (dibatasi per kategori agar tetap ringan)
        l2_by_group: Dict[str, List[str]] = defaultdict(list)
        seen_l2 = set()
        for b_id in bridge_l1:
            for nb in adj.get(b_id, []):
                if nb in seen_l2 or nb not in node_map:
                    continue
                nd = node_map[nb]
                if nd["lapisan"] == "2":
                    seen_l2.add(nb)
                    l2_by_group[nd["group"]].append(nb)

        keep_ids = set(core_l1)
        # Tambahkan tetangga L1 tingkat Peraturan/PeristiwaPerubahan/Putusan agar silsilah antar-UU tetap terlihat
        for c_id in list(core_l1):
            for nb in adj.get(c_id, []):
                nd = node_map.get(nb)
                if nd and nd["group"] in ("peraturan", "peristiwaperubahan", "putusanpengadilan", "butiramar"):
                    keep_ids.add(nb)

        for grp, cand_ids in l2_by_group.items():
            cand_ids.sort(key=lambda x: len(adj.get(x, [])), reverse=True)
            for cid in cand_ids[:max_l2_per_group]:
                keep_ids.add(cid)
                # Pastikan minimal 1 jangkar L1 penghubungnya ikut agar node L2 tidak mengambang
                for nb in adj.get(cid, []):
                    if nb in bridge_l1:
                        keep_ids.add(nb)
                        break

        sub_nodes = [node_map[i] for i in keep_ids if i in node_map]
        sub_edges = [e for e in edges if e["from"] in keep_ids and e["to"] in keep_ids]
        return {"nodes": sub_nodes, "edges": sub_edges}

    datasets_meta: List[Dict[str, Any]] = []

    def _write_ds(key: str, label: str, payload: Dict[str, Any], is_default: bool = False) -> None:
        fname = f"data_{key}.js"
        fpath = out_dir / fname
        js_txt = f"window.GRAPH_DATASETS = window.GRAPH_DATASETS || {{}}; window.GRAPH_DATASETS[{json.dumps(key)}] = {json.dumps(payload, ensure_ascii=False)};\n"
        fpath.write_text(js_txt, encoding="utf-8")
        datasets_meta.append(
            {
                "key": key,
                "label": label,
                "file": fname,
                "n_nodes": len(payload["nodes"]),
                "n_edges": len(payload["edges"]),
                "default": is_default,
            }
        )

    # 1. Default ringan: Pasangan UU 31/2004 & UU 45/2009
    _write_ds(
        "pair_uu31_45",
        "Pasangan Utama: UU 31/2004 & UU 45/2009 (Default Ringan)",
        _collect_subgraph([("uu/2004/31", "UU Nomor 31 Tahun 2004"), ("uu/2009/45", "UU Nomor 45 Tahun 2009")], max_l2_per_group=45),
        is_default=True,
    )

    # 2. Ringkasan semua peraturan (hanya node Peraturan, PeristiwaPerubahan, PutusanPengadilan, ButirAmar)
    ov_ids = {n["id"] for n in nodes if n["group"] in ("peraturan", "peristiwaperubahan", "putusanpengadilan", "butiramar")}
    _write_ds(
        "all_peraturan",
        "Ringkasan Semua Regulasi (Peraturan, Perubahan & Putusan MK)",
        {
            "nodes": [n for n in nodes if n["id"] in ov_ids],
            "edges": [e for e in edges if e["from"] in ov_ids and e["to"] in ov_ids],
        },
    )

    # 3. Satu dataset kecil per masing-masing UU/Permen di korpus
    for rn in reg_nodes:
        rid = rn["eli_id"]
        rlbl = rn["full_name"]
        key = "reg_" + _slug(rid)
        _write_ds(key, f"{rlbl} ({rid})", _collect_subgraph([(rid, rlbl)], max_l2_per_group=55))

    return datasets_meta


def build_uu31_uu45_html(
    datasets_meta: List[Dict[str, Any]],
    full_data_js: str = "graf_gabungan_data.js",
) -> str:
    """Satu halaman graf interaktif super ringan: pilih UU via dropdown + buka/tutup kategori lewat tombol legend."""
    options_html = []
    for ds in datasets_meta:
        sel = " selected" if ds.get("default") else ""
        options_html.append(
            f'<option value="{html.escape(ds["key"])}"{sel}>{html.escape(ds["label"])} [{ds["n_nodes"]} node]</option>'
        )
    options_html.append(
        '<option value="full_merged">Semua Regulasi — Graf Gabungan Penuh (Lapisan 1 + 2, Muat On-Demand)</option>'
    )

    categories = [
        ("peraturan", "Peraturan", "#e11d48", 1),
        ("peristiwaperubahan", "Perubahan", "#f43f5e", 1),
        ("putusanpengadilan", "Putusan", "#8b5cf6", 1),
        ("butiramar", "Amar Putusan", "#a855f7", 1),
        ("pasal", "Pasal", "#0284c7", 1),
        ("versipasal", "Versi Pasal", "#2563eb", 1),
        ("tindak_pidana", "Tindak Pidana", "#b91c1c", 2),
        ("sanksi", "Sanksi", "#dc2626", 2),
        ("kewajiban", "Kewajiban", "#d97706", 2),
        ("larangan", "Larangan", "#ea580c", 2),
        ("hak", "Hak / Wewenang", "#0891b2", 2),
        ("pihak", "Pihak / Lembaga", "#059669", 2),
        ("pengecualian", "Pengecualian", "#ca8a04", 2),
        ("konsep", "Konsep", "#64748b", 2),
    ]

    body = f"""
<style>
  .cat-bar {{
    display:flex; gap:7px; flex-wrap:wrap; align-items:center;
    margin-bottom:10px; padding:10px 12px;
    background:#1e293b; border:1px solid #334155; border-radius:10px;
  }}
  .cat-chip {{
    display:inline-flex; align-items:center; gap:6px;
    padding:5px 10px; border-radius:999px; font-size:12px; font-weight:600;
    cursor:pointer; user-select:none; border:1.5px solid #475569;
    background:#0f172a; color:#f1f5f9; transition:all .15s ease;
  }}
  .cat-chip:hover {{ border-color:#38bdf8; }}
  .cat-chip.off {{ opacity:0.35; text-decoration:line-through; background:#0b1220; border-color:#1e293b; }}
  .cat-dot {{ width:10px; height:10px; border-radius:3px; display:inline-block; flex-shrink:0; }}
  .cat-cnt {{ font-size:11px; color:#94a3b8; font-weight:500; }}
  .preset-bar {{ display:flex; gap:6px; flex-wrap:wrap; margin-bottom:10px; align-items:center; }}
  .preset-btn {{
    background:#1e293b; color:#e2e8f0; border:1px solid #475569;
    padding:5px 10px; border-radius:7px; font-size:12px; font-weight:600; cursor:pointer;
  }}
  .preset-btn:hover {{ background:#334155; border-color:#38bdf8; color:#38bdf8; }}
</style>

<h1>Graf Regulasi Interaktif (Per-UU &amp; Filter Kategori Buka/Tutup)</h1>
<p class="sub">Pilih regulasi melalui dropdown (dimuat <i>on-demand</i> agar tetap ringan), lalu <b>klik kategori di bawah</b> untuk membuka atau menutup <i>Peraturan, Pasal, Tindak Pidana, Sanksi, Kewajiban, Hak/Wewenang, Pihak/Lembaga, Putusan</i> sesuai kebutuhan.</p>

<div class="toolbar" style="align-items:center;justify-content:space-between;flex-wrap:wrap;">
  <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
    <label for="uuSelect" style="font-size:13px;font-weight:600;color:#cbd5e1;">Pilih Regulasi:</label>
    <select id="uuSelect" style="min-width:360px;">
      {''.join(options_html)}
    </select>
    <input type="text" id="nodeSearch" placeholder="Cari pasal / pidana / lembaga..." style="min-width:210px;" />
    <button onclick="resetView()">Reset Zoom</button>
  </div>
  <div id="graphStats" class="badge b-info">Memuat...</div>
</div>

<div class="preset-bar">
  <span style="font-size:12px;color:#94a3b8;font-weight:600;">Preset Cepat:</span>
  <button class="preset-btn" onclick="setPreset('all')">Buka Semua</button>
  <button class="preset-btn" onclick="setPreset('none')">Tutup Semua</button>
  <button class="preset-btn" onclick="setPreset('l1')">Hanya Lapisan 1 (Struktur UU)</button>
  <button class="preset-btn" onclick="setPreset('pidana')">Pidana &amp; Sanksi</button>
  <button class="preset-btn" onclick="setPreset('wewenang')">Hak, Wewenang &amp; Lembaga</button>
  <button class="preset-btn" onclick="setPreset('wajib')">Kewajiban, Larangan &amp; Pengecualian</button>
</div>

<div id="catBar" class="cat-bar"></div>

<div id="fullWarn" style="display:none;margin-bottom:10px;padding:10px 14px;background:#3b2f13;border:1px solid #92400e;border-radius:8px;color:#fde68a;font-size:13px;">
  <b>Mode Graf Gabungan Penuh:</b> Memuat seluruh 7.687 node (Lapisan 1 + 2) secara <i>on-demand</i>. Gunakan tombol kategori di atas untuk menutup kategori yang tidak diperlukan agar lebih ringan.
</div>

<div class="net-box" id="network"></div>
<div class="detail-box" id="detail">Klik salah satu node pada graf untuk melihat teks lengkap, kategori, ELI ID, status, dan URL sumber resmi.</div>

<script>
const DATASETS_META = {json.dumps(datasets_meta, ensure_ascii=False)};
const FULL_DATA_JS = {json.dumps(full_data_js)};
const CATEGORIES = {json.dumps(categories, ensure_ascii=False)};

window.GRAPH_DATASETS = window.GRAPH_DATASETS || {{}};
let rawDataset = {{ nodes: [], edges: [] }};
let visibleNodes = [];
let network = null;
let currentKey = 'pair_uu31_45';

// Default: buka semua kategori utama (kecuali 'konsep' yg sangat padat agar tampilan awal bersih & ringan)
const enabledCats = new Set(CATEGORIES.map(c => c[0]).filter(k => k !== 'konsep'));

function normGroup(g) {{
  if (g === 'tindakan_pidana') return 'tindak_pidana';
  return g;
}}

function renderCategoryBar() {{
  const counts = {{}};
  rawDataset.nodes.forEach(n => {{
    const g = normGroup(n.group);
    counts[g] = (counts[g] || 0) + 1;
  }});
  const bar = document.getElementById('catBar');
  bar.innerHTML = CATEGORIES.map(([key, label, color, layer]) => {{
    const cnt = counts[key] || 0;
    const isOn = enabledCats.has(key);
    return `<div class="cat-chip ${{isOn ? '' : 'off'}}" onclick="toggleCat('${{key}}')" title="Klik untuk ${{isOn ? 'menutup' : 'membuka'}} kategori ${{label}} (Lapisan ${{layer}})">`
         + `<span class="cat-dot" style="background:${{color}};"></span>`
         + `<span>${{label}}</span>`
         + `<span class="cat-cnt">(${{cnt}})</span>`
         + `</div>`;
  }}).join('');
}}

function toggleCat(key) {{
  if (enabledCats.has(key)) enabledCats.delete(key);
  else enabledCats.add(key);
  renderCategoryBar();
  drawFiltered();
}}

function setPreset(mode) {{
  enabledCats.clear();
  if (mode === 'all') {{
    CATEGORIES.forEach(c => enabledCats.add(c[0]));
  }} else if (mode === 'l1') {{
    CATEGORIES.filter(c => c[3] === 1).forEach(c => enabledCats.add(c[0]));
  }} else if (mode === 'pidana') {{
    ['peraturan', 'pasal', 'versipasal', 'tindak_pidana', 'sanksi'].forEach(k => enabledCats.add(k));
  }} else if (mode === 'wewenang') {{
    ['peraturan', 'pasal', 'versipasal', 'hak', 'pihak'].forEach(k => enabledCats.add(k));
  }} else if (mode === 'wajib') {{
    ['peraturan', 'pasal', 'versipasal', 'kewajiban', 'larangan', 'pengecualian'].forEach(k => enabledCats.add(k));
  }}
  renderCategoryBar();
  drawFiltered();
}}

function drawFiltered() {{
  const isFull = currentKey === 'full_merged';
  const filteredNodes = rawDataset.nodes.filter(n => enabledCats.has(normGroup(n.group)));
  const keepIds = new Set(filteredNodes.map(n => n.id));
  const filteredEdges = rawDataset.edges.filter(e => keepIds.has(e.from) && keepIds.has(e.to));
  visibleNodes = filteredNodes;

  document.getElementById('graphStats').textContent =
    `${{filteredNodes.length.toLocaleString()}} / ${{rawDataset.nodes.length.toLocaleString()}} node | ${{filteredEdges.length.toLocaleString()}} relasi`;

  const container = document.getElementById('network');
  if (network) {{ network.destroy(); network = null; }}

  network = new vis.Network(
    container,
    {{ nodes: new vis.DataSet(filteredNodes), edges: new vis.DataSet(filteredEdges) }},
    {{
      physics: isFull && filteredNodes.length > 500
        ? {{ enabled: true, solver: 'forceAtlas2Based', stabilization: {{ iterations: 70, fit: true }} }}
        : {{ enabled: true, solver: 'forceAtlas2Based', forceAtlas2Based: {{ gravitationalConstant: -55, springLength: 130 }}, stabilization: {{ iterations: 110, fit: true }} }},
      interaction: {{ hover: true, navigationButtons: true, keyboard: true }},
      edges: {{ arrows: 'to', smooth: {{ type: 'continuous' }}, font: {{ size: 10, color: '#94a3b8', strokeWidth: 0 }} }},
      nodes: {{ font: {{ color: '#f8fafc', size: 11 }}, borderWidth: 1.5 }},
    }}
  );
  network.on('click', params => {{
    if (!params.nodes.length) return;
    const nd = visibleNodes.find(x => x.id === params.nodes[0]);
    if (!nd) return;
    document.getElementById('detail').innerHTML = `
      <div style="font-size:15px;font-weight:700;color:#38bdf8;margin-bottom:6px;">${{nd.full_name || nd.label}}</div>
      <div style="font-size:12px;color:#94a3b8;margin-bottom:6px;">
        Kategori: <span class="badge b-info">${{nd.group}}</span>
        &nbsp;|&nbsp; Lapisan: <span class="badge b-ok">${{nd.lapisan}}</span>
        ${{nd.eli_id ? `&nbsp;|&nbsp; ELI ID: <code>${{nd.eli_id}}</code>` : ''}}
      </div>
      <div style="font-size:13px;color:#e2e8f0;white-space:pre-wrap;">${{nd.desc || '(Tidak ada deskripsi tambahan)'}}</div>
    `;
  }});
}}

function loadScriptOnce(src, onReady) {{
  const s = document.createElement('script');
  s.src = src;
  s.onload = onReady;
  s.onerror = () => {{ document.getElementById('graphStats').textContent = 'Gagal memuat ' + src; }};
  document.body.appendChild(s);
}}

function applySelection() {{
  currentKey = document.getElementById('uuSelect').value;
  document.getElementById('fullWarn').style.display = currentKey === 'full_merged' ? 'block' : 'none';
  document.getElementById('graphStats').textContent = 'Memuat data regulasi...';

  if (currentKey === 'full_merged') {{
    if (window.FULL_GRAPH_DATA) {{
      rawDataset = window.FULL_GRAPH_DATA;
      renderCategoryBar();
      drawFiltered();
    }} else {{
      loadScriptOnce(FULL_DATA_JS, () => {{
        rawDataset = window.FULL_GRAPH_DATA;
        renderCategoryBar();
        drawFiltered();
      }});
    }}
    return;
  }}

  if (window.GRAPH_DATASETS[currentKey]) {{
    rawDataset = window.GRAPH_DATASETS[currentKey];
    renderCategoryBar();
    drawFiltered();
    return;
  }}

  const meta = DATASETS_META.find(d => d.key === currentKey);
  if (!meta) return;
  loadScriptOnce(meta.file, () => {{
    rawDataset = window.GRAPH_DATASETS[currentKey] || {{ nodes: [], edges: [] }};
    renderCategoryBar();
    drawFiltered();
  }});
}}

function resetView() {{ if (network) network.fit({{ animation: true }}); }}

document.getElementById('uuSelect').addEventListener('change', applySelection);
document.getElementById('nodeSearch').addEventListener('input', e => {{
  const q = e.target.value.trim().toLowerCase();
  if (!network || !q) return;
  const hit = visibleNodes.find(n => (n.full_name || '').toLowerCase().includes(q) || (n.eli_id || '').toLowerCase().includes(q));
  if (hit) {{ network.selectNodes([hit.id]); network.focus(hit.id, {{ scale: 1.2, animation: true }}); }}
}});

applySelection();
</script>
"""
    return _nav_head("Graf Regulasi Interaktif (Per-UU & Toggle Kategori)", "uu", need_vis=True) + body + COMMON_FOOT


def build_thematic_per_uu_html(
    nodes: List[Dict],
    edges: List[Dict],
    title: str,
    subtitle: str,
    active_key: str,
    target_groups: set,
    max_per_uu: int = 160,
) -> str:
    """Bangun halaman HTML tematik ringan (Pidana/Sanksi, Kewenangan/Lembaga, Kewajiban/Larangan) dengan dropdown Per-UU."""
    node_map = {n["id"]: n for n in nodes}
    reg_nodes = sorted(
        [n for n in nodes if n["group"] == "peraturan" and n.get("eli_id")],
        key=lambda x: (x["eli_id"].split("/")[0], x["eli_id"]),
    )
    reg_ids = [r["eli_id"] for r in reg_nodes]

    # Indeks tetangga & peta node -> regulasi (dari eli_id atau tetangga Lapisan 1)
    adj: Dict[str, List[str]] = defaultdict(list)
    for e in edges:
        adj[e["from"]].append(e["to"])
        adj[e["to"]].append(e["from"])

    def _infer_regs(nid: str) -> List[str]:
        nd = node_map.get(nid, {})
        eid = (nd.get("eli_id") or "").lower()
        found = []
        for rid in reg_ids:
            rl = rid.lower()
            if eid == rl or eid.startswith(rl + "/") or ("@" + rl) in eid:
                found.append(rid)
        if found:
            return found
        # Cek 1-hop ke node Lapisan 1 (VersiPasal / Pasal / Peraturan)
        for nb in adj.get(nid, []):
            neid = (node_map.get(nb, {}).get("eli_id") or "").lower()
            for rid in reg_ids:
                rl = rid.lower()
                if neid == rl or neid.startswith(rl + "/") or ("@" + rl) in neid:
                    if rid not in found:
                        found.append(rid)
        return found

    core_nodes = [n for n in nodes if n["group"] in target_groups]
    # Urutkan node inti berdasarkan derajat tertinggi agar relasi paling penting selalu tampil
    core_nodes.sort(key=lambda n: len(adj.get(n["id"], [])), reverse=True)

    # Kumpulkan subgraf ringan per regulasi + gabungan ringkas (semua UU top-180)
    buckets: Dict[str, Dict[str, Any]] = {}
    all_selected_ids = set()

    def _build_bucket(cand_core: List[Dict], limit: int) -> Dict[str, Any]:
        sel_ids = set()
        for cn in cand_core[:limit]:
            sel_ids.add(cn["id"])
            # Sertakan maks 2 tetangga jangkar (versipasal/pasal/peraturan/target_groups) agar keterhubungan jelas
            added_nb = 0
            for nb in adj.get(cn["id"], []):
                ng = node_map.get(nb, {}).get("group", "")
                if ng in target_groups or ng in ("versipasal", "pasal", "peraturan"):
                    sel_ids.add(nb)
                    added_nb += 1
                    if added_nb >= 2:
                        break
        b_nodes = [node_map[i] for i in sel_ids if i in node_map]
        b_edges = [e for e in edges if e["from"] in sel_ids and e["to"] in sel_ids]
        return {"nodes": b_nodes, "edges": b_edges}

    reg_buckets_core: Dict[str, List[Dict]] = defaultdict(list)
    for cn in core_nodes:
        rlist = _infer_regs(cn["id"])
        for rid in rlist:
            reg_buckets_core[rid].append(cn)

    buckets["all_top"] = _build_bucket(core_nodes, limit=95)
    options_html = [
        f'<option value="all_top" selected>Semua Regulasi (Top Keterhubungan Teratas — Ringan)</option>'
    ]
    for rn in reg_nodes:
        rid = rn["eli_id"]
        cands = reg_buckets_core.get(rid, [])
        if not cands:
            continue
        buckets[rid] = _build_bucket(cands, limit=max_per_uu // 2)
        options_html.append(
            f'<option value="{html.escape(rid)}">{html.escape(rn["full_name"])} ({len(cands)} node inti)</option>'
        )

    # Tabel 25 norma teratas
    table_rows = []
    for cn in core_nodes[:25]:
        regs_str = ", ".join(_infer_regs(cn["id"])[:2]) or "-"
        table_rows.append(
            f"<tr><td><span class='badge b-info'>{html.escape(cn['group'])}</span></td>"
            f"<td><b>{html.escape(cn['full_name'][:90])}</b></td>"
            f"<td><code>{html.escape(regs_str)}</code></td>"
            f"<td>{html.escape((cn.get('desc') or '')[:160])}</td></tr>"
        )

    body = f"""
<h1>{html.escape(title)}</h1>
<p class="sub">{html.escape(subtitle)}</p>

<div class="toolbar" style="align-items:center;justify-content:space-between;flex-wrap:wrap;">
  <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
    <label for="regFilter" style="font-size:13px;font-weight:600;color:#cbd5e1;">Filter Regulasi (Per-UU):</label>
    <select id="regFilter" style="min-width:340px;">{''.join(options_html)}</select>
    <input type="text" id="searchBox" placeholder="Cari norma / pasal..." style="min-width:200px;" />
    <button onclick="if(net) net.fit({{animation:true}})">Reset Zoom</button>
  </div>
  <div id="statBadge" class="badge b-info">Memuat...</div>
</div>

<div class="net-box" id="network"></div>
<div class="detail-box" id="detail">Klik salah satu node untuk melihat teks lengkap, tipe entitas, dan relasinya.</div>

<h2>Ringkasan 25 Entitas Teratas pada Kategori Ini</h2>
<table>
  <thead><tr><th>Tipe</th><th>Nama Entitas</th><th>Regulasi Terkait</th><th>Deskripsi Ringkas</th></tr></thead>
  <tbody>{''.join(table_rows)}</tbody>
</table>

<script>
const BUCKETS = {json.dumps(buckets, ensure_ascii=False)};
let net = null;
let curNodes = [];

function drawBucket(key) {{
  const b = BUCKETS[key] || BUCKETS['all_top'];
  curNodes = b.nodes;
  document.getElementById('statBadge').textContent = `${{b.nodes.length}} node | ${{b.edges.length}} relasi`;
  if (net) {{ net.destroy(); net = null; }}
  net = new vis.Network(
    document.getElementById('network'),
    {{ nodes: new vis.DataSet(b.nodes), edges: new vis.DataSet(b.edges) }},
    {{
      physics: {{ enabled: true, solver: 'forceAtlas2Based', forceAtlas2Based: {{ gravitationalConstant: -55, springLength: 130 }}, stabilization: {{ iterations: 100, fit: true }} }},
      interaction: {{ hover: true, navigationButtons: true }},
      edges: {{ arrows: 'to', smooth: {{ type: 'continuous' }}, font: {{ size: 10, color: '#94a3b8', strokeWidth: 0 }} }},
      nodes: {{ font: {{ color: '#f8fafc', size: 11 }}, borderWidth: 1.5 }}
    }}
  );
  net.on('click', p => {{
    if (!p.nodes.length) return;
    const nd = curNodes.find(x => x.id === p.nodes[0]);
    if (!nd) return;
    document.getElementById('detail').innerHTML = `
      <div style="font-size:15px;font-weight:700;color:#38bdf8;margin-bottom:6px;">${{nd.full_name || nd.label}}</div>
      <div style="font-size:12px;color:#94a3b8;margin-bottom:6px;">Tipe: <span class="badge b-info">${{nd.group}}</span> | Lapisan: <span class="badge b-ok">${{nd.lapisan}}</span> ${{nd.eli_id ? `| ELI: <code>${{nd.eli_id}}</code>` : ''}}</div>
      <div style="font-size:13px;color:#e2e8f0;white-space:pre-wrap;">${{nd.desc || '(Tidak ada deskripsi tambahan)'}}</div>
    `;
  }});
}}

document.getElementById('regFilter').addEventListener('change', e => drawBucket(e.target.value));
document.getElementById('searchBox').addEventListener('input', e => {{
  const q = e.target.value.trim().toLowerCase();
  if (!net || !q) return;
  const hit = curNodes.find(n => (n.full_name || '').toLowerCase().includes(q) || (n.eli_id || '').toLowerCase().includes(q));
  if (hit) {{ net.selectNodes([hit.id]); net.focus(hit.id, {{ scale: 1.2, animation: true }}); }}
}});
drawBucket('all_top');
</script>
"""
    return _nav_head(title, active_key, need_vis=True) + body + COMMON_FOOT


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


def build_2lapis_vs_flat_html(root_dir: Path) -> str:
    """Halaman ringan (pure HTML/CSS) perbandingan skor RAGAS + workflow LightRAG 2-Lapis vs Flat 1-Lapis."""
    from compare_2lapis_vs_flat import compute_comparison

    comp = compute_comparison(root_dir)
    rows = comp["summary"]
    wtl = comp["wtl"]
    gpt_ref = comp.get("gpt54_2lapis_ref")

    avg_df = sum(r["Faithfulness_Delta"] for r in rows) / max(1, len(rows))
    avg_dc = sum(r["Context_Recall_Delta"] for r in rows) / max(1, len(rows))
    avg_da = sum(r["Answer_Correctness_Delta"] for r in rows) / max(1, len(rows))
    wins_total = sum(
        (1 if r["Faithfulness_Delta"] > 0 else 0)
        + (1 if r["Context_Recall_Delta"] > 0 else 0)
        + (1 if r["Answer_Correctness_Delta"] > 0 else 0)
        for r in rows
    )
    cells_total = 3 * len(rows)

    def _bar_pair(v2: float, vf: float) -> str:
        p2 = max(0.0, min(100.0, v2 * 100.0))
        pf = max(0.0, min(100.0, vf * 100.0))
        return (
            f"<div style='display:flex;flex-direction:column;gap:4px;min-width:130px;'>"
            f"<div style='display:flex;align-items:center;gap:6px;font-size:11.5px;'>"
            f"<span style='width:46px;color:#38bdf8;font-weight:700;'>2-Lapis</span>"
            f"<div class='bar-wrap' style='flex:1;'><div class='bar-fill' style='width:{p2:.1f}%;background:#38bdf8;'></div></div>"
            f"<span style='width:44px;text-align:right;font-weight:700;'>{v2:.4f}</span></div>"
            f"<div style='display:flex;align-items:center;gap:6px;font-size:11.5px;'>"
            f"<span style='width:46px;color:#fbbf24;font-weight:600;'>Flat</span>"
            f"<div class='bar-wrap' style='flex:1;'><div class='bar-fill' style='width:{pf:.1f}%;background:#f59e0b;'></div></div>"
            f"<span style='width:44px;text-align:right;color:#cbd5e1;'>{vf:.4f}</span></div>"
            f"</div>"
        )

    score_rows_html = []
    for r in rows:
        badge_note = " <span class='badge b-ok'>Terbaik vs GPT-5.4</span>" if r["Model"] == "gemma4_31b" else ""
        score_rows_html.append(
            f"<tr>"
            f"<td><b>{html.escape(r['Model'])}</b>{badge_note}</td>"
            f"<td>{_bar_pair(r['Faithfulness_2Lapis'], r['Faithfulness_Flat'])}"
            f"<div style='font-size:11px;color:#34d399;margin-top:2px;'>Δ {r['Faithfulness_Delta']:+.4f} ({r['Faithfulness_RelPct']:+.1f}%)</div></td>"
            f"<td>{_bar_pair(r['Context_Recall_2Lapis'], r['Context_Recall_Flat'])}"
            f"<div style='font-size:11px;color:#34d399;margin-top:2px;'>Δ {r['Context_Recall_Delta']:+.4f} ({r['Context_Recall_RelPct']:+.1f}%)</div></td>"
            f"<td>{_bar_pair(r['Answer_Correctness_2Lapis'], r['Answer_Correctness_Flat'])}"
            f"<div style='font-size:11px;color:#34d399;margin-top:2px;'>Δ {r['Answer_Correctness_Delta']:+.4f} ({r['Answer_Correctness_RelPct']:+.1f}%)</div></td>"
            f"</tr>"
        )

    wtl_html = []
    for w in wtl:
        wtl_html.append(
            f"<tr><td><b>{html.escape(w['Model'])}</b></td><td>{html.escape(w['Metric'])}</td>"
            f"<td><span class='badge b-ok'>{w['2Lapis_Win']} soal</span></td>"
            f"<td><span class='badge b-info'>{w['Tie']} soal</span></td>"
            f"<td><span class='badge b-warn'>{w['Flat_Win']} soal</span></td></tr>"
        )

    gpt_note = ""
    if gpt_ref:
        gpt_note = (
            f"<div class='detail-box' style='margin-top:12px;'>"
            f"<b>Catatan Referensi OpenAI GPT-5.4 (khusus 2-Lapis):</b> "
            f"Faithfulness = <b>{gpt_ref['Faithfulness']:.4f}</b> | "
            f"Context Recall = <b>{gpt_ref['Context_Recall']:.4f}</b> | "
            f"Answer Correctness = <b>{gpt_ref['Answer_Correctness']:.4f}</b>. "
            f"Evaluasi Flat untuk GPT-5.4 belum dijalankan karena API key OpenAI tidak aktif; "
            f"berdasarkan uji keselarasan terhadap GPT-5.4, <b>gemma4_31b</b> adalah judge lokal paling akurat &amp; stabil."
            f"</div>"
        )

    body = f"""
<style>
  .wf-col {{ display:flex; flex-direction:column; gap:0; margin-top:12px; }}
  .wf-box {{
    background:#0f172a; border:1.5px solid #334155; border-left:5px solid var(--c, #38bdf8);
    border-radius:10px; padding:11px 14px;
  }}
  .wf-top {{ display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:4px; }}
  .wf-pill {{ font-size:11px; font-weight:700; padding:2px 8px; border-radius:999px; background:var(--c, #38bdf8); color:#0f172a; }}
  .wf-tag {{ font-size:11px; color:#94a3b8; font-weight:600; text-transform:uppercase; }}
  .wf-title {{ font-size:14px; font-weight:700; color:#f8fafc; }}
  .wf-desc {{ font-size:12.5px; color:#cbd5e1; margin-top:3px; line-height:1.45; }}
  .wf-arr {{ text-align:center; padding:5px 0; color:#94a3b8; font-size:12px; font-weight:600; }}
</style>

<h1>Perbandingan LightRAG 2-Lapis Hirarki vs LightRAG Flat (1-Lapis)</h1>
<p class="sub">Hasil eksperimen ablasi pada <b>6 dokumen regulasi yang sama</b>, <b>100 skenario QA yang sama</b>, <b>Gemma 4:12B + BGE-M3</b>, dan <b>prompt kontrol <code>prompt_hukum.py</code> yang identik</b>.</p>

<div class="grid">
  <div class="card"><div class="lbl">Dominasi LightRAG 2-Lapis</div><div class="val" style="color:#34d399;">{wins_total}/{cells_total} Sel</div><div class="lbl">Menang di seluruh 4 judge &times; 3 metrik</div></div>
  <div class="card"><div class="lbl">Rata-rata Kenaikan Faithfulness</div><div class="val">{avg_df:+.4f}</div><div class="lbl">Gemma 4:31B: 0.8884 &rarr; 0.9275</div></div>
  <div class="card"><div class="lbl">Rata-rata Kenaikan Context Recall</div><div class="val">{avg_dc:+.4f}</div><div class="lbl">Gemma 4:31B: +38.8% relatif!</div></div>
  <div class="card"><div class="lbl">Rata-rata Kenaikan Correctness</div><div class="val">{avg_da:+.4f}</div><div class="lbl">Gemma 4:26B: +0.0384 (+7.6%)</div></div>
</div>

<h2>1. Tabel Perbandingan Skor RAGAS (4 Model Judge Lokal)</h2>
<table>
  <thead>
    <tr>
      <th>Model LLM Judge</th>
      <th>Faithfulness</th>
      <th>Context Recall</th>
      <th>Answer Correctness</th>
    </tr>
  </thead>
  <tbody>
    {''.join(score_rows_html)}
  </tbody>
</table>
{gpt_note}

<h2>2. Workflow &amp; Perbedaan Cara Kerja: 2-Lapis Hirarki vs Flat (1-Lapis)</h2>
<div class="split">
  <div class="card">
    <h2 style="margin-top:0;color:#38bdf8;">Alur LightRAG 2-Lapis Hirarki (Dengan Metadata JDIH)</h2>
    <div class="wf-col">
      <div class="wf-box" style="--c:#0284c7;">
        <div class="wf-top"><span class="wf-pill">Tahap 1–2</span><span class="wf-tag">Input &amp; Ekstraksi</span></div>
        <div class="wf-title">Metadata JDIH BPK + Ekstraksi MinerU v4</div>
        <div class="wf-desc">Parsing status berlaku, silsilah perubahan, &amp; <code>url_sumber</code> resmi + ekstraksi teks 6 PDF regulasi.</div>
      </div>
      <div class="wf-arr">&darr; Bangun graf silsilah deterministik</div>
      <div class="wf-box" style="--c:#e11d48;">
        <div class="wf-top"><span class="wf-pill">Tahap 3–4</span><span class="wf-tag">Lapisan 1 &amp; Jangkar</span></div>
        <div class="wf-title">Graf Lapisan 1 + Injeksi Header Jangkar VersiPasal</div>
        <div class="wf-desc">Setiap chunk diberi jangkar eksplisit (mis. <code>Pasal 93 ayat (2) versi UU 45/2009</code>) sebelum masuk LLM.</div>
      </div>
      <div class="wf-arr">&darr; Indexing norma substantif (Gemma 4:12B)</div>
      <div class="wf-box" style="--c:#6366f1;">
        <div class="wf-top"><span class="wf-pill">Tahap 5–6</span><span class="wf-tag">Lapisan 2 &amp; Merging Opsi B</span></div>
        <div class="wf-title">Penautan L1+L2 + Real Chunk Grounding</div>
        <div class="wf-desc">Menautkan Tindak Pidana, Sanksi, &amp; Kewenangan ke VersiPasal Lapisan 1; kontrak <code>source_id</code> 100% sah (0% fallback WEIGHT).</div>
      </div>
      <div class="wf-arr">&darr; Retrieval <code>mode="mix"</code> + <code>prompt_hukum.py</code></div>
      <div class="wf-box" style="--c:#10b981;">
        <div class="wf-top"><span class="wf-pill">Hasil</span><span class="wf-tag">Unggul di 12/12 Metrik</span></div>
        <div class="wf-title">Bukti Tepat Versi + Jawaban Minim Halusinasi</div>
        <div class="wf-desc">Context Recall naik hingga <b>+38.8%</b> &amp; Faithfulness mencapai <b>0.9275–0.9404</b>.</div>
      </div>
    </div>
  </div>

  <div class="card">
    <h2 style="margin-top:0;color:#fbbf24;">Alur LightRAG Flat / 1-Lapis (Korpus Dokumen Saja)</h2>
    <div class="wf-col">
      <div class="wf-box" style="--c:#0284c7;">
        <div class="wf-top"><span class="wf-pill">Tahap 1</span><span class="wf-tag">Input Mentah</span></div>
        <div class="wf-title">6 Dokumen Chunk Mentah MinerU (Tanpa Metadata JDIH)</div>
        <div class="wf-desc">Langsung memakai teks chunk mentah tanpa <code>metadata_regulasi.json</code> maupun status keberlakuan.</div>
      </div>
      <div class="wf-arr">&darr; Tanpa Lapisan 1 &amp; tanpa jangkar VersiPasal</div>
      <div class="wf-box" style="--c:#d97706;">
        <div class="wf-top"><span class="wf-pill">Tahap 2</span><span class="wf-tag">Indexing 1-Lapis</span></div>
        <div class="wf-title">Indexing LightRAG Standar (Gemma 4:12B + BGE-M3)</div>
        <div class="wf-desc">LLM mengekstrak entitas &amp; relasi secara datar tanpa struktur hierarki perubahan antar-UU.</div>
      </div>
      <div class="wf-arr">&darr; Tanpa penautan silsilah perubahan</div>
      <div class="wf-box" style="--c:#ef4444;">
        <div class="wf-top"><span class="wf-pill">Tahap 3</span><span class="wf-tag">Retrieval Datar</span></div>
        <div class="wf-title">Retrieval <code>mode="mix"</code> + <code>prompt_hukum.py</code></div>
        <div class="wf-desc">Pencarian lebih mudah kehilangan konteks perubahan pasal (UU 31/2004 vs UU 45/2009) &amp; relasi lintas-pasal.</div>
      </div>
      <div class="wf-arr">&darr; Evaluasi RAGAS 100 Skenario</div>
      <div class="wf-box" style="--c:#f59e0b;">
        <div class="wf-top"><span class="wf-pill">Hasil</span><span class="wf-tag">Baseline Pembanding</span></div>
        <div class="wf-title">Skor Lebih Rendah di Seluruh Metrik</div>
        <div class="wf-desc">Context Recall turun (<code>0.1874</code> pada Gemma 4:31B) &amp; Faithfulness lebih rendah (<code>0.8884</code>).</div>
      </div>
    </div>
  </div>
</div>

<h2>3. Perbandingan Head-to-Head per Baris (100 Skenario QA)</h2>
<table>
  <thead><tr><th>Model Judge</th><th>Metrik</th><th>2-Lapis Menang</th><th>Seri (Tie)</th><th>Flat Menang</th></tr></thead>
  <tbody>{''.join(wtl_html)}</tbody>
</table>
"""
    return _nav_head("Perbandingan LightRAG 2-Lapis vs Flat", "cmp", need_vis=False) + body + COMMON_FOOT


def build_demo_lightrag_minirag_html() -> str:
    """Visualisasi ringkas, formal, dan padat perbandingan alur proses LightRAG 2-Lapis vs MiniRAG."""
    body = """
<style>
  .flow-col { display:flex; flex-direction:column; align-items:stretch; gap:0; margin-top:12px; }
  .flow-step {
    background:#0f172a;
    border:1.5px solid #334155;
    border-left:5px solid var(--accent, #38bdf8);
    border-radius:10px;
    padding:11px 14px;
    transition:transform .15s ease, border-color .15s ease;
  }
  .flow-step:hover { transform:translateY(-2px); border-color:var(--accent, #38bdf8); }
  .flow-head { display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:4px; }
  .flow-num {
    font-size:11px; font-weight:700; padding:2px 8px; border-radius:999px;
    background:var(--accent, #38bdf8); color:#0f172a; white-space:nowrap;
  }
  .flow-tag { font-size:11px; color:#94a3b8; font-weight:600; text-transform:uppercase; }
  .flow-title { font-size:14px; font-weight:700; color:#f8fafc; line-height:1.35; }
  .flow-desc { font-size:12.5px; color:#cbd5e1; margin-top:3px; line-height:1.45; }
  .flow-arrow { text-align:center; padding:5px 0; color:#94a3b8; font-size:12px; font-weight:600; }
  .flow-split { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
  @media (max-width:600px) { .flow-split { grid-template-columns:1fr; } }
</style>

<h1>Alur Kerja: LightRAG 2-Lapis vs MiniRAG</h1>
<p class="sub">Ringkasan proses pencarian hingga penyusunan jawaban saat sistem menerima pertanyaan hukum (contoh: <i>sanksi pidana bagi kapal asing yang beroperasi di ZEEI tanpa SIPI</i>).</p>

<div class="split">
  <div class="card">
    <h2 style="margin-top:0;color:#38bdf8;">LightRAG 2-Lapis (Berbasis Hierarki Regulasi)</h2>
    <div class="flow-col">
      <div class="flow-step" style="--accent:#0284c7;">
        <div class="flow-head"><span class="flow-num">1</span><span class="flow-tag">Masukan</span></div>
        <div class="flow-title">Pertanyaan &amp; Skenario Kasus</div>
        <div class="flow-desc">Sistem membaca kronologi kasus dan inti pertanyaan secara utuh.</div>
      </div>
      <div class="flow-arrow">&darr;</div>
      <div class="flow-step" style="--accent:#6366f1;">
        <div class="flow-head"><span class="flow-num">2</span><span class="flow-tag">Analisis Kata Kunci</span></div>
        <div class="flow-title">Pemisahan Istilah Khusus &amp; Tema Hukum</div>
        <div class="flow-desc">Mengenali objek kasus (<i>kapal asing, ZEEI, SIPI</i>) sekaligus topik hukumnya (<i>sanksi pidana</i>).</div>
      </div>
      <div class="flow-arrow">&darr;</div>
      <div class="flow-split">
        <div class="flow-step" style="--accent:#e11d48;">
          <div class="flow-head"><span class="flow-num">3a</span><span class="flow-tag">Lapisan 1</span></div>
          <div class="flow-title">Pengecekan Status &amp; Versi UU</div>
          <div class="flow-desc">Memastikan pasal yang dipakai adalah versi terbaru yang masih berlaku (<b>UU 45/2009</b>).</div>
        </div>
        <div class="flow-step" style="--accent:#059669;">
          <div class="flow-head"><span class="flow-num">3b</span><span class="flow-tag">Teks Pasal</span></div>
          <div class="flow-title">Pengambilan Kutipan Resmi</div>
          <div class="flow-desc">Mengambil potongan teks pasal paling relevan secara langsung dan terukur.</div>
        </div>
      </div>
      <div class="flow-arrow">&darr;</div>
      <div class="flow-step" style="--accent:#dc2626;">
        <div class="flow-head"><span class="flow-num">4</span><span class="flow-tag">Lapisan 2</span></div>
        <div class="flow-title">Penelusuran Pidana &amp; Sanksi</div>
        <div class="flow-desc">Menghubungkan pelanggaran dengan pasal larangan dan ancaman hukumannya.</div>
      </div>
      <div class="flow-arrow">&darr;</div>
      <div class="flow-step" style="--accent:#10b981;">
        <div class="flow-head"><span class="flow-num">5</span><span class="flow-tag">Jawaban</span></div>
        <div class="flow-title">Jawaban Hukum Terstruktur &amp; Akurat</div>
        <div class="flow-desc">Menyajikan ringkasan, analisis norma, sanksi, dan dasar hukum resmi berbasis bukti.</div>
      </div>
    </div>
  </div>

  <div class="card">
    <h2 style="margin-top:0;color:#fbbf24;">MiniRAG (Pembanding 1-Lapis Datar)</h2>
    <div class="flow-col">
      <div class="flow-step" style="--accent:#0284c7;">
        <div class="flow-head"><span class="flow-num">1</span><span class="flow-tag">Masukan</span></div>
        <div class="flow-title">Pertanyaan &amp; Skenario Kasus</div>
        <div class="flow-desc">Menerima pertanyaan hukum yang sama.</div>
      </div>
      <div class="flow-arrow">&darr;</div>
      <div class="flow-step" style="--accent:#64748b;">
        <div class="flow-head"><span class="flow-num">2</span><span class="flow-tag">Pencarian Awal</span></div>
        <div class="flow-title">Pencocokan Kata Kunci Tunggal</div>
        <div class="flow-desc">Mencari entitas pada satu basis data datar tanpa pemisahan versi aturan.</div>
      </div>
      <div class="flow-arrow">&darr;</div>
      <div class="flow-step" style="--accent:#d97706;">
        <div class="flow-head"><span class="flow-num">3</span><span class="flow-tag">Graf 1-Lapis</span></div>
        <div class="flow-title">Penelusuran Tanpa Hierarki Perubahan</div>
        <div class="flow-desc">Hubungan perubahan antar-UU tidak terpisah tegas sehingga aturan lama dan baru mudah tercampur.</div>
      </div>
      <div class="flow-arrow">&darr;</div>
      <div class="flow-step" style="--accent:#dc2626;">
        <div class="flow-head"><span class="flow-num">4</span><span class="flow-tag">Kendala Konteks</span></div>
        <div class="flow-title">Konteks Terlalu Panjang (~95 Potongan)</div>
        <div class="flow-desc">Teks bukti mencapai ~38.000 token sehingga melampaui batas kapasitas model lokal.</div>
      </div>
      <div class="flow-arrow">&darr;</div>
      <div class="flow-step" style="--accent:#f59e0b;">
        <div class="flow-head"><span class="flow-num">5</span><span class="flow-tag">Jawaban</span></div>
        <div class="flow-title">Jawaban Rawan Tercampur Informasi</div>
        <div class="flow-desc">Berisiko mengutip pasal yang kurang tepat atau terpotong saat diproses model bahasa.</div>
      </div>
    </div>
  </div>
</div>

<h2>Ringkasan Perbedaan Utama</h2>
<table>
  <thead><tr><th>Aspek</th><th>LightRAG 2-Lapis</th><th>MiniRAG (1-Lapis)</th></tr></thead>
  <tbody>
    <tr><td><b>Struktur Regulasi</b></td><td>Memisahkan silsilah &amp; versi UU (Lapisan 1) dari isi norma (Lapisan 2).</td><td>Seluruh informasi digabung datar dalam satu lapisan.</td></tr>
    <tr><td><b>Ukuran Bukti</b></td><td>Ringkas dan fokus (&le; 7.000 token), langsung muat di model lokal.</td><td>Sangat panjang (~38.000 token), perlu pemotongan konteks tambahan.</td></tr>
    <tr><td><b>Ketepatan Jawaban</b></td><td>Konsisten merujuk pasal terbaru yang berlaku dengan halusinasi sangat rendah.</td><td>Lebih rentan tercampur pasal dari peraturan atau versi lain.</td></tr>
  </tbody>
</table>
"""
    return _nav_head("Alur Kerja: LightRAG 2-Lapis vs MiniRAG", "demo", need_vis=False) + body + COMMON_FOOT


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

    # Simpan file data graf gabungan penuh terpisah (lazy-load agar halaman HTML utama tetap ringan!)
    full_js_name = "graf_gabungan_data.js"
    full_js_path = out_dir / full_js_name
    full_payload = json.dumps({"nodes": nodes, "edges": edges}, ensure_ascii=False)
    full_js_path.write_text(f"window.FULL_GRAPH_DATA = {full_payload};\n", encoding="utf-8")
    print(f"[OK] {full_js_name:<36} -> {full_js_path.stat().st_size / 1024:>6.1f} KB (lazy-load)")

    # Ekspor dataset kecil per-UU (lazy-load) agar halaman graf interaktif super ringan (<30 KB)
    per_uu_meta = export_per_uu_graph_datasets(nodes, edges, out_dir)
    print(f"[OK] Diekspor {len(per_uu_meta)} file dataset kecil per-UU (lazy-load) ke {out_dir}")

    pages = {
        "index.html": build_index_html(nodes, edges, ragas_info),
        "graf_relasi_uu31_uu45.html": build_uu31_uu45_html(per_uu_meta, full_data_js=full_js_name),
        "demo_proses_lightrag_minirag.html": build_demo_lightrag_minirag_html(),
        "perbandingan_2lapis_vs_flat.html": build_2lapis_vs_flat_html(Path(__file__).resolve().parent.parent.parent),
        "graf_eksplorasi_terfilter.html": build_filtered_explorer_html(nodes, edges),
    }
    for fname, content in pages.items():
        fpath = out_dir / fname
        fpath.write_text(content, encoding="utf-8")
        print(f"[OK] {fname:<36} -> {fpath.stat().st_size / 1024:>6.1f} KB")

    print(f"\n[SUKSES] Dashboard HTML ringan siap dibuka di browser: {out_dir / 'index.html'}")


if __name__ == "__main__":
    main()
