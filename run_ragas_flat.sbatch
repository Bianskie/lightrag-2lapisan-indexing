#!/bin/bash
#SBATCH --job-name=ragas_flat_eval
#SBATCH --account=student
#SBATCH --partition=a100-long
#SBATCH --qos=a100_1gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=64G
#SBATCH --output=9_evaluasi_flat_tanpa_lapisan1/hasil_evaluasi/ragas_flat_eval_%j.log

# ==============================================================================
# SLURM Batch Script: Evaluasi RAGAS pada Output LightRAG Flat (Tanpa Lapisan 1)
#
# Argumen Posisional:
#   $1 = JUDGE      : all | gemma3:12b | gemma4:26b | gemma4:31b | qwen4 | gpt-5.4 (default: gemma4:31b)
#   $2 = CSV_INPUT  : default 9_evaluasi_flat_tanpa_lapisan1/hasil_query/hasil_query_lightrag_flat.csv
#   $3 = MAX_ROWS   : batas baris uji coba (kosongkan = semua 100 baris)
#   $4 = OUTPUT_DIR : default 9_evaluasi_flat_tanpa_lapisan1/hasil_evaluasi
#
# Contoh Pemakaian di HPC (dari ~/task/lightrag_2lapis):
#   sbatch run_ragas_flat.sbatch gemma4:31b
#   sbatch run_ragas_flat.sbatch qwen4
#   export OPENAI_API_KEY="sk-..." && sbatch --export=ALL run_ragas_flat.sbatch gpt-5.4
# ==============================================================================

set -e

JUDGE="${1:-gemma4:31b}"
CSV_IN="${2:-9_evaluasi_flat_tanpa_lapisan1/hasil_query/hasil_query_lightrag_flat.csv}"
MAX_ROWS_ARG="${3:-}"
OUT_DIR="${4:-9_evaluasi_flat_tanpa_lapisan1/hasil_evaluasi}"

cd "${SLURM_SUBMIT_DIR:-$HOME/task/lightrag_2lapis}"
mkdir -p "$OUT_DIR" "$OUT_DIR/gemma3_12b" "$OUT_DIR/gemma4_26b" "$OUT_DIR/gemma4_31b" "$OUT_DIR/qwen4" "$OUT_DIR/gpt5_4"

[ -f "$HOME/.bashrc" ] && source "$HOME/.bashrc"
[ -f "$HOME/.openai_env" ] && source "$HOME/.openai_env"

if [ ! -f "$CSV_IN" ]; then
    echo "[ERROR] File hasil query Flat belum ada: $CSV_IN"
    echo "Jalankan sbatch run_query_flat.sbatch terlebih dahulu."
    exit 1
fi

if [ "$JUDGE" = "gpt-5.4" ] && [ -z "${OPENAI_API_KEY:-}" ]; then
    echo "[ERROR] OPENAI_API_KEY belum di-set untuk judge gpt-5.4!"
    exit 1
fi

source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate lightrag_env
export PATH="$HOME/ollama_local/bin:$HOME/bin:$PATH"
OLLAMA_BIN="$HOME/ollama_local/bin/ollama"
if [ ! -x "$OLLAMA_BIN" ]; then
    OLLAMA_BIN="$(command -v ollama)"
fi

export EMBED_MODEL="bge-m3:latest"
export OLLAMA_MODELS="$HOME/task/lightrag_proses/models"
PORT=$((11600 + (${SLURM_JOB_ID:-100} % 1000)))
export OLLAMA_HOST="http://127.0.0.1:$PORT"

OLLAMA_HOST="127.0.0.1:$PORT" "$OLLAMA_BIN" serve >"/tmp/ollama_ragas_flat_${SLURM_JOB_ID:-local}.log" 2>&1 &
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

echo "=== [RAGAS FLAT] Evaluasi LightRAG Flat (Judge: $JUDGE) ==="
python 7_query_dan_evaluasi/proses/run_ragas_eval.py \
    --csv "$CSV_IN" \
    --judge "$JUDGE" \
    --ollama-host "$OLLAMA_HOST" \
    --embed-provider ollama \
    --embed-model "$EMBED_MODEL" \
    --num-ctx 16384 \
    --batch-chars 24000 \
    --overlap-chunks 1 \
    --run-suffix "flat" \
    --output-dir "$OUT_DIR" \
    $EXTRA_FLAGS

echo "=== [SELESAI] Evaluasi RAGAS LightRAG Flat ($JUDGE) selesai! Output: $OUT_DIR ==="
