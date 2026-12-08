#!/usr/bin/env python3
"""
extract_and_chunk_3uu.py
========================
Tahap Pra-Pemrosesan 6 Dokumen Perundangan Korpus Aktif menggunakan **MinerU v4 (mode `pipeline` GPU A100)**
untuk LightRAG 2-Lapis Hirarki V1 (tanpa UU 11/2020):
  1. UU Nomor 31 Tahun 2004 (uu/2004/31 — UU Induk Perikanan)
  2. UU Nomor 45 Tahun 2009 (uu/2009/45 — UU Perubahan Perikanan)
  3. Permen KP Nomor PER.05/MEN/2005 (permen-kp/2005/5 — Tindakan Karantina Ikan)
  4. Permen KKP Nomor 56/PERMEN-KP/2016 (permen-kp/2016/56 — Larangan Penangkapan/Pengeluaran Lobster, Kepiting, Rajungan)
  5. UU Darurat Nomor 12 Tahun 1951 (uu-drt/1951/12 — Senjata Api & Bahan Peledak)
  6. UU Nomor 1 Tahun 2023 (uu/2023/1 — Kitab Undang-Undang Hukum Pidana / KUHP)

Alur Ekstraksi:
  1. Setiap dokumen diekstrak oleh **MinerU v4 (`mineru-kit` / `mineru` pada GPU A100)**.
     Jika `hasil/mineru_raw/<slug>` sudah memiliki `output.md` & `content_list.json` (atau `hasil/teks_md/<md_name>`
     sudah tersedia tanpa `--force-extract`), otomatis dilewati (`[SKIP]` / `[MINERU SKIP]`).
  2. Pembersihan noise header/footer cetak & catchword Markdown hasil MinerU v4.
  3. Pra-chunking *boundary-aware* (~512 token + 100 overlap) ber-header pasal kanonik yang
     kompatibel 100% dengan `kepala_chunk.py`.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import tiktoken

try:
    import fitz  # PyMuPDF — dipakai khusus untuk pra-pemotongan halaman PDF omnibus (bukan pengekstrak teks final)
except ImportError:
    fitz = None


# Kata kunci domain kelautan & perikanan untuk pra-pemotongan & penyaringan pasal UU 11/2020
MARITIME_PHRASE_KEYWORDS = [
    "kelautan",
    "perikanan",
    "nelayan",
    "pembudi daya ikan",
    "pembudi daya-ikan",
    "pembudidaya ikan",
    "sumber daya ikan",
    "kapal perikanan",
    "wilayah pengelolaan perikanan",
    "pesisir",
    "pulau-pulau kecil",
    "pengawasan perikanan",
]
MARITIME_ACRONYM_KEYWORDS = ["siup", "sipi", "sikpi", "zeei"]

MARITIME_KEYWORD_RE = re.compile(
    r"(?:"
    + "|".join(re.escape(k) for k in MARITIME_PHRASE_KEYWORDS)
    + r"|"
    + "|".join(rf"\b{re.escape(a)}\b" for a in MARITIME_ACRONYM_KEYWORDS)
    + r")",
    re.IGNORECASE,
)

DOCS_CONFIG = [
    {
        "id": "uu/2004/31",
        "label": "UU Nomor 31 Tahun 2004",
        "slug": "uu_31_2004",
        "md_name": "UU_Nomor_31_Tahun_2004.md",
        "pdf_candidates": [
            "UU Nomor 31 Tahun 2004.pdf",
            "UU_Nomor_31_Tahun_2004.pdf",
            "perikanan/UU Nomor 31 Tahun 2004.pdf",
        ],
        "is_omnibus": False,
    },
    {
        "id": "uu/2009/45",
        "label": "UU Nomor 45 Tahun 2009",
        "slug": "uu_45_2009",
        "md_name": "UU_Nomor_45_Tahun_2009.md",
        "pdf_candidates": [
            "UU Nomor 45 Tahun 2009.pdf",
            "UU_Nomor_45_Tahun_2009.pdf",
            "perikanan/UU Nomor 45 Tahun 2009.pdf",
        ],
        "is_omnibus": False,
    },
    {
        "id": "permen-kp/2005/5",
        "label": "Permen KP Nomor PER.05/MEN/2005",
        "slug": "permen_kp_05_2005",
        "md_name": "Permen_KP_Nomor_05_Tahun_2005.md",
        "pdf_candidates": [
            "perikanan/2005permenkp005.pdf",
            "2005permenkp005.pdf",
        ],
        "is_omnibus": False,
    },
    {
        "id": "permen-kp/2016/56",
        "label": "Permen KKP Nomor 56 Tahun 2016",
        "slug": "permen_kkp_56_2016",
        "md_name": "Permen_KKP_Nomor_56_Tahun_2016.md",
        "pdf_candidates": [
            "perikanan/Permen KKP Nomor 56 Tahun 2016.pdf",
            "Permen KKP Nomor 56 Tahun 2016.pdf",
        ],
        "is_omnibus": False,
    },
    {
        "id": "uu-drt/1951/12",
        "label": "UU Darurat Nomor 12 Tahun 1951",
        "slug": "uu_darurat_12_1951",
        "md_name": "UU_Darurat_Nomor_12_Tahun_1951.md",
        "pdf_candidates": [
            "perikanan/UU Darurat Nomor 12 Tahun 1951.pdf",
            "UU Darurat Nomor 12 Tahun 1951.pdf",
        ],
        "is_omnibus": False,
    },
    {
        "id": "uu/2023/1",
        "label": "UU Nomor 1 Tahun 2023",
        "slug": "uu_1_2023",
        "md_name": "UU_Nomor_1_Tahun_2023.md",
        "pdf_candidates": [
            "perikanan/UU Nomor 1 Tahun 2023.pdf",
            "UU Nomor 1 Tahun 2023.pdf",
        ],
        "is_omnibus": False,
    },
]


def preslice_omnibus_pdf_by_keywords(
    pdf_path: Path,
    sliced_pdf_path: Path,
    buffer_pages: int = 2,
) -> Path:
    """
    Memindai halaman PDF omnibus (UU 11/2020) menggunakan PyMuPDF (`fitz`) untuk mencari
    halaman yang mengandung kata kunci domain kelautan & perikanan, menambahkan buffer
    ±`buffer_pages` halaman di sekitar setiap kecocokan, lalu menyimpannya menjadi PDF
    sementara agar MinerU v4 hanya memproses halaman relevan.
    """
    if fitz is None:
        raise ImportError(
            "PyMuPDF (`fitz`) belum terinstal! Jalankan di env lightrag_env: pip install pymupdf"
        )

    sliced_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    src_doc = fitz.open(str(pdf_path))
    total_pages = len(src_doc)
    matched_pages: List[int] = []

    for idx in range(total_pages):
        txt = src_doc[idx].get_text("text") or ""
        if MARITIME_KEYWORD_RE.search(txt):
            matched_pages.append(idx)

    if not matched_pages:
        src_doc.close()
        raise RuntimeError(
            f"Tidak ditemukan satu pun halaman yang cocok dengan kata kunci kelautan/perikanan di {pdf_path.name}!"
        )

    # Tambahkan buffer ±2 halaman di sekitar setiap halaman yang cocok
    selected_set: Set[int] = set()
    for p in matched_pages:
        lo = max(0, p - buffer_pages)
        hi = min(total_pages - 1, p + buffer_pages)
        for q in range(lo, hi + 1):
            selected_set.add(q)

    selected_pages = sorted(selected_set)

    # Susun PDF potongan sementara untuk diproses MinerU v4
    out_doc = fitz.open()
    for p in selected_pages:
        out_doc.insert_pdf(src_doc, from_page=p, to_page=p)
    out_doc.save(str(sliced_pdf_path))
    out_doc.close()
    src_doc.close()

    print(
        f"[PRE-SLICE OMNIBUS] {pdf_path.name}: {len(matched_pages)} halaman cocok "
        f"-> {len(selected_pages)}/{total_pages} halaman (buffer ±{buffer_pages}) "
        f"disimpan ke {sliced_pdf_path.name}",
        flush=True,
    )
    return sliced_pdf_path


def find_mineru_binary() -> str:
    """Mencari executable MinerU v4 (prioritas mineru-kit standalone agar tidak butuh daemon server)."""
    py_bin_dir = Path(sys.executable).resolve().parent
    candidates = [
        py_bin_dir / "mineru-kit",
        py_bin_dir / "magic-pdf",
        py_bin_dir / "mineru",
        Path(shutil.which("mineru-kit") or ""),
        Path(shutil.which("magic-pdf") or ""),
        Path(shutil.which("mineru") or ""),
    ]
    for cand in candidates:
        if str(cand) and cand.is_file() and os.access(str(cand), os.X_OK):
            return str(cand)
    raise RuntimeError(
        "Executable MinerU v4 (`mineru-kit` / `mineru` / `magic-pdf`) tidak ditemukan di environment aktif!"
    )


def execute_mineru_v4(pdf_path: Path, output_dir: Path, device: str = "cuda") -> Path:
    """
    Menjalankan ekstraksi PDF menggunakan MinerU v4 (`mineru-kit` standalone atau `mineru` + server lokal)
    untuk menghasilkan `output.md` dan `content_list.json` di `output_dir`.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    target_cl = output_dir / "content_list.json"
    target_md = output_dir / "output.md"

    if target_md.exists() and target_cl.exists():
        print(f"[MINERU SKIP] Artefak MinerU v4 sudah tersedia di: {output_dir}", flush=True)
        return target_md

    selected_bin = find_mineru_binary()
    bin_name = Path(selected_bin).name.lower()

    sub_env = os.environ.copy()
    sub_env["MINERU_DEVICE_MODE"] = "cuda" if device == "cuda" else "cpu"
    if device == "cuda":
        sub_env["CUDA_VISIBLE_DEVICES"] = os.environ.get("CUDA_VISIBLE_DEVICES", "0")

    print(f"[MINERU v4] Binary  : {selected_bin}", flush=True)
    print(f"[MINERU v4] Input   : {pdf_path}", flush=True)
    print(f"[MINERU v4] Output  : {output_dir} (device={device})", flush=True)

    server_proc = None
    try:
        if "mineru-kit" not in bin_name and "magic-pdf" not in bin_name:
            print("[MINERU v4] Menyalakan local mineru server sementara...", flush=True)
            server_proc = subprocess.Popen(
                [selected_bin, "server", "start"],
                env=sub_env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            import time
            time.sleep(5)

        used_tier = "basic"
        for tier in ("basic", "standard"):
            used_tier = tier
            cmd_md = [
                selected_bin, "parse", str(pdf_path),
                "-o", str(output_dir),
                "-f", "markdown",
                "--pages", "all",
                "--tier", tier,
            ]
            if "mineru-kit" not in bin_name:
                cmd_md.extend(["--wait", "3600"])

            print(f"[MINERU v4] Command : {' '.join(cmd_md)}", flush=True)
            res = subprocess.run(cmd_md, env=sub_env, check=False)

            md_files = [f for f in output_dir.rglob("*.md") if f.resolve() != target_md.resolve()]
            if md_files:
                shutil.copy2(md_files[0], target_md)
                if not target_cl.exists() and "mineru-kit" in bin_name:
                    cmd_json = [
                        selected_bin, "parse", str(pdf_path),
                        "-o", str(output_dir),
                        "-f", "middle_json",
                        "--pages", "all",
                        "--tier", tier,
                    ]
                    subprocess.run(cmd_json, env=sub_env, check=False)
                break

            print(f"[MINERU v4] Tier '{tier}' (rc={res.returncode}) belum menghasilkan .md, mencoba fallback...", flush=True)
    finally:
        if server_proc is not None:
            server_proc.terminate()

    cl_files = [f for f in output_dir.rglob("*content_list*.json") if f.resolve() != target_cl.resolve()]
    if not cl_files:
        cl_files = [f for f in output_dir.rglob("*.json") if f.resolve() != target_cl.resolve()]
    if cl_files and not target_cl.exists():
        shutil.copy2(cl_files[0], target_cl)
    elif target_md.exists() and not target_cl.exists():
        target_cl.write_text(
            json.dumps({"source": str(pdf_path), "output_md": str(target_md), "tier": used_tier}, indent=2),
            encoding="utf-8",
        )

    if pdf_path.exists() and not (output_dir / "origin.pdf").exists():
        shutil.copy2(pdf_path, output_dir / "origin.pdf")

    if not target_md.exists():
        raise FileNotFoundError(
            f"Ekstraksi MinerU v4 selesai tetapi `output.md` tidak ditemukan di {output_dir}. "
            f"Periksa log MinerU di atas."
        )
    return target_md

def clean_mineru_markdown(raw: str) -> str:
    """Membersihkan gambar base64/markdown, noise header/footer cetak, link situs, dan catchword dari Markdown MinerU v4."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    # Hapus gambar inline base64 maupun link gambar markdown/HTML (sering dihasilkan MinerU v4 dari stempel/lampiran scan)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"(?is)<img\b[^>]*>", "", text)
    text = re.sub(r"(?i)data:image/[a-z0-9.+-]+;base64,[A-Za-z0-9+/=\s]+", "", text)
    text = re.sub(r"(?m)^\s*SK\s+No\s+\d+\s*[A-Z]?\s*$", "", text)
    text = re.sub(r"(?m)^\s*-\s*\d+\s*-\s*$", "", text)
    text = re.sub(r"(?m)^\s*#*\s*PRESIDEN\s+REPUBLIK\s+INDONESIA\s*$", "", text)
    text = re.sub(
        r"(?im)^.*(?:www\.djpp|peraturan\.bpk\.go\.id|jdih\.setneg|lembaran\s+negara\s+republik\s+indonesia).*$",
        "",
        text,
    )
    text = re.sub(r"(?m)^[^\n]{0,70}\.\s*\.\s*\.(?:\*\*)?\s*$", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split_top_level_omnibus_articles(section_text: str) -> List[Tuple[str, str]]:
    """
    Memecah teks omnibus UU 11/2020 menjadi daftar `(nomor_pasal_induk, blok_teks_utuh)`
    pada batas Pasal induk omnibus (misal Pasal 18, Pasal 19, Pasal 27), BUKAN pada
    nomor pasal yang dikutip di dalam perubahan UU lain (`Ketentuan Pasal 26 diubah...`).
    """
    paras = [p.strip() for p in section_text.split("\n\n") if p.strip()]
    top_articles: List[Tuple[str, List[str]]] = []
    curr_num: Optional[str] = None
    curr_buf: List[str] = []

    pasal_head_re = re.compile(r"^(?:#+\s*|\*\*)?Pasal\s+(\d+[A-Z]?)(?:\*\*)?\s*$", re.I)
    omnibus_intro_re = re.compile(
        r"^(?:Beberapa\s+ketentuan\s+dalam\s+Undang-Undang|Ketentuan\s+dalam\s+Undang-Undang|"
        r"Dalam\s+Undang-Undang\s+Nomor|Undang-Undang\s+Nomor\s+\d+\s+Tahun\s+\d{4}|"
        r"Untuk\s+memberikan\s+kemudahan|Pemerintah\s+Pusat\s+)",
        re.I,
    )
    quoted_sub_re = re.compile(r"^(?:\(\d+[a-z]?\)|\d+\.\s+|[a-z]\.\s+|Ketentuan\s+Pasal\s+\d+|Di\s+antara\s+Pasal)", re.I)

    for idx, p in enumerate(paras):
        m_head = pasal_head_re.match(p)
        is_top_pasal = False
        if m_head:
            cand_num = m_head.group(1).upper()
            next_p = paras[idx + 1] if idx + 1 < len(paras) else ""
            prev_p = paras[idx - 1] if idx > 0 else ""
            # Heading Pasal induk omnibus biasanya diikuti kalimat pengantar UU yang diubah,
            # ATAU didahului heading Bagian/Paragraf, dan BUKAN didahului kalimat "diubah sehingga berbunyi sebagai berikut:"
            is_after_amend_quote = bool(
                re.search(r"(?:berbunyi\s+sebagai\s+berikut|disisipkan\s+\d*\s*pasal|sebagai\s+berikut)\s*:?\s*$", prev_p, re.I)
            )
            if not is_after_amend_quote and (
                omnibus_intro_re.match(next_p)
                or re.search(r"^(?:#+\s*|\*\*)?(?:Bagian|Paragraf|BAB)\b", prev_p, re.I)
                or (curr_num is None and not quoted_sub_re.match(next_p))
            ):
                is_top_pasal = True

        if is_top_pasal and m_head:
            if curr_num is not None and curr_buf:
                top_articles.append((curr_num, curr_buf))
            curr_num = m_head.group(1).upper()
            curr_buf = [f"Pasal {curr_num}"]
        else:
            if curr_num is not None:
                curr_buf.append(p)

    if curr_num is not None and curr_buf:
        top_articles.append((curr_num, curr_buf))

    return [(num, "\n\n".join(buf)) for num, buf in top_articles]


def filter_omnibus_maritime_articles(full_md: str) -> Tuple[str, List[str]]:
    """
    Menyaring hasil `output.md` MinerU v4 untuk UU 11/2020 di tingkat **Pasal induk**
    berdasarkan kata kunci domain kelautan & perikanan.
    Setiap Pasal yang lolos diambil 100% utuh (judul, seluruh ayat/huruf, syarat, sanksi)
    ditambah Penjelasan Pasal yang bersesuaian.
    """
    m_penj = re.search(r"(?im)^(?:#+\s*|\*\*)?PENJELASAN\s+ATAS\s+UNDANG-UNDANG\b", full_md)
    if m_penj:
        body_part = full_md[: m_penj.start()].strip()
        penj_part = full_md[m_penj.start() :].strip()
    else:
        body_part = full_md
        penj_part = ""

    body_articles = _split_top_level_omnibus_articles(body_part)
    kept_blocks: List[str] = []
    kept_pasal_nums: List[str] = []

    for num, block in body_articles:
        if MARITIME_KEYWORD_RE.search(block):
            kept_blocks.append(block)
            if num not in kept_pasal_nums:
                kept_pasal_nums.append(num)

    # Jika pola splitting top-level tidak menemukan blok (misal format heading MinerU berbeda),
    # fallback ke pemisahan berdasarkan "Pasal <N>" diikuti "Undang-Undang Nomor"
    if not kept_blocks:
        raw_splits = re.split(
            r"(?im)(?=^(?:#+\s*|\*\*)?Pasal\s+\d+[A-Z]?(?:\*\*)?\s*\n+(?:Beberapa\s+ketentuan|Ketentuan\s+dalam\s+Undang-Undang))",
            body_part,
        )
        for blk in raw_splits:
            blk = blk.strip()
            if not blk or not MARITIME_KEYWORD_RE.search(blk):
                continue
            m_n = re.match(r"^(?:#+\s*|\*\*)?Pasal\s+(\d+[A-Z]?)\b", blk, re.I)
            if m_n:
                kept_blocks.append(blk)
                num = m_n.group(1).upper()
                if num not in kept_pasal_nums:
                    kept_pasal_nums.append(num)

    if not kept_blocks:
        raise RuntimeError(
            "Tidak ada Pasal domain kelautan/perikanan yang berhasil disaring dari output.md MinerU UU 11/2020!"
        )

    # Ambil bagian Penjelasan Pasal yang bersesuaian untuk setiap Pasal yang lolos
    penj_blocks: List[str] = []
    if penj_part and kept_pasal_nums:
        # Pecah penjelasan per "Pasal <N>"
        penj_splits = re.split(r"(?im)(?=^(?:#+\s*|\*\*)?Pasal\s+\d+[A-Z]?(?:\*\*)?\b)", penj_part)
        kept_set = set(kept_pasal_nums)
        for pblk in penj_splits:
            pblk = pblk.strip()
            m_pn = re.match(r"^(?:#+\s*|\*\*)?Pasal\s+(\d+[A-Z]?)\b", pblk, re.I)
            if m_pn and m_pn.group(1).upper() in kept_set:
                penj_blocks.append(pblk)

    result_parts = list(kept_blocks)
    if penj_blocks:
        result_parts.append("PENJELASAN\n\n" + "\n\n".join(penj_blocks))

    print(
        f"[FILTER OMNIBUS] Lolos {len(kept_pasal_nums)} Pasal induk kelautan/perikanan: "
        f"{', '.join('Pasal ' + n for n in kept_pasal_nums)} "
        f"(+ {len(penj_blocks)} blok penjelasan)",
        flush=True,
    )
    return "\n\n".join(result_parts).strip(), kept_pasal_nums


def detect_segment_info(
    para: str,
    current_pasal: str,
    in_penjelasan: bool,
    current_omnibus_pengubah: Optional[str] = None,
    current_target_induk: Optional[str] = None,
) -> Tuple[str, bool, Optional[str], Optional[str], Optional[str]]:
    """Mendeteksi pasal aktif, status penjelasan, nomor ayat, serta pasal pengubah & UU induk sasaran."""
    clean_p = re.sub(r"^(?:#+\s*|\*\*)", "", para).strip()
    p_low = clean_p.lower()
    if re.match(r"^penjelasan\b", p_low):
        in_penjelasan = True
        if not re.match(r"^penjelasan\s+pasal\s+\d+", p_low):
            current_pasal = "Penjelasan Umum"

    # Deteksi perpindahan UU induk sasaran di dalam omnibus ("Undang-Undang Nomor 27 Tahun 2007", "32 Tahun 2014", "31 Tahun 2004")
    m_uu_target = re.search(
        r"(?:Beberapa\s+ketentuan\s+dalam\s+|Ketentuan\s+dalam\s+)Undang-Undang\s+Nomor\s+(\d+)\s+Tahun\s+(\d{4})",
        clean_p,
        re.I,
    )
    if m_uu_target:
        current_target_induk = f"uu/{m_uu_target.group(2)}/{int(m_uu_target.group(1))}"

    if not in_penjelasan:
        if any(k in p_low for k in ["menimbang", "mengingat", "memutuskan"]) and not re.search(r"pasal\s+\d+", p_low):
            return "Pembukaan", False, None, current_omnibus_pengubah, current_target_induk
        m_ins = re.search(r"disisipkan[^\n.]+?(?:yakni|yaitu)\s+Pasal\s+(\d+[A-Z]?)", clean_p, re.I)
        if m_ins:
            return f"Pasal {m_ins.group(1).upper()}", False, None, current_omnibus_pengubah, current_target_induk
        m_ubah = re.search(r"(?:Ketentuan\s+(?:ayat\s+\(\w+\)\s+)?|Angka\s+\d+\s+)Pasal\s+(\d+[A-Z]?)", clean_p, re.I)
        if m_ubah:
            return f"Pasal {m_ubah.group(1).upper()}", False, None, current_omnibus_pengubah, current_target_induk
        m_head = re.match(r"^Pasal\s+(\d+[A-Z]?)\b", clean_p, re.I)
        if m_head and m_head.group(1).upper() not in {"I", "II", "III"}:
            pnum = m_head.group(1).upper()
            return f"Pasal {pnum}", False, None, current_omnibus_pengubah, current_target_induk
    else:
        m_head = re.match(r"^(?:Angka\s+\d+\s+)?Pasal\s+(\d+[A-Z]?)\b", clean_p, re.I)
        if m_head and m_head.group(1).upper() not in {"I", "II", "III"}:
            return f"Penjelasan Pasal {m_head.group(1).upper()}", True, None, current_omnibus_pengubah, current_target_induk

    m_ayat = re.match(r"^\((\d+[a-z]?)\)\s+", clean_p)
    ayat = m_ayat.group(1) if m_ayat else None
    return current_pasal, in_penjelasan, ayat, current_omnibus_pengubah, current_target_induk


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
    is_omnibus: bool = False,
) -> List[Dict]:
    """Memecah teks Markdown MinerU v4 menjadi chunk ~512 token ber-header pasal kompatibel `kepala_chunk.py`."""
    enc = tiktoken.get_encoding("cl100k_base")
    paragraphs = [p.strip() for p in md_text.split("\n\n") if p.strip()]

    chunks: List[Dict] = []
    curr_items: List[Tuple[str, str, Optional[str]]] = []
    curr_tokens = 0
    current_pasal = "Pembukaan"
    in_penjelasan = False
    current_omnibus_pengubah: Optional[str] = None
    current_target_induk: Optional[str] = None
    prev_last_pasal: Optional[str] = None
    effective_limit = chunk_size - 24

    def flush_chunk():
        nonlocal prev_last_pasal
        if not curr_items:
            return
        header = format_chunk_header(label_uu, curr_items, prev_last_pasal)
        body = "\n\n".join(x[0] for x in curr_items)
        full_content = f"{header}\n{body}"
        cid = f"{sumber_id}/chunk/{len(chunks) + 1:04d}"
        rec: Dict = {
            "chunk_id": cid,
            "sumber_id": sumber_id,
            "tokens": len(enc.encode(full_content)),
            "pasal_ref": curr_items[0][1],
            "content": full_content,
        }
        if is_omnibus:
            if current_omnibus_pengubah:
                rec["pasal_pengubah"] = current_omnibus_pengubah
            if current_target_induk:
                rec["target_induk"] = current_target_induk
        chunks.append(rec)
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

    for idx_p, p in enumerate(paragraphs):
        # Untuk omnibus, lacak perpindahan Pasal pengubah induk (mis. Pasal 18, Pasal 19, Pasal 27)
        if is_omnibus and not in_penjelasan:
            m_top = re.match(r"^(?:#+\s*|\*\*)?Pasal\s+(\d+[A-Z]?)(?:\*\*)?\s*$", p, re.I)
            next_p = paragraphs[idx_p + 1] if idx_p + 1 < len(paragraphs) else ""
            if m_top and re.search(r"Undang-Undang\s+Nomor\s+\d+\s+Tahun\s+\d{4}", next_p, re.I):
                if curr_items:
                    flush_chunk()
                    curr_items, curr_tokens = [], 0
                    prev_last_pasal = None
                current_omnibus_pengubah = f"Pasal {m_top.group(1).upper()}"

        (
            current_pasal,
            in_penjelasan,
            ayat,
            current_omnibus_pengubah,
            current_target_induk,
        ) = detect_segment_info(
            p,
            current_pasal,
            in_penjelasan,
            current_omnibus_pengubah,
            current_target_induk,
        )
        p_tokens = len(enc.encode(p))
        if p_tokens > 420:
            raw_units = []
            for line_part in p.split("\n"):
                line_part = line_part.strip()
                if not line_part:
                    continue
                if len(enc.encode(line_part)) > 420:
                    raw_units.extend(re.split(r"(?<=[.;])\s+", line_part))
                else:
                    raw_units.append(line_part)
            units = []
            for ru in raw_units:
                ru = ru.strip()
                if not ru:
                    continue
                ru_toks = enc.encode(ru)
                if len(ru_toks) > effective_limit:
                    # Hard token-limit split agar tidak pernah menghasilkan chunk > 512 token
                    step = max(256, effective_limit - 32)
                    for start_i in range(0, len(ru_toks), step):
                        units.append(enc.decode(ru_toks[start_i : start_i + step]))
                else:
                    units.append(ru)
        else:
            units = [p]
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
    ap = argparse.ArgumentParser(
        description="Ekstraksi MinerU v4 (pipeline GPU) & Chunking 6 Dokumen Regulasi (LightRAG 2-Lapis V1)"
    )
    ap.add_argument("--input-dir", default="../input", help="Folder berisi 6 file PDF regulasi (termasuk subfolder perikanan/)")
    ap.add_argument("--mineru-dir", default="../hasil/mineru_raw", help="Folder output mentah MinerU v4")
    ap.add_argument("--out-md-dir", default="../hasil/teks_md", help="Folder output teks Markdown bersih untuk Lapisan 1")
    ap.add_argument("--out-chunk-dir", default="../hasil/chunks_mentah", help="Folder output JSON chunks mentah")
    ap.add_argument("--device", default="cuda", choices=["cuda", "cpu"], help="Device untuk MinerU v4 (default: cuda)")
    ap.add_argument("--buffer-pages", type=int, default=2, help="Buffer ±halaman untuk pra-pemotongan PDF omnibus (default: 2)")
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
    print(f"EKSTRAKSI MINERU v4 (PIPELINE GPU) & CHUNKING {len(DOCS_CONFIG)} DOKUMEN (LIGHTRAG 2-LAPIS V1)")
    print(f"Input PDF Dir   : {in_dir}")
    print(f"MinerU Raw Dir  : {mineru_root} (device={args.device}, backend=pipeline)")
    print(f"Output MD Dir   : {md_dir}")
    print(f"Output Chunks   : {chunk_dir}")
    print("=" * 72)

    for cfg in DOCS_CONFIG:
        md_path = md_dir / cfg["md_name"]
        doc_mineru_dir = mineru_root / cfg["slug"]

        if md_path.exists() and not args.force_extract:
            print(f"[SKIP] Memakai Markdown bersih yang sudah ada: {md_path.name}", flush=True)
            raw_existing = md_path.read_text(encoding="utf-8")
            md_text = clean_mineru_markdown(raw_existing)
            if md_text != raw_existing:
                print(
                    f"[CLEAN] Membersihkan noise/base64 pada {md_path.name}: "
                    f"{len(raw_existing):,} -> {len(md_text):,} char",
                    flush=True,
                )
                md_path.write_text(md_text, encoding="utf-8")
        else:
            pdf_path = next((in_dir / cand for cand in cfg["pdf_candidates"] if (in_dir / cand).exists()), None)
            if pdf_path is None:
                raise FileNotFoundError(
                    f"PDF untuk {cfg['label']} tidak ditemukan di {in_dir} (dicari: {cfg['pdf_candidates']})"
                )
            if args.force_extract and doc_mineru_dir.exists():
                shutil.rmtree(doc_mineru_dir)

            pdf_for_mineru = pdf_path
            if cfg["is_omnibus"]:
                sliced_pdf = doc_mineru_dir / "omnibus_kelautan_perikanan_presliced.pdf"
                if not (doc_mineru_dir / "output.md").exists() or args.force_extract:
                    pdf_for_mineru = preslice_omnibus_pdf_by_keywords(
                        pdf_path=pdf_path,
                        sliced_pdf_path=sliced_pdf,
                        buffer_pages=args.buffer_pages,
                    )

            raw_md_path = execute_mineru_v4(pdf_for_mineru, doc_mineru_dir, device=args.device)
            raw_md = clean_mineru_markdown(raw_md_path.read_text(encoding="utf-8"))

            if cfg["is_omnibus"]:
                md_text, kept_pasals = filter_omnibus_maritime_articles(raw_md)
                # Simpan ringkasan pasal omnibus yang terjaring untuk audit & kepala_chunk.py
                meta_out = md_dir / "uu_11_2020_pasal_terjaring.json"
                meta_out.write_text(
                    json.dumps(
                        {"pasal_pengubah": [f"Pasal {n}" for n in kept_pasals]},
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
            else:
                md_text = raw_md

            md_path.write_text(md_text, encoding="utf-8")

        chunks = chunk_document(
            md_text=md_text,
            sumber_id=cfg["id"],
            label_uu=cfg["label"],
            chunk_size=args.chunk_size,
            overlap=args.overlap,
            is_omnibus=cfg["is_omnibus"],
        )
        chunk_out = chunk_dir / f"chunks_{cfg['slug']}.json"
        chunk_out.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")
        avg_tok = sum(c["tokens"] for c in chunks) / max(1, len(chunks))
        print(
            f"[OK] {cfg['label']:<24} | MD: {len(md_text):>7,} char | "
            f"Chunks: {len(chunks):>3} (avg {avg_tok:.1f} tok) -> {chunk_out.name}",
            flush=True,
        )

    print("=" * 72)
    print(f"[SELESAI] Ekstraksi MinerU v4 (pipeline) & pra-chunking {len(DOCS_CONFIG)} dokumen selesai.")


if __name__ == "__main__":
    main()
