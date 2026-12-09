# Laporan Penautan Graf Lapisan 2 ke Lapisan 1

## 1. Ringkasan Topologi Graf Gabungan
- **Node MiniRAG (Lapisan 2):** 6010
- **Relasi MiniRAG (Lapisan 2):** 6556
- **Format Nama Huruf Kecil:** `False`
- **Total Graf Gabungan Akhir:** **7687 node**, **15999 edge**

## 2. Metrik Keberhasilan Penautan (Anchoring Metrics)
- **Struktur Cocok Jangkar:** `2070/2073 (100%)`
- **Struktur Karangan (Dipindah ke Jangkar Chunk):** 3
- **Struktur Tanpa Jangkar Chunk:** 0
- **Peraturan Korpus Ditulis LLM (Dilebur ke Lapisan 1):** 0
- **Kata Kunci Relasi Sesuai Skema:** `6509/6556 (99%)`
- **Arah & Jenis Relasi Sah:** `5190/6509 (80%)`
- **Versi Norma Terhubung Lewat Graf:** 3804
- **Versi Cadangan Chunk:** 133
- **Norma Tanpa Versi:** 0
- **Norma Yatim (Tanpa Relasi):** 119
- **Turunan Relasi Mengancamkan:** 617

## 3. Rincian Galat & Anomali (Contoh, Maks 15 per Jenis)
### struktur karangan (dipindah ke jangkar chunk) (Total: 3)
- `Pasal 76B UU Perikanan versi UU Nomor 40 Tahun 2009 -> Pasal 76 ayat (9) UU Perikanan versi UU Nomor 45 Tahun 2009`
- `Pasal 245 KUP (UU 1/2023) versi UU Nomor 1 Tahun 2023 -> Pasal 243 ayat (2) KUHP (UU 1/2023) versi UU Nomor 1 Tahun 2023`
- `Pasal 613 -> Pasal 593 KUHP (UU 1/2023) versi UU Nomor 1 Tahun 2023`

### jenis entitas melanggar arah skema (Total: 1319)
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Nelayan [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Nelayan kecil [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Pembudi daya ikan [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Pembudi daya-ikan kecil [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Setiap orang [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Menteri [pihak]`
- `'definisi': Pasal 1 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Pemerintah Daerah [pihak]`
- `'definisi': Pasal 1 angka 24 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Menteri [pihak]`
- `'definisi': Pasal 1 angka 26 UU Perikanan versi UU Nomor 31 Tahun 2004 [struktur] -- Pemerintah Daerah [pihak]`
- `'objek kewajiban': Surat Izin Kapal Pengangkut Ikan [konsep] -- Delegasi Pengaturan Tata Cara dan Syarat SIUP, SIPI, dan SIKPI [hak]`
- `'objek kewajiban': Surat Izin Kapal Pengangkut Ikan [konsep] -- Tindak Pidana Pengangkutan Ikan Tanpa SIKPI oleh Kapal Pengangkut Ikan di Wilayah Pengelolaan Perikanan Republik Indonesia [tindak_pidana]`
- `'objek kewajiban': Surat Izin Kapal Pengangkut Ikan [konsep] -- Kapal Perikanan [konsep]`
- `'dasar perizinan': Surat Izin Kapal Pengangkut Ikan [konsep] -- Pendaftaran Kapal Perikanan [kewajiban]`
- `'subjek kewajiban': Kapal Perikanan [konsep] -- Kewajiban Memiliki SIKPI bagi Kapal Perikanan [kewajiban]`
- `'objek kewajiban': Kapal Perikanan [konsep] -- Surat Izin Penangkapan Ikan [konsep]`

### kata kunci di luar skema (Total: 47)
- `objek kewenangan (Pelabuhan Perikanan -- Hak Menteri dalam Menetapkan Instrumen Pengelolaan Sumber Daya Ikan)`
- `objek tindak_pidana (Pemerintah -- Tindak Pidana Tanpa Hak Menggunakan atau Mengakses Komputer atau Sistem Elektronik)`
- `objek kewenangan (Daerah, Jalur, dan Waktu atau Musim Penangkapan Ikan -- Hak Menteri dalam Menetapkan Instrumen Pengelolaan Sumber Daya Ikan)`
- `objek kewenangan (Sistem Pemantauan Kapal Perikanan -- Hak Menteri dalam Menetapkan Instrumen Pengelolaan Sumber Daya Ikan)`
- `objek kewenangan (Jenis Ikan Baru yang Akan Dibudidayakan -- Hak Menteri dalam Menetapkan Instrumen Pengelolaan Sumber Daya Ikan)`
- `objek kewenangan (Pembudidayaan Ikan dan Perlindungannya -- Hak Menteri dalam Menetapkan Instrumen Pengelolaan Sumber Daya Ikan)`
- `subjek tindak_pidana (Nakhoda -- Penjelasan Pasal 549 KUHP (UU 1/2023) versi UU Nomor 1 Tahun 2023)`
- `objek tindak_pidana (Masyarakat -- Tindak Pidana Tanpa Hak Menggunakan atau Mengakses Komputer atau Sistem Elektronik)`
- `Peraturan Menteri (Pasal 36 ayat (4) UU Perikanan versi UU Nomor 31 Tahun 2004 -- delegasi pengaturan)`
- `dasar_hukum (delegasi pengaturan -- Pasal 32 UU Perikanan versi UU Nomor 45 Tahun 2009)`
- `dasar_hukum (delegasi pengaturan -- Pasal 35A ayat (4) UU Perikanan versi UU Nomor 45 Tahun 2009)`
- `objek kewenangan (Potensi dan Alokasi Sumber Daya Ikan -- Hak Menteri dalam Menetapkan Instrumen Pengelolaan Sumber Daya Ikan)`
- `objek kewenangan (Jumlah Tangkapan yang Diperbolehkan -- Hak Menteri dalam Menetapkan Instrumen Pengelolaan Sumber Daya Ikan)`
- `objek kewenangan (Rencana Pengelolaan Perikanan -- Hak Menteri dalam Menetapkan Instrumen Pengelolaan Sumber Daya Ikan)`
- `objek kewenangan (Hak Menteri dalam Menetapkan Instrumen Pengelolaan Sumber Daya Ikan -- Potensi dan Alokasi Lahan Pembudidayaan Ikan)`
