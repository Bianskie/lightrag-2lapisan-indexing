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

    # 3. Embed ulang seluruh node Lapisan 1 ke entities_vdb LightRAG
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
            vdb_key = compute_mdhash_id(nama, prefix="ent-")
            data_for_vdb[vdb_key] = {
                "entity_name": nama,
                "entity_type": etype,
                "content": f"{nama}\n{desc}".strip(),
                "source_id": "lapisan1",
                "file_path": "lapisan1_metadata_jdih",
            }
        await rag.entities_vdb.upsert(data_for_vdb)
        await rag.entities_vdb.index_done_callback()
        print(f"[OK] {len(data_for_vdb)} node Lapisan 1 berhasil di-embed ke vdb_entities.json LightRAG!")

    print("=" * 72)
    print(f"[SUKSES] Storage LightRAG 2-Lapis siap digunakan untuk query di: {final_storage}")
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
