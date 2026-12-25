#!/bin/bash
#SBATCH --job-name=rebuild_l1_merge
#SBATCH --account=student
#SBATCH --partition=a100-short
#SBATCH --qos=a100_1gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=64G
#SBATCH --output=rebuild_l1_merge_%j.log

# ==============================================================================
# SLURM Batch Script: Rebuild CEPAT Lapisan 1 + Merging & Sinkronisasi LightRAG
# (TANPA mengulang MinerU Tahap 2 & TANPA mengulang Indexing Lapisan 2 Tahap 5!)
#
# Kapan dipakai:
#   Saat ada perbaikan metadata/url_sumber/status pada .txt JDIH di Tahap 1,
#   sedangkan teks PDF & storage Lapisan 2 (Gemma 4:12B) sudah selesai dan valid.
#
# Yang dibersihkan otomatis sebelum rebuild:
#   - 3_graf_lapisan1_regulasi/hasil/*
#   - 6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan/*
#   - 6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis/
#
# Yang DIPERTAHANKAN UTUH (TIDAK disentuh):
#   - 2_ekstraksi_mineru_dan_chunking/hasil/ (hasil MinerU & Markdown 6 dokumen)
#   - 4_persiapan_chunk_berjangkar/hasil/chunks_all_6doc_mapped.json
#   - 5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2/
#
# Cara submit di HPC (dari root folder lightrag_2lapis / lightrag_ragas):
#   sbatch run_rebuild_lapisan1_dan_merge.sbatch
# ==============================================================================

set -e

cd "${SLURM_SUBMIT_DIR:-$(pwd)}"

# 0. Validasi prasyarat Lapisan 2 sudah ada (agar tidak membuang waktu jika belum)
if [ ! -f "5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2/graph_chunk_entity_relation.graphml" ]; then
    echo "[ERROR] Storage Lapisan 2 tidak ditemukan di 5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2/"
    echo "Jalankan pipeline penuh (run_lightrag_2lapis.sbatch) terlebih dahulu."
    exit 1
fi
if [ ! -f "4_persiapan_chunk_berjangkar/hasil/chunks_all_6doc_mapped.json" ]; then
    echo "[ERROR] File chunks_all_6doc_mapped.json tidak ditemukan di 4_persiapan_chunk_berjangkar/hasil/"
    exit 1
fi

# 1. Aktifkan Environment Conda & PATH Ollama lokal
[ -f "$HOME/.bashrc" ] && source "$HOME/.bashrc"
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate lightrag_env
export PATH="$HOME/ollama_local/bin:$HOME/bin:$PATH"

export EMBED_MODEL="bge-m3:latest"
export OLLAMA_MODELS="$HOME/task/lightrag_proses/models"
PORT=$((11600 + (${SLURM_JOB_ID:-100} % 1000)))
export OLLAMA_HOST="http://127.0.0.1:$PORT"

echo "[INFO] Menyalakan Ollama lokal di compute node ($OLLAMA_HOST) untuk embedding $EMBED_MODEL..."
OLLAMA_HOST="127.0.0.1:$PORT" ollama serve >"/tmp/ollama_l1merge_${SLURM_JOB_ID:-local}.log" 2>&1 &
OLLAMA_PID=$!
trap 'kill $OLLAMA_PID 2>/dev/null || true' EXIT

for i in $(seq 1 30); do
    if curl -sf "$OLLAMA_HOST/api/tags" >/dev/null 2>&1; then
        echo "[INFO] Server Ollama siap di $OLLAMA_HOST"
        break
    fi
    sleep 1
done

if ! curl -s "$OLLAMA_HOST/api/tags" | grep -q "$EMBED_MODEL"; then
    echo "[INFO] Mengunduh model embedding $EMBED_MODEL..."
    OLLAMA_HOST="$OLLAMA_HOST" ollama pull "$EMBED_MODEL"
fi

echo "=================================================================="
echo "[0/3] Membersihkan Output Lapisan 1 & Merging Lama (Lapisan 2 Aman)"
echo "=================================================================="
rm -rf 3_graf_lapisan1_regulasi/hasil/*
rm -rf 6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan/*
rm -rf 6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis
mkdir -p \
    1_parsing_metadata_jdih/hasil \
    3_graf_lapisan1_regulasi/hasil \
    6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan \
    6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis

echo "=================================================================="
echo "[1/3] Kompilasi Ulang Metadata JDIH BPK (url_sumber Terverifikasi)"
echo "=================================================================="
python 1_parsing_metadata_jdih/proses/kompilasi_metadata.py \
    --data-dir 1_parsing_metadata_jdih/input/data_mentah \
    --out 1_parsing_metadata_jdih/hasil/metadata_regulasi.json

echo "=================================================================="
echo "[2/3] Pembangunan Ulang Graf Lapisan 1 (Metadata Baru + 6 Dokumen)"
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
echo "[3/3] Merging Ulang Graf L1+L2 & Sinkronisasi ke Storage LightRAG"
echo "=================================================================="
python 6_penautan_dan_sinkronisasi_graf/proses/tautkan_layer_hirarki.py \
    --graf 5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2/graph_chunk_entity_relation.graphml \
    --chunks 4_persiapan_chunk_berjangkar/hasil/chunks_all_6doc_mapped.json \
    --lapisan1 3_graf_lapisan1_regulasi/hasil \
    --metadata 1_parsing_metadata_jdih/hasil/metadata_regulasi.json \
    --skema 3_graf_lapisan1_regulasi/proses/skema_relasi_regulasi.yaml \
    --vdb-chunks 5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2/vdb_chunks.json \
    --out 6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan

python 6_penautan_dan_sinkronisasi_graf/proses/sync_gabungan_to_lightrag.py \
    --layer2-storage 5_indexing_lapisan2_lightrag/hasil/storage_lightrag_lapisan2 \
    --gabungan-graphml 6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan/gabungan.graphml \
    --entitas-baru 6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan/entitas_baru_embed.json \
    --out-storage 6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis

echo "=================================================================="
echo "[VERIFIKASI] Ringkasan url_sumber pada Lapisan 1 & Graf Gabungan:"
echo "=================================================================="
python -c "
import json
data = json.load(open('3_graf_lapisan1_regulasi/hasil/lapisan1.json', encoding='utf-8'))
for n in data['nodes']:
    if n.get('kelas') == 'Peraturan':
        print(f\"  - {n['id']:18s} | {n.get('label',''):32s} | status={n.get('status','-'):14s} | url={n.get('url_sumber','-')}\")
"
for f in \
    3_graf_lapisan1_regulasi/hasil/lapisan1.json \
    6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan/gabungan.graphml \
    6_penautan_dan_sinkronisasi_graf/hasil/graf_gabungan/entitas_baru_embed.json \
    6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis/graph_chunk_entity_relation.graphml \
    6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis/vdb_entities.json; do
    echo "  [CHECK] $f -> bpk: $(grep -o 'peraturan.bpk.go.id' "$f" | wc -l) | jdih_kkp: $(grep -o 'jdih.kkp.go.id' "$f" | wc -l)"
done

echo "=================================================================="
echo "[SELESAI] Rebuild Lapisan 1 + Merging Selesai 100% (Lapisan 2 Aman)!"
echo "  - Storage Siap Query : 6_penautan_dan_sinkronisasi_graf/hasil/storage_lightrag_2lapis/"
echo "=================================================================="
