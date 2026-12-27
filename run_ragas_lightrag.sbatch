#!/bin/bash
#SBATCH --job-name=ragas_lightrag_4m
#SBATCH --account=student
#SBATCH --partition=a100-long
#SBATCH --qos=a100_1gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=64G
#SBATCH --output=7_query_dan_evaluasi/hasil_evaluasi/ragas_lightrag_4m_%j.log

# ==============================================================================
# SLURM Batch Script: Evaluasi RAGAS 4-Model Lokal pada Output LightRAG 2-Lapis
#
# 4 Model LLM Judge (100% Ollama Lokal — tanpa OpenAI/GPT-4o):
#   1. gemma3:12b   (Ollama lokal)
#   2. gemma4:26b   (Ollama lokal, think: false)
#   3. gemma4:31b   (Ollama lokal, think: false)
#   4. qwen4        (Ollama lokal, think: false — default tag: qwen4:latest, bisa override ke qwen4:35b)
#
# Embedding SERAGAM: bge-m3:latest (via Ollama lokal)
#
# Argumen Posisional (semua opsional):
#   $1 = JUDGE       : all | gemma3:12b | gemma4:26b | gemma4:31b | qwen4 (default: all)
#   $2 = CSV_INPUT   : default 7_query_dan_evaluasi/hasil_3/hasil_query_lightrag_2lapis.csv
#   $3 = MAX_ROWS    : batas baris uji coba (kosongkan = semua 100 baris)
#   $4 = OUTPUT_DIR  : default 7_query_dan_evaluasi/hasil_evaluasi (otomatis dipisah ke subfolder gemma3_12b/, gemma4_26b/, gemma4_31b/, qwen4/)
#   $5 = QWEN4_MODEL : tag Ollama Qwen 4 lokal (default: qwen4:latest)
#
# Contoh Pemakaian di HPC (dari root folder ~/task/lightrag_2lapis):
#   1) Jalankan semua 4 model lokal sekaligus:
#      sbatch run_ragas_lightrag.sbatch all
#
#   2) Jalankan per model secara paralel (disarankan):
#      sbatch run_ragas_lightrag.sbatch gemma3:12b
#      sbatch run_ragas_lightrag.sbatch gemma4:26b
#      sbatch run_ragas_lightrag.sbatch gemma4:31b
#      sbatch run_ragas_lightrag.sbatch qwen4
# ==============================================================================

set -e

JUDGE="${1:-all}"
CSV_IN="${2:-7_query_dan_evaluasi/hasil_3/hasil_query_lightrag_2lapis.csv}"
MAX_ROWS_ARG="${3:-}"
OUT_DIR="${4:-7_query_dan_evaluasi/hasil_evaluasi}"
QWEN_TAG="${5:-${QWEN4_MODEL:-qwen4:latest}}"

cd "${SLURM_SUBMIT_DIR:-$HOME/task/lightrag_2lapis}"
mkdir -p "$OUT_DIR" "$OUT_DIR/gemma3_12b" "$OUT_DIR/gemma4_26b" "$OUT_DIR/gemma4_31b" "$OUT_DIR/qwen4"

if [ ! -f "$CSV_IN" ]; then
    echo "[ERROR] File CSV input tidak ditemukan: $CSV_IN"
    echo "Pastikan run_query_scenario.sbatch sudah selesai menghasilkan CSV."
    exit 1
fi

# 1. Aktifkan Environment Conda & Binary Ollama Lokal Eksplisit (v0.40.26+)
[ -f "$HOME/.bashrc" ] && source "$HOME/.bashrc"
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate lightrag_env
export PATH="$HOME/ollama_local/bin:$HOME/bin:$PATH"
OLLAMA_BIN="$HOME/ollama_local/bin/ollama"
if [ ! -x "$OLLAMA_BIN" ]; then
    OLLAMA_BIN="$(command -v ollama)"
fi

