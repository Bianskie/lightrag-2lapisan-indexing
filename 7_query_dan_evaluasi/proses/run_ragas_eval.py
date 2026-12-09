#!/usr/bin/env python3
"""
Patch V2.1 untuk run_ragas_eval.py:
- Stabilisasi JSON (num_predict=4096 & dynamic retry)
- Kalibrasi Prompt V2.1 (Sadar OCR + Lintas-Chunk + Premis Skenario)
- Hybrid Verbatim Chunk Retrieval (Exact Pasal/UU + Dense BGE-M3)
- Penggabungan Background_Scenario + Question
"""

from pathlib import Path
import py_compile
import re
import shutil


def resolve_target_file(filename: str = "run_ragas_eval.py") -> Path:
    candidates = [
        Path(__file__).resolve().parent / filename,
        Path.cwd() / filename,
        Path.home() / "task" / "ragas_task" / filename,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        f"File '{filename}' tidak ditemukan di lokasi berikut:\n"
        + "\n".join(f"  - {c}" for c in candidates)
    )


def apply_patch() -> None:
    target_path = resolve_target_file("run_ragas_eval.py")
    backup_path = target_path.with_name(f"{target_path.name}.bak_before_v2_1")

    if not backup_path.exists():
        shutil.copy2(target_path, backup_path)
        print(f"[INFO] Backup dibuat: {backup_path}")
    else:
        print(f"[INFO] Backup sudah ada, dilewati: {backup_path}")

    s = target_path.read_text(encoding="utf-8")

    # 0. Pastikan dependensi tipe & numpy terimpor agar valid di analyzer workspace
    if "import numpy as np" not in s:
        if "import requests" in s:
            s = s.replace("import requests", "import numpy as np\nimport requests", 1)
        else:
            s = "import numpy as np\n" + s

    if "Tuple" not in s:
        if "from typing import " in s:
            s = s.replace("from typing import ", "from typing import Tuple, ", 1)
        else:
            s = "from typing import Tuple\n" + s

    # A. Stabilisasi JSON (num_predict=4096 & dynamic retry)
    if "num_predict: int = 2048," in s:
        s = s.replace("num_predict: int = 2048,", "num_predict: int = 4096,", 1)

    if "current_predict = num_predict" not in s:
        old_init = """    current_ctx = num_ctx
    last_err = None

    for attempt in range(1, max_retries + 1):
        payload: Dict[str, Any] = {"""
        new_init = """    current_ctx = num_ctx
    current_predict = num_predict
    last_err = None

    for attempt in range(1, max_retries + 1):
        cur_temp = 0.0 if attempt == 1 else min(0.3, 0.1 * (attempt - 1))
        payload: Dict[str, Any] = {"""
        assert old_init in s, "Blok init call_llm_json tidak ditemukan!"
        s = s.replace(old_init, new_init, 1)

        old_opt = """            "options": {
                "temperature": 0.0,
                "num_ctx": current_ctx,
                "num_predict": num_predict,
            },"""
        new_opt = """            "options": {
                "temperature": cur_temp,
                "num_ctx": current_ctx,
                "num_predict": current_predict,
            },"""
        assert old_opt in s, "Blok options call_llm_json tidak ditemukan!"
        s = s.replace(old_opt, new_opt, 1)

        old_exc = """            if current_ctx > 12288:
                current_ctx = 12288
            time.sleep(wait_s)"""
        new_exc = """            if "JSON" in str(e):
                current_predict = min(8192, current_predict + 2048)
            elif current_ctx > 12288:
                current_ctx = 12288
            time.sleep(wait_s)"""
        assert old_exc in s, "Blok except call_llm_json tidak ditemukan!"
        s = s.replace(old_exc, new_exc, 1)

    # B. Kalibrasi Prompt V2.1 (Sadar OCR + Lintas-Chunk + Premis Skenario)
    old_gt = """Aturan pemecahan:
- Jika terdapat rujukan gabungan beberapa pasal atau beberapa unsur sanksi dalam satu kalimat, pecahlah menjadi klaim-klaim tunggal yang terpisah agar masing-masing pasal/fakta dapat diperiksa secara akurat terhadap konteks."""
    new_gt = """Aturan pemecahan:
- Jika terdapat rujukan gabungan beberapa pasal atau beberapa unsur sanksi dalam satu kalimat, pecahlah menjadi klaim-klaim tunggal yang terpisah agar masing-masing pasal/fakta dapat diperiksa secara akurat terhadap konteks.
- Pastikan SELURUH kalimat dan setiap nomor pasal/sanksi di JAWABAN ACUAN tercakup ke dalam daftar pernyataan tanpa ada satu pun yang terlewat."""
    if "tanpa ada satu pun yang terlewat" not in s:
        assert old_gt in s, "Blok GT_STATEMENT_GENERATOR_PROMPT tidak ditemukan!"
        s = s.replace(old_gt, new_gt, 1)

    new_faith_prompt = '''FAITHFULNESS_NLI_PROMPT = """Anda adalah evaluator RAGAS yang ketat dan akurat untuk metrik Faithfulness pada domain Hukum Perikanan Indonesia.
Tugas Anda adalah menilai apakah setiap pernyataan (statement) dari jawaban sistem didukung secara EKSPLISIT oleh BUKTI KONTEKS (atau merupakan premis fakta kasus yang tertulis di SKENARIO & PERTANYAAN).

Aturan Penilaian Ketat & Akurat:
1. Berikan verdict: 1 HANYA jika substansi pernyataan hukum didukung secara eksplisit oleh isi BUKTI KONTEKS (termasuk kecocokan nomor Pasal induk, subjek hukum, kewenangan, dan besaran sanksi apabila disebutkan).
2. Fakta Skenario (Premis Kasus): Jika suatu pernyataan semata-mata mengulang atau merujuk fakta kejadian/lokasi/sikap terdakwa yang sudah tertulis eksplisit pada SKENARIO & PERTANYAAN (bukan klaim pasal/hukum), berikan verdict: 1. Namun, SETIAP klaim dasar hukum, nomor pasal, atau sanksi WAJIB didukung secara eksplisit oleh BUKTI KONTEKS.
3. Berikan verdict: 0 jika klaim hukum tidak ditemukan di BUKTI KONTEKS, bertentangan, nomor pasalnya salah/tidak ada, nominal sanksinya keliru, atau berupa opini/praktik hukum/pengetahuan luar yang tidak tertulis di bukti maupun skenario.
4. Lintas-Chunk & Cacat OCR Dokumen UU:
  - Nomor/judul Undang-Undang (mis. UU No. 45 Tahun 2009 atau UU No. 31 Tahun 2004) cukup tercantum pada salah satu chunk atau bagian ENTITIES di BUKTI KONTEKS (tidak wajib diulang di setiap potongan pasal).
  - Jika penomoran ayat (mis. "(1)", "(2)") terpotong akibat cacat OCR dokumen sumber, namun teks ketentuan, Pasal induk, subjek hukum, dan ancaman sanksinya cocok secara eksplisit dengan pernyataan, berikan verdict: 1.
5. Anda boleh menggabungkan informasi dari beberapa chunk berbeda di dalam BUKTI KONTEKS (penalaran multi-hop) selama seluruh unsurnya tertulis.
6. Pada field "reason", tuliskan alasan singkat dan jelas dalam Bahasa Indonesia. Hanya sebutkan `chunk_id` yang benar-benar tercantum pada BUKTI KONTEKS (DILARANG mengarang `chunk_id`).

SKENARIO & PERTANYAAN:
{question}

BUKTI KONTEKS (GABUNGAN DARI SELURUH POTONGAN):
{context}

DAFTAR PERNYATAAN (STATEMENTS):
{statements_json}

Keluarkan HANYA dalam format JSON valid berikut (tanpa teks tambahan):
{{
  "verdicts": [
    {{
      "statement": "<isi pernyataan persis dari daftar>",
      "reason": "<penjelasan mengapa pernyataan ini didukung secara eksplisit atau tidak didukung oleh bukti konteks>",
      "verdict": 1
    }}
  ]
}}"""'''

    s, n_rep = re.subn(
        r'FAITHFULNESS_NLI_PROMPT\s*=\s*""".*?"""',
        lambda _: new_faith_prompt,
        s,
        count=1,
        flags=re.DOTALL,
    )
    assert n_rep == 1, "FAITHFULNESS_NLI_PROMPT tidak ditemukan!"

    new_cr_prompt = '''CONTEXT_RECALL_NLI_PROMPT = """Anda adalah evaluator RAGAS yang ketat dan akurat untuk metrik Context Recall pada domain Hukum Perikanan Indonesia.
Tugas Anda adalah memeriksa apakah setiap pernyataan dari JAWABAN ACUAN (Ground Truth) dapat ditemukan atau diatribusikan secara EKSPLISIT pada BUKTI KONTEKS yang diambil sistem.

Aturan Penilaian Ketat & Akurat:
1. Berikan attributed: 1 HANYA jika informasi pada klaim benar-benar ditemukan secara eksplisit di dalam BUKTI KONTEKS. Jika klaim merujuk nomor Pasal atau nominal sanksi spesifik, bukti harus memuat ketentuan yang bersesuaian secara eksplisit (JANGAN memberi nilai 1 hanya karena kemiripan topik umum atau pengetahuan luar).
2. Berikan attributed: 0 jika klaim, dasar pasalnya, atau narasi praktik hakim/yurisprudensi tidak ditemukan di dalam BUKTI KONTEKS.
3. Lintas-Chunk & Cacat OCR Dokumen UU:
  - Nomor/judul Undang-Undang (mis. UU No. 45 Tahun 2009 atau UU No. 31 Tahun 2004) cukup tercantum pada salah satu chunk atau bagian ENTITIES di BUKTI KONTEKS (tidak wajib diulang di setiap potongan pasal).
  - Jika penomoran ayat (mis. "(1)", "(2)") terpotong akibat cacat OCR dokumen sumber, namun teks ketentuan, Pasal induk, subjek hukum, dan ancaman sanksinya cocok secara eksplisit dengan klaim, berikan attributed: 1.
4. Anda boleh menggabungkan bukti dari beberapa potongan berbeda di dalam BUKTI KONTEKS (multi-hop) selama seluruh unsurnya benar-benar tertulis di bukti.
5. Pada field "reason", berikan alasan yang jelas dalam Bahasa Indonesia dan hanya kutip `chunk_id` yang benar-benar ada di BUKTI KONTEKS.

SKENARIO & PERTANYAAN:
{question}

BUKTI KONTEKS (GABUNGAN DARI SELURUH POTONGAN):
{context}

DAFTAR PERNYATAAN JAWABAN ACUAN (GROUND TRUTH STATEMENTS):
{statements_json}

Keluarkan HANYA dalam format JSON valid berikut (tanpa teks tambahan):
{{
  "classifications": [
    {{
      "statement": "<isi pernyataan acuan persis dari daftar>",
      "reason": "<alasan mengapa klaim ini ditemukan secara eksplisit atau tidak ditemukan di dalam bukti konteks>",
      "attributed": 1
    }}
  ]
}}"""'''

    s, n_rep = re.subn(
        r'CONTEXT_RECALL_NLI_PROMPT\s*=\s*""".*?"""',
        lambda _: new_cr_prompt,
        s,
        count=1,
        flags=re.DOTALL,
    )
    assert n_rep == 1, "CONTEXT_RECALL_NLI_PROMPT tidak ditemukan!"

    # C. Hybrid Verbatim Retrieval
    sec5_marker = "\n# ==============================================================================\n# 5. EVALUATOR 3 METRIK RAGAS PER BARIS"
    i_sec4 = s.find("def extract_evidence_map_reduce(")
    i_sec5 = s.find(sec5_marker)
    assert i_sec4 != -1 and i_sec5 != -1 and i_sec5 > i_sec4, "Penanda extract_evidence_map_reduce tidak ditemukan!"

    i_helper = s.find("def _extract_legal_refs(")
    if i_helper != -1 and i_helper < i_sec4:
        i_sec4 = i_helper

    new_func = r'''def _extract_legal_refs(text: str) -> Dict[str, Any]:
    pasals = sorted(set(
        re.sub(r"\s+", " ", m.strip().lower())
        for m in re.findall(r"Pasal\s+\d+[A-Za-z]?", text, flags=re.I)
    ))
    uu_pairs = sorted(set(
        re.findall(r"(?:UU\s+No\.?|Undang-Undang\s+Nomor)\s*(\d+)\s+Tahun\s+(\d{4})", text, flags=re.I)
    ))
    return {"pasals": pasals, "uu_pairs": uu_pairs}


def _tokenize_simple(text: str) -> set:
    return set(re.findall(r"[a-z0-9]{3,}", text.lower()))


def _embed_texts_batch(
    texts: List[str],
    embed_provider: str = "ollama",
    ollama_host: str = "http://127.0.0.1:11435",
    embed_model: str = "bge-m3:latest",
    batch_size: int = 24,
    timeout: int = 120,
) -> Optional[np.ndarray]:
    if not texts:
        return None
    all_vecs: List[List[float]] = []
    try:
        if embed_provider == "openai":
            api_key = os.environ.get("OPENAI_API_KEY", "").strip()
            if not api_key:
                return None
            for i in range(0, len(texts), batch_size):
                batch = [t[:2500] for t in texts[i : i + batch_size]]
                resp = requests.post(
                    "https://api.openai.com/v1/embeddings",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={"model": embed_model, "input": batch},
                    timeout=timeout,
                )
                resp.raise_for_status()
                embs = [d["embedding"] for d in resp.json()["data"]]
                all_vecs.extend(embs)
        else:
            base_url = ollama_host.rstrip("/")
            if not base_url.startswith("http://") and not base_url.startswith("https://"):
                base_url = f"http://{base_url}"
            url = f"{base_url}/api/embed"
            for i in range(0, len(texts), batch_size):
                batch = [t[:2500] for t in texts[i : i + batch_size]]
                resp = requests.post(
                    url,
                    json={"model": embed_model, "input": batch},
                    timeout=timeout,
                )
                resp.raise_for_status()
                embs = resp.json().get("embeddings")
                if not isinstance(embs, list) or len(embs) != len(batch):
                    return None
                all_vecs.extend(embs)

        mat = np.asarray(all_vecs, dtype=np.float32)
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return mat / norms
    except Exception as e:
        print(f"[WARNING] Hybrid retrieval fallback ke lexical karena error embed ({embed_model}): {e}", flush=True)
        return None


def extract_evidence_map_reduce(
    question: str,
    statements: List[str],
    raw_context: str,
    provider: str,
    model: str,
    ollama_host: str,
    think: Optional[bool],
    num_ctx: int,
    batch_chars: int = 25000,
    overlap_chunks: int = 1,
    max_reduced_chars: int = 24000,
    embed_provider: str = "ollama",
    embed_model: str = "bge-m3:latest",
) -> str:
    """
    Hybrid Verbatim Chunk Retrieval Deterministik (seragam untuk 4 judge):
    - Memisahkan blok -----Entities----- dan -----Sources----- sesuai format input.
    - Memecah chunk utuh verbatim di batas `chunk-<hash>,doc-<hash>` tanpa ringkasan LLM.
    - Menggabungkan exact-match Pasal/UU + dense cosine similarity (`bge-m3:latest`).
    - Mengembalikan potongan chunk verbatim <= budget karakter (default 24K char)
      + entitas relevan agar aman di num_ctx=16384 tanpa kehilangan bukti.
    """
    if not raw_context or not raw_context.strip():
        return "[KONTEKS KOSONG]"

    budget_limit = min(max_reduced_chars, batch_chars) if (batch_chars and batch_chars > 4000) else max_reduced_chars
    if len(raw_context) <= budget_limit:
        return raw_context

    if "-----Sources-----" in raw_context:
        header, sources_part = raw_context.split("-----Sources-----", 1)
        raw_pieces = re.split(r"(?=chunk-[a-f0-9]+,doc-[a-f0-9]+)", sources_part)
        chunks = [
            p.strip()
            for p in raw_pieces
            if p.strip() and re.match(r"^chunk-[a-f0-9]+,doc-[a-f0-9]+", p.strip())
        ]
    else:
        parts = re.split(r"(?=chunk-[a-f0-9]{16,})", raw_context)
        header = parts[0] if parts else ""
        chunks = [p.strip() for p in parts[1:] if p.strip()]

    if not chunks:
        chunks = [c.strip() for c in re.split(r"\n{2,}", raw_context) if c.strip()]
        header = ""

    query_text = (question + "\n" + "\n".join(statements)).strip()
    refs = _extract_legal_refs(query_text)
    q_tokens = _tokenize_simple(query_text)

    sims = np.zeros(len(chunks), dtype=np.float32)
    vecs = _embed_texts_batch(
        [query_text] + chunks,
        embed_provider=embed_provider,
        ollama_host=ollama_host,
        embed_model=embed_model,
    )
    if vecs is not None and len(vecs) == len(chunks) + 1:
        q_vec = vecs[0]
        c_vecs = vecs[1:]
        sims = np.dot(c_vecs, q_vec)
    else:
        for idx, ch in enumerate(chunks):
            ch_tokens = _tokenize_simple(ch)
            sims[idx] = len(q_tokens & ch_tokens) / max(1, len(q_tokens))

    scored = []
    for idx, ch in enumerate(chunks):
        ch_l = ch.lower()
        pasal_hits = sum(
            1 for p in refs["pasals"]
            if re.search(r"\b" + re.escape(p) + r"\b", ch_l)
        )
        uu_hits = sum(
            1 for num, yr in refs["uu_pairs"]
            if re.search(rf"\b{num}\s+tahun\s+{yr}\b", ch_l)
        )
        scored.append((idx, pasal_hits, uu_hits, float(sims[idx]), ch))

    ent_entries = re.findall(r'"""[^"]+""",[0-9.]+,"""[^"]+"""', header)
    ent_scored = []
    for ent in ent_entries:
        e_tok = _tokenize_simple(ent)
        ov = len(q_tokens & e_tok) / max(1, len(q_tokens))
        if ov > 0:
            ent_scored.append((ov, ent))
    ent_scored.sort(key=lambda x: x[0], reverse=True)
    ent_block = ""
    if ent_scored:
        ent_block = "[ENTITIES RELEVAN]\n" + "\n".join(e for _, e in ent_scored[:6])[:1800]

    budget = budget_limit - len(ent_block) - 200
    selected_indices: List[int] = []
    selected_set = set()
    used_chars = 0

    def try_add(candidates: List[Tuple[int, int, int, float, str]], max_take: int) -> None:
        nonlocal used_chars
        taken = 0
        for item in candidates:
            idx, _, _, _, ch = item
            if idx in selected_set:
                continue
            if used_chars + len(ch) + 10 > budget and selected_indices:
                continue
            selected_set.add(idx)
            selected_indices.append(idx)
            used_chars += len(ch) + 10
            taken += 1
            if taken >= max_take:
                break

    tier1 = sorted([x for x in scored if x[1] > 0], key=lambda x: (x[1], x[3]), reverse=True)
    try_add(tier1, 12)

    tier2 = sorted([x for x in scored if x[2] > 0], key=lambda x: (x[2], x[3]), reverse=True)
    try_add(tier2, 2)

    tier3 = sorted(scored, key=lambda x: x[3], reverse=True)
    try_add(tier3, max(0, 16 - len(selected_indices)))

    blocks: List[str] = []
    if ent_block:
        blocks.append(ent_block)
    for idx in sorted(selected_indices):
        blocks.append(chunks[idx])

    return "\n\n".join(blocks)
'''
    s = s[:i_sec4] + new_func + s[i_sec5:]

    # D. Gabungkan Background_Scenario + Question ke seluruh prompt & retrieval
    old_read = """    question = str(row.get("Question") or row.get("question") or "").strip()
    bg_scenario = str(row.get("Background_Scenario") or "").strip()"""
    new_read = """    question = str(row.get("Question") or row.get("question") or "").strip()
    bg_scenario = str(row.get("Background_Scenario") or "").strip()
    if bg_scenario and bg_scenario.lower() != "nan":
        combined_question = f"Latar Belakang Skenario:\\n{bg_scenario}\\n\\nPertanyaan:\\n{question}"
    else:
        combined_question = question"""
    if "combined_question =" not in s:
        assert old_read in s, "Blok baca question/bg_scenario tidak ditemukan!"
        s = s.replace(old_read, new_read, 1)

    for old_sub, new_sub in [
        (
            "STATEMENT_GENERATOR_PROMPT.format(question=question, response=answer)",
            "STATEMENT_GENERATOR_PROMPT.format(question=combined_question, response=answer)",
        ),
        (
            "GT_STATEMENT_GENERATOR_PROMPT.format(question=question, ground_truth=ground_truth)",
            "GT_STATEMENT_GENERATOR_PROMPT.format(question=combined_question, ground_truth=ground_truth)",
        ),
        (
            "    faith_evidence_ctx = extract_evidence_map_reduce(\n        question=question,",
            "    faith_evidence_ctx = extract_evidence_map_reduce(\n        question=combined_question,",
        ),
        (
            "    cr_evidence_ctx = extract_evidence_map_reduce(\n        question=question,",
            "    cr_evidence_ctx = extract_evidence_map_reduce(\n        question=combined_question,",
        ),
        (
            "    nli_json = call_llm_json(\n        FAITHFULNESS_NLI_PROMPT.format(\n            context=faith_evidence_ctx,\n            statements_json=json.dumps(statements, ensure_ascii=False, indent=2),\n        ),",
            "    nli_json = call_llm_json(\n        FAITHFULNESS_NLI_PROMPT.format(\n            question=combined_question,\n            context=faith_evidence_ctx,\n            statements_json=json.dumps(statements, ensure_ascii=False, indent=2),\n        ),",
        ),
        (
            "    cr_json = call_llm_json(\n        CONTEXT_RECALL_NLI_PROMPT.format(\n            question=question,",
            "    cr_json = call_llm_json(\n        CONTEXT_RECALL_NLI_PROMPT.format(\n            question=combined_question,",
        ),
        (
            "    ac_json = call_llm_json(\n        ANSWER_CORRECTNESS_PROMPT.format(\n            question=question,",
            "    ac_json = call_llm_json(\n        ANSWER_CORRECTNESS_PROMPT.format(\n            question=combined_question,",
        ),
    ]:
        if old_sub in s:
            s = s.replace(old_sub, new_sub, 1)

    for row_hdr in [
        '    faith_row = {\n        "ID_QA": id_qa,\n        "question": question,',
        '    recall_row = {\n        "ID_QA": id_qa,\n        "question": question,',
        '    correct_row = {\n        "ID_QA": id_qa,\n        "question": question,',
    ]:
        if row_hdr in s:
            s = s.replace(row_hdr, row_hdr.replace('"question": question,', '"question": combined_question,'), 1)

    old_call_tail = """        batch_chars=batch_chars,
        overlap_chunks=overlap_chunks,
    )"""
    new_call_tail = """        batch_chars=batch_chars,
        overlap_chunks=overlap_chunks,
        embed_provider=embed_provider,
        embed_model=embed_model,
    )"""
    if "embed_model=embed_model,\n    )" not in s:
        assert s.count(old_call_tail) == 2, "Pemanggilan extract_evidence_map_reduce tidak berjumlah 2!"
        s = s.replace(old_call_tail, new_call_tail)

    s = re.sub(
        r'print\("EVALUASI RAGAS SCENARIO-PERIKANAN-QA \([^)]*\)"\)',
        'print("EVALUASI RAGAS SCENARIO-PERIKANAN-QA (ADJUSTED V2.1: BG+Q + HYBRID VERBATIM + UNIFIED BGE-M3)")',
        s,
        count=1,
    )

    target_path.write_text(s, encoding="utf-8")
    print(f"[OK] Patch V2.1 berhasil diterapkan ke: {target_path}")

    py_compile.compile(str(target_path), doraise=True)
    print(f"[OK] Validasi sintaks berhasil: {target_path}")


if __name__ == "__main__":
    apply_patch()