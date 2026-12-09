# Panduan Lengkap Hulu ke Hilir — LightRAG 2-Lapis Hirarki V1 di Server HPC BRIN

Dokumen ini memandu seluruh proses dari awal sampai akhir (100% via `sbatch` di HPC BRIN Mahameru-AI) untuk **korpus 6 dokumen aktif (tanpa UU 11/2020)**:
1. Sinkronisasi kode, input PDF (6 dokumen), & data mentah metadata (`input/data_mentah/`) via Git (`git pull origin main`).
2. Verifikasi 6 file PDF regulasi di `input/` dan `input/perikanan/`.
3. Aktivasi Conda (`lightrag_env`), verifikasi lokasi Ollama (`~/ollama_local/bin/ollama` / `~/bin/ollama`), dan MinerU v4.
4. Eksekusi **Indexing LightRAG 2-Lapis (Tahap 0–6 untuk 6 Dokumen)** & **Query Skenario** via `sbatch`.
5. Panduan lengkap **Troubleshooting**.

---

## TAHAP 1: Tarik Pembaruan Terbaru dari GitHub di HPC

Masuk ke folder repositori Anda di HPC lalu tarik commit terbaru dari branch `main`:

```bash
cd ~/task/lightrag_2lapis   # atau lokasi clone repo lightrag-2lapisan-indexing Anda
git pull origin main
chmod +x *.sbatch */proses/*.py
```

Verifikasi seluruh **6 file PDF regulasi** (di `2_ekstraksi_mineru_dan_chunking/input/`) dan data mentah metadata (di `1_parsing_metadata_jdih/input/data_mentah/`) tersedia:

```bash
ls -lh 2_ekstraksi_mineru_dan_chunking/input/*.pdf \
       2_ekstraksi_mineru_dan_chunking/input/perikanan/*.pdf \
       1_parsing_metadata_jdih/input/data_mentah/*.txt
```

Pastikan 6 PDF ini muncul dan ukurannya tidak 0 byte:
1. `2_ekstraksi_mineru_dan_chunking/input/UU Nomor 31 Tahun 2004.pdf` (`uu/2004/31`)
2. `2_ekstraksi_mineru_dan_chunking/input/UU Nomor 45 Tahun 2009.pdf` (`uu/2009/45`)
3. `2_ekstraksi_mineru_dan_chunking/input/perikanan/2005permenkp005.pdf` (`permen-kp/2005/5`)
4. `2_ekstraksi_mineru_dan_chunking/input/perikanan/Permen KKP Nomor 56 Tahun 2016.pdf` (`permen-kp/2016/56`)
5. `2_ekstraksi_mineru_dan_chunking/input/perikanan/UU Darurat Nomor 12 Tahun 1951.pdf` (`uu-drt/1951/12`)
6. `2_ekstraksi_mineru_dan_chunking/input/perikanan/UU Nomor 1 Tahun 2023.pdf` (`uu/2023/1`)

*(Catatan: `2_ekstraksi_mineru_dan_chunking/hasil/mineru_raw/` dan `teks_md/` sudah tersedia sehingga MinerU otomatis di-skip bila dijalankan ulang tanpa `--force-extract`.)*

---

## TAHAP 5: Aktivasi Conda & Cek Lokasi Ollama + MinerU v4 (Tanpa Menjalankan Proses Berat)

### 1. Masuk ke Environment Conda `lightrag_env`
```bash
source ~/miniconda3/etc/profile.d/conda.sh
conda activate lightrag_env
```
Pastikan prompt berubah menjadi `(lightrag_env) [pharjawirya@mahoni01 lightrag_2lapis]$`.

### 2. Verifikasi Lokasi Ollama Anda di HPC
Berdasarkan konfigurasi akun HPC Anda (`pharjawirya`) di `ragas_eval` dan `pengujian_lightrag`:
- **Biner Ollama portabel:** `~/bin/ollama` (`/home/pharjawirya/bin/ollama`)
- **Penyimpanan model lokal:** `~/.ollama/models/`
- **Server Ollama bersama:** `mahoni01:11435` (`http://127.0.0.1:11435`)

