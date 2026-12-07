# Laporan Penautan Graf Lapisan 2 ke Lapisan 1

## 1. Ringkasan Topologi Graf Gabungan
- **Node MiniRAG (Lapisan 2):** 1544
- **Relasi MiniRAG (Lapisan 2):** 1619
- **Format Nama Huruf Kecil:** `False`
- **Total Graf Gabungan Akhir:** **2635 node**, **6455 edge**

## 2. Metrik Keberhasilan Penautan (Anchoring Metrics)
- **Struktur Cocok Jangkar:** `495/506 (98%)`
- **Struktur Karangan (Dipindah ke Jangkar Chunk):** 11
- **Struktur Tanpa Jangkar Chunk:** 0
- **Peraturan Korpus Ditulis LLM (Dilebur ke Lapisan 1):** 0
- **Kata Kunci Relasi Sesuai Skema:** `1617/1619 (100%)`
- **Arah & Jenis Relasi Sah:** `1208/1617 (75%)`
- **Versi Norma Terhubung Lewat Graf:** 991
- **Versi Cadangan Chunk:** 47
- **Norma Tanpa Versi:** 0
- **Norma Yatim (Tanpa Relasi):** 23
- **Turunan Relasi Mengancamkan:** 29

## 3. Rincian Galat & Anomali (Contoh, Maks 15 per Jenis)
### struktur karangan (dipindah ke jangkar chunk) (Total: 11)
- `Pasal 11 UU Perikanan (dihapus) -> Pasal 11 UU Perikanan`
- `Pasal 12 UU Perikanan (dihapus) -> Pasal 11 UU Perikanan`
- `Pasal 22 -> Pasal 1 UU Perikanan versi UU Nomor 11 Tahun 2020`
- `Pasal 23 -> Pasal 1 UU Perikanan versi UU Nomor 11 Tahun 2020`
- `Pasal 24 -> Pasal 1 UU Perikanan versi UU Nomor 11 Tahun 2020`
- `Pasal 25 -> Pasal 1 UU Perikanan versi UU Nomor 11 Tahun 2020`
- `Pasal 26 -> Pasal 1 UU Perikanan versi UU Nomor 11 Tahun 2020`
- `Pasal 27 -> Pasal 1 UU Perikanan versi UU Nomor 11 Tahun 2020`
- `Pasal 28 -> Pasal 1 UU Perikanan versi UU Nomor 11 Tahun 2020`
- `Pasal 29 -> Pasal 1 UU Perikanan versi UU Nomor 11 Tahun 2020`
- `Pasal 144 UU Perikanan (dihapus) -> Pasal 13 UU Perikanan versi UU Nomor 11 Tahun 2020`

### jenis entitas melanggar arah skema (Total: 409)
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Nelayan [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Nelayan kecil [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Pembudi daya ikan [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Pembudi daya-ikan kecil [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Setiap Orang [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Korporasi [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Menteri [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Pemerintah [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Pemerintah Daerah [pihak]`
- `'definisi': Nelayan [pihak] -- Pasal 1 UU Perikanan versi UU Nomor 11 Tahun 2020 [struktur]`
- `'cakupan subjek': Setiap Orang [pihak] -- Pasal 4 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur]`
- `'definisi': Setiap Orang [pihak] -- Pasal 26 [struktur]`
- `'pengaturan kewajiban': Pasal 2 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Asas Pengelolaan Perikanan [konsep]`
- `'objek kewajiban': Surat Izin Kapal Pengangkut Ikan [konsep] -- Kapal Perikanan [konsep]`
- `'pelanggaran kewajiban': Surat Izin Kapal Pengangkut Ikan [konsep] -- Tindak Pidana Pengangkutan Ikan Tanpa SIKPI [tindak_pidana]`

### kata kunci di luar skema (Total: 2)
- `objek kewenangan (Hak Menteri Membentuk Komisi Nasional -- Komisi Nasional)`
- `dasar hukum (Peraturan Pemerintah -- Kewajiban Pengaturan Nilai Tambah, Jaminan Bahan Baku, dan Pembatasan Ekspor)`
