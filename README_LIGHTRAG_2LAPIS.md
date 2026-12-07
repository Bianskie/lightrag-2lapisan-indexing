# LightRAG 2-Lapis Hirarki V1

Dokumentasi implementasi **Knowledge Graph 2-Lapis Hirarki V1 berbasis LightRAG (`lightrag-hku`)** dengan ekstraktor **MinerU v4**, LLM **Gemma 4:12B (`think: false`)**, dan Embedding **BGE-M3 (`bge-m3:latest`)** untuk memenuhi **Tugas 4 dan Tugas 5 Pabian**:

- **Tugas 4:** Pembangunan indeks graph **LightRAG** dengan 2 tahapan:
  1. **Lapisan 1 (Graf Relasi Regulasi):** Dibangun secara deterministik oleh kode dari metadata JDIH BPK (`metadata_regulasi.json`), ontologi `skema_relasi_regulasi.yaml` v1.2, serta naskah 3 dokumen perundangan.
  2. **Lapisan 2 (Graf Konten Norma berbasis LightRAG):** Diekstrak oleh **LightRAG** (Gemma 4:12B + BGE-M3) menggunakan **3 dokumen**:
     - `UU Nomor 31 Tahun 2004` (`uu/2004/31` — UU Induk Perikanan)
     - `UU Nomor 45 Tahun 2009` (`uu/2009/45` — UU Perubahan Perikanan)
     - `UU Nomor 11 Tahun 2020` (`uu/2020/11` — Omnibus Cipta Kerja, khusus **Pasal 27** sektor Perikanan)
  3. **Penautan & Re-Indexing Embedding:** Menggabungkan Lapisan 1 + Lapisan 2 menjadi `gabungan.graphml` dan menanamkan ulang vektor node Lapisan 1 (`entitas_baru_embed.json`) ke `vdb_entities.json` LightRAG.
- **Tugas 5:** Menjalankan **LightRAG 2-Lapis** dengan input **pertanyaan skenario** (`Background_Scenario` + `Question`) hingga menghasilkan output jawaban chatbot/LLM (`Answer`) beserta konteks retrieval (`Context`) yang siap disambungkan ke evaluasi RAGAS di tahap berikutnya.

---

## 1. Alur Pipeline 2-Lapis LightRAG (6 Tahap Indexing + Query Skenario)

```text
input/ (3 PDF: UU 31/2004, UU 45/2009, UU 11/2020)
   │
   ▼ [Tahap 1] proses/extract_and_chunk_3uu.py (MinerU v4 di GPU A100)
hasil/mineru_raw/ + hasil/teks_md/*.md + hasil/chunks_mentah/chunks_*.json
   │
   ▼ [Tahap 2] proses/graf_relasi_uu_asli.py (+ metadata_regulasi.json)
hasil/lapisan1/ (lapisan1.graphml, lapisan1.json, jangkar.json)
   │
   ▼ [Tahap 3] proses/kepala_chunk.py
hasil/chunks_berjangkar/ (chunks_uu31, chunks_uu45, chunks_uu11_pasal27)
   │
   ▼ [Tahap 4] proses/index_layer2_hpc.py (LightRAG + prompt_lightrag_layer2_v1.py + Gemma 4:12B)
hasil/storage_lightrag_lapisan2/ + chunks_all_3uu_mapped.json
   │
   ▼ [Tahap 5] proses/tautkan_layer_hirarki.py
hasil/graf_gabungan/ (gabungan.graphml, entitas_baru_embed.json, laporan_penautan.md)
   │
   ▼ [Tahap 6] proses/sync_gabungan_to_lightrag.py
hasil/storage_lightrag_2lapis/  <-- Storage Final LightRAG 2-Lapis (GraphML + VDB BGE-M3)
   │
   ▼ [Tugas 5] proses/query_lightrag_scenario.py (Mode Tunggal CLI atau Mode Batch CSV)
hasil/hasil_query_lightrag_2lapis.csv (Question, Background_Scenario, Ground_Truth, Answer, Context)
```

---

## 2. Daftar Perubahan & File Baru yang Ditambahkan

