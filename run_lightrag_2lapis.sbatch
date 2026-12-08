#!/bin/bash
#SBATCH --job-name=lightrag_2lapis_6doc
#SBATCH --account=student
#SBATCH --partition=a100-short
#SBATCH --qos=a100_1gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=100G
#SBATCH --output=lightrag_2lapis_%j.log

# ==============================================================================
# SLURM Batch Script: Pipeline Lengkap Indexing LightRAG 2-Lapis Hirarki (6 Dokumen)
#
# Korpus Aktif 6 Dokumen (UU 11/2020 telah dihapus):
#   1. UU Nomor 31 Tahun 2004          (uu/2004/31       — Induk UU Perikanan)
#   2. UU Nomor 45 Tahun 2009          (uu/2009/45       — Perubahan atas UU 31/2004)
#   3. Permen KP Nomor PER.05/MEN/2005 (permen-kp/2005/5 — Tindakan Karantina Ikan)
#   4. Permen KKP Nomor 56 Tahun 2016  (permen-kp/2016/56— Larangan Lobster, Kepiting, Rajungan)
#   5. UU Darurat Nomor 12 Tahun 1951  (uu-drt/1951/12   — Senjata Api & Bahan Peledak)
#   6. UU Nomor 1 Tahun 2023           (uu/2023/1        — Kitab Undang-Undang Hukum Pidana / KUHP)
#
# Model:
#   - Ekstraktor PDF : MinerU v4 (pipeline di GPU A100)
#   - LLM Extraction : gemma4:12b (think: false, temperature=0.0, num_ctx=16384)
#   - Embedding      : bge-m3:latest (dim=1024)
#
# Catatan:
#   - Metadata Lapisan 1 dikompilasi otomatis ke hasil/metadata_regulasi.json
#     dari input/data_mentah/ (+ fallback terverifikasi), tanpa mengubah proses/metadata_regulasi.json.
#   - TANPA --force-extract agar hasil/mineru_raw/uu_31_2004 & uu_45_2009 otomatis di-skip.
#   - Artefak lama UU 11/2020 (jika masih tersisa di HPC) dibersihkan otomatis sebelum indexing.
#
# Cara submit di HPC:
#   sbatch run_lightrag_2lapis.sbatch
# ==============================================================================

set -e

cd "${SLURM_SUBMIT_DIR:-$(pwd)}"
mkdir -p hasil/mineru_raw hasil/teks_md hasil/chunks_mentah hasil/lapisan1 hasil/chunks_berjangkar hasil/storage_lightrag_lapisan2 hasil/graf_gabungan hasil/storage_lightrag_2lapis

# 0. Bersihkan artefak lama UU 11/2020 jika masih ada agar tidak mencemari indeks 6 dokumen
rm -rf hasil/mineru_raw/uu_11_2020* \
       hasil/teks_md/UU_Nomor_11_Tahun_2020* \
       hasil/teks_md/uu_11_2020* \
       hasil/chunks_mentah/chunks_uu_11_2020* \
       hasil/chunks_berjangkar/chunks_uu11* \
       hasil/chunks_berjangkar/chunks_all_3uu_mapped.json 2>/dev/null || true

if [ -f "hasil/storage_lightrag_lapisan2/kv_store_doc_status.json" ] && grep -q "uu/2020/11" "hasil/storage_lightrag_lapisan2/kv_store_doc_status.json" 2>/dev/null; then
    echo "[INFO] Terdeteksi indeks lama yang masih memuat uu/2020/11 — mereset storage Lapisan 2 untuk rebuild bersih 6 dokumen..."
    rm -rf hasil/storage_lightrag_lapisan2 hasil/storage_lightrag_2lapis hasil/graf_gabungan hasil/lapisan1
    mkdir -p hasil/lapisan1 hasil/storage_lightrag_lapisan2 hasil/graf_gabungan hasil/storage_lightrag_2lapis
fi

if [ -f "hasil/storage_lightrag_lapisan2/kv_store_text_chunks.json" ] && grep -q "data:image/" "hasil/storage_lightrag_lapisan2/kv_store_text_chunks.json" 2>/dev/null; then
    echo "[INFO] Terdeteksi chunk gambar base64 (data:image/) di storage Lapisan 2 — mereset storage untuk rebuild bersih..."
    rm -rf hasil/storage_lightrag_lapisan2 hasil/storage_lightrag_2lapis hasil/graf_gabungan
    mkdir -p hasil/storage_lightrag_lapisan2 hasil/graf_gabungan hasil/storage_lightrag_2lapis
fi

# 1. Aktifkan Environment Conda & PATH Ollama (v0.40.16 di ollama_local)
[ -f "$HOME/.bashrc" ] && source "$HOME/.bashrc"
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate lightrag_env
export PATH="$HOME/ollama_local/bin:$HOME/bin:$PATH"

export CONCURRENCY=1
export NUM_CTX=16384
export NUM_PREDICT=3072
export LLM_MODEL="gemma4:12b"
export EMBED_MODEL="bge-m3:latest"

# 2. Ollama Lokal di Compute Node A100 (Port Dinamis Anti-Collision)
export OLLAMA_MODELS="$HOME/task/lightrag_proses/models"
PORT=$((11600 + ($SLURM_JOB_ID % 1000)))
export OLLAMA_HOST="http://127.0.0.1:$PORT"

echo "[INFO] Menyalakan Ollama lokal di compute node ($OLLAMA_HOST) dengan OLLAMA_MODELS=$OLLAMA_MODELS..."
OLLAMA_HOST="127.0.0.1:$PORT" ollama serve >"/tmp/ollama_${SLURM_JOB_ID}.log" 2>&1 &
OLLAMA_PID=$!
trap 'kill $OLLAMA_PID 2>/dev/null || true' EXIT

for i in $(seq 1 30); do
    if curl -sf "$OLLAMA_HOST/api/tags" >/dev/null 2>&1; then
        echo "[INFO] Server Ollama siap di $OLLAMA_HOST"
        break
    fi
    sleep 1
done

for M in "$LLM_MODEL" "$EMBED_MODEL"; do
    if ! curl -s "$OLLAMA_HOST/api/tags" | grep -q "$M"; then
        echo "[INFO] Mengunduh model $M ke Ollama..."
        OLLAMA_HOST="$OLLAMA_HOST" ollama pull "$M"
    fi
done

echo "=================================================================="
echo "[TAHAP 0/6] Kompilasi Metadata Regulasi (input/data_mentah -> hasil/metadata_regulasi.json)"
echo "=================================================================="
python proses/kompilasi_metadata.py \
    --data-dir input/data_mentah \
    --out hasil/metadata_regulasi.json

echo "=================================================================="
echo "[TAHAP 1/6] Ekstraksi MinerU v4 (GPU A100) & Pra-Chunking 6 Dokumen"
echo "=================================================================="
python proses/extract_and_chunk_3uu.py \
    --input-dir ../input \
    --mineru-dir ../hasil/mineru_raw \
    --out-md-dir ../hasil/teks_md \
    --out-chunk-dir ../hasil/chunks_mentah \
    --device cuda

echo "=================================================================="
echo "[TAHAP 2/6] Pembangunan Graf Lapisan 1 (Metadata JDIH BPK + 6 Dokumen)"
echo "=================================================================="
python proses/graf_relasi_uu_asli.py \
    --metadata hasil/metadata_regulasi.json \
    --induk uu/2004/31 \
    --teks "uu/2004/31=hasil/teks_md/UU_Nomor_31_Tahun_2004.md" \
    --teks "uu/2009/45=hasil/teks_md/UU_Nomor_45_Tahun_2009.md" \
    --teks "permen-kp/2005/5=hasil/teks_md/Permen_KP_Nomor_05_Tahun_2005.md" \
    --teks "permen-kp/2016/56=hasil/teks_md/Permen_KKP_Nomor_56_Tahun_2016.md" \
    --teks "uu-drt/1951/12=hasil/teks_md/UU_Darurat_Nomor_12_Tahun_1951.md" \
    --teks "uu/2023/1=hasil/teks_md/UU_Nomor_1_Tahun_2023.md" \
    --out hasil/lapisan1

echo "=================================================================="
echo "[TAHAP 3/6] Injeksi Header Jangkar VersiPasal ke Chunk 6 Dokumen"
echo "=================================================================="
python proses/kepala_chunk.py \
    --chunks hasil/chunks_mentah/chunks_uu_31_2004.json \
    --lapisan1 hasil/lapisan1/lapisan1.json \
    --sumber uu/2004/31 \
    --induk uu/2004/31 \
    --laporan-md hasil/chunks_berjangkar/laporan_injeksi_uu31.md \
    --out hasil/chunks_berjangkar/chunks_uu31_berjangkar.json

python proses/kepala_chunk.py \
    --chunks hasil/chunks_mentah/chunks_uu_45_2009.json \
    --lapisan1 hasil/lapisan1/lapisan1.json \
    --sumber uu/2009/45 \
    --induk uu/2004/31 \
    --laporan-md hasil/chunks_berjangkar/laporan_injeksi_uu45.md \
    --out hasil/chunks_berjangkar/chunks_uu45_berjangkar.json

