#!/bin/bash
#SBATCH --job-name=lightrag_2lapis_qa
#SBATCH --account=student
#SBATCH --partition=a100-long
#SBATCH --qos=a100_1gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=64G
#SBATCH --output=7_query_dan_evaluasi/hasil_3/lightrag_2lapis_qa_%j.log

# ==============================================================================
# SLURM Batch Script: Tahap 7 — Batch Query LightRAG 2-Lapis + prompt_hukum.py
# Partisi   : a100-long (aman untuk 100 baris skenario + ekstraksi Context & Answer)
# Direktori : ~/task/lightrag_2lapis
# Output    : 7_query_dan_evaluasi/hasil_3/ (terpisah dari hasil_1/ & hasil_2/)
#
# Argumen Posisional (semua opsional):
#   $1 = CSV_INPUT  : path CSV pertanyaan skenario
#                     (default: 7_query_dan_evaluasi/input/scenario_perikanan_qa_input.csv)
#                     Ketik "single" jika ingin uji 1 pertanyaan skenario CLI saja.
#   $2 = CSV_OUTPUT : path CSV output
#                     (default: 7_query_dan_evaluasi/hasil_3/hasil_query_lightrag_2lapis.csv)
#   $3 = MAX_ROWS   : batas jumlah baris untuk uji coba (kosongkan = semua 100 baris)
#
# Contoh Pemakaian di HPC (~/task/lightrag_2lapis):
#   1) Jalankan batch penuh 100 pertanyaan skenario (DEFAULT -> ke hasil_3/):
#      sbatch run_query_scenario.sbatch
#
#   2) Uji coba cepat 3 baris terlebih dahulu:
#      sbatch run_query_scenario.sbatch 7_query_dan_evaluasi/input/scenario_perikanan_qa_input.csv 7_query_dan_evaluasi/hasil_3/test_3baris.csv 3
#
#   3) Uji 1 pertanyaan skenario tunggal (CLI):
#      sbatch run_query_scenario.sbatch single
# ==============================================================================

set -e

CSV_IN="${1:-7_query_dan_evaluasi/input/scenario_perikanan_qa_input.csv}"
CSV_OUT="${2:-7_query_dan_evaluasi/hasil_3/hasil_query_lightrag_2lapis.csv}"
MAX_ROWS_ARG="${3:-}"

cd "${SLURM_SUBMIT_DIR:-$HOME/task/lightrag_2lapis}"
mkdir -p 7_query_dan_evaluasi/hasil_3

[ -f "$HOME/.bashrc" ] && source "$HOME/.bashrc"
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate lightrag_env
export PATH="$HOME/ollama_local/bin:$HOME/bin:$PATH"

export LLM_MODEL="gemma4:12b"
export EMBED_MODEL="bge-m3:latest"
export NUM_CTX=14336
export NUM_PREDICT=2048

export OLLAMA_MODELS="$HOME/task/lightrag_proses/models"
PORT=$((11600 + ($SLURM_JOB_ID % 1000)))
export OLLAMA_HOST="http://127.0.0.1:$PORT"

echo "[INFO] Direktori kerja : $(pwd)"
echo "[INFO] Partisi SLURM   : a100-long (Job ID: $SLURM_JOB_ID)"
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

# Auto-deteksi lokasi storage LightRAG 2-Lapis (monorepo baru vs struktur lama)
if [ -d "6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis" ]; then
    STORAGE_DIR="6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis"
elif [ -d "hasil/storage_lightrag_2lapis" ]; then
    STORAGE_DIR="hasil/storage_lightrag_2lapis"
else
    echo "[ERROR] Storage LightRAG 2-Lapis tidak ditemukan di 6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis maupun hasil/storage_lightrag_2lapis!"
    exit 1
fi
echo "[INFO] Storage LightRAG: $STORAGE_DIR"

if [ "$CSV_IN" = "single" ]; then
    echo "=== [TAHAP 7] Uji Tunggal Query LightRAG 2-Lapis + prompt_hukum.py (Skenario Kapal Asing ZEEI) ==="
    python 7_query_dan_evaluasi/proses/query_lightrag_scenario.py \
        --working-dir "$STORAGE_DIR" \
        --scenario "Seorang nakhoda kapal penangkap ikan berbendera asing berlayar di Zona Ekonomi Eksklusif Indonesia (ZEEI) tanpa memiliki Surat Izin Penangkapan Ikan (SIPI). Kapal tersebut terdeteksi oleh petugas pengawas perikanan." \
        --question "Kalau saya nakhoda kapal asing dan beroperasi di ZEEI tanpa SIPI, dari pasal mana saja saya bisa dikenai pidana dan berapa ancaman hukumannya?" \
        --show-context \
        --use-prompt-hukum
else
    EXTRA_FLAGS=""
    if [ -n "$MAX_ROWS_ARG" ]; then
        EXTRA_FLAGS="--max-rows $MAX_ROWS_ARG"
    fi
    echo "=================================================================="
    echo "=== [TAHAP 7] Batch Query LightRAG 2-Lapis + prompt_hukum.py ==="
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
fi
