#!/usr/bin/env python3
"""
extract_and_chunk_3uu.py
========================
Tahap Pra-Pemrosesan 3 Dokumen Perundangan menggunakan **MinerU v4** untuk
LightRAG 2-Lapis Hirarki V1 (Tugas 4 Pabian):
  1. UU Nomor 31 Tahun 2004 (uu/2004/31 — UU Induk Perikanan)
  2. UU Nomor 45 Tahun 2009 (uu/2009/45 — UU Perubahan Perikanan)
  3. UU Nomor 11 Tahun 2020 (uu/2020/11 — Omnibus Cipta Kerja, KHUSUS Pasal 27 sektor Perikanan)

Pengekstrak Dokumen:
  - 100% menggunakan **MinerU v4** (`mineru-kit` / `mineru` / `magic-pdf`) pada GPU NVIDIA A100
    (atau CPU jika `--device cpu`) untuk menghasilkan artefak layout-aware
    (`content_list.json`, `output.md`, `origin.pdf`) di `hasil/mineru_raw/<slug>/`.
  - Khusus UU Nomor 11 Tahun 2020 (769 halaman), setelah diekstrak oleh MinerU v4,
    otomatis mengisolasi bagian **Pasal 27** (perubahan atas UU Nomor 31 Tahun 2004
    tentang Perikanan) beserta Penjelasan Pasal 27 ke `hasil/teks_md/UU_Nomor_11_Tahun_2020_Pasal27.md`.
  - Melakukan pra-chunking *boundary-aware* (~512 token + 100 overlap) dengan format header
    pasal kanonik yang 100% kompatibel dengan `kepala_chunk.py`.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import tiktoken


DOCS_CONFIG = [
    {
        "id": "uu/2004/31",
        "label": "UU Nomor 31 Tahun 2004",
        "slug": "uu_31_2004",
        "md_name": "UU_Nomor_31_Tahun_2004.md",
        "pdf_candidates": ["UU Nomor 31 Tahun 2004.pdf", "UU_Nomor_31_Tahun_2004.pdf"],
        "pasal_pengubah": None,
        "omnibus_pasal": None,
    },
    {
        "id": "uu/2009/45",
        "label": "UU Nomor 45 Tahun 2009",
        "slug": "uu_45_2009",
        "md_name": "UU_Nomor_45_Tahun_2009.md",
        "pdf_candidates": ["UU Nomor 45 Tahun 2009.pdf", "UU_Nomor_45_Tahun_2009.pdf"],
        "pasal_pengubah": None,
        "omnibus_pasal": None,
    },
    {
        "id": "uu/2020/11",
        "label": "UU Nomor 11 Tahun 2020",
        "slug": "uu_11_2020_pasal27",
        "md_name": "UU_Nomor_11_Tahun_2020_Pasal27.md",
        "pdf_candidates": [
            "UU_Nomor_11_Tahun_2020-compressed.pdf",
            "UU Nomor 11 Tahun 2020.pdf",
            "UU_Nomor_11_Tahun_2020.pdf",
        ],
        "pasal_pengubah": "Pasal 27",
        "omnibus_pasal": 27,
    },
]


def find_mineru_binary() -> str:
    """Mencari executable MinerU v4 di environment Conda aktif atau PATH."""
    py_bin_dir = Path(sys.executable).resolve().parent
    candidates = [
        py_bin_dir / "mineru-kit",
        py_bin_dir / "mineru",
        py_bin_dir / "magic-pdf",
        Path(shutil.which("mineru-kit") or ""),
        Path(shutil.which("mineru") or ""),
        Path(shutil.which("magic-pdf") or ""),
    ]
    for cand in candidates:
        if str(cand) and cand.is_file() and os.access(str(cand), os.X_OK):
            return str(cand)
    raise RuntimeError(
        "Executable MinerU v4 (`mineru` / `mineru-kit` / `magic-pdf`) tidak ditemukan di environment aktif!\n"
        "Pastikan `mineru[core]>=4.0.0` (dan `pymupdf`) terpasang di Conda env `lightrag_env`."
    )


def execute_mineru_v4(pdf_path: Path, output_dir: Path, device: str = "cuda") -> Path:
    """
    Menjalankan ekstraksi PDF menggunakan MinerU v4 untuk menghasilkan
    `output.md`, `content_list.json`, dan `origin.pdf` di `output_dir`.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    target_cl = output_dir / "content_list.json"
    target_md = output_dir / "output.md"

    if target_md.exists() and target_cl.exists():
        print(f"[MINERU SKIP] Artefak MinerU v4 sudah tersedia di: {output_dir}")
        return target_md

    selected_bin = find_mineru_binary()
    bin_name = Path(selected_bin).name.lower()

    sub_env = os.environ.copy()
    sub_env["MINERU_DEVICE_MODE"] = "cuda" if device == "cuda" else "cpu"
    if device == "cuda":
        sub_env["CUDA_VISIBLE_DEVICES"] = os.environ.get("CUDA_VISIBLE_DEVICES", "0")

    print(f"[MINERU v4] Binary : {selected_bin}")
    print(f"[MINERU v4] Input  : {pdf_path}")
    print(f"[MINERU v4] Output : {output_dir} (device={device})")

    if "mineru-kit" in bin_name:
        if not target_cl.exists():
            cmd_json = [
                selected_bin, "parse", str(pdf_path),
                "-o", str(output_dir), "-f", "middle_json", "--pages", "all", "--tier", "standard",
            ]
            subprocess.run(cmd_json, env=sub_env, check=False)
        if not target_md.exists():
            cmd_md = [
                selected_bin, "parse", str(pdf_path),
                "-o", str(output_dir), "-f", "markdown", "--pages", "all", "--tier", "standard",
            ]
            subprocess.run(cmd_md, env=sub_env, check=False)
    else:
        cmd_std = [selected_bin, "-p", str(pdf_path), "-o", str(output_dir), "-m", "auto"]
        res = subprocess.run(cmd_std, env=sub_env, check=False)
        if res.returncode != 0:
            cmd_fallback = [selected_bin, "parse", str(pdf_path), "-o", str(output_dir)]
            subprocess.run(cmd_fallback, env=sub_env, check=False)

    # Kumpulkan output.md & content_list.json dari subdirektori keluaran MinerU v4
    md_files = [f for f in output_dir.rglob("*.md") if f.resolve() != target_md.resolve()]
    cl_files = [f for f in output_dir.rglob("*content_list*.json") if f.resolve() != target_cl.resolve()]
    if not cl_files:
        cl_files = [f for f in output_dir.rglob("*.json") if f.resolve() != target_cl.resolve()]

    if md_files and not target_md.exists():
        shutil.copy2(md_files[0], target_md)
    if cl_files and not target_cl.exists():
        shutil.copy2(cl_files[0], target_cl)
    if pdf_path.exists() and not (output_dir / "origin.pdf").exists():
        shutil.copy2(pdf_path, output_dir / "origin.pdf")

    if not target_md.exists():
        raise FileNotFoundError(
            f"Ekstraksi MinerU v4 selesai tetapi `output.md` tidak ditemukan di {output_dir}. "
            f"Periksa log MinerU di atas."
        )
    return target_md


