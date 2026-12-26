#!/usr/bin/env python3
"""
query_lightrag_scenario.py
==========================
Engine Query LightRAG 2-Lapis Hirarki untuk Pertanyaan Skenario (Tugas 5 Pabian).

Mendukung 2 Mode Eksekusi:
  1. Mode Pertanyaan Skenario Tunggal (CLI):
     python query_lightrag_scenario.py \
       --scenario "Seorang nakhoda kapal asing berlayar di ZEEI tanpa SIPI..." \
       --question "Dari pasal mana saja saya bisa dikenai pidana?"

  2. Mode Batch CSV Pertanyaan Skenario (siap disambungkan ke RAGAS nanti):
     python query_lightrag_scenario.py \
       --csv ../input/scenario_perikanan_qa.csv \
       --output ../hasil/hasil_query_lightrag_2lapis.csv
     - Otomatis menggabungkan kolom `Background_Scenario` + `Question` menjadi input query
       (sesuai instruksi pembimbing).
     - Mengambil **Answer** (`rag.aquery`) DAN **Context** (`only_need_context=True`) dengan
       `PARAM_QUERY_HUKUM` terkalibrasi (mode="mix", top_k=6, chunk_top_k=25, max_total_tokens=7000).
     - Menyimpan checkpoint setiap baris selesai (auto-resume jika terputus).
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
sys.path.insert(0, str(_SCRIPT_DIR))
sys.path.insert(0, str((_SCRIPT_DIR / "../../5_indexing_lapisan2_lightrag/proses").resolve()))
from prompt_lightrag_layer2_v1 import ENTITY_TYPES, apply_prompts
from prompt_hukum import REGULASI_SYSTEM_PROMPT, build_chat_user_prompt


LLM_MODEL = os.getenv("LLM_MODEL", "gemma4:12b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3:latest")
NUM_CTX = int(os.getenv("NUM_CTX", "14336"))       # Lega untuk 7000 token konteks + system prompt hukum + 2048 token output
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


def build_query_params(
    mode: str = "mix",
    top_k: int = 6,
    chunk_top_k: int = 25,
    max_entity_tokens: int = 1500,
    max_relation_tokens: int = 1500,
    max_total_tokens: int = 7000,
):
    param_answer = QueryParam(
        mode=mode,
        top_k=top_k,
        chunk_top_k=chunk_top_k,
        max_entity_tokens=max_entity_tokens,
        max_relation_tokens=max_relation_tokens,
        max_total_tokens=max_total_tokens,
        enable_rerank=False,
        only_need_context=False,
    )
    param_context = QueryParam(
        mode=mode,
        top_k=top_k,
        chunk_top_k=chunk_top_k,
        max_entity_tokens=max_entity_tokens,
        max_relation_tokens=max_relation_tokens,
        max_total_tokens=max_total_tokens,
        enable_rerank=False,
        only_need_context=True,
    )
    return param_answer, param_context


def combine_scenario_question(scenario: str, question: str) -> str:
    sc = (scenario or "").strip()
    q = (question or "").strip()
    if sc and q:
        return f"Skenario Kasus:\n{sc}\n\nPertanyaan:\n{q}"
    return q or sc


async def generate_with_prompt_hukum(
    question: str,
    scenario: str,
    raw_context: str,
) -> str:
    """Bangkitkan jawaban hukum terstruktur 4 bagian memakai REGULASI_SYSTEM_PROMPT + bukti retrieval LightRAG."""
    retrieved_contexts = [
        {
            "doc_title": "Korpus Regulasi Perikanan & Kemaritiman (LightRAG 2-Lapis)",
            "page": "-",
            "pasal": "Graf Entitas, Relasi Lapisan 1-2 & Potongan Pasal",
            "text": str(raw_context or "").strip(),
        }
    ]
    user_prompt = build_chat_user_prompt(
        query=question or scenario,
        retrieved_contexts=retrieved_contexts,
        background_scenario=scenario if scenario else None,
    )
    return await llm_model_func(
        prompt=user_prompt,
        system_prompt=REGULASI_SYSTEM_PROMPT,
    )


async def init_rag(working_dir: Path) -> LightRAG:
    if not working_dir.exists():
        raise FileNotFoundError(
            f"Storage LightRAG 2-Lapis tidak ditemukan di: {working_dir}\n"
            f"Pastikan Tahap 1-5 (Lapisan 1 -> Lapisan 2 -> Penautan -> Sync) sudah selesai."
        )
    rag = LightRAG(
        working_dir=str(working_dir),
        llm_model_name=LLM_MODEL,
        llm_model_max_async=1,
        embedding_func_max_async=1,
        llm_model_func=llm_model_func,
        addon_params=apply_prompts({"entity_types": ENTITY_TYPES}),
        embedding_func=EmbeddingFunc(
            embedding_dim=1024,
            max_token_size=4096,
            func=embedding_func,
        ),
    )
    await rag.initialize_storages()
    return rag


async def run_single_query(
    working_dir: Path,
    scenario: str,
    question: str,
    param_answer: QueryParam,
    param_context: QueryParam,
    show_context: bool = False,
    use_prompt_hukum: bool = False,
) -> None:
    rag = await init_rag(working_dir)
    full_prompt = combine_scenario_question(scenario, question)

    print("=" * 72)
    print("[INPUT SKENARIO & PERTANYAAN]")
    print(full_prompt)
    print(f"[PROMPT MODE] {'prompt_hukum.py (SinkronAIR 4-Bagian)' if use_prompt_hukum else 'Default LightRAG'}")
    print("=" * 72)

    ctx = None
    if show_context or use_prompt_hukum:
        ctx = await rag.aquery(full_prompt, param=param_context)
        if show_context:
            print("\n[KONTEKS RETRIEVAL LIGHTRAG 2-LAPIS (RINGKASAN 1500 CHAR)]")
            print(str(ctx)[:1500])
            print("-" * 72)

    if use_prompt_hukum:
        answer = await generate_with_prompt_hukum(question=question, scenario=scenario, raw_context=str(ctx or ""))
    else:
        answer = await rag.aquery(full_prompt, param=param_answer)
    print("\n[JAWABAN CHATBOT LIGHTRAG 2-LAPIS (GEMMA 4:12B)]")
    print(answer)
    print("=" * 72)


async def run_batch_csv(
    working_dir: Path,
    csv_path: Path,
    output_path: Path,
    param_answer: QueryParam,
    param_context: QueryParam,
    max_rows: Optional[int] = None,
    resume: bool = True,
    use_prompt_hukum: bool = False,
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
                print(f"[RESUME] Melanjutkan batch query dari baris ke-{start_idx}/{len(df_in)}")
        except Exception as e:
            print(f"[INFO] Memulai dari baris 0 karena gagal baca checkpoint: {e}")
            results, start_idx = [], 0

    rag = await init_rag(working_dir)

    print("=" * 72)
    print("BATCH QUERY LIGHTRAG 2-LAPIS — SCENARIO QA (TUGAS 5 PABIAN)")
    print(f"  Storage   : {working_dir}")
    print(f"  Input CSV : {csv_path} ({len(df_in)} baris)")
    print(f"  Output CSV: {output_path}")
    print(f"  Prompt    : {'prompt_hukum.py (SinkronAIR 4-Bagian, 1x retrieval)' if use_prompt_hukum else 'Default LightRAG'}")
    print(f"  LLM / Emb : {LLM_MODEL} (think=False, num_ctx={NUM_CTX}, num_predict={NUM_PREDICT}) / {EMBED_MODEL}")
    print("=" * 72)

    def _clean_cell(val: Any) -> str:
        if val is None or (isinstance(val, float) and np.isnan(val)):
            return ""
        s = str(val).strip()
        return "" if s.lower() == "nan" else s

    for idx in tqdm(range(start_idx, len(df_in)), initial=start_idx, total=len(df_in), desc="LightRAG 2-Lapis QA"):
        row = df_in.iloc[idx]
        q_raw = _clean_cell(row.get("Question") if "Question" in row else row.get("question"))
        sc_raw = _clean_cell(row.get("Background_Scenario") if "Background_Scenario" in row else row.get("background_scenario"))
        gt_raw = _clean_cell(
            row.get("Ground_Truth")
            if "Ground_Truth" in row
            else (row.get("ground_truth") if "ground_truth" in row else row.get("reference"))
        )

        full_query = combine_scenario_question(sc_raw, q_raw)

        try:
            ctx_text = await rag.aquery(full_query, param=param_context)
            if use_prompt_hukum:
                ans_text = await generate_with_prompt_hukum(
                    question=q_raw,
                    scenario=sc_raw,
                    raw_context=str(ctx_text or ""),
                )
            else:
                ans_text = await rag.aquery(full_query, param=param_answer)
        except Exception as e:
            print(f"[ERROR Row {idx}] Gagal query LightRAG: {e}", flush=True)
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
    print(f"[SUKSES] {len(results)} jawaban skenario LightRAG 2-Lapis tersimpan di: {output_path}")
    print("File CSV ini memiliki kolom (Question, Background_Scenario, Ground_Truth, Answer, Context)")
    print("sehingga siap langsung disambungkan ke pipeline RAGAS di tahap selanjutnya.")
    print("=" * 72)


def main() -> None:
    ap = argparse.ArgumentParser(description="Query LightRAG 2-Lapis untuk Pertanyaan Skenario (Tugas 5 Pabian)")
    ap.add_argument("--working-dir", default="../../6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis", help="Folder storage LightRAG 2-Lapis")
    ap.add_argument("--csv", default=None, help="Path CSV berisi pertanyaan skenario (Mode Batch)")
    ap.add_argument("--output", default="../hasil/hasil_query_lightrag_2lapis.csv", help="Path CSV output (Mode Batch)")
    ap.add_argument("--scenario", default="", help="Teks latar belakang skenario (Mode Tunggal)")
    ap.add_argument(
        "--question",
        default="Kalau saya nakhoda kapal asing dan beroperasi di ZEEI tanpa SIPI, dari pasal mana saja saya bisa dikenai pidana?",
        help="Pertanyaan skenario (Mode Tunggal)",
    )
    ap.add_argument("--show-context", action="store_true", help="Tampilkan ringkasan konteks retrieval pada Mode Tunggal")
    ap.add_argument("--mode", default="mix", choices=["mix", "hybrid", "local", "global", "naive"])
    ap.add_argument("--top-k", type=int, default=6)
    ap.add_argument("--chunk-top-k", type=int, default=25)
    ap.add_argument("--max-entity-tokens", type=int, default=1500)
    ap.add_argument("--max-relation-tokens", type=int, default=1500)
    ap.add_argument("--max-total-tokens", type=int, default=7000)
    ap.add_argument("--max-rows", type=int, default=None, help="Batasi jumlah baris untuk uji coba (Mode Batch)")
    ap.add_argument("--no-resume", action="store_true", help="Ulangi dari baris ke-0 (Mode Batch)")
    ap.add_argument(
        "--use-prompt-hukum",
        action="store_true",
        help="Gunakan REGULASI_SYSTEM_PROMPT & build_chat_user_prompt dari prompt_hukum.py (1x retrieval + format 4-bagian).",
    )
    args = ap.parse_args()

    script_dir = Path(__file__).resolve().parent

    def _resolve_existing(p_str: str) -> Path:
        p = Path(p_str)
        if p.is_absolute():
            return p
        if p.exists():
            return p.resolve()
        return (script_dir / p).resolve()

    wdir = _resolve_existing(args.working_dir)
    param_ans, param_ctx = build_query_params(
        mode=args.mode,
        top_k=args.top_k,
        chunk_top_k=args.chunk_top_k,
        max_entity_tokens=args.max_entity_tokens,
        max_relation_tokens=args.max_relation_tokens,
        max_total_tokens=args.max_total_tokens,
    )

    if args.csv:
        csv_p = _resolve_existing(args.csv)
        out_p = Path(args.output).resolve()
        asyncio.run(
            run_batch_csv(
                working_dir=wdir,
                csv_path=csv_p,
                output_path=out_p,
                param_answer=param_ans,
                param_context=param_ctx,
                max_rows=args.max_rows,
                resume=not args.no_resume,
                use_prompt_hukum=args.use_prompt_hukum,
            )
        )
    else:
        asyncio.run(
            run_single_query(
                working_dir=wdir,
                scenario=args.scenario,
                question=args.question,
                param_answer=param_ans,
                param_context=param_ctx,
                show_context=args.show_context,
                use_prompt_hukum=args.use_prompt_hukum,
            )
        )


if __name__ == "__main__":
    main()
