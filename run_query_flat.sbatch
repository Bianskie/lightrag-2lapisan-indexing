#!/bin/bash
#SBATCH --job-name=lightrag_flat_qa
#SBATCH --account=student
#SBATCH --partition=a100-long
#SBATCH --qos=a100_1gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=64G
#SBATCH --output=9_evaluasi_flat_tanpa_lapisan1/hasil_query/lightrag_flat_qa_%j.log

# ==============================================================================
# SLURM Batch Script: Batch Query 100 Skenario QA pada LightRAG Flat (Tanpa Lapisan 1)
# Menggunakan prompt_hukum.py yang 100% identik dengan hasil_3 (2-Lapis) agar
# perbandingan Flat vs 2-Lapis bersifat apples-to-apples!
#
# Argumen Posisional (opsional):
#   $1 = CSV_INPUT  : default 7_query_dan_evaluasi/input/scenario_perikanan_qa_input.csv
#   $2 = CSV_OUTPUT : default 9_evaluasi_flat_tanpa_lapisan1/hasil_query/hasil_query_lightrag_flat.csv
#   $3 = MAX_ROWS   : batas baris uji coba (kosongkan = semua 100 baris)
#
# Cara submit di HPC (dari ~/task/lightrag_2lapis):
#   sbatch run_query_flat.sbatch
# ==============================================================================

set -e

CSV_IN="${1:-7_query_dan_evaluasi/input/scenario_perikanan_qa_input.csv}"
CSV_OUT="${2:-9_evaluasi_flat_tanpa_lapisan1/hasil_query/hasil_query_lightrag_flat.csv}"
MAX_ROWS_ARG="${3:-}"
STORAGE_DIR="8_indexing_flat_tanpa_lapisan1/hasil/storage_lightrag_flat"

cd "${SLURM_SUBMIT_DIR:-$HOME/task/lightrag_2lapis}"
mkdir -p 9_evaluasi_flat_tanpa_lapisan1/hasil_query

if [ ! -f "$STORAGE_DIR/graph_chunk_entity_relation.graphml" ]; then
    echo "[ERROR] Storage LightRAG Flat tidak ditemukan di $STORAGE_DIR"
    echo "Jalankan sbatch run_indexing_flat.sbatch terlebih dahulu."
    exit 1
fi

[ -f "$HOME/.bashrc" ] && source "$HOME/.bashrc"
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate lightrag_env
export PATH="$HOME/ollama_local/bin:$HOME/bin:$PATH"
OLLAMA_BIN="$HOME/ollama_local/bin/ollama"
if [ ! -x "$OLLAMA_BIN" ]; then
    OLLAMA_BIN="$(command -v ollama)"
fi

export LLM_MODEL="gemma4:12b"
export EMBED_MODEL="bge-m3:latest"
export NUM_CTX=14336
export NUM_PREDICT=2048

export OLLAMA_MODELS="$HOME/task/lightrag_proses/models"
PORT=$((11600 + (${SLURM_JOB_ID:-100} % 1000)))
export OLLAMA_HOST="http://127.0.0.1:$PORT"

OLLAMA_HOST="127.0.0.1:$PORT" "$OLLAMA_BIN" serve >"/tmp/ollama_flat_qa_${SLURM_JOB_ID:-local}.log" 2>&1 &
OLLAMA_PID=$!
trap 'kill $OLLAMA_PID 2>/dev/null || true' EXIT

for i in $(seq 1 30); do
    if curl -sf "$OLLAMA_HOST/api/tags" >/dev/null 2>&1; then
        echo "[INFO] Server Ollama siap di $OLLAMA_HOST"
        break
    fi
    sleep 1
done

EXTRA_FLAGS=""
if [ -n "$MAX_ROWS_ARG" ]; then
    EXTRA_FLAGS="--max-rows $MAX_ROWS_ARG"
fi

echo "=================================================================="
echo "=== [QUERY FLAT] Batch Query LightRAG Flat + prompt_hukum.py ==="
echo "  Storage    : $STORAGE_DIR"
echo "  Input CSV  : $CSV_IN"
echo "  Output CSV : $CSV_OUT"
echo "  Max Rows   : ${MAX_ROWS_ARG:-SEMUA (100 baris)}"
echo "=================================================================="

python 7_query_dan_evaluasi/proses/query_lightrag_scenario.py \
    --working-dir "$STORAGE_DIR" \
    --csv "$CSV_IN" \
    --output "$CSV_OUT" \
    --use-prompt-hukum \
    $EXTRA_FLAGS