def clean_mineru_markdown(raw: str) -> str:
    """Membersihkan noise header/footer cetak, link situs, dan catchword dari Markdown hasil MinerU v4."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(?m)^\s*-\s*\d+\s*-\s*$", "", text)
    text = re.sub(r"(?m)^\s*#*\s*PRESIDEN\s+REPUBLIK\s+INDONESIA\s*$", "", text)
    text = re.sub(r"(?im)^.*(?:www\.djpp|peraturan\.bpk\.go\.id|jdih\.setneg|lembaran\s+negara\s+republik\s+indonesia).*$", "", text)
    text = re.sub(r"(?m)^[^\n]{0,70}\.\s*\.\s*\.(?:\*\*)?\s*$", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def isolate_omnibus_pasal(full_md: str, omnibus_pasal: int) -> str:
    """
    Mengisolasi khusus Pasal `omnibus_pasal` (Pasal 27 sektor Perikanan) beserta
    Penjelasannya dari naskah Markdown UU Nomor 11 Tahun 2020 hasil ekstraksi MinerU v4.
    """
    p_num = omnibus_pasal
    next_num = omnibus_pasal + 1

    body_pat = re.compile(
        rf"(?is)((?:#+\s*|\*\*)?Pasal\s+{p_num}(?:\*\*)?\s*\n+.*?Ketentuan\s+dalam\s+Undang-Undang\s+Nomor\s+31\s+Tahun\s+2004.*?)"
        rf"(?=\n+\s*(?:#+\s*|\*\*)?Pasal\s+{next_num}\b|\n+\s*(?:#+\s*|\*\*)?Bagian\s+Ketiga\b|\n+\s*(?:#+\s*|\*\*)?Paragraf\s+3\b)",
    )
    m_body = body_pat.search(full_md)
    if not m_body:
        m_body = re.search(
            rf"(?is)((?:#+\s*|\*\*)?Pasal\s+{p_num}\b[^\n]*\n+.*?31\s+Tahun\s+2004.*?)"
            rf"(?=\n+\s*(?:#+\s*|\*\*)?Pasal\s+{next_num}\b)",
            full_md,
        )
    body_text = m_body.group(1).strip() if m_body else ""
    if not body_text:
        raise RuntimeError(
            f"Gagal mengisolasi Pasal {p_num} (sektor Perikanan) dari hasil MinerU UU 11/2020. "
            f"Periksa format heading pada output.md MinerU."
        )

    penj_text = ""
    m_penj_sec = re.search(r"(?is)\bPENJELASAN\s+ATAS\s+UNDANG-UNDANG\b.*", full_md)
    if m_penj_sec:
        penj_all = m_penj_sec.group(0)
        m_p27 = re.search(
            rf"(?is)((?:#+\s*|\*\*)?Pasal\s+{p_num}\b.*?)(?=\n+\s*(?:#+\s*|\*\*)?Pasal\s+{next_num}\b)",
            penj_all,
        )
        if m_p27:
            penj_text = "\n\nPENJELASAN\n\n" + m_p27.group(1).strip()

    return (body_text + penj_text).strip()


def detect_segment_info(para: str, current_pasal: str, in_penjelasan: bool) -> Tuple[str, bool, Optional[str]]:
    """Mendeteksi pasal aktif, status penjelasan, dan nomor ayat dari satu paragraf."""
    clean_p = re.sub(r"^(?:#+\s*|\*\*)", "", para).strip()
    p_low = clean_p.lower()
    if re.match(r"^penjelasan\b", p_low):
        in_penjelasan = True

    if not in_penjelasan:
        if any(k in p_low for k in ["menimbang", "mengingat", "memutuskan"]) and not re.search(r"pasal\s+\d+", p_low):
            return "Pembukaan", False, None
        m_ins = re.search(r"disisipkan[^\n.]+?(?:yakni|yaitu)\s+Pasal\s+(\d+[A-Z]?)", clean_p, re.I)
        if m_ins:
            return f"Pasal {m_ins.group(1).upper()}", False, None
        m_ubah = re.search(r"(?:Ketentuan\s+(?:ayat\s+\(\w+\)\s+)?|Angka\s+\d+\s+)Pasal\s+(\d+[A-Z]?)", clean_p, re.I)
        if m_ubah:
            return f"Pasal {m_ubah.group(1).upper()}", False, None
        m_head = re.match(r"^Pasal\s+(\d+[A-Z]?)\b", clean_p, re.I)
        if m_head and m_head.group(1).upper() not in {"I", "II", "III"}:
            return f"Pasal {m_head.group(1).upper()}", False, None
    else:
        m_head = re.match(r"^(?:Angka\s+\d+\s+)?Pasal\s+(\d+[A-Z]?)\b", clean_p, re.I)
        if m_head and m_head.group(1).upper() not in {"I", "II", "III"}:
            return f"Penjelasan Pasal {m_head.group(1).upper()}", True, None

    m_ayat = re.match(r"^\((\d+[a-z]?)\)\s+", clean_p)
    ayat = m_ayat.group(1) if m_ayat else None
    return current_pasal, in_penjelasan, ayat


def format_chunk_header(label_uu: str, items: List[Tuple[str, str, Optional[str]]], prev_last_pasal: Optional[str]) -> str:
    """
    Membentuk header yang 100% kompatibel dengan `kepala_chunk.py`:
      "UU Nomor 45 Tahun 2009 | Pasal 93 ayat (1)-(4)"
    """
    seen_order: List[str] = []
    ayats_by_pasal: Dict[str, List[str]] = {}
    for _, p_label, ayat in items:
        if p_label not in seen_order:
            seen_order.append(p_label)
            ayats_by_pasal[p_label] = []
        if ayat and ayat not in ayats_by_pasal[p_label]:
            ayats_by_pasal[p_label].append(ayat)

    parts: List[str] = []
    for idx, p_label in enumerate(seen_order):
        if p_label in ("Pembukaan", "Penjelasan Umum"):
            parts.append(p_label)
            continue
        ayats = ayats_by_pasal[p_label]
        seg = p_label
        if ayats and not p_label.startswith("Penjelasan"):
            if len(ayats) == 1:
                seg += f" ayat ({ayats[0]})"
            else:
                seg += f" ayat ({ayats[0]})-({ayats[-1]})"
        if idx == 0 and prev_last_pasal == p_label:
            seg += " (lanjutan)"
        parts.append(seg)

    body = ", ".join(parts) if parts else "Pembukaan"
    return f"{label_uu} | {body}"


def chunk_document(
    md_text: str,
    sumber_id: str,
    label_uu: str,
    chunk_size: int = 512,
    overlap: int = 100,
) -> List[Dict]:
    """Memecah teks Markdown MinerU v4 menjadi chunk ~512 token ber-header pasal kompatibel `kepala_chunk.py`."""
    enc = tiktoken.get_encoding("cl100k_base")
    paragraphs = [p.strip() for p in md_text.split("\n\n") if p.strip()]

    chunks: List[Dict] = []
    curr_items: List[Tuple[str, str, Optional[str]]] = []
    curr_tokens = 0
    current_pasal = "Pembukaan"
    in_penjelasan = False
    prev_last_pasal: Optional[str] = None
    effective_limit = chunk_size - 24  # cadangan header

    def flush_chunk():
        nonlocal prev_last_pasal
        if not curr_items:
            return
        header = format_chunk_header(label_uu, curr_items, prev_last_pasal)
        body = "\n\n".join(x[0] for x in curr_items)
        full_content = f"{header}\n{body}"
        cid = f"{sumber_id}/chunk/{len(chunks) + 1:04d}"
        chunks.append(
            {
                "chunk_id": cid,
                "sumber_id": sumber_id,
                "tokens": len(enc.encode(full_content)),
                "pasal_ref": curr_items[0][1],
                "content": full_content,
            }
        )
        prev_last_pasal = curr_items[-1][1]

    def build_overlap(items: List[Tuple[str, str, Optional[str]]]) -> Tuple[List[Tuple[str, str, Optional[str]]], int]:
        ov: List[Tuple[str, str, Optional[str]]] = []
        ov_toks = 0
        for item in reversed(items):
            t = len(enc.encode(item[0]))
            if ov_toks + t <= overlap:
                ov.insert(0, item)
                ov_toks += t
            else:
                break
        return ov, ov_toks

    for p in paragraphs:
        current_pasal, in_penjelasan, ayat = detect_segment_info(p, current_pasal, in_penjelasan)
        p_tokens = len(enc.encode(p))
        units = re.split(r"(?<=[.;])\s+", p) if p_tokens > 420 else [p]
        for u in units:
            u = u.strip()
            if not u:
                continue
            u_tok = len(enc.encode(u))
            if curr_tokens + u_tok > effective_limit and curr_items:
                flush_chunk()
                curr_items, curr_tokens = build_overlap(curr_items)
            curr_items.append((u, current_pasal, ayat))
            curr_tokens += u_tok

    flush_chunk()
    return chunks


def main():
    ap = argparse.ArgumentParser(description="Ekstraksi MinerU v4 & Chunking 3 UU Perikanan (LightRAG 2-Lapis V1)")
    ap.add_argument("--input-dir", default="../input", help="Folder berisi 3 file PDF regulasi")
    ap.add_argument("--mineru-dir", default="../hasil/mineru_raw", help="Folder output mentah MinerU v4 (content_list.json & output.md)")
    ap.add_argument("--out-md-dir", default="../hasil/teks_md", help="Folder output teks Markdown bersih untuk Lapisan 1")
    ap.add_argument("--out-chunk-dir", default="../hasil/chunks_mentah", help="Folder output JSON chunks mentah")
    ap.add_argument("--device", default="cuda", choices=["cuda", "cpu"], help="Device untuk MinerU v4 (default: cuda)")
    ap.add_argument("--chunk-size", type=int, default=512)
    ap.add_argument("--overlap", type=int, default=100)
    ap.add_argument("--force-extract", action="store_true", help="Jalankan ulang MinerU v4 meski output.md sudah ada")
    args = ap.parse_args()

    script_dir = Path(__file__).resolve().parent
    in_dir = (script_dir / args.input_dir).resolve()
    mineru_root = (script_dir / args.mineru_dir).resolve()
    md_dir = (script_dir / args.out_md_dir).resolve()
    chunk_dir = (script_dir / args.out_chunk_dir).resolve()
    mineru_root.mkdir(parents=True, exist_ok=True)
    md_dir.mkdir(parents=True, exist_ok=True)
    chunk_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 72)
    print("EKSTRAKSI MINERU v4 & CHUNKING 3 UU PERIKANAN (LIGHTRAG 2-LAPIS V1)")
    print(f"Input PDF Dir   : {in_dir}")
    print(f"MinerU Raw Dir  : {mineru_root} (device={args.device})")
    print(f"Output MD Dir   : {md_dir}")
    print(f"Output Chunks   : {chunk_dir}")
    print("=" * 72)

    for cfg in DOCS_CONFIG:
        md_path = md_dir / cfg["md_name"]
        doc_mineru_dir = mineru_root / cfg["slug"]

        if md_path.exists() and not args.force_extract:
            print(f"[SKIP] Memakai Markdown bersih yang sudah ada: {md_path.name}")
            md_text = md_path.read_text(encoding="utf-8")
        else:
            pdf_path = next((in_dir / cand for cand in cfg["pdf_candidates"] if (in_dir / cand).exists()), None)
            if pdf_path is None:
                raise FileNotFoundError(
                    f"PDF untuk {cfg['label']} tidak ditemukan di {in_dir} (dicari: {cfg['pdf_candidates']})"
                )
            if args.force_extract and doc_mineru_dir.exists():
                shutil.rmtree(doc_mineru_dir)
            raw_md_path = execute_mineru_v4(pdf_path, doc_mineru_dir, device=args.device)
            raw_md = clean_mineru_markdown(raw_md_path.read_text(encoding="utf-8"))
            if cfg["omnibus_pasal"] is not None:
                md_text = isolate_omnibus_pasal(raw_md, cfg["omnibus_pasal"])
            else:
                md_text = raw_md
            md_path.write_text(md_text, encoding="utf-8")

        chunks = chunk_document(
            md_text=md_text,
            sumber_id=cfg["id"],
            label_uu=cfg["label"],
            chunk_size=args.chunk_size,
            overlap=args.overlap,
        )
        chunk_out = chunk_dir / f"chunks_{cfg['slug']}.json"
        chunk_out.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")
        avg_tok = sum(c["tokens"] for c in chunks) / max(1, len(chunks))
        print(
            f"[OK] {cfg['label']:<24} | MD: {len(md_text):>7,} char | "
            f"Chunks: {len(chunks):>3} (avg {avg_tok:.1f} tok) -> {chunk_out.name}"
        )

    print("=" * 72)
    print("[SELESAI] Ekstraksi MinerU v4 & pra-chunking 3 dokumen selesai.")


if __name__ == "__main__":
    main()
