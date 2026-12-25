#!/usr/bin/env python3
"""
sync_gabungan_to_lightrag.py
============================
Tahap Akhir Pembangunan Index 2-Lapis LightRAG (Tugas 4 Pabian):
  1. Menyalin storage Lapisan 2 (`hasil/storage_lightrag_lapisan2/`) ke storage final
     (`hasil/storage_lightrag_2lapis/`).
  2. Menimpa `graph_chunk_entity_relation.graphml` di storage final dengan
     `hasil/graf_gabungan/gabungan.graphml` (Graf 2-Lapis hasil `tautkan_layer_hirarki.py`).
  3. Melakukan re-indexing vektor (`vdb_entities.json`) untuk seluruh node Lapisan 1
     dari `entitas_baru_embed.json` menggunakan `bge-m3:latest` melalui API internal LightRAG,
     sehingga saat query dijalankan LightRAG dapat me-retrieve node Lapisan 1 (silsilah
     perubahan, versi pasal, masa berlaku, putusan MK) maupun norma Lapisan 2 secara penuh!
"""

import argparse
import asyncio
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import networkx as nx
from lightrag import LightRAG
from lightrag.llm.ollama import ollama_embed
from lightrag.utils import EmbeddingFunc, compute_mdhash_id

_SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPT_DIR))
sys.path.insert(0, str((_SCRIPT_DIR / "../../5_indexing_lapisan2_lightrag/proses").resolve()))
from prompt_lightrag_layer2_v1 import ENTITY_TYPES, apply_prompts


EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3:latest")


def _normalize_host(host: str) -> str:
    host = (host or "http://127.0.0.1:11435").strip().rstrip("/")
    if not host.startswith("http://") and not host.startswith("https://"):
        host = f"http://{host}"
    return host


async def dummy_llm(*args, **kwargs) -> str:
    return ""


async def embedding_func(texts: List[str]) -> np.ndarray:
    host = _normalize_host(os.getenv("OLLAMA_HOST", "http://127.0.0.1:11435"))
    last_err = None
    for attempt in range(1, 6):
        try:
            return await ollama_embed(texts, embed_model=EMBED_MODEL, host=host)
        except Exception as e:
            last_err = e
            wait_s = attempt * 5
            print(f"[RETRY EMBED {attempt}/5] Menunggu {wait_s}s: {e}", flush=True)
            await asyncio.sleep(wait_s)
    raise last_err


