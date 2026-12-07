#!/bin/bash
#SBATCH --job-name=lightrag_2lapis_qa
#SBATCH --account=student
#SBATCH --partition=a100-short
#SBATCH --qos=a100_1gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=64G
#SBATCH --output=lightrag_2lapis_qa_%j.log

# ==============================================================================
# SLURM Batch Script: Query LightRAG 2-Lapis untuk Pertanyaan Skenario (Tugas 5 Pabian)
#
# Argumen Posisional:
#   $1 = CSV_INPUT  : path CSV pertanyaan skenario (kosongkan = jalankan 1 contoh skenario CLI)
#   $2 = CSV_OUTPUT : path CSV output (default: hasil/hasil_query_lightrag_2lapis.csv)
#   $3 = MAX_ROWS   : batas baris untuk uji coba (kosongkan = semua baris)
#
# Contoh Pemakaian via sbatch:
#   1) Uji 1 pertanyaan skenario default:
#      sbatch run_query_scenario.sbatch
#
#   2) Uji batch 3 baris dari CSV skenario:
#      sbatch run_query_scenario.sbatch input/perikanan_federated_eval_gemma3judge.csv hasil/test_qa.csv 3
#
#   3) Jalankan batch penuh (100 pertanyaan skenario):
#      sbatch run_query_scenario.sbatch input/perikanan_federated_eval_gemma3judge.csv hasil/hasil_query_lightrag_2lapis.csv
# ==============================================================================

set -e

CSV_IN="${1:-}"
CSV_OUT="${2:-hasil/hasil_query_lightrag_2lapis.csv}"
MAX_ROWS_ARG="${3:-}"

cd "${SLURM_SUBMIT_DIR:-$(pwd)}"
mkdir -p hasil

[ -f "$HOME/.bashrc" ] && source "$HOME/.bashrc"
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate lightrag_env
export PATH="$HOME/ollama_local/bin:$HOME/bin:$PATH"

export LLM_MODEL="gemma4:12b"
export EMBED_MODEL="bge-m3:latest"
export NUM_CTX=12288
export NUM_PREDICT=1500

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

if [ -n "$CSV_IN" ]; then
    EXTRA_FLAGS=""
    if [ -n "$MAX_ROWS_ARG" ]; then
        EXTRA_FLAGS="--max-rows $MAX_ROWS_ARG"
    fi
    echo "=== [TUGAS 5] Batch Query LightRAG 2-Lapis pada CSV Skenario ==="
    python proses/query_lightrag_scenario.py \
        --working-dir ../hasil/storage_lightrag_2lapis \
        --csv "$CSV_IN" \
        --output "$CSV_OUT" \
        $EXTRA_FLAGS
else
    echo "=== [TUGAS 5] Uji Tunggal Query LightRAG 2-Lapis (Skenario Kapal Asing ZEEI) ==="
    python proses/query_lightrag_scenario.py \
        --working-dir ../hasil/storage_lightrag_2lapis \
        --scenario "Seorang nakhoda kapal penangkap ikan berbendera asing berlayar di Zona Ekonomi Eksklusif Indonesia (ZEEI) tanpa memiliki Surat Izin Penangkapan Ikan (SIPI). Kapal tersebut terdeteksi oleh petugas pengawas perikanan." \
        --question "Kalau saya nakhoda kapal asing dan beroperasi di ZEEI tanpa SIPI, dari pasal mana saja saya bisa dikenai pidana dan berapa ancaman hukumannya?" \
        --show-context
fi
