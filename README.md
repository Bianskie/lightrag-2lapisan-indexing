# LightRAG 2-Lapis Hirarki V1 (Korpus 6 Dokumen Regulasi)

Dokumentasi Arsitektur Monorepo **Knowledge Graph 2-Lapis Hirarki V1 berbasis LightRAG (`lightrag-hku`)** dengan ekstraktor **MinerU v4 (GPU A100)**, LLM **Gemma 4:12B (`think: false`)**, dan Embedding **BGE-M3 (`bge-m3:latest`)**.

Setiap tahapan pemrosesan diurutkan secara kronologis (`1_` s/d `7_`) dan dipisahkan tegas menjadi subfolder **`input/`** (bila ada masukan mentah), **`proses/`** (skrip & konfigurasi), dan **`hasil/`** (keluaran artefak, graf, & laporan) agar asal-usul setiap berkas dapat dilacak 100%.

> **Panduan Eksekusi HPC:** [PANDUAN_HPC_LIGHTRAG_2LAPIS.md](PANDUAN_HPC_LIGHTRAG_2LAPIS.md)  
> **Diagram Alur Arsitektur (Mermaid):** [alur_indexing_2lapis.mmd](alur_indexing_2lapis.mmd)

---

## 1. Korpus Aktif (6 Dokumen Regulasi — Tanpa UU 11/2020)

| No | ID ELI | Dokumen Regulasi | Peran di Lapisan 1 |
| :-: | :--- | :--- | :--- |
| 1 | `uu/2004/31` | **UU Nomor 31 Tahun 2004** tentang Perikanan | Peraturan Induk |
| 2 | `uu/2009/45` | **UU Nomor 45 Tahun 2009** tentang Perubahan atas UU 31/2004 | Peraturan Perubahan |
| 3 | `permen-kp/2005/5` | **Permen KP Nomor PER.05/MEN/2005** tentang Tindakan Karantina Ikan | Peraturan Mandiri |
| 4 | `permen-kp/2016/56` | **Permen KKP Nomor 56/PERMEN-KP/2016** tentang Larangan Lobster, Kepiting, Rajungan | Peraturan Pelaksana |
| 5 | `uu-drt/1951/12` | **UU Darurat Nomor 12 Tahun 1951** tentang Senjata Api & Bahan Peledak | Peraturan Mandiri (dicabut sebagian oleh KUHP 1/2023) |
| 6 | `uu/2023/1` | **UU Nomor 1 Tahun 2023** tentang Kitab Undang-Undang Hukum Pidana (KUHP) | Peraturan Induk / Mandiri |

---

## 2. Peta Struktur Monorepo (`input/` vs `proses/` vs `hasil/`)

```text
lightrag_ragas/  (Home / Root)
├── README.md                                  # Dokumentasi utama monorepo & traceability matrix
├── PANDUAN_HPC_LIGHTRAG_2LAPIS.md             # Panduan eksekusi hulu-ke-hilir di HPC BRIN
├── alur_indexing_2lapis.mmd                   # Diagram arsitektur & alur pipeline 2-Lapis (Mermaid)
├── run_lightrag_2lapis.sbatch                 # Orchestrator SLURM A100 untuk Tahap 1–6
├── run_query_scenario.sbatch                  # Orchestrator SLURM A100 untuk Tahap 7 (Query Skenario)
│
├── 1_parsing_metadata_jdih/
│   ├── input/
│   │   └── data_mentah/                       # Teks salinan halaman Details JDIH BPK (.txt)
│   ├── proses/
│   │   ├── parsing_link_jdih.py               # Parser halaman salinan JDIH BPK
│   │   └── kompilasi_metadata.py              # Kompilator metadata 6 dokumen (+ deteksi mismatch & fallback)
│   └── hasil/
│       ├── metadata_regulasi.json             # Output metadata resmi 6 dokumen (+ UU 1/2026)
│       └── metadata_regulasi_referensi_v1.json # Arsip referensi metadata sebelumnya
│
├── 2_ekstraksi_mineru_dan_chunking/
│   ├── input/
│   │   ├── UU Nomor 31 Tahun 2004.pdf
│   │   ├── UU Nomor 45 Tahun 2009.pdf
│   │   └── perikanan/                         # 4 PDF tambahan (Permen KP 05/2005, Permen KKP 56/2016, UU Drt 12/1951, KUHP 1/2023)
│   ├── proses/
│   │   └── extract_and_chunk_3uu.py           # Ekstraktor MinerU v4 GPU + strip base64 + chunker 512 token
│   └── hasil/
│       ├── mineru_raw/                        # Output mentah MinerU v4 per dokumen
│       ├── teks_md/                           # Markdown bersih per dokumen (6 file .md)
│       └── chunks_mentah/                     # Chunk mentah ~512 token per dokumen (6 file .json)
│
├── 3_graf_lapisan1_regulasi/
│   ├── proses/
│   │   ├── graf_relasi_uu_asli.py             # Builder Graf Lapisan 1 deterministik (multi-induk)
│   │   └── skema_relasi_regulasi.yaml         # Ontologi skema relasi regulasi v1.2
│   └── hasil/
│       ├── lapisan1.graphml                   # Graf Lapisan 1 NetworkX
│       ├── lapisan1.json                      # JSON node & edge Lapisan 1
│       ├── jangkar.json                       # Peta label <-> ID jangkar
│       └── laporan_validasi_lapisan1.md       # Laporan audit validasi Lapisan 1
│
├── 4_persiapan_chunk_berjangkar/
│   ├── proses/
│   │   └── kepala_chunk.py                    # Injektor header jangkar VersiPasal + filter "Cukup jelas."
│   └── hasil/
│       ├── chunks_*_berjangkar.json           # 6 file chunk berjangkar siap diekstrak LLM
│       ├── chunks_all_6doc_mapped.json        # Peta chunk-<md5> LightRAG -> versi_id Lapisan 1
│       └── laporan_injeksi_*.md               # 6 laporan ringkasan injeksi chunk
│
├── 5_indexing_lapisan2_lightrag/
│   ├── proses/
│   │   ├── index_layer2_hpc.py                # Engine indexing LightRAG (Gemma 4:12B + BGE-M3)
│   │   ├── prompt_lightrag_layer2_v1.py       # Prompt resmi LightRAG 2-Lapis V1 (aktif)
│   │   ├── prompt_lightrag_layer2_v3.py       # Arsip varian prompt V3
│   │   ├── prompt_indexing_layer2_uu-V3.py    # Arsip varian prompt MiniRAG V3
│   │   └── render_minirag_skema.py            # Compiler prompt otomatis dari skema YAML
│   └── hasil/
│       ├── storage_lightrag_lapisan2/         # Output GraphML, KV stores, & VDB Lapisan 2
│       └── lightrag_2lapis_34237.log          # Arsip log SLURM indexing
│
├── 6_penautan_dan_sinkronisasi_graf/
│   ├── proses/
│   │   ├── tautkan_layer_hirarki.py           # Linker perajut Lapisan 2 ke Lapisan 1
│   │   └── sync_gabungan_to_lightrag.py       # Pemasang gabungan.graphml & re-embed node Lapisan 1
│   └── hasil/
│       ├── graf_gabungan/                     # gabungan.graphml (7.687 node / 15.999 edge), entitas_baru_embed.json, laporan_penautan.md
│       └── storage_lightrag_2lapis/           # Storage Final LightRAG 2-Lapis siap query
│
└── 7_query_dan_evaluasi/
    ├── proses/
    │   ├── query_lightrag_scenario.py         # Engine query skenario (CLI tunggal & batch CSV)
    │   ├── run_ragas_eval.py                  # Evaluator metrik RAGAS
    │   ├── evaluate_mentor_metrics.py         # Evaluator 11 metrik audit mentor
    │   └── generate_html_graph.py             # Generator visualisasi graf interaktif HTML
    └── hasil/
        └── lightrag_2lapis_qa_34240.log       # Arsip log SLURM query & tempat hasil CSV/HTML evaluasi
```