Cek dengan 2 perintah ringan ini:
```bash
ls -lh ~/bin/ollama
OLLAMA_HOST=http://127.0.0.1:11435 ~/bin/ollama list
```
Pastikan `gemma4:12b` dan `bge-m3:latest` muncul (jika belum muncul, skrip `run_lightrag_2lapis.sbatch` akan otomatis melakukan `ollama pull` dari dalam *compute node*).

### 3. Pastikan Dependensi Environment Lengkap (via `sbatch`)
Jika `mineru`, `pymupdf`, atau `pyyaml` belum terpasang di `lightrag_env`, pasang via `sbatch`:
```bash
sbatch --account=student --partition=a100-short --qos=a100_1gpu --gres=gpu:1 \
  --output=setup_deps_%j.log \
  --wrap="source ~/miniconda3/etc/profile.d/conda.sh && conda activate lightrag_env && pip install -q 'mineru[core]>=4.0.0' pymupdf pyyaml tiktoken pandas tqdm httpx"
```

---

## TAHAP 6: Eksekusi Indexing LightRAG 2-Lapis (6 Dokumen) via `sbatch`

Jalankan seluruh tahapan (Tahap 0 Kompilasi Metadata $\rightarrow$ Tahap 1 Ekstraksi MinerU v4 $\rightarrow$ Tahap 2 Lapisan 1 $\rightarrow$ Tahap 3 Jangkar Chunk $\rightarrow$ Tahap 4 LightRAG Lapisan 2 $\rightarrow$ Tahap 5 Penautan $\rightarrow$ Tahap 6 Re-Embed Lapisan 1 ke LightRAG) melalui SLURM:

```bash
cd ~/task/lightrag_2lapis
sbatch run_lightrag_2lapis.sbatch
```

Pantau status dan log-nya:
```bash
squeue -u $USER
tail -f lightrag_2lapis_<JOB_ID>.log
```
*(Tekan `Ctrl + C` untuk keluar dari `tail -f` tanpa mematikan job).*

Setelah selesai (`[SELESAI] Pipeline Indexing LightRAG 2-Lapis (6 Dokumen) Selesai 100%!`), periksa laporan audit:
```bash
cat 3_graf_lapisan1_regulasi/hasil/laporan_validasi_lapisan1.md
cat 6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan/laporan_penautan.md
ls -lh 6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis/
```

---

## TAHAP 7: Eksekusi Tugas 5 (Query LightRAG 2-Lapis untuk Pertanyaan Skenario) via `sbatch`

1. **Uji 1 pertanyaan skenario default (memastikan chatbot menjawab lengkap dengan versi pasal & sanksi):**
   ```bash
   cd ~/task/lightrag_2lapis
   sbatch run_query_scenario.sbatch
   ```
   Cek jawabannya di `cat lightrag_2lapis_qa_<JOB_ID>.log`.

2. **Jalankan Batch CSV Pertanyaan Skenario** (salin dulu file CSV skenario ke `~/task/lightrag_2lapis/input/`, misalnya dari `~/task/ragas_task/input/perikanan_federated_eval_gemma3judge.csv`):
   ```bash
   cp ~/task/ragas_task/input/perikanan_federated_eval_gemma3judge.csv ~/task/lightrag_2lapis/input/

   # Uji 3 baris dulu:
   sbatch run_query_scenario.sbatch input/perikanan_federated_eval_gemma3judge.csv hasil/test_qa.csv 3

   # Jalankan penuh 100 baris:
   sbatch run_query_scenario.sbatch input/perikanan_federated_eval_gemma3judge.csv hasil/hasil_query_lightrag_2lapis.csv
   ```

---

## TAHAP 8: Panduan Troubleshooting (Solusi Jika Muncul Error di HPC)

### Error 1: `ollama: command not found` atau `~/bin/ollama: No such file or directory`
- **Penyebab:** Biner `ollama` tersimpan di direktori lain selain `~/bin/ollama` (misalnya `~/projek-legal-rag/bin/ollama` atau `/usr/local/bin/ollama`).
- **Solusi — Cari letak biner `ollama` Anda:**
  ```bash
  which ollama 2>/dev/null
  find ~ -maxdepth 4 -name "ollama" -type f 2>/dev/null
  ```