python proses/kepala_chunk.py \
    --chunks hasil/chunks_mentah/chunks_permen_kp_05_2005.json \
    --lapisan1 hasil/lapisan1/lapisan1.json \
    --sumber permen-kp/2005/5 \
    --induk permen-kp/2005/5 \
    --laporan-md hasil/chunks_berjangkar/laporan_injeksi_permenkp05_2005.md \
    --out hasil/chunks_berjangkar/chunks_permenkp05_2005_berjangkar.json

python proses/kepala_chunk.py \
    --chunks hasil/chunks_mentah/chunks_permen_kkp_56_2016.json \
    --lapisan1 hasil/lapisan1/lapisan1.json \
    --sumber permen-kp/2016/56 \
    --induk permen-kp/2016/56 \
    --laporan-md hasil/chunks_berjangkar/laporan_injeksi_permenkkp56_2016.md \
    --out hasil/chunks_berjangkar/chunks_permenkkp56_2016_berjangkar.json

python proses/kepala_chunk.py \
    --chunks hasil/chunks_mentah/chunks_uu_darurat_12_1951.json \
    --lapisan1 hasil/lapisan1/lapisan1.json \
    --sumber uu-drt/1951/12 \
    --induk uu-drt/1951/12 \
    --laporan-md hasil/chunks_berjangkar/laporan_injeksi_uudrt12_1951.md \
    --out hasil/chunks_berjangkar/chunks_uudrt12_1951_berjangkar.json

python proses/kepala_chunk.py \
    --chunks hasil/chunks_mentah/chunks_uu_1_2023.json \
    --lapisan1 hasil/lapisan1/lapisan1.json \
    --sumber uu/2023/1 \
    --induk uu/2023/1 \
    --laporan-md hasil/chunks_berjangkar/laporan_injeksi_uu1_2023.md \
    --out hasil/chunks_berjangkar/chunks_uu1_2023_berjangkar.json

echo "=================================================================="
echo "[TAHAP 4/6] Indexing LightRAG Lapisan 2 (Gemma 4:12B + BGE-M3 — 6 Dokumen)"
echo "=================================================================="
python proses/index_layer2_hpc.py \
    --chunks hasil/chunks_berjangkar/chunks_uu31_berjangkar.json \
    --chunks hasil/chunks_berjangkar/chunks_uu45_berjangkar.json \
    --chunks hasil/chunks_berjangkar/chunks_permenkp05_2005_berjangkar.json \
    --chunks hasil/chunks_berjangkar/chunks_permenkkp56_2016_berjangkar.json \
    --chunks hasil/chunks_berjangkar/chunks_uudrt12_1951_berjangkar.json \
    --chunks hasil/chunks_berjangkar/chunks_uu1_2023_berjangkar.json \
    --working-dir hasil/storage_lightrag_lapisan2 \
    --mapped-chunks-out hasil/chunks_berjangkar/chunks_all_6doc_mapped.json

echo "=================================================================="
echo "[TAHAP 5/6] Penautan Graf Lapisan 2 (LightRAG) ke Lapisan 1"
echo "=================================================================="
python proses/tautkan_layer_hirarki.py \
    --graf hasil/storage_lightrag_lapisan2/graph_chunk_entity_relation.graphml \
    --chunks hasil/chunks_berjangkar/chunks_all_6doc_mapped.json \
    --lapisan1 hasil/lapisan1 \
    --metadata hasil/metadata_regulasi.json \
    --skema proses/skema_relasi_regulasi.yaml \
    --out hasil/graf_gabungan

echo "=================================================================="
echo "[TAHAP 6/6] Sinkronisasi Graf Gabungan & Re-Embed Lapisan 1 ke LightRAG"
echo "=================================================================="
python proses/sync_gabungan_to_lightrag.py \
    --layer2-storage ../hasil/storage_lightrag_lapisan2 \
    --gabungan-graphml ../hasil/graf_gabungan/gabungan.graphml \
    --entitas-baru ../hasil/graf_gabungan/entitas_baru_embed.json \
    --out-storage ../hasil/storage_lightrag_2lapis

echo "=================================================================="
echo "[SELESAI] Pipeline Indexing LightRAG 2-Lapis (6 Dokumen) Selesai 100%!"
echo "  - Metadata Lapisan 1 : hasil/metadata_regulasi.json"
echo "  - Lapisan 1          : hasil/lapisan1/lapisan1.graphml"
echo "  - Graf Gabungan      : hasil/graf_gabungan/gabungan.graphml"
echo "  - Storage Siap Query : hasil/storage_lightrag_2lapis/"
echo "=================================================================="
