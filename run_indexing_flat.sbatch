#!/bin/bash
#SBATCH --job-name=lightrag_flat_idx
#SBATCH --account=student
#SBATCH --partition=a100-long
#SBATCH --qos=a100_1gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=100G
#SBATCH --output=8_indexing_flat_tanpa_lapisan1/hasil/lightrag_flat_idx_%j.log

# ==============================================================================
# SLURM Batch Script: Indexing LightRAG Flat / 1-Lapis (TANPA Lapisan 1 & Metadata)
#
# Korpus: 6 Dokumen Mentah dari 2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/
#   - TANPA lapisan1.json, TANPA metadata_regulasi.json, TANPA kepala_chunk.py
#   - Model identik dengan 2-Lapis: gemma4:12b (think: false) + bge-m3:latest
#   - Output Storage: 8_indexing_flat_tanpa_lapisan1/hasil/storage_lightrag_flat/
#
# Cara submit di HPC (dari ~/task/lightrag_2lapis):
#   sbatch run_indexing_flat.sbatch
# ==============================================================================

set -e

cd "${SLURM_SUBMIT_DIR:-$HOME/task/lightrag_2lapis}"
mkdir -p 8_indexing_flat_tanpa_lapisan1/hasil/storage_lightrag_flat

[ -f "$HOME/.bashrc" ] && source "$HOME/.bashrc"
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate lightrag_env
export PATH="$HOME/ollama_local/bin:$HOME/bin:$PATH"
OLLAMA_BIN="$HOME/ollama_local/bin/ollama"
if [ ! -x "$OLLAMA_BIN" ]; then
    OLLAMA_BIN="$(command -v ollama)"
fi

export CONCURRENCY=1
export NUM_CTX=16384
export NUM_PREDICT=3072
export LLM_MODEL="gemma4:12b"
export EMBED_MODEL="bge-m3:latest"

export OLLAMA_MODELS="$HOME/task/lightrag_proses/models"
PORT=$((11600 + (${SLURM_JOB_ID:-100} % 1000)))
export OLLAMA_HOST="http://127.0.0.1:$PORT"

echo "=================================================================="
echo "[INFO] Job ID        : ${SLURM_JOB_ID:-local}"
echo "[INFO] Mode          : LightRAG FLAT (1-Lapis, Tanpa Lapisan 1 / Metadata)"
echo "[INFO] OLLAMA_BIN    : $OLLAMA_BIN"
echo "[INFO] Ollama Host   : $OLLAMA_HOST"
echo "[INFO] Ollama Models : $OLLAMA_MODELS"
echo "=================================================================="

OLLAMA_HOST="127.0.0.1:$PORT" "$OLLAMA_BIN" serve >"/tmp/ollama_flat_idx_${SLURM_JOB_ID:-local}.log" 2>&1 &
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
    if ! curl -s "$OLLAMA_HOST/api/tags" | grep -q "\"$M\""; then
        echo "[INFO] Mengunduh model $M ke Ollama..."
        OLLAMA_HOST="$OLLAMA_HOST" "$OLLAMA_BIN" pull "$M"
    fi
done

echo "=== [INDEXING FLAT] Memulai Indexing 6 Dokumen Mentah (Tanpa Lapisan 1) ==="
python 8_indexing_flat_tanpa_lapisan1/proses/index_flat_hpc.py \
    --chunks 2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/chunks_uu_31_2004.json \
    --chunks 2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/chunks_uu_45_2009.json \
    --chunks 2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/chunks_permen_kp_05_2005.json \
    --chunks 2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/chunks_permen_kkp_56_2016.json \
    --chunks 2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/chunks_uu_darurat_12_1951.json \
    --chunks 2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/chunks_uu_1_2023.json \
    --working-dir 8_indexing_flat_tanpa_lapisan1/hasil/storage_lightrag_flat \
    --batch-size 10

echo "=================================================================="
echo "[SELESAI] Indexing LightRAG Flat Selesai 100%!"
echo "  - Storage Siap Query: 8_indexing_flat_tanpa_lapisan1/hasil/storage_lightrag_flat/"
echo "  - Lanjutkan dengan  : sbatch run_query_flat.sbatch"
echo "=================================================================="