- Jika ketemu misalnya di `/home/pharjawirya/tools/ollama`, buat symlink ke `~/bin/ollama` supaya semua `.sbatch` langsung mengenalinya:
  ```bash
  mkdir -p ~/bin
  ln -sf /home/pharjawirya/tools/ollama ~/bin/ollama
  chmod +x ~/bin/ollama
  ```

### Error 2: `Connection refused` / `could not connect to ollama server` di Port `11435`
- **Penyebab:** Server Ollama bersama di `mahoni01:11435` sedang mati atau berjalan di port berbeda (misal `11434` atau `11500`).
- **Solusi:**
  1. Cek port Ollama yang aktif di `mahoni01`:
     ```bash
     ps aux | grep ollama
     ss -tulpn 2>/dev/null | grep 1143
     ```
  2. Cek juga letak folder model Anda (agar tidak mengunduh ulang 8+ GB):
     ```bash
     find ~ -maxdepth 3 -name "models" -type d 2>/dev/null
     ls -lh ~/.ollama/models/manifests/registry.ollama.ai/library/ 2>/dev/null
     ```
  3. Di dalam `run_lightrag_2lapis.sbatch` & `run_query_scenario.sbatch`, **sudah ada fallback otomatis**: jika `mahoni01:11435` tidak merespons, compute node otomatis menyalakan `OLLAMA_HOST=127.0.0.1:11435 ollama serve &`. Jika model Anda disimpan di folder non-default (misal `~/models`), cukup tambahkan `export OLLAMA_MODELS="$HOME/models"` di bagian atas file `.sbatch`.

### Error 3: `HTTP 404` / `model 'gemma4:12b' not found` (atau `bge-m3:latest` not found)
- **Penyebab:** Model belum ada di server Ollama yang sedang dituju.
- **Solusi:** Cek daftar model di `OLLAMA_HOST` yang dipakai:
  ```bash
  OLLAMA_HOST=http://127.0.0.1:11435 ~/bin/ollama list
  ```
  Jika benar-benar belum ada, `run_lightrag_2lapis.sbatch` sudah otomatis menjalankan `ollama pull "$M"` dari compute node.

### Error 4: `conda: command not found` atau `Could not find conda environment: lightrag_env`
- **Solusi:**
  ```bash
  find ~ -maxdepth 3 -name "conda.sh" 2>/dev/null
  source ~/miniconda3/etc/profile.d/conda.sh
  conda env list
  ```
  Jika nama env berbeda (misal `minirag`), ganti dengan `sed -i 's/lightrag_env/nama_env_kamu/g' *.sbatch`.

### Error 5: `Executable MinerU v4 tidak ditemukan` (`mineru: command not found`)
- **Solusi:** Cek di dalam `lightrag_env`:
  ```bash
  which mineru mineru-kit magic-pdf 2>/dev/null
  ```
  Jika belum terpasang, jalankan perintah instalasi `mineru[core]>=4.0.0 pymupdf` via `sbatch` pada Tahap 5.3.

### Error 6: `sbatch: error: QOSMaxMemoryPerJob` atau Job Terputus (*Time Limit* `a100-short`)
- Jika `QOSMaxMemoryPerJob` muncul, turunkan `#SBATCH --mem=100G` di `run_lightrag_2lapis.sbatch` menjadi `#SBATCH --mem=64G`.
- Jika job terputus di tengah jalan (misalnya saat MinerU sedang memproses UU 11/2020 769 halaman, atau saat indexing LightRAG), **cukup submit ulang `sbatch run_lightrag_2lapis.sbatch`**:
  - `extract_and_chunk_3uu.py` otomatis melewati (`[MINERU SKIP]`) dokumen yang sudah selesai diekstrak!
  - `query_lightrag_scenario.py` otomatis melanjutkan (`[RESUME]`) dari baris terakhir yang sudah tersimpan di CSV!
