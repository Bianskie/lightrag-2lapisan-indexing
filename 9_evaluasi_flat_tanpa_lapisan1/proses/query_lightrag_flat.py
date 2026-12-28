#!/usr/bin/env python3
"""
query_lightrag_flat.py
======================
Engine Batch Query LightRAG Flat / 1-Lapis (TANPA Lapisan 1 & TANPA Metadata JDIH)
untuk 100 Pertanyaan Skenario Hukum Perikanan.

Fitur Utama:
  - Membaca 100 baris (`ID_QA`, `Question`, `Background_Scenario`, `Ground_Truth`)
    dari `7_query_dan_evaluasi/input/scenario_perikanan_qa_input.csv`.
  - Menggunakan storage Flat murni (`8_indexing_flat_tanpa_lapisan1/hasil/storage_lightrag_flat/`)
    TANPA menyuntikkan skema/prompt Lapisan 1-2.
  - Menggunakan parameter retrieval (`PARAM_QUERY_HUKUM`: mode="mix", top_k=6,
    chunk_top_k=25, max_total_tokens=7000) dan prompt generasi yang 100% IDENTIK
    (`prompt_hukum.py`: `REGULASI_SYSTEM_PROMPT` + `build_chat_user_prompt`, format 4 bagian)
    dengan LightRAG 2-Lapis (`hasil_3`), sehingga perbandingan Flat vs 2-Lapis 100% adil.
  - Menghasilkan CSV dengan 7 kolom lengkap siap RAGAS:
    `ID_QA`, `Question`, `Background_Scenario`, `Combined_Query`, `Ground_Truth`, `Answer`, `Context`
    beserta auto-resume per baris.
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import numpy as np
import pandas as pd
from lightrag import LightRAG, QueryParam
from lightrag.llm.ollama import ollama_embed
from lightrag.utils import EmbeddingFunc
from tqdm import tqdm

_SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str((_SCRIPT_DIR / "../../7_query_dan_evaluasi/proses").resolve()))
from prompt_hukum import REGULASI_SYSTEM_PROMPT, build_chat_user_prompt


LLM_MODEL = os.getenv("LLM_MODEL", "gemma4:12b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3:latest")
NUM_CTX = int(os.getenv("NUM_CTX", "14336"))
NUM_PREDICT = int(os.getenv("NUM_PREDICT", "2048"))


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
        },
        "messages": messages,
    }

    async with httpx.AsyncClient(timeout=240.0) as client:
        last_err = None
        for attempt in range(1, 6):
            try:
                resp = await client.post(f"{host}/api/chat", json=payload)
                resp.raise_for_status()
                return resp.json().get("message", {}).get("content", "")
            except Exception as e:
                last_err = e
                wait_s = attempt * 5
                print(f"[RETRY LLM {attempt}/5] Menunggu {wait_s}s: {e}", flush=True)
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
            print(f"[RETRY EMBED {attempt}/5] Menunggu {wait_s}s: {e}", flush=True)
            await asyncio.sleep(wait_s)
    raise last_err


def combine_scenario_question(scenario: str, question: str) -> str:
    sc = (scenario or "").strip()
    q = (question or "").strip()
    if sc and q:
        return f"Skenario Kasus:\n{sc}\n\nPertanyaan:\n{q}"
    return q or sc


async def generate_with_prompt_hukum(question: str, scenario: str, raw_context: str) -> str:
    """Bangkitkan jawaban terstruktur 4-bagian menggunakan prompt_hukum.py (sama persis dengan 2-Lapis)."""
    retrieved_contexts = [
        {
            "doc_title": "Korpus Regulasi Perikanan & Kemaritiman (LightRAG Flat 1-Lapis)",
            "page": "-",
            "pasal": "Hasil Retrieval LightRAG Flat (Tanpa Lapisan 1)",
            "text": str(raw_context or "").strip(),
        }
    ]
    user_prompt = build_chat_user_prompt(
        query=question or scenario,
        retrieved_contexts=retrieved_contexts,
        background_scenario=scenario if scenario else None,
    )
    return await llm_model_func(prompt=user_prompt, system_prompt=REGULASI_SYSTEM_PROMPT)


async def init_flat_rag(working_dir: Path) -> LightRAG:
    if not working_dir.exists():
        raise FileNotFoundError(
            f"Storage LightRAG Flat tidak ditemukan di: {working_dir}\n"
            f"Jalankan sbatch run_indexing_flat.sbatch terlebih dahulu."
        )
    rag = LightRAG(
        working_dir=str(working_dir),
        llm_model_name=LLM_MODEL,
        llm_model_max_async=1,
        embedding_func_max_async=1,
        llm_model_func=llm_model_func,
        embedding_func=EmbeddingFunc(
            embedding_dim=1024,
            max_token_size=4096,
            func=embedding_func,
        ),
    )
    await rag.initialize_storages()
    return rag


async def run_batch_flat(
    working_dir: Path,
    csv_path: Path,
    output_path: Path,
    param_context: QueryParam,
    max_rows: Optional[int] = None,
    resume: bool = True,
) -> None:
    df_in = pd.read_csv(csv_path)
    if max_rows is not None and max_rows > 0:
        df_in = df_in.head(max_rows)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    results: List[Dict[str, Any]] = []
    start_idx = 0

    if resume and output_path.exists():
        try:
            results = [{str(k): v for k, v in r.items()} for r in pd.read_csv(output_path).to_dict("records")]
            start_idx = len(results)
            if start_idx > 0:
                print(f"[RESUME] Melanjutkan batch query Flat dari baris ke-{start_idx}/{len(df_in)}")
        except Exception as e:
            print(f"[INFO] Memulai dari baris 0 karena gagal baca checkpoint: {e}")
            results, start_idx = [], 0

    rag = await init_flat_rag(working_dir)

    print("=" * 72)
    print("BATCH QUERY LIGHTRAG FLAT (TANPA LAPISAN 1) + prompt_hukum.py")
    print(f"  Storage   : {working_dir}")
    print(f"  Input CSV : {csv_path} ({len(df_in)} baris)")
    print(f"  Output CSV: {output_path}")
    print(f"  LLM / Emb : {LLM_MODEL} (think=False, num_ctx={NUM_CTX}, num_predict={NUM_PREDICT}) / {EMBED_MODEL}")
    print("=" * 72)

    def _clean(val: Any) -> str:
        if val is None or (isinstance(val, float) and np.isnan(val)):
            return ""
        s = str(val).strip()
        return "" if s.lower() == "nan" else s

    for idx in tqdm(range(start_idx, len(df_in)), initial=start_idx, total=len(df_in), desc="LightRAG Flat QA"):
        row = df_in.iloc[idx]
        q_raw = _clean(row.get("Question") if "Question" in row else row.get("question"))
        sc_raw = _clean(row.get("Background_Scenario") if "Background_Scenario" in row else row.get("background_scenario"))
        gt_raw = _clean(
            row.get("Ground_Truth")
            if "Ground_Truth" in row
            else (row.get("ground_truth") if "ground_truth" in row else row.get("reference"))
        )

        full_query = combine_scenario_question(sc_raw, q_raw)

        try:
            ctx_text = await rag.aquery(full_query, param=param_context)
            ans_text = await generate_with_prompt_hukum(
                question=q_raw,
                scenario=sc_raw,
                raw_context=str(ctx_text or ""),
            )
        except Exception as e:
            print(f"[ERROR Row {idx}] Gagal query LightRAG Flat: {e}", flush=True)
            ctx_text = ""
            ans_text = f"[ERROR] {e}"

        results.append(
            {
                "ID_QA": int(row["ID_QA"]) if "ID_QA" in row and pd.notna(row["ID_QA"]) else idx,
                "Question": q_raw,
                "Background_Scenario": sc_raw,
                "Combined_Query": full_query,
                "Ground_Truth": gt_raw,
                "Answer": str(ans_text or "").strip(),
                "Context": str(ctx_text or "").strip(),
            }
        )
        pd.DataFrame(results).to_csv(output_path, index=False, encoding="utf-8")
        print(
            f"[OK {idx + 1}/{len(df_in)}] ID_QA={results[-1]['ID_QA']} | "
            f"Answer={len(results[-1]['Answer'])} chars | Context={len(results[-1]['Context'])} chars",
            flush=True,
        )

    print("=" * 72)
    print(f"[SUKSES] {len(results)} jawaban LightRAG Flat tersimpan di: {output_path}")
    print("Kolom: ID_QA, Question, Background_Scenario, Combined_Query, Ground_Truth, Answer, Context")
    print("=" * 72)


def main() -> None:
    ap = argparse.ArgumentParser(description="Batch Query LightRAG Flat (Tanpa Lapisan 1) + prompt_hukum.py")
    ap.add_argument("--working-dir", default="8_indexing_flat_tanpa_lapisan1/hasil/storage_lightrag_flat")
    ap.add_argument("--csv", default="7_query_dan_evaluasi/input/scenario_perikanan_qa_input.csv")
    ap.add_argument("--output", default="9_evaluasi_flat_tanpa_lapisan1/hasil_query/hasil_query_lightrag_flat.csv")
    ap.add_argument("--mode", default="mix", choices=["mix", "hybrid", "local", "global", "naive"])
    ap.add_argument("--top-k", type=int, default=6)
    ap.add_argument("--chunk-top-k", type=int, default=25)
    ap.add_argument("--max-entity-tokens", type=int, default=1500)
    ap.add_argument("--max-relation-tokens", type=int, default=1500)
    ap.add_argument("--max-total-tokens", type=int, default=7000)
    ap.add_argument("--max-rows", type=int, default=None)
    ap.add_argument("--no-resume", action="store_true")
    args = ap.parse_args()

    param_ctx = QueryParam(
        mode=args.mode,
        top_k=args.top_k,
        chunk_top_k=args.chunk_top_k,
        max_entity_tokens=args.max_entity_tokens,
        max_relation_tokens=args.max_relation_tokens,
        max_total_tokens=args.max_total_tokens,
        enable_rerank=False,
        only_need_context=True,
    )

    asyncio.run(
        run_batch_flat(
            working_dir=Path(args.working_dir).resolve(),
            csv_path=Path(args.csv).resolve(),
            output_path=Path(args.output).resolve(),
            param_context=param_ctx,
            max_rows=args.max_rows,
            resume=not args.no_resume,
        )
    )


if __name__ == "__main__":
    main()
