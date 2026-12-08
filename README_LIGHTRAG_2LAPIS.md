# LightRAG 2-Lapis Hirarki V1 (Korpus 6 Dokumen Regulasi)

Dokumentasi implementasi **Knowledge Graph 2-Lapis Hirarki V1 berbasis LightRAG (`lightrag-hku`)** dengan ekstraktor **MinerU v4**, LLM **Gemma 4:12B (`think: false`)**, dan Embedding **BGE-M3 (`bge-m3:latest`)**:

- **Indexing 2-Lapis (6 Dokumen Korpus Aktif — Tanpa UU 11/2020):**
  1. **Lapisan 1 (Graf Relasi Regulasi):** Dibangun secara deterministik dari kompilasi otomatis metadata JDIH BPK (`input/data_mentah/*.txt` + fallback terverifikasi $\rightarrow$ `hasil/metadata_regulasi.json`), ontologi `skema_relasi_regulasi.yaml` v1.2, serta naskah 6 dokumen perundangan.
  2. **Lapisan 2 (Graf Konten Norma berbasis LightRAG):** Diekstrak oleh **LightRAG** (Gemma 4:12B + BGE-M3) menggunakan **6 dokumen**:
     - `input/UU Nomor 31 Tahun 2004.pdf` (`uu/2004/31` — UU Induk Perikanan)
     - `input/UU Nomor 45 Tahun 2009.pdf` (`uu/2009/45` — UU Perubahan atas UU 31/2004)
     - `input/perikanan/2005permenkp005.pdf` (`permen-kp/2005/5` — Permen KP Nomor PER.05/MEN/2005 tentang Tindakan Karantina Ikan)
     - `input/perikanan/Permen KKP Nomor 56 Tahun 2016.pdf` (`permen-kp/2016/56` — Larangan Penangkapan/Pengeluaran Lobster, Kepiting, Rajungan)
     - `input/perikanan/UU Darurat Nomor 12 Tahun 1951.pdf` (`uu-drt/1951/12` — Senjata Api & Bahan Peledak)
     - `input/perikanan/UU Nomor 1 Tahun 2023.pdf` (`uu/2023/1` — Kitab Undang-Undang Hukum Pidana / KUHP)
  3. **Penautan & Re-Indexing Embedding:** Menggabungkan Lapisan 1 + Lapisan 2 menjadi `gabungan.graphml` dan menanamkan ulang vektor node Lapisan 1 (`entitas_baru_embed.json`) ke `vdb_entities.json` LightRAG.
- **Query Skenario:** Menjalankan **LightRAG 2-Lapis** dengan input **pertanyaan skenario** (`Background_Scenario` + `Question`) hingga menghasilkan output jawaban chatbot/LLM (`Answer`) beserta konteks retrieval (`Context`) yang siap dievaluasi dengan RAGAS.

---

## 1. Alur Pipeline 2-Lapis LightRAG (Tahap 0–6 Indexing + Query Skenario)

```text
input/ (6 PDF di input/ & input/perikanan/) + input/data_mentah/ (*.txt JDIH BPK)
   │
   ▼ [Tahap 0] proses/kompilasi_metadata.py
hasil/metadata_regulasi.json (otomatis, tanpa mengubah proses/metadata_regulasi.json)
   │
   ▼ [Tahap 1] proses/extract_and_chunk_3uu.py (MinerU v4 di GPU A100)
hasil/mineru_raw/ + hasil/teks_md/*.md + hasil/chunks_mentah/chunks_*.json
   │
   ▼ [Tahap 2] proses/graf_relasi_uu_asli.py (+ hasil/metadata_regulasi.json)
hasil/lapisan1/ (lapisan1.graphml, lapisan1.json, jangkar.json)
   │
   ▼ [Tahap 3] proses/kepala_chunk.py (untuk 6 dokumen)
hasil/chunks_berjangkar/ (chunks_*_berjangkar.json)
   │
   ▼ [Tahap 4] proses/index_layer2_hpc.py (LightRAG + prompt_lightrag_layer2_v1.py + Gemma 4:12B)
hasil/storage_lightrag_lapisan2/ + chunks_all_6doc_mapped.json
   │
   ▼ [Tahap 5] proses/tautkan_layer_hirarki.py
hasil/graf_gabungan/ (gabungan.graphml, entitas_baru_embed.json, laporan_penautan.md)
   │
   ▼ [Tahap 6] proses/sync_gabungan_to_lightrag.py
hasil/storage_lightrag_2lapis/  <-- Storage Final LightRAG 2-Lapis (GraphML + VDB BGE-M3)
   │
   ▼ [Query] proses/query_lightrag_scenario.py (Mode Tunggal CLI atau Mode Batch CSV)
hasil/hasil_query_lightrag_2lapis.csv (Question, Background_Scenario, Ground_Truth, Answer, Context)
```