export QWEN4_MODEL="$QWEN_TAG"
export EMBED_MODEL="bge-m3:latest"

# 2. Nyalakan Ollama Lokal di Compute Node A100 (Port Dinamis Anti-Collision)
export OLLAMA_MODELS="$HOME/task/lightrag_proses/models"
PORT=$((11600 + (${SLURM_JOB_ID:-100} % 1000)))
export OLLAMA_HOST="http://127.0.0.1:$PORT"

echo "=================================================================="
echo "[INFO] Job ID        : ${SLURM_JOB_ID:-local}"
echo "[INFO] Judge         : $JUDGE"
echo "[INFO] CSV Input     : $CSV_IN"
echo "[INFO] Output Dir    : $OUT_DIR"
echo "[INFO] Qwen4 Tag     : $QWEN4_MODEL"
echo "[INFO] OLLAMA_BIN    : $OLLAMA_BIN"
echo "[INFO] Ollama Host   : $OLLAMA_HOST"
echo "[INFO] Ollama Models : $OLLAMA_MODELS"
echo "=================================================================="

OLLAMA_HOST="127.0.0.1:$PORT" "$OLLAMA_BIN" serve >"/tmp/ollama_ragas_lr_${SLURM_JOB_ID:-local}.log" 2>&1 &
OLLAMA_PID=$!
trap 'kill $OLLAMA_PID 2>/dev/null || true' EXIT

for i in $(seq 1 30); do
    if curl -sf "$OLLAMA_HOST/api/tags" >/dev/null 2>&1; then
        echo "[INFO] Server Ollama siap di $OLLAMA_HOST"
        break
    fi
    sleep 1
done

ensure_ollama_model() {
    local model_name="$1"
    if ! curl -s "$OLLAMA_HOST/api/tags" | grep -q "\"$model_name\""; then
        echo "[INFO] Mengunduh model Ollama: $model_name ..."
        OLLAMA_HOST="$OLLAMA_HOST" "$OLLAMA_BIN" pull "$model_name"
    else
        echo "[INFO] Model Ollama sudah tersedia: $model_name"
    fi
}

ensure_ollama_model "$EMBED_MODEL"

case "$JUDGE" in
    all)
        ensure_ollama_model "gemma3:12b"
        ensure_ollama_model "gemma4:26b"
        ensure_ollama_model "gemma4:31b"
        ensure_ollama_model "$QWEN4_MODEL"
        ;;
    gemma3:12b|gemma4:26b|gemma4:31b)
        ensure_ollama_model "$JUDGE"
        ;;
    qwen4)
        ensure_ollama_model "$QWEN4_MODEL"
        ;;
    *)
        echo "[ERROR] Model judge tidak valid: '$JUDGE'. Pilihan sah: all | gemma3:12b | gemma4:26b | gemma4:31b | qwen4"
        exit 1
        ;;
esac

EXTRA_FLAGS=""
if [ -n "$MAX_ROWS_ARG" ]; then
    EXTRA_FLAGS="--max-rows $MAX_ROWS_ARG"
fi

echo "=== [TAHAP 7] Mulai Evaluasi RAGAS 4-Model Lokal (Judge: $JUDGE) ==="
python 7_query_dan_evaluasi/proses/run_ragas_eval.py \
    --csv "$CSV_IN" \
    --judge "$JUDGE" \
    --qwen-model "$QWEN4_MODEL" \
    --ollama-host "$OLLAMA_HOST" \
    --embed-provider ollama \
    --embed-model "$EMBED_MODEL" \
    --num-ctx 16384 \
    --batch-chars 24000 \
    --overlap-chunks 1 \
    --run-suffix "4models_lokal" \
    --output-dir "$OUT_DIR" \
    $EXTRA_FLAGS

echo "=== [SELESAI] Evaluasi RAGAS LightRAG ($JUDGE) Selesai! Output di: $OUT_DIR ==="
