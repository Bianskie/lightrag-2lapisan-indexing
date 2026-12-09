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
# Struktur Monorepo Berurutan (Tahap 1 -> Tahap 6):
#   1_parsing_metadata_jdih/          -> kompilasi metadata JDIH BPK (input/ -> hasil/)
#   2_ekstraksi_mineru_dan_chunking/  -> ekstraksi PDF MinerU v4 GPU A100 & chunking 512 token
#   3_graf_lapisan1_regulasi/         -> pembangunan graf Lapisan 1 deterministik
#   4_persiapan_chunk_berjangkar/     -> injeksi header jangkar VersiPasal ke chunk
#   5_indexing_lapisan2_lightrag/     -> indexing LightRAG Lapisan 2 (Gemma 4:12B + BGE-M3)
#   6_penautan_dan_sinkronisasi_graf/ -> penautan L1+L2 & sinkronisasi VDB storage final
#
# Cara submit di HPC:
#   sbatch run_lightrag_2lapis.sbatch
# ==============================================================================

set -e

cd "${SLURM_SUBMIT_DIR:-$(pwd)}"

mkdir -p \
    1_parsing_metadata_jdih/hasil \
    2_ekstraksi_mineru_dan_chunking/hasil/mineru_raw \
    2_ekstraksi_mineru_dan_chunking/hasil/teks_md \
    2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah \
    3_graf_lapisan1_regulasi/hasil \
    4_persiapan_chunk_berjangkar/hasil \
    5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2 \
    6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan \
    6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis \
    7_query_dan_evaluasi/hasil

# 0. Deteksi otomatis jika storage Lapisan 2 masih memuat data:image/ (base64 lama)
if [ -f "5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2/kv_store_text_chunks.json" ] && \
   grep -q "data:image/" "5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2/kv_store_text_chunks.json" 2>/dev/null; then
    echo "[INFO] Terdeteksi chunk gambar base64 (data:image/) di storage Lapisan 2 — mereset storage untuk rebuild bersih..."
    rm -rf 5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2 \
           6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan \
           6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis
    mkdir -p 5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2 \
             6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan \
             6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis
fi

# 1. Aktifkan Environment Conda & PATH Ollama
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
echo "[TAHAP 1/6] Parsing & Kompilasi Metadata Regulasi JDIH BPK"
echo "=================================================================="
python 1_parsing_metadata_jdih/proses/kompilasi_metadata.py \
    --data-dir 1_parsing_metadata_jdih/input/data_mentah \
    --out 1_parsing_metadata_jdih/hasil/metadata_regulasi.json

echo "=================================================================="
echo "[TAHAP 2/6] Ekstraksi MinerU v4 (GPU A100) & Pra-Chunking 6 Dokumen"
echo "=================================================================="
python 2_ekstraksi_mineru_dan_chunking/proses/extract_and_chunk_3uu.py \
    --input-dir ../input \
    --mineru-dir ../hasil/mineru_raw \
    --out-md-dir ../hasil/teks_md \
    --out-chunk-dir ../hasil/chunks_mentah \
    --device cuda

echo "=================================================================="
echo "[TAHAP 3/6] Pembangunan Graf Lapisan 1 (Metadata JDIH BPK + 6 Dokumen)"
echo "=================================================================="
python 3_graf_lapisan1_regulasi/proses/graf_relasi_uu_asli.py \
    --metadata 1_parsing_metadata_jdih/hasil/metadata_regulasi.json \
    --induk uu/2004/31 \
    --teks "uu/2004/31=2_ekstraksi_mineru_dan_chunking/hasil/teks_md/UU_Nomor_31_Tahun_2004.md" \
    --teks "uu/2009/45=2_ekstraksi_mineru_dan_chunking/hasil/teks_md/UU_Nomor_45_Tahun_2009.md" \
    --teks "permen-kp/2005/5=2_ekstraksi_mineru_dan_chunking/hasil/teks_md/Permen_KP_Nomor_05_Tahun_2005.md" \
    --teks "permen-kp/2016/56=2_ekstraksi_mineru_dan_chunking/hasil/teks_md/Permen_KKP_Nomor_56_Tahun_2016.md" \
    --teks "uu-drt/1951/12=2_ekstraksi_mineru_dan_chunking/hasil/teks_md/UU_Darurat_Nomor_12_Tahun_1951.md" \
    --teks "uu/2023/1=2_ekstraksi_mineru_dan_chunking/hasil/teks_md/UU_Nomor_1_Tahun_2023.md" \
    --out 3_graf_lapisan1_regulasi/hasil

echo "=================================================================="
echo "[TAHAP 4/6] Injeksi Header Jangkar VersiPasal ke Chunk 6 Dokumen"
echo "=================================================================="
python 4_persiapan_chunk_berjangkar/proses/kepala_chunk.py \
    --chunks 2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/chunks_uu_31_2004.json \
    --lapisan1 3_graf_lapisan1_regulasi/hasil/lapisan1.json \
    --sumber uu/2004/31 \
    --induk uu/2004/31 \
    --laporan-md 4_persiapan_chunk_berjangkar/hasil/laporan_injeksi_uu31.md \
    --out 4_persiapan_chunk_berjangkar/hasil/chunks_uu31_berjangkar.json

