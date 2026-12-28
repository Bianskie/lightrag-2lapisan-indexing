#!/usr/bin/env python3
"""
index_flat_hpc.py
=================
Engine Indexing LightRAG Flat / 1-Lapis (TANPA Lapisan 1 & TANPA Metadata JDIH).

Tujuan (Eksperimen Ablasi — Variabel Pembanding):
  Membandingkan performa LightRAG 2-Lapis Hirarki (dengan Lapisan 1 + Metadata JDIH)
  melawan LightRAG Flat / 1-Lapis murni pada 6 dokumen korpus yang SAMA PERSIS:
    1. UU Nomor 31 Tahun 2004
    2. UU Nomor 45 Tahun 2009
    3. Permen KP Nomor PER.05/MEN/2005
    4. Permen KKP Nomor 56 Tahun 2016
    5. UU Darurat Nomor 12 Tahun 1951
    6. UU Nomor 1 Tahun 2023 (KUHP)

Perbedaan dari 2-Lapis:
  - Membaca chunk mentah langsung dari `2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/`
    (TANPA kepala jangkar VersiPasal dari `kepala_chunk.py`).
  - TIDAK membangun `lapisan1.json`, TIDAK memakai `metadata_regulasi.json`, dan
    TIDAK melakukan penautan/merging Lapisan 1 + Lapisan 2.
  - Menggunakan prompt standar LightRAG + model LLM & embedding yang 100% identik
    (`gemma4:12b` think=False + `bge-m3:latest`).
"""

import argparse
import asyncio
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List

import httpx
import numpy as np
from lightrag import LightRAG
from lightrag.llm.ollama import ollama_embed
from lightrag.utils import EmbeddingFunc


LLM_MODEL = os.getenv("LLM_MODEL", "gemma4:12b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3:latest")
CONCURRENCY = int(os.getenv("CONCURRENCY", "1"))
NUM_CTX = int(os.getenv("NUM_CTX", "16384"))
NUM_PREDICT = int(os.getenv("NUM_PREDICT", "3072"))

DATA_IMAGE_RE = re.compile(r"!\[[^\]]*\]\(data:image/[^)]+\)", re.I)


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
                return resp.json().get("message", {}).get("content", "")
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
            return await ollama_embed(texts, embed_model=EMBED_MODEL, host=host)
        except Exception as e:
            last_err = e
            wait_s = attempt * 5
            print(
                f"[RETRY EMBED {attempt}/5] Menunggu {wait_s}s setelah error Ollama ({EMBED_MODEL}): {e}",
                flush=True,
            )
            await asyncio.sleep(wait_s)
    raise last_err


def load_raw_chunks(chunk_files: List[str]) -> List[str]:
    """Memuat seluruh teks chunk mentah (tanpa jangkar Lapisan 1 & tanpa metadata JDIH)."""
    docs: List[str] = []
    skipped = 0
    for cf in chunk_files:
        p = Path(cf)
        if not p.exists():
            raise FileNotFoundError(f"File chunk mentah tidak ditemukan: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
        for item in data:
            if not isinstance(item, dict):
                continue
            txt = (item.get("content") or item.get("text") or "").strip()
            txt = DATA_IMAGE_RE.sub("", txt).strip()
            if not txt:
                skipped += 1
                continue
            docs.append(txt)
    print(f"[INFO] Total chunk mentah (Flat / tanpa Lapisan 1) dimuat: {len(docs)} (dilewati kosong: {skipped})")
    return docs


async def run_flat_indexing(chunk_files: List[str], working_dir: Path, batch_size: int = 10) -> None:
    working_dir.mkdir(parents=True, exist_ok=True)
    docs = load_raw_chunks(chunk_files)

    print("=" * 72)
    print("INDEXING LIGHTRAG FLAT / 1-LAPIS (KORPUS DOKUMEN SAJA — TANPA LAPISAN 1)")
    print(f"  Storage   : {working_dir}")
    print(f"  LLM / Emb : {LLM_MODEL} (think=False, num_ctx={NUM_CTX}) / {EMBED_MODEL}")
    print(f"  Total Doc : {len(docs)} chunk mentah dari {len(chunk_files)} file")
    print("=" * 72)

    rag = LightRAG(
        working_dir=str(working_dir),
        llm_model_name=LLM_MODEL,
        llm_model_max_async=CONCURRENCY,
        embedding_func_max_async=CONCURRENCY,
        llm_model_func=llm_model_func,
        chunk_token_size=1200,
        chunk_overlap_token_size=100,
        embedding_func=EmbeddingFunc(
            embedding_dim=1024,
            max_token_size=4096,
            func=embedding_func,
        ),
    )
    await rag.initialize_storages()

    # LightRAG otomatis melewati dokumen yang sudah ada di doc_status (auto-resume)
    for start in range(0, len(docs), batch_size):
        batch = docs[start : start + batch_size]
        end = min(start + batch_size, len(docs))
        print(f"[BATCH {start + 1}-{end}/{len(docs)}] Meng-index {len(batch)} chunk mentah...", flush=True)
        await rag.ainsert(batch)

    print("=" * 72)
    print(f"[SELESAI] Indexing LightRAG Flat (Tanpa Lapisan 1) selesai di: {working_dir}")
    print("=" * 72)


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Indexing LightRAG Flat / 1-Lapis (Korpus Dokumen Saja, Tanpa Lapisan 1 & Metadata JDIH)"
    )
    ap.add_argument(
        "--chunks",
        action="append",
        required=True,
        help="Path ke file chunks_*.json mentah (dapat diulang berkali-kali untuk 6 dokumen).",
    )
    ap.add_argument(
        "--working-dir",
        default="8_indexing_flat_tanpa_lapisan1/hasil/storage_lightrag_flat",
        help="Direktori output storage LightRAG Flat.",
    )
    ap.add_argument(
        "--batch-size",
        type=int,
        default=10,
        help="Jumlah chunk per batch ainsert (default: 10).",
    )
    args = ap.parse_args()
    asyncio.run(run_flat_indexing(args.chunks, Path(args.working_dir).resolve(), batch_size=args.batch_size))


if __name__ == "__main__":
    main()
