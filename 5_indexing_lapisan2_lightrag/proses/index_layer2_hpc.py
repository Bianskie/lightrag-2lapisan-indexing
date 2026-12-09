#!/usr/bin/env python3
"""
index_layer2_hpc.py
===================
Engine Indexing LightRAG Lapisan 2 (Gemma 4:12B `think: false` + BGE-M3) untuk
Arsitektur Knowledge Graph 2-Lapis Hirarki — 6 Dokumen Korpus Aktif (Tanpa UU 11/2020):
  1. UU Nomor 31 Tahun 2004 (uu/2004/31 — Induk UU Perikanan)
  2. UU Nomor 45 Tahun 2009 (uu/2009/45 — Perubahan atas UU 31/2004)
  3. Permen KP Nomor PER.05/MEN/2005 (permen-kp/2005/5 — Tindakan Karantina Ikan)
  4. Permen KKP Nomor 56 Tahun 2016 (permen-kp/2016/56 — Larangan Penangkapan/Pengeluaran Lobster, Kepiting, Rajungan)
  5. UU Darurat Nomor 12 Tahun 1951 (uu-drt/1951/12 — Senjata Api & Bahan Peledak)
  6. UU Nomor 1 Tahun 2023 (uu/2023/1 — Kitab Undang-Undang Hukum Pidana / KUHP)

Fitur Utama:
  - Menggantikan skrip MiniRAG (dan file HTML korup) dengan engine **LightRAG (`lightrag-hku`)**
    murni berbasiskan konfigurasi stabil `pengujian_lightrag/proses/run_lightrag.py` V3.2.0.
  - Direct HTTP Request ke Ollama `/api/chat` dengan `"think": False`, `temperature=0.0`,
    `CONCURRENCY=1`, `NUM_CTX=16384`, `NUM_PREDICT=3072`, dan 5x exponential backoff retry.
  - Menyuntikkan prompt LightRAG 2-Lapis V1 (`prompt_lightrag_layer2_v1.py`) agar LLM hanya
    mengekstrak norma Lapisan 2 yang berjangkar ke VersiPasal Lapisan 1.
  - Membaca 1 atau lebih berkas `chunks_*_berjangkar.json` (otomatis melewati chunk non-substantif
    dengan `lapisan2 == False`).
  - Menghasilkan berkas `chunks_berjangkar_terpetakan.json` yang memetakan `chunk-<md5>` internal
    LightRAG -> `versi_id` Lapisan 1, sehingga `tautkan_layer_hirarki.py` dapat menautkan 100%
    `source_id` LightRAG ke Lapisan 1 tanpa kehilangan jangkar!
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import httpx
import numpy as np
from lightrag import LightRAG
from lightrag.llm.ollama import ollama_embed
from lightrag.utils import EmbeddingFunc, compute_mdhash_id

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from prompt_lightrag_layer2_v1 import ENTITY_TYPES, apply_prompts


LLM_MODEL = os.getenv("LLM_MODEL", "gemma4:12b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3:latest")
CONCURRENCY = int(os.getenv("CONCURRENCY", "1"))
NUM_CTX = int(os.getenv("NUM_CTX", "16384"))
NUM_PREDICT = int(os.getenv("NUM_PREDICT", "3072"))


def _normalize_host(host: str) -> str:
    host = (host or "http://127.0.0.1:11435").strip().rstrip("/")
    if not host.startswith("http://") and not host.startswith("https://"):
        host = f"http://{host}"
    return host


async def llm_model_func(
    prompt: str,
    system_prompt: str = None,
    history_messages: list = None,
    keyword_extraction: bool = False,
    **kwargs,
) -> str:
    host = _normalize_host(os.getenv("OLLAMA_HOST", "http://127.0.0.1:11435"))
    messages: List[Dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    for h in (history_messages or []):
        if isinstance(h, dict) and "role" in h and "content" in h:
            messages.append({"role": h["role"], "content": h["content"]})
    if prompt:
        messages.append({"role": "user", "content": prompt})

    payload: Dict[str, Any] = {
        "model": LLM_MODEL,
        "think": False,
        "stream": False,
        "options": {
            "temperature": 0.0,
            "num_ctx": NUM_CTX,
            "num_predict": NUM_PREDICT,
            "top_p": 0.9,
        },
        "messages": messages,
    }

    async with httpx.AsyncClient(timeout=300.0) as client:
        last_err = None
        for attempt in range(1, 6):
            try:
                resp = await client.post(f"{host}/api/chat", json=payload)
                resp.raise_for_status()
                data = resp.json()
                return data.get("message", {}).get("content", "")
            except Exception as e:
                last_err = e
                wait_s = attempt * 5
                print(
                    f"[RETRY LLM {attempt}/5] Menunggu {wait_s}s setelah error Ollama ({LLM_MODEL}): {e}",
                    flush=True,
                )
                await asyncio.sleep(wait_s)
        raise last_err


async def embedding_func(texts: List[str]) -> np.ndarray:
    host = _normalize_host(os.getenv("OLLAMA_HOST", "http://127.0.0.1:11435"))
    last_err = None
    for attempt in range(1, 6):
        try:
            return await ollama_embed(
                texts,
                embed_model=EMBED_MODEL,
                host=host,
            )
        except Exception as e:
            last_err = e
            wait_s = attempt * 5
            print(
                f"[RETRY EMBED {attempt}/5] Menunggu {wait_s}s setelah error Ollama ({EMBED_MODEL}): {e}",
                flush=True,
            )
            await asyncio.sleep(wait_s)
    raise last_err


def load_anchored_chunks(chunk_files: List[str]) -> List[Dict[str, Any]]:
    """Memuat seluruh chunk berjangkar dari dokumen korpus dan menyaring hanya `lapisan2 == True`."""
    selected: List[Dict[str, Any]] = []
    skipped = 0
    for cf in chunk_files:
        p = Path(cf)
        if not p.exists():
            raise FileNotFoundError(f"File chunk berjangkar tidak ditemukan: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
        for item in data:
            if not isinstance(item, dict):
                continue
            if not item.get("lapisan2", True):
                skipped += 1
                continue
            txt = (item.get("content") or "").strip()
            if not txt:
                skipped += 1
                continue
            selected.append(item)
    print(f"[INFO] Total chunk berjangkar dimuat: {len(selected)} (dilewati non-normatif: {skipped})")
    return selected


def export_mapped_chunks_for_linker(
    selected_chunks: List[Dict[str, Any]],
    working_dir: Path,
    mapped_out_path: Path,
) -> None:
    """
    Membangun file JSON gabungan chunk berjangkar yang juga menyertakan ID internal LightRAG
    (`chunk-<md5>`) dari `kv_store_text_chunks.json`, agar `tautkan_layer_hirarki.py` dapat
    mencocokkan `source_id` node LightRAG ke `versi_id` Lapisan 1 secara akurat 100%.
    """
    mapped_records: List[Dict[str, Any]] = list(selected_chunks)
    seen_ids = {c.get("chunk_id") for c in mapped_records}

    # 1. Pemetaan langsung berdasarkan MD5 hash konten (standar LightRAG)
    for c in selected_chunks:
        lr_id = compute_mdhash_id(c["content"].strip(), prefix="chunk-")
        if lr_id not in seen_ids:
            rec = dict(c)
            rec["orig_chunk_id"] = c.get("chunk_id")
            rec["chunk_id"] = lr_id
            mapped_records.append(rec)
            seen_ids.add(lr_id)

    # 2. Pemetaan tambahan dari kv_store_text_chunks.json aktual LightRAG (jika LightRAG memodifikasi spasi)
    kv_chunks_path = working_dir / "kv_store_text_chunks.json"
    if kv_chunks_path.exists():
        kv_chunks = json.loads(kv_chunks_path.read_text(encoding="utf-8"))
        # Indeks berdasarkan file_path yang kita kirim saat ainsert (memuat orig_chunk_id)
        by_orig_id = {}
        for c in selected_chunks:
            cid = str(c.get("chunk_id"))
            by_orig_id[cid] = c
            by_orig_id[cid.replace("/", "_")] = c
        for lr_cid, kv_val in kv_chunks.items():
            if lr_cid in seen_ids or not isinstance(kv_val, dict):
                continue
            fp = str(kv_val.get("file_path") or "")
            matched = None
            if "#" in fp:
                cand = fp.split("#", 1)[1].strip()
                matched = by_orig_id.get(cand)
            if matched is None:
                kv_content = str(kv_val.get("content") or "")[:120].strip()
                for c in selected_chunks:
                    if kv_content and kv_content in c["content"]:
                        matched = c
                        break
            if matched is not None:
                rec = dict(matched)
                rec["orig_chunk_id"] = matched.get("chunk_id")
                rec["chunk_id"] = lr_cid
                mapped_records.append(rec)
                seen_ids.add(lr_cid)

    mapped_out_path.parent.mkdir(parents=True, exist_ok=True)
    mapped_out_path.write_text(json.dumps(mapped_records, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[OK] Peta chunk berjangkar LightRAG tersimpan di: {mapped_out_path} ({len(mapped_records)} entri)")


async def run_indexing(
    chunk_files: List[str],
    working_dir: str,
    mapped_chunks_out: str,
) -> None:
    wdir = Path(working_dir).resolve()
    wdir.mkdir(parents=True, exist_ok=True)

    selected_chunks = load_anchored_chunks(chunk_files)
    if not selected_chunks:
        raise RuntimeError("Tidak ada chunk berjangkar dengan lapisan2=True untuk diindeks!")

    addon_params = apply_prompts({"entity_types": ENTITY_TYPES})

    rag = LightRAG(
        working_dir=str(wdir),
        llm_model_name=LLM_MODEL,
        chunk_token_size=1024,          # > 512 token agar chunk berjangkar TIDAK dipotong ulang oleh LightRAG
        chunk_overlap_token_size=0,     # Overlap sudah ditangani saat pra-chunking
        llm_model_max_async=CONCURRENCY,
        embedding_func_max_async=1,
        embedding_batch_num=16,
        entity_extract_max_gleaning=0,
        llm_model_func=llm_model_func,
        addon_params=addon_params,
        embedding_func=EmbeddingFunc(
            embedding_dim=1024,
            max_token_size=4096,
            func=embedding_func,
        ),
    )

    await rag.initialize_storages()

    contents = [c["content"].strip() for c in selected_chunks]
    file_paths = [
        f"{c.get('peraturan_id', 'uu')}#{c.get('chunk_id', f'chunk-{idx+1:04d}')}".replace("/", "_")
        for idx, c in enumerate(selected_chunks)
    ]

    print("=" * 72)
    print("MEMULAI INDEXING LIGHTRAG LAPISAN 2 (2-LAPIS HIRARKI — GEMMA 4:12B)")
    print(f"  Working Dir   : {wdir}")
    print(f"  Model LLM     : {LLM_MODEL} (think=False) | Embed: {EMBED_MODEL}")
    print(f"  Context Window: NUM_CTX={NUM_CTX} | NUM_PREDICT={NUM_PREDICT} | CONCURRENCY={CONCURRENCY}")
    print(f"  Total Chunks  : {len(contents)} chunk berjangkar dari {len(chunk_files)} dokumen")
    print("=" * 72)

    await rag.ainsert(contents, file_paths=file_paths)

    export_mapped_chunks_for_linker(
        selected_chunks=selected_chunks,
        working_dir=wdir,
        mapped_out_path=Path(mapped_chunks_out).resolve(),
    )
    print("[SUKSES] INDEXING LIGHTRAG LAPISAN 2 SELESAI 100%!")


def main() -> None:
    ap = argparse.ArgumentParser(description="Engine Indexing LightRAG Lapisan 2 (6 Dokumen Korpus — LightRAG 2-Lapis)")
    ap.add_argument(
        "--chunks",
        action="append",
        required=True,
        help="Path file JSON chunk berjangkar dari kepala_chunk.py (boleh diulang untuk seluruh dokumen korpus).",
    )
    ap.add_argument(
        "--working-dir",
        default="../hasil/storage_lightrag_lapisan2",
        help="Folder output storage LightRAG Lapisan 2 (default: ../hasil/storage_lightrag_lapisan2).",
    )
    ap.add_argument(
        "--mapped-chunks-out",
        default="../../4_persiapan_chunk_berjangkar/hasil/chunks_all_6doc_mapped.json",
        help="Output JSON gabungan chunk berjangkar terpetakan ke chunk-<md5> LightRAG untuk tautkan_layer_hirarki.py.",
    )
    args = ap.parse_args()

    asyncio.run(
        run_indexing(
            chunk_files=args.chunks,
            working_dir=args.working_dir,
            mapped_chunks_out=args.mapped_chunks_out,
        )
    )


if __name__ == "__main__":
    main()