---

## 2. Daftar Skrip & Peran Masing-Masing

| File | Fungsi & Penyesuaian |
| :--- | :--- |
| `proses/parsing_link_jdih.py` | Parser halaman salinan JDIH BPK (`.txt`). Mendukung normalisasi ID `UU`, `UUDrt`/`UU Darurat` (`uu-drt`), dan `Permen KKP`/`Permen KP` (`permen-kp`). |
| `proses/kompilasi_metadata.py` | Mengompilasi `input/data_mentah/*.txt` menjadi `hasil/metadata_regulasi.json` untuk 6 dokumen aktif (tanpa UU 11/2020), lengkap dengan deteksi ketidakcocokan isi `.txt` dan fallback metadata terverifikasi. |
| `proses/extract_and_chunk_3uu.py` | Mengekstrak 6 PDF di `input/` dan `input/perikanan/` menggunakan **MinerU v4** (`mineru-kit` / `mineru`, GPU A100) ke `hasil/mineru_raw/`, membersihkan Markdown ke `hasil/teks_md/`, dan melakukan pra-chunking ~512 token ber-header pasal kanonik ke `hasil/chunks_mentah/`. |
| `proses/graf_relasi_uu_asli.py` | Membangun graf Lapisan 1 dari `hasil/metadata_regulasi.json` dan 6 naskah Markdown. Mendukung multi-regulasi induk mandiri (`uu/2004/31`, `permen-kp/2005/5`, `permen-kp/2016/56`, `uu-drt/1951/12`, `uu/2023/1`) serta peraturan perubahan (`uu/2009/45`). |
| `proses/kepala_chunk.py` | Menyuntikkan header jangkar `VersiPasal` Lapisan 1 ke seluruh chunk 6 dokumen. |
| `proses/prompt_lightrag_layer2_v1.py` | Prompt LightRAG 2-Lapis V1 (`v1.0-lightrag-2lapis`) yang diperbarui untuk korpus 6 dokumen (tanpa UU 11/2020) dengan contoh ekstraksi UU Perikanan & Permen KKP 56/2016. |
| `proses/index_layer2_hpc.py` | Engine **LightRAG (`lightrag-hku`)** Lapisan 2 (Gemma 4:12B `think: false` + BGE-M3) + pemetaan `chunk-<md5>` $\rightarrow$ `versi_id` (`chunks_all_6doc_mapped.json`). |
| `proses/tautkan_layer_hirarki.py` | Menautkan graf Lapisan 2 ke Lapisan 1 menjadi `gabungan.graphml` & `entitas_baru_embed.json`. |
| `proses/sync_gabungan_to_lightrag.py` | Memasang `gabungan.graphml` ke `hasil/storage_lightrag_2lapis/` dan re-embed seluruh node Lapisan 1 ke `vdb_entities.json`. |
| `run_lightrag_2lapis.sbatch` | Skrip SLURM HPC A100 untuk menjalankan seluruh Tahap 0–6 otomatis dalam 1 job `sbatch` (termasuk pembersihan otomatis artefak lama UU 11/2020). |
| `run_query_scenario.sbatch` | Skrip SLURM HPC A100 untuk menjalankan query skenario tunggal maupun batch CSV via `sbatch`. |

---

## 3. Cara Menjalankan di Server HPC (via `git pull` + `sbatch`)

1. **Tarik pembaruan terbaru dari GitHub di HPC:**
   ```bash
   cd ~/task/lightrag_2lapis   # sesuaikan dengan folder repo Anda di HPC
   git pull origin main
   chmod +x *.sbatch proses/*.py
   ```
2. **Jalankan Indexing LightRAG 2-Lapis (6 Dokumen) via `sbatch`:**
   ```bash
   sbatch run_lightrag_2lapis.sbatch
   ```
   Pantau progresnya dengan `squeue -u $USER` dan `tail -f lightrag_2lapis_<JOB_ID>.log`.
   Setelah selesai, periksa laporan validasi & penautan:
   ```bash
   cat hasil/lapisan1/laporan_validasi_lapisan1.md
   cat hasil/graf_gabungan/laporan_penautan.md
   ```
3. **Jalankan Query LightRAG 2-Lapis pada Pertanyaan Skenario via `sbatch`:**
   ```bash
   # Uji 1 pertanyaan skenario default:
   sbatch run_query_scenario.sbatch

   # Uji coba 3 baris CSV:
   sbatch run_query_scenario.sbatch input/perikanan_federated_eval_gemma3judge.csv hasil/test_qa_lightrag.csv 3

   # Jalankan batch penuh:
   sbatch run_query_scenario.sbatch input/perikanan_federated_eval_gemma3judge.csv hasil/hasil_query_lightrag_2lapis.csv
   ```
