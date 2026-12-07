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
#   3. UU Nomor 11 Tahun 2020 (uu/2020/11 — Omnibus Cipta Kerja, Pasal 27)
#
# Model:
#   - LLM Extraction : gemma4:12b (think: false, temperature=0.0, num_ctx=16384)
#   - Embedding      : bge-m3:latest (dim=1024)
#
# Cara submit di HPC:
#   sbatch run_lightrag_2lapis.sbatch
# ==============================================================================

set -e

cd "${SLURM_SUBMIT_DIR:-$(pwd)}"
mkdir -p hasil/teks_md hasil/chunks_mentah hasil/lapisan1 hasil/chunks_berjangkar hasil/storage_lightrag_lapisan2 hasil/graf_gabungan hasil/storage_lightrag_2lapis

# 1. Aktifkan Environment Conda & PATH Ollama
[ -f "$HOME/.bashrc" ] && source "$HOME/.bashrc"
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate lightrag_env
export PATH="$HOME/bin:$PATH"

export CONCURRENCY=1
export NUM_CTX=16384
export NUM_PREDICT=3072
export LLM_MODEL="gemma4:12b"
export EMBED_MODEL="bge-m3:latest"

# 2. Hubungkan ke Ollama Bersama (mahoni01:11435) atau Fallback Ollama Lokal
export OLLAMA_HOST="http://127.0.0.1:11435"
if ! curl -s "$OLLAMA_HOST/api/tags" >/dev/null 2>&1; then
    echo "[INFO] Membuka SSH tunnel ke Ollama bersama di mahoni01:11435..."
    ssh -f -N -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -L 11435:127.0.0.1:11435 mahoni01 || true
    sleep 3
fi
if ! curl -s "$OLLAMA_HOST/api/tags" >/dev/null 2>&1; then
    echo "[INFO] Menyalakan Ollama lokal di compute node (127.0.0.1:11435)..."
    OLLAMA_HOST=127.0.0.1:11435 ollama serve >/dev/null 2>&1 &
    sleep 5
fi

for M in "$LLM_MODEL" "$EMBED_MODEL"; do
    if ! curl -s "$OLLAMA_HOST/api/tags" | grep -q "$M"; then
        echo "[INFO] Mengunduh model $M ke Ollama..."
        OLLAMA_HOST="$OLLAMA_HOST" ollama pull "$M"
    fi
done

echo "=================================================================="
echo "[TAHAP 1/6] Ekstraksi MinerU v4 (GPU A100) & Pra-Chunking 3 UU"
echo "=================================================================="
python proses/extract_and_chunk_3uu.py \
    --input-dir ../input \
    --mineru-dir ../hasil/mineru_raw \
    --out-md-dir ../hasil/teks_md \
    --out-chunk-dir ../hasil/chunks_mentah \
    --device cuda

echo "=================================================================="
echo "[TAHAP 2/6] Pembangunan Graf Lapisan 1 (Metadata BPK JDIH + 3 UU)"
echo "=================================================================="
python proses/graf_relasi_uu_asli.py \
    --metadata proses/metadata_regulasi.json \
    --induk uu/2004/31 \
    --teks "uu/2004/31=hasil/teks_md/UU_Nomor_31_Tahun_2004.md" \
    --teks "uu/2009/45=hasil/teks_md/UU_Nomor_45_Tahun_2009.md" \
    --teks "uu/2020/11=hasil/teks_md/UU_Nomor_11_Tahun_2020_Pasal27.md" \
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

python proses/kepala_chunk.py \
    --chunks hasil/chunks_mentah/chunks_uu_11_2020_pasal27.json \
    --lapisan1 hasil/lapisan1/lapisan1.json \
    --sumber uu/2020/11 \
    --induk uu/2004/31 \
    --pasal-pengubah "Pasal 27" \
    --out hasil/chunks_berjangkar/chunks_uu11_pasal27_berjangkar.json

echo "=================================================================="
echo "[TAHAP 4/6] Indexing LightRAG Lapisan 2 (Gemma 4:12B + BGE-M3)"
echo "=================================================================="
python proses/index_layer2_hpc.py \
    --chunks hasil/chunks_berjangkar/chunks_uu31_berjangkar.json \
    --chunks hasil/chunks_berjangkar/chunks_uu45_berjangkar.json \
    --chunks hasil/chunks_berjangkar/chunks_uu11_pasal27_berjangkar.json \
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