---

## 3. Hubungan Sebab-Akibat (*Traceability Matrix*)

| Tahap | Folder `input/` & `proses/` | Folder `hasil/` (Keluaran) | Dipakai oleh Tahap |
| :---: | :--- | :--- | :---: |
| **1** | `data_mentah/*.txt` + `kompilasi_metadata.py` | `metadata_regulasi.json` | Tahap 3 & 6 |
| **2** | 6 PDF di `input/` + `extract_and_chunk_3uu.py` | `mineru_raw/`, `teks_md/*.md`, `chunks_mentah/*.json` | Tahap 3 & 4 |
| **3** | `graf_relasi_uu_asli.py` + `metadata_regulasi.json` + `teks_md/*.md` | `lapisan1.graphml`, `lapisan1.json`, `jangkar.json` | Tahap 4 & 6 |
| **4** | `kepala_chunk.py` + `chunks_mentah/*.json` + `lapisan1.json` | 6x `chunks_*_berjangkar.json` (525 chunk normatif) | Tahap 5 |
| **5** | `index_layer2_hpc.py` + `prompt_lightrag_layer2_v1.py` + Gemma 4:12B | `storage_lightrag_lapisan2/` + `chunks_all_6doc_mapped.json` | Tahap 6 |
| **6** | `tautkan_layer_hirarki.py` + `sync_gabungan_to_lightrag.py` | `gabungan.graphml` (**7.687 node / 15.999 edge**) + `storage_lightrag_2lapis/` | Tahap 7 |
| **7** | `query_lightrag_scenario.py`, `run_ragas_eval.py`, `evaluate_mentor_metrics.py`, `generate_html_graph.py` | CSV jawaban skenario, skor RAGAS, laporan metrik, & HTML graf | Pelaporan Akhir |

---

## 4. Ringkasan Hasil Indexing Terbaru (6 Dokumen, 525 Chunk)

Berdasarkan [laporan_penautan.md](6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan/laporan_penautan.md):
- **Total Graf Gabungan Akhir:** **7.687 node**, **15.999 edge**
- **Struktur Cocok Jangkar:** `2.070 / 2.073` (**100%**)
- **Struktur Tanpa Jangkar Chunk:** `0`
- **Peraturan Korpus Ditulis LLM:** `0`
- **Kata Kunci Relasi Sesuai Skema:** `6.509 / 6.556` (**99%**)
- **Norma Tanpa Versi:** `0`
- **Turunan Relasi Mengancamkan:** `617`

---

## 5. Cara Menjalankan di Server HPC (via `git pull` + `sbatch`)

```bash
cd ~/task/lightrag_2lapis
git pull origin main
chmod +x *.sbatch */proses/*.py

# Menjalankan seluruh pipeline indexing Tahap 1–6:
sbatch run_lightrag_2lapis.sbatch

# Menjalankan query skenario Tahap 7 (uji 1 pertanyaan default):
sbatch run_query_scenario.sbatch
```