async def sync_to_lightrag(
    layer2_storage: Path,
    gabungan_graphml: Path,
    entitas_baru_json: Path,
    final_storage: Path,
) -> None:
    if not layer2_storage.exists():
        raise FileNotFoundError(f"Storage Lapisan 2 tidak ditemukan: {layer2_storage}")
    if not gabungan_graphml.exists():
        raise FileNotFoundError(f"Graf gabungan tidak ditemukan: {gabungan_graphml}")
    if not entitas_baru_json.exists():
        raise FileNotFoundError(f"File entitas_baru_embed.json tidak ditemukan: {entitas_baru_json}")

    # 1. Salin storage Lapisan 2 -> storage final 2-Lapis
    if final_storage.exists():
        shutil.rmtree(final_storage)
    shutil.copytree(layer2_storage, final_storage)

    # 2. Pasang gabungan.graphml ke storage final LightRAG
    target_graphml = final_storage / "graph_chunk_entity_relation.graphml"
    shutil.copy2(gabungan_graphml, target_graphml)
    print(f"[OK] Graf gabungan dipasang ke: {target_graphml}")

    # 2b. Bersihkan cache query lama (mix:query:, hybrid:query:, dll.) tanpa menghapus cache ekstraksi L2
    cache_path = final_storage / "kv_store_llm_response_cache.json"
    if cache_path.is_file():
        try:
            cache_data = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(cache_data, dict):
                removed_keys = [k for k in list(cache_data.keys()) if ":query:" in str(k)]
                for rk in removed_keys:
                    cache_data.pop(rk, None)
                cache_path.write_text(json.dumps(cache_data, ensure_ascii=False), encoding="utf-8")
                print(f"[OK] Cache query lama dibersihkan: {len(removed_keys)} entri dihapus (cache ekstraksi L2 aman).")
        except Exception as e:
            print(f"[PERINGATAN] Gagal membersihkan cache query: {e}")

    # 3. Embed ulang seluruh node Lapisan 1 ke entities_vdb LightRAG (source_id ketat = real chunk_id atau "")
    payload = json.loads(entitas_baru_json.read_text(encoding="utf-8"))
    entitas_l1 = payload.get("entitas", [])
    print(f"[INFO] Memulai re-indexing embedding ({EMBED_MODEL}) untuk {len(entitas_l1)} node Lapisan 1...")

    rag = LightRAG(
        working_dir=str(final_storage),
        llm_model_name="gemma4:12b",
        llm_model_max_async=1,
        embedding_func_max_async=1,
        embedding_batch_num=16,
        llm_model_func=dummy_llm,
        addon_params=apply_prompts({"entity_types": ENTITY_TYPES}),
        embedding_func=EmbeddingFunc(
            embedding_dim=1024,
            max_token_size=4096,
            func=embedding_func,
        ),
    )
    await rag.initialize_storages()

    if entitas_l1:
        data_for_vdb: Dict[str, Dict[str, Any]] = {}
        for item in entitas_l1:
            nama = str(item.get("nama", "")).strip()
            if not nama:
                continue
            desc = str(item.get("description", "")).strip()
            etype = str(item.get("entity_type", "peraturan")).strip()
            clean_sid = str(item.get("source_id", "")).strip()
            vdb_key = compute_mdhash_id(nama, prefix="ent-")
            data_for_vdb[vdb_key] = {
                "entity_name": nama,
                "entity_type": etype,
                "content": f"{nama}\n{desc}".strip(),
                "source_id": clean_sid,
                "file_path": "lapisan1_metadata_jdih",
            }
        await rag.entities_vdb.upsert(data_for_vdb)
        await rag.entities_vdb.index_done_callback()
        print(f"[OK] {len(data_for_vdb)} node Lapisan 1 berhasil di-embed ke vdb_entities.json LightRAG!")

    # 4. HARD PRE-FLIGHT VALIDATION GATE (Kontrak source_id ketat + url_sumber + cache bersih)
    vdb_chunks_path = final_storage / "vdb_chunks.json"
    vdb_chunks_raw = json.loads(vdb_chunks_path.read_text(encoding="utf-8"))
    valid_chunk_ids = {
        str(r.get("__id__") or r.get("id") or "").strip()
        for r in vdb_chunks_raw.get("data", [])
        if isinstance(r, dict)
    }
    valid_chunk_ids.discard("")

    G_final = nx.read_graphml(target_graphml)
    missing_graph = []
    grounded_l1_nodes = 0
    for nid, nd in G_final.nodes(data=True):
        sid = str(nd.get("source_id", "") or "").strip()
        if nd.get("lapisan") in (1, "1") and sid:
            grounded_l1_nodes += 1
        for tok in [t.strip() for t in sid.split("<SEP>") if t.strip()]:
            if tok not in valid_chunk_ids:
                missing_graph.append(("node", nid, tok))
    for u, v, ed in G_final.edges(data=True):
        sid = str(ed.get("source_id", "") or "").strip()
        for tok in [t.strip() for t in sid.split("<SEP>") if t.strip()]:
            if tok not in valid_chunk_ids:
                missing_graph.append(("edge", f"{u}->{v}", tok))

    vdb_ent_raw = json.loads((final_storage / "vdb_entities.json").read_text(encoding="utf-8"))
    missing_vdb = []
    for row in vdb_ent_raw.get("data", []):
        if not isinstance(row, dict):
            continue
        sid = str(row.get("source_id", "") or "").strip()
        for tok in [t.strip() for t in sid.split("<SEP>") if t.strip()]:
            if tok not in valid_chunk_ids:
                missing_vdb.append((row.get("entity_name", "?"), tok))

    raw_graph_txt = target_graphml.read_text(encoding="utf-8")
    bpk_cnt = raw_graph_txt.count("peraturan.bpk.go.id")
    kkp_cnt = raw_graph_txt.count("jdih.kkp.go.id")

    print("=" * 72)
    print("[VALIDATION GATE] Audit Integritas Storage LightRAG 2-Lapis:")
    print(f"  - Chunk sah di vdb_chunks.json           : {len(valid_chunk_ids)}")
    print(f"  - Node Lapisan 1 ter-grounding ke chunk  : {grounded_l1_nodes}")
    print(f"  - source_id ilegal di GraphML            : {len(missing_graph)}")
    print(f"  - source_id ilegal di vdb_entities.json  : {len(missing_vdb)}")
    print(f"  - URL sumber di GraphML (bpk / jdih_kkp) : {bpk_cnt} / {kkp_cnt}")
    print("=" * 72)

    if missing_graph or missing_vdb:
        raise RuntimeError(
            f"[VALIDATION FAILED] Ditemukan source_id di luar vdb_chunks.json! "
            f"GraphML missing={len(missing_graph)} (sample: {missing_graph[:5]}), "
            f"VDB missing={len(missing_vdb)} (sample: {missing_vdb[:5]})."
        )
    if bpk_cnt < 5 or kkp_cnt < 1:
        raise RuntimeError(
            f"[VALIDATION FAILED] URL sumber di GraphML tidak lengkap (bpk={bpk_cnt}, jdih_kkp={kkp_cnt})."
        )

    print("=" * 72)
    print(f"[SUKSES] Storage LightRAG 2-Lapis LOLOS VALIDASI & siap query di: {final_storage}")
    print("=" * 72)


def main() -> None:
    ap = argparse.ArgumentParser(description="Sinkronisasi Graf Gabungan 2-Lapis ke Storage LightRAG")
    ap.add_argument("--layer2-storage", default="../../5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2")
    ap.add_argument("--gabungan-graphml", default="../hasil/graf_gabungan/gabungan.graphml")
    ap.add_argument("--entitas-baru", default="../hasil/graf_gabungan/entitas_baru_embed.json")
    ap.add_argument("--out-storage", default="../hasil/storage_lightrag_2lapis")
    args = ap.parse_args()

    script_dir = Path(__file__).resolve().parent

    def _resolve_path(p_str: str) -> Path:
        p = Path(p_str)
        if p.is_absolute():
            return p
        if not str(p_str).startswith(".."):
            return (Path.cwd() / p).resolve()
        return (script_dir / p).resolve()

    asyncio.run(
        sync_to_lightrag(
            layer2_storage=_resolve_path(args.layer2_storage),
            gabungan_graphml=_resolve_path(args.gabungan_graphml),
            entitas_baru_json=_resolve_path(args.entitas_baru),
            final_storage=_resolve_path(args.out_storage),
        )
    )


if __name__ == "__main__":
    main()