| File | Status | Fungsi & Penyesuaian |
| :--- | :---: | :--- |
| `proses/extract_and_chunk_3uu.py` | **BARU** | Mengekstrak 3 PDF di `input/` menggunakan **MinerU v4** (`mineru-kit` / `mineru`, GPU A100) ke `hasil/mineru_raw/`, otomatis mengisolasi **Pasal 27** (sektor Perikanan) dari UU 11/2020 ke `hasil/teks_md/`, lalu memecahnya menjadi chunk ~512 token ber-header pasal kanonik kompatibel `kepala_chunk.py`. |
| `proses/graf_relasi_uu_asli.py` | **DIPERBARUI** | Mengaktifkan metode **`parse_induk()`** yang sebelumnya belum diaktifkan, sehingga naskah asli `UU Nomor 31 Tahun 2004` (`uu/2004/31`) kini diparsing penuh menjadi node `Pasal` & `VersiPasal` asli sebelum ditimpa versi perubahan `UU 45/2009` dan `UU 11/2020`. |
| `proses/prompt_lightrag_layer2_v1.py` | **BARU** | Prompt LightRAG 2-Lapis **V1** (`v1.0-lightrag-2lapis`) yang mengadaptasi ontologi 2-Lapis (`skema_relasi_regulasi.yaml` v1.2) ke format tuple native **LightRAG (`lightrag-hku`)**: 8 jenis entitas, aturan jangkar Lapisan 1, 18 kata kunci relasi skema, contoh 3 UU, dan `rag_response` multi-versi. |
| `proses/index_layer2_hpc.py` | **DIGANTI TOTAL** | File sebelumnya berupa halaman HTML GitHub korup (455 KB). Diganti total dengan engine **LightRAG (`lightrag-hku`)** V1 + Gemma 4:12B (`think: false`, `NUM_CTX=16384`, `NUM_PREDICT=3072`, `CONCURRENCY=1`, 5x retry) + pemetaan otomatis `chunk-<md5>` -> `versi_id` (`chunks_all_3uu_mapped.json`) agar 100% cocok dengan `tautkan_layer_hirarki.py`. |
| `proses/sync_gabungan_to_lightrag.py` | **BARU** | Memasang `gabungan.graphml` ke storage final `hasil/storage_lightrag_2lapis/` dan melakukan re-indexing vektor (`vdb_entities.json`) untuk seluruh node Lapisan 1 dari `entitas_baru_embed.json` menggunakan `bge-m3:latest`. |
| `proses/query_lightrag_scenario.py` | **BARU** | Implementasi **Tugas 5**: Menjalankan query LightRAG 2-Lapis (`mode="mix"`, `top_k=6`, `chunk_top_k=25`, `max_total_tokens=7000`, `NUM_CTX=12288`) untuk input skenario tunggal maupun batch CSV (`Background_Scenario` + `Question` -> `Answer` + `Context`). |
| `run_lightrag_2lapis.sbatch` | **BARU** | Skrip SLURM HPC A100 untuk menjalankan seluruh 6 tahapan **Tugas 4** otomatis dalam 1 job `sbatch`. |
| `run_query_scenario.sbatch` | **BARU** | Skrip SLURM HPC A100 untuk menjalankan **Tugas 5** (uji skenario tunggal maupun batch CSV) via `sbatch`. |

---

## 3. Cara Menjalankan di Server HPC (100% via `sbatch`)

1. **Upload folder `lightrag_ragas/` ke HPC** (misal ke `~/task/lightrag_ragas/`), lalu rapikan format baris & izin file:
   ```bash
   cd ~/task/lightrag_ragas
   sed -i 's/\r$//' *.sbatch proses/*.py
   chmod +x *.sbatch proses/*.py
   ```
2. **Pastikan `mineru[core]>=4.0.0`, `pymupdf`, dan dependensi pendukung terpasang di `lightrag_env`** (jalankan via `sbatch` jika belum ada):
   ```bash
   sbatch --account=student --partition=a100-short --qos=a100_1gpu --gres=gpu:1 \
     --wrap="source ~/miniconda3/etc/profile.d/conda.sh && conda activate lightrag_env && pip install -q 'mineru[core]>=4.0.0' pymupdf pyyaml tiktoken pandas tqdm httpx"
   ```
3. **Jalankan Tugas 4 (Indexing LightRAG 2-Lapis untuk 3 UU) via `sbatch`:**
   ```bash
   sbatch run_lightrag_2lapis.sbatch
   ```
   Pantau progresnya dengan `squeue -u $USER` dan `tail -f lightrag_2lapis_<JOB_ID>.log`.
   Setelah selesai, periksa laporan validasi & penautan:
   ```bash
   cat hasil/lapisan1/laporan_validasi_lapisan1.md
   cat hasil/graf_gabungan/laporan_penautan.md
   ```
4. **Jalankan Tugas 5 (Query LightRAG 2-Lapis pada Pertanyaan Skenario) via `sbatch`:**
   - **Uji 1 pertanyaan skenario default:**
     ```bash
     sbatch run_query_scenario.sbatch
     ```
   - **Jalankan batch CSV pertanyaan skenario** (misal menggunakan CSV `Scenario-Perikanan-QA` yang disalin ke `input/`):
     ```bash
     # Uji coba 3 baris dulu:
     sbatch run_query_scenario.sbatch input/perikanan_federated_eval_gemma3judge.csv hasil/test_qa_lightrag.csv 3

     # Jalankan 100 baris penuh:
     sbatch run_query_scenario.sbatch input/perikanan_federated_eval_gemma3judge.csv hasil/hasil_query_lightrag_2lapis.csv
     ```
5. *(Opsional)* **Buat Visualisasi Graf Interaktif HTML** dari `gabungan.graphml`:
   ```bash
   sbatch --account=student --partition=a100-short --qos=a100_1gpu --gres=gpu:1 \
     --wrap="source ~/miniconda3/etc/profile.d/conda.sh && conda activate lightrag_env && python proses/generate_html_graph.py --input hasil/graf_gabungan/gabungan.graphml --output hasil/graf_gabungan/visualisasi_lightrag_2lapis.html"
   ```
