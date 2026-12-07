#!/bin/bash
#SBATCH --job-name=lightrag_2lapis_3uu
#SBATCH --account=student
#SBATCH --partition=a100-short
#SBATCH --qos=a100_1gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=100G
#SBATCH --output=lightrag_2lapis_%j.log

# ==============================================================================
# SLURM Batch Script: Pipeline Lengkap Indexing LightRAG 2-Lapis Hirarki (Tugas 4 Pabian)
#
# Korpus 3 Dokumen:
#   1. UU Nomor 31 Tahun 2004 (uu/2004/31 — Induk)
#   2. UU Nomor 45 Tahun 2009 (uu/2009/45 — Perubahan)
#   3. UU Nomor 11 Tahun 2020 (uu/2020/11 — Omnibus Cipta Kerja, Filter Domain Kelautan & Perikanan)
#
# Model:
#   - Ekstraktor PDF : MinerU v4 (-b pipeline di GPU A100) + PyMuPDF pre-slice (±2 hal) utk UU 11/2020
#   - LLM Extraction : gemma4:12b (think: false, temperature=0.0, num_ctx=16384)
#   - Embedding      : bge-m3:latest (dim=1024)
#
# Catatan:
#   - TANPA --force-extract agar hasil/mineru_raw/uu_31_2004 & uu_45_2009 otomatis di-skip ([MINERU SKIP]).
#
# Cara submit di HPC:
#   sbatch run_lightrag_2lapis.sbatch
# ==============================================================================

set -e

cd "${SLURM_SUBMIT_DIR:-$(pwd)}"
mkdir -p hasil/mineru_raw hasil/teks_md hasil/chunks_mentah hasil/lapisan1 hasil/chunks_berjangkar hasil/storage_lightrag_lapisan2 hasil/graf_gabungan hasil/storage_lightrag_2lapis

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
echo "[TAHAP 1/6] Ekstraksi MinerU v4 (pipeline GPU A100) & Pra-Chunking 3 UU"
echo "=================================================================="
python proses/extract_and_chunk_3uu.py \
    --input-dir ../input \
    --mineru-dir ../hasil/mineru_raw \
    --out-md-dir ../hasil/teks_md \
    --out-chunk-dir ../hasil/chunks_mentah \
    --device cuda \
    --buffer-pages 2

echo "=================================================================="
echo "[TAHAP 2/6] Pembangunan Graf Lapisan 1 (Metadata BPK JDIH + 3 UU)"
echo "=================================================================="
python proses/graf_relasi_uu_asli.py \
    --metadata proses/metadata_regulasi.json \
    --induk uu/2004/31 \
    --teks "uu/2004/31=hasil/teks_md/UU_Nomor_31_Tahun_2004.md" \
    --teks "uu/2009/45=hasil/teks_md/UU_Nomor_45_Tahun_2009.md" \
    --teks "uu/2020/11=hasil/teks_md/UU_Nomor_11_Tahun_2020_Kelautan_Perikanan.md" \
    --out hasil/lapisan1

echo "=================================================================="
echo "[TAHAP 3/6] Injeksi Header Jangkar VersiPasal ke Chunk 3 UU"
echo "=================================================================="
python proses/kepala_chunk.py \
    --chunks hasil/chunks_mentah/chunks_uu_31_2004.json \
    --lapisan1 hasil/lapisan1/lapisan1.json \
    --sumber uu/2004/31 \
    --induk uu/2004/31 \
    --out hasil/chunks_berjangkar/chunks_uu31_berjangkar.json

python proses/kepala_chunk.py \
    --chunks hasil/chunks_mentah/chunks_uu_45_2009.json \
    --lapisan1 hasil/lapisan1/lapisan1.json \
    --sumber uu/2009/45 \
    --induk uu/2004/31 \
    --out hasil/chunks_berjangkar/chunks_uu45_berjangkar.json

# Baca daftar pasal pengubah UU 11/2020 yang terjaring (default: Pasal 18,Pasal 19,Pasal 27)
PASAL_OMNIBUS="Pasal 18,Pasal 19,Pasal 27"
if [ -f "hasil/teks_md/uu_11_2020_pasal_terjaring.json" ]; then
    PASAL_DETECTED=$(python -c "import json; d=json.load(open('hasil/teks_md/uu_11_2020_pasal_terjaring.json')); print(','.join(d.get('pasal_pengubah', [])))" 2>/dev/null || true)
    if [ -n "$PASAL_DETECTED" ]; then
        PASAL_OMNIBUS="$PASAL_DETECTED"
    fi
fi
echo "[INFO] Pasal pengubah omnibus UU 11/2020: $PASAL_OMNIBUS"

python proses/kepala_chunk.py \
    --chunks hasil/chunks_mentah/chunks_uu_11_2020_kelautan_perikanan.json \
    --lapisan1 hasil/lapisan1/lapisan1.json \
    --sumber uu/2020/11 \
    --induk uu/2004/31 \
    --pasal-pengubah "$PASAL_OMNIBUS" \
    --out hasil/chunks_berjangkar/chunks_uu11_kelautan_perikanan_berjangkar.json

echo "=================================================================="
echo "[TAHAP 4/6] Indexing LightRAG Lapisan 2 (Gemma 4:12B + BGE-M3)"
echo "=================================================================="
python proses/index_layer2_hpc.py \
    --chunks hasil/chunks_berjangkar/chunks_uu31_berjangkar.json \
    --chunks hasil/chunks_berjangkar/chunks_uu45_berjangkar.json \
    --chunks hasil/chunks_berjangkar/chunks_uu11_kelautan_perikanan_berjangkar.json \
    --working-dir hasil/storage_lightrag_lapisan2 \
    --mapped-chunks-out hasil/chunks_berjangkar/chunks_all_3uu_mapped.json

echo "=================================================================="
echo "[TAHAP 5/6] Penautan Graf Lapisan 2 (LightRAG) ke Lapisan 1"
echo "=================================================================="
python proses/tautkan_layer_hirarki.py \
    --graf hasil/storage_lightrag_lapisan2/graph_chunk_entity_relation.graphml \
    --chunks hasil/chunks_berjangkar/chunks_all_3uu_mapped.json \
    --lapisan1 hasil/lapisan1 \
    --metadata proses/metadata_regulasi.json \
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
echo "[SELESAI] Pipeline Indexing LightRAG 2-Lapis (3 UU) Selesai 100%!"
echo "  - Lapisan 1          : hasil/lapisan1/lapisan1.graphml"
echo "  - Graf Gabungan      : hasil/graf_gabungan/gabungan.graphml"
echo "  - Storage Siap Query : hasil/storage_lightrag_2lapis/"
echo "=================================================================="