python 4_persiapan_chunk_berjangkar/proses/kepala_chunk.py \
    --chunks 2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/chunks_uu_45_2009.json \
    --lapisan1 3_graf_lapisan1_regulasi/hasil/lapisan1.json \
    --sumber uu/2009/45 \
    --induk uu/2004/31 \
    --laporan-md 4_persiapan_chunk_berjangkar/hasil/laporan_injeksi_uu45.md \
    --out 4_persiapan_chunk_berjangkar/hasil/chunks_uu45_berjangkar.json

python 4_persiapan_chunk_berjangkar/proses/kepala_chunk.py \
    --chunks 2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/chunks_permen_kp_05_2005.json \
    --lapisan1 3_graf_lapisan1_regulasi/hasil/lapisan1.json \
    --sumber permen-kp/2005/5 \
    --induk permen-kp/2005/5 \
    --laporan-md 4_persiapan_chunk_berjangkar/hasil/laporan_injeksi_permenkp05_2005.md \
    --out 4_persiapan_chunk_berjangkar/hasil/chunks_permenkp05_2005_berjangkar.json

python 4_persiapan_chunk_berjangkar/proses/kepala_chunk.py \
    --chunks 2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/chunks_permen_kkp_56_2016.json \
    --lapisan1 3_graf_lapisan1_regulasi/hasil/lapisan1.json \
    --sumber permen-kp/2016/56 \
    --induk permen-kp/2016/56 \
    --laporan-md 4_persiapan_chunk_berjangkar/hasil/laporan_injeksi_permenkkp56_2016.md \
    --out 4_persiapan_chunk_berjangkar/hasil/chunks_permenkkp56_2016_berjangkar.json

python 4_persiapan_chunk_berjangkar/proses/kepala_chunk.py \
    --chunks 2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/chunks_uu_darurat_12_1951.json \
    --lapisan1 3_graf_lapisan1_regulasi/hasil/lapisan1.json \
    --sumber uu-drt/1951/12 \
    --induk uu-drt/1951/12 \
    --laporan-md 4_persiapan_chunk_berjangkar/hasil/laporan_injeksi_uudrt12_1951.md \
    --out 4_persiapan_chunk_berjangkar/hasil/chunks_uudrt12_1951_berjangkar.json

python 4_persiapan_chunk_berjangkar/proses/kepala_chunk.py \
    --chunks 2_ekstraksi_mineru_dan_chunking/hasil/chunks_mentah/chunks_uu_1_2023.json \
    --lapisan1 3_graf_lapisan1_regulasi/hasil/lapisan1.json \
    --sumber uu/2023/1 \
    --induk uu/2023/1 \
    --laporan-md 4_persiapan_chunk_berjangkar/hasil/laporan_injeksi_uu1_2023.md \
    --out 4_persiapan_chunk_berjangkar/hasil/chunks_uu1_2023_berjangkar.json

echo "=================================================================="
echo "[TAHAP 5/6] Indexing LightRAG Lapisan 2 (Gemma 4:12B + BGE-M3 — 6 Dokumen)"
echo "=================================================================="
python 5_indexing_lapisan2_lightrag/proses/index_layer2_hpc.py \
    --chunks 4_persiapan_chunk_berjangkar/hasil/chunks_uu31_berjangkar.json \
    --chunks 4_persiapan_chunk_berjangkar/hasil/chunks_uu45_berjangkar.json \
    --chunks 4_persiapan_chunk_berjangkar/hasil/chunks_permenkp05_2005_berjangkar.json \
    --chunks 4_persiapan_chunk_berjangkar/hasil/chunks_permenkkp56_2016_berjangkar.json \
    --chunks 4_persiapan_chunk_berjangkar/hasil/chunks_uudrt12_1951_berjangkar.json \
    --chunks 4_persiapan_chunk_berjangkar/hasil/chunks_uu1_2023_berjangkar.json \
    --working-dir 5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2 \
    --mapped-chunks-out 4_persiapan_chunk_berjangkar/hasil/chunks_all_6doc_mapped.json

echo "=================================================================="
echo "[TAHAP 6/6] Penautan Graf L1+L2 & Sinkronisasi Storage Final LightRAG"
echo "=================================================================="
python 6_penautan_dan_sinkronisasi_graf/proses/tautkan_layer_hirarki.py \
    --graf 5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2/graph_chunk_entity_relation.graphml \
    --chunks 4_persiapan_chunk_berjangkar/hasil/chunks_all_6doc_mapped.json \
    --lapisan1 3_graf_lapisan1_regulasi/hasil \
    --metadata 1_parsing_metadata_jdih/hasil/metadata_regulasi.json \
    --skema 3_graf_lapisan1_regulasi/proses/skema_relasi_regulasi.yaml \
    --out 6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan

python 6_penautan_dan_sinkronisasi_graf/proses/sync_gabungan_to_lightrag.py \
    --layer2-storage 5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2 \
    --gabungan-graphml 6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan/gabungan.graphml \
    --entitas-baru 6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan/entitas_baru_embed.json \
    --out-storage 6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis

echo "=================================================================="
echo "[SELESAI] Pipeline Indexing LightRAG 2-Lapis (6 Dokumen) Selesai 100%!"
echo "  - Metadata Lapisan 1 : 1_parsing_metadata_jdih/hasil/metadata_regulasi.json"
echo "  - Lapisan 1          : 3_graf_lapisan1_regulasi/hasil/lapisan1.graphml"
echo "  - Graf Gabungan      : 6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan/gabungan.graphml"
echo "  - Storage Siap Query : 6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis/"
echo "=================================================================="
