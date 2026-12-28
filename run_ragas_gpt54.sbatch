#!/bin/bash
#SBATCH --job-name=ragas_gpt54
#SBATCH --account=student
#SBATCH --partition=a100-short
#SBATCH --qos=a100_1gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --output=7_query_dan_evaluasi/hasil_evaluasi/ragas_gpt54_%j.log

# ==============================================================================
# SLURM Batch Script: Evaluasi RAGAS dengan OpenAI GPT-5.4 pada LightRAG hasil_3
#
# Fitur:
#   - LLM Judge : OpenAI GPT-5.4 (model default: gpt-5.4, bisa override via $4)
#   - Embedding : SERAGAM bge-m3:latest via Ollama lokal (agar 100% apples-to-apples
#                 dengan gemma3:12b, gemma4:26b, gemma4:31b, dan qwen4!)
#   - Input     : 7_query_dan_evaluasi/hasil_3/hasil_query_lightrag_2lapis.csv
#   - Output    : 7_query_dan_evaluasi/hasil_evaluasi/gpt5_4/
#                 (langsung terbaca otomatis oleh compare_ragas_models.py!)
#
# Argumen Posisional (semua opsional):
#   $1 = CSV_INPUT    : default 7_query_dan_evaluasi/hasil_3/hasil_query_lightrag_2lapis.csv
#   $2 = MAX_ROWS     : batas baris untuk uji coba (kosongkan = semua 100 baris)
#   $3 = OUTPUT_DIR   : default 7_query_dan_evaluasi/hasil_evaluasi
#   $4 = OPENAI_MODEL : ID model OpenAI (default: gpt-5.4)
#
# Cara Menjalankan di HPC (dari ~/task/lightrag_2lapis):
#   1) Set API Key terlebih dahulu (JANGAN simpan API key di dalam skrip GitHub!):
#      export OPENAI_API_KEY="sk-proj-..."
#
#   2) Uji coba cepat 2 baris dulu:
#      sbatch --export=ALL run_ragas_gpt54.sbatch "" 2
#
#   3) Jalankan penuh 100 baris:
#      sbatch --export=ALL run_ragas_gpt54.sbatch
# ==============================================================================

set -e

CSV_IN="${1:-7_query_dan_evaluasi/hasil_3/hasil_query_lightrag_2lapis.csv}"
MAX_ROWS_ARG="${2:-}"
OUT_DIR="${3:-7_query_dan_evaluasi/hasil_evaluasi}"
OPENAI_MODEL_ARG="${4:-${OPENAI_MODEL:-gpt-5.4}}"

cd "${SLURM_SUBMIT_DIR:-$HOME/task/lightrag_2lapis}"
mkdir -p "$OUT_DIR" "$OUT_DIR/gpt5_4"

# Muat .bashrc & opsional ~/.openai_env jika user menyimpannya di home HPC
[ -f "$HOME/.bashrc" ] && source "$HOME/.bashrc"
[ -f "$HOME/.openai_env" ] && source "$HOME/.openai_env"

if [ -z "${OPENAI_API_KEY:-}" ]; then
    echo "[ERROR] OPENAI_API_KEY belum di-set!"
    echo "Jalankan dulu di terminal HPC:"
    echo "  export OPENAI_API_KEY='sk-proj-...'"
    echo "  sbatch --export=ALL run_ragas_gpt54.sbatch"
    exit 1
fi

if [ ! -f "$CSV_IN" ]; then
    echo "[ERROR] File CSV input tidak ditemukan: $CSV_IN"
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
export OPENAI_MODEL="$OPENAI_MODEL_ARG"
export OLLAMA_MODELS="$HOME/task/lightrag_proses/models"
PORT=$((11600 + (${SLURM_JOB_ID:-100} % 1000)))
export OLLAMA_HOST="http://127.0.0.1:$PORT"

echo "=================================================================="
echo "[INFO] Job ID        : ${SLURM_JOB_ID:-local}"
echo "[INFO] Judge         : gpt-5.4 (OpenAI model: $OPENAI_MODEL)"
echo "[INFO] CSV Input     : $CSV_IN"
echo "[INFO] Output Dir    : $OUT_DIR/gpt5_4"
echo "[INFO] Embed Model   : $EMBED_MODEL via $OLLAMA_HOST"
echo "=================================================================="

OLLAMA_HOST="127.0.0.1:$PORT" "$OLLAMA_BIN" serve >"/tmp/ollama_gpt54_${SLURM_JOB_ID:-local}.log" 2>&1 &
OLLAMA_PID=$!
trap 'kill $OLLAMA_PID 2>/dev/null || true' EXIT

for i in $(seq 1 30); do
    if curl -sf "$OLLAMA_HOST/api/tags" >/dev/null 2>&1; then
        echo "[INFO] Server Ollama (embedding) siap di $OLLAMA_HOST"
        break
    fi
    sleep 1
done

if ! curl -s "$OLLAMA_HOST/api/tags" | grep -q "\"$EMBED_MODEL\""; then
    echo "[INFO] Mengunduh model embedding $EMBED_MODEL ..."
    OLLAMA_HOST="$OLLAMA_HOST" "$OLLAMA_BIN" pull "$EMBED_MODEL"
fi

EXTRA_FLAGS=""
if [ -n "$MAX_ROWS_ARG" ]; then
    EXTRA_FLAGS="--max-rows $MAX_ROWS_ARG"
fi

echo "=== [TAHAP 7] Mulai Evaluasi RAGAS GPT-5.4 pada LightRAG hasil_3 ==="
python 7_query_dan_evaluasi/proses/run_ragas_eval.py \
    --csv "$CSV_IN" \
    --judge "gpt-5.4" \
    --openai-model "$OPENAI_MODEL" \
    --ollama-host "$OLLAMA_HOST" \
    --embed-provider ollama \
    --embed-model "$EMBED_MODEL" \
    --batch-chars 24000 \
    --overlap-chunks 1 \
    --run-suffix "gpt54" \
    --output-dir "$OUT_DIR" \
    $EXTRA_FLAGS

echo "=== [SELESAI] Evaluasi RAGAS GPT-5.4 selesai! Output di: $OUT_DIR/gpt5_4 ==="
