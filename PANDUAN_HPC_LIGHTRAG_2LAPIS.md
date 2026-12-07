# Panduan Lengkap Hulu ke Hilir — LightRAG 2-Lapis Hirarki V1 di Server HPC BRIN

Dokumen ini memandu seluruh proses dari awal sampai akhir (100% via `sbatch` di HPC BRIN Mahameru-AI):
1. Transfer skema, metadata, & seluruh skrip via GitHub Gist (`lightrag_2lapis_v1.b64`).
2. Persiapan folder kerja & 3 file PDF regulasi di HPC.
3. Aktivasi Conda (`lightrag_env`), verifikasi lokasi Ollama (`~/bin/ollama`, `~/.ollama/models`, `mahoni01:11435`), dan MinerU v4.
4. Eksekusi **Tugas 4** (Indexing LightRAG 2-Lapis untuk 3 UU) & **Tugas 5** (Query Skenario) via `sbatch`.
5. Panduan lengkap **Troubleshooting** (jika muncul `not found`, `Connection refused`, `404 model not found`, dsb.).

---

## TAHAP 1: Upload Paket Skema & Skrip (`lightrag_2lapis_v1.b64`) ke GitHub Gist

File **`d:\magang brin\lightrag_ragas\lightrag_2lapis_v1.b64`** sudah berisi **16 file lengkap berformat Linux (LF)** (skema YAML, `metadata_regulasi.json`, seluruh skrip `proses/*.py`, `run_lightrag_2lapis.sbatch`, `run_query_scenario.sbatch`, dan `README_LIGHTRAG_2LAPIS.md`) yang dikompres `tar.xz` + dipotong 76 karakter/baris (ukuran sangat ringan ~40–50 KB, **dijamin tidak Error 500** di Gist).

1. Di VS Code laptop Anda, buka **`d:\magang brin\lightrag_ragas\lightrag_2lapis_v1.b64`**.
2. Tekan **`Ctrl + A`** lalu **`Ctrl + C`**.
3. Buka **[https://gist.github.com/](https://gist.github.com/)** di browser.
4. Isi nama file: `lightrag_2lapis_v1.b64`, paste isinya, lalu klik **Create secret gist**.
5. Klik tombol **Raw** di pojok kanan atas Gist, lalu salin URL Raw dari *address bar* browser Anda.

---

## TAHAP 2: Login ke HPC & Pembuatan Folder Kerja (Hulu)

1. Login ke server HPC:
   ```bash
   ssh pharjawirya@<alamat-hpc>
   ```
2. Cek dulu isi folder `~/task/` agar tidak bentrok dengan folder `ragas_task` atau `lightrag_testing` yang lama:
   ```bash
   ls -la ~/task/
   ```
3. Buat folder kerja baru khusus LightRAG 2-Lapis (misalnya `~/task/lightrag_2lapis`) beserta subfolder `input/` dan `hasil/`:
   ```bash
   mkdir -p ~/task/lightrag_2lapis/input
   mkdir -p ~/task/lightrag_2lapis/hasil
   cd ~/task/lightrag_2lapis
   pwd
   # Output: /home/pharjawirya/task/lightrag_2lapis
   ```
   *(Jika folder `~/task/lightrag_2lapis` sudah pernah ada sebelumnya dan ingin dibersihkan dari file lama, amankan dulu dengan `mkdir -p arsip_lama && mv *.sbatch proses/ arsip_lama/ 2>/dev/null || true`.)*

---

## TAHAP 3: Ekstrak Paket Gist ke Folder `~/task/lightrag_2lapis`

Masih di dalam `~/task/lightrag_2lapis`, jalankan perintah ini (perhatikan huruf **`-xJvf`** dengan **`J` besar** untuk `tar.xz`):

```bash
cd ~/task/lightrag_2lapis
curl -sL "<TEMPEL_URL_RAW_GIST_DI_SINI>" | base64 -d | tar -xJvf -
chmod +x *.sbatch proses/*.py
ls -lh
ls -lh proses/
```

*(Cadangan tanpa Gist: karena ukurannya hanya ~40–50 KB, Anda bisa ketik `cat << 'EOF' | base64 -d | tar -xJvf -`, paste isi `lightrag_2lapis_v1.b64`, Enter, ketik `EOF`, lalu Enter.)*

---

## TAHAP 4: Memasukkan 3 File PDF Regulasi ke `~/task/lightrag_2lapis/input/`

File PDF **tidak** dimasukkan ke Gist karena `UU_Nomor_11_Tahun_2020-compressed.pdf` berukuran ~15 MB (terlalu besar untuk Gist). Masukkan ketiga PDF ke `~/task/lightrag_2lapis/input/` dengan salah satu cara berikut:

- **Cara A (Dari PowerShell Laptop via `scp`):**
  ```powershell
  scp "d:\magang brin\lightrag_ragas\input\*.pdf" pharjawirya@<alamat-hpc>:~/task/lightrag_2lapis/input/
  ```
- **Cara B (Drag & Drop di VS Code Remote-SSH / MobaXterm):**
  Tarik ketiga file PDF dari `d:\magang brin\lightrag_ragas\input\` ke `/home/pharjawirya/task/lightrag_2lapis/input/`.
- **Cara C (Cek jika PDF sudah ada di folder lain di HPC):**
  ```bash
  find ~ -name "*45*2009*.pdf" -o -name "*31*2004*.pdf" -o -name "*11*2020*.pdf" 2>/dev/null
  ```

**Verifikasi kelengkapan 3 PDF di HPC:**
```bash
ls -lh ~/task/lightrag_2lapis/input/
```
Pastikan ketiga file ini muncul dan ukurannya tidak 0 byte:
1. `UU Nomor 31 Tahun 2004.pdf` (~401 KB)
2. `UU Nomor 45 Tahun 2009.pdf` (~188 KB)
3. `UU_Nomor_11_Tahun_2020-compressed.pdf` (~15 MB)

*(Bonus Hemat Waktu: Jika Anda sudah punya hasil ekstraksi MinerU v4 `UU Nomor 45 Tahun 2009` dari eksperimen sebelumnya di `~/task/lightrag_testing/data/UU_Nomor_45_Tahun_2009/`, salin ke `~/task/lightrag_2lapis/hasil/mineru_raw/uu_45_2009/` agar MinerU otomatis melewati UU 45/2009!)*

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

## TAHAP 6: Eksekusi Tugas 4 (Indexing LightRAG 2-Lapis 3 UU) via `sbatch`

Jalankan seluruh 6 tahapan Tugas 4 (Ekstraksi MinerU v4 $\rightarrow$ Lapisan 1 $\rightarrow$ Jangkar Chunk $\rightarrow$ LightRAG Lapisan 2 $\rightarrow$ Penautan $\rightarrow$ Re-Embed Lapisan 1 ke LightRAG) melalui SLURM:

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

Setelah selesai (`[SELESAI] Pipeline Indexing LightRAG 2-Lapis (3 UU) Selesai 100%!`), periksa laporan audit:
```bash
cat hasil/lapisan1/laporan_validasi_lapisan1.md
cat hasil/graf_gabungan/laporan_penautan.md
ls -lh hasil/storage_lightrag_2lapis/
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
