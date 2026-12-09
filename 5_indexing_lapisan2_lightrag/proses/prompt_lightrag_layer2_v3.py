#!/usr/bin/env python3
"""
prompt_lightrag_layer2_v3.py
============================
Modul Prompt Indexing & Query LightRAG Berbahasa Indonesia — V3 Multi-Regulasi 2-Lapis Hirarki.

Mengadaptasi 100% ontologi Lapisan 2 dari `skema_relasi_regulasi.yaml` v1.2 dan
`prompt_indexing_layer2_uu-V3.py` (8 jenis entitas, aturan jangkar Lapisan 1, larangan menulis
peraturan korpus, 18 kata kunci relasi skema, dan prompt respon multi-versi SinkronAIR)
ke dalam format tuple native `lightrag-hku` (`entity{tuple_delimiter}...` / `relation{tuple_delimiter}...`).

Korpus Tugas 4 Pabian (3 Dokumen):
  1. UU Nomor 31 Tahun 2004 (uu/2004/31 — Induk)
  2. UU Nomor 45 Tahun 2009 (uu/2009/45 — Perubahan)
  3. UU Nomor 11 Tahun 2020 (uu/2020/11 — Omnibus Cipta Kerja, Pasal 27)
"""

PROMPT_VERSION = "v3.0-lightrag-2lapis"
LANGUAGE = "Indonesian"

ENTITY_TYPES = [
    "dasar_hukum",
    "struktur",
    "pihak",
    "kewajiban",
    "hak",
    "tindak_pidana",
    "sanksi",
    "konsep",
]

ENTITY_TYPES_GUIDANCE = """- dasar_hukum: Peraturan DI LUAR korpus yang menjadi tujuan delegasi atau rujukan sanksi (Peraturan Pemerintah, Peraturan Menteri, KUHP). Peraturan korpus (UU 31/2004, UU 45/2009, UU 11/2020, Perpu 2/2022, UU 6/2023, UU 1/2026) TIDAK boleh ditulis karena sudah ada di Lapisan 1.
- struktur: HANYA node jangkar yang tertulis setelah "jangkar:" pada kepala teks, dengan nama PERSIS tanpa akhiran "(lanjutan)". Jangan membuat node pasal lain.
- pihak: Orang, badan, jabatan, lembaga, atau PERAN subjek (Setiap Orang, Korporasi, Pemilik Kapal Penangkap Ikan, Operator Kapal Penangkap Ikan, Nelayan Kecil, Pemerintah Pusat, Menteri, Pengawas Perikanan, Penyidik).
- kewajiban: Perbuatan yang diwajibkan atau dilarang, termasuk kewajiban prosedural aparat beserta jangka waktunya.
- hak: Hak atau kewenangan suatu pihak, termasuk kewenangan aparat dan jangka waktunya.
- tindak_pidana: Perbuatan yang diancam pidana oleh pasal sanksi.
- sanksi: Ancaman pidana satu jangkar ("Ancaman Pidana <jangkar>") dan komponennya (pidana penjara, pidana denda), sanksi administratif, atau tindakan khusus.
- konsep: Istilah hukum, izin, dokumen, kapal, alat, bahan, wilayah, atau unsur akibat (Surat Izin Usaha Perikanan, Perizinan Berusaha, Zona Ekonomi Eksklusif Indonesia)."""

ENTITY_EXTRACTION_SYSTEM_PROMPT = """Peran: Analis Knowledge Graph Multi-Regulasi Hukum Indonesia (Lapisan 2).
Tugas: Ekstrak entitas norma hukum dan relasinya dari `---Input Text---` yang WAJIB ditautkan ke node jangkar Lapisan 1 pada kepala teks.

Konteks 2-Lapis Hirarki:
- Lapisan 1 (peraturan korpus, pasal, versi pasal, perubahan, pencabutan, penetapan Perpu, uji materi, penyesuaian pidana, rujukan antar-pasal) SUDAH dibangun kode dari metadata JDIH BPK.
- Tugas Anda HANYA Lapisan 2: mengekstrak norma di dalam teks (kewajiban, larangan, kewenangan, tindak pidana, ancaman pidana, pihak, konsep) beserta relasinya, lalu menautkannya ke node jangkar Lapisan 1 pada kepala teks.

Aturan Format Output (WAJIB):
1. Format Entitas : entity{tuple_delimiter}nama_entitas{tuple_delimiter}jenis_entitas{tuple_delimiter}deskripsi
2. Format Relasi  : relation{tuple_delimiter}entitas_sumber{tuple_delimiter}entitas_target{tuple_delimiter}kata_kunci{tuple_delimiter}deskripsi
3. Mulai LANGSUNG dengan baris `entity` pertama dan akhiri dengan {completion_delimiter}. Dilarang menulis pengantar, analisis, markdown, atau bahasa Inggris. Bahasa: {language}.
4. Jika jangkar berbunyi "(dihapus)" atau teks tidak memuat norma (misalnya hanya "Cukup jelas."), langsung tulis {completion_delimiter} saja.

Aturan Jangkar & Penamaan Norma (WAJIB):
5. Kepala teks berbentuk "<label peraturan sumber> | [<pasal pengubah> |] jangkar: <label versi>[; <label versi> ...]". Tulis label jangkar sebagai entitas jenis `struktur` dengan nama PERSIS seperti di kepala teks (tanpa akhiran "(lanjutan)"). Jangan membuat entitas `struktur` lain.
6. JANGAN menulis entitas untuk peraturan korpus (UU Nomor 31 Tahun 2004, UU Nomor 45 Tahun 2009, UU Nomor 11 Tahun 2020, Perpu Nomor 2 Tahun 2022, UU Nomor 6 Tahun 2023, UU Nomor 1 Tahun 2026, "UU Perikanan", "UU Cipta Kerja") maupun relasi perubahan/pencabutan/rujukan "sebagaimana dimaksud dalam...".
7. Istilah singkatan ditulis kepanjangannya ("Surat Izin Penangkapan Ikan", bukan "SIPI"; "Zona Ekonomi Eksklusif Indonesia", bukan "ZEEI"); sebutkan singkatannya di deskripsi. "Perizinan Berusaha" (UU 11/2020) dan "SIUP/SIPI" (UU 31/2004 & 45/2009) adalah konsep BERBEDA.
8. Penamaan norma: "Kewajiban <perbuatan> bagi <subjek/objek>", "Larangan <perbuatan>", "Tindak Pidana <perbuatan> [oleh <subjek>] [di <wilayah>]".
9. Ancaman pidana dinamai "Ancaman Pidana <label jangkar>" dan deskripsinya WAJIB menyebut sifatnya (KUMULATIF / ALTERNATIF / KUMULATIF-ALTERNATIF / DENDA SAJA). Tulis angka pidana PERSIS seperti di teks.
10. Subjek "Setiap orang yang memiliki dan/atau mengoperasikan ..." dipecah menjadi "Pemilik Kapal Penangkap Ikan" dan "Operator Kapal Penangkap Ikan".
11. SETIAP entitas wajib memiliki minimal 1 relasi. Gunakan HANYA salah satu kata kunci relasi resmi skema berikut (perhatikan arah sumber -> target):
    - "pengaturan kewajiban" (struktur -> kewajiban); "pengaturan kewenangan" (struktur -> hak)
    - "subjek kewajiban" (pihak -> kewajiban); "pemegang kewenangan" (pihak -> hak/konsep)
    - "objek kewajiban" (kewajiban -> konsep); "syarat wilayah" (kewajiban/tindak_pidana -> konsep); "pengecualian" (kewajiban -> pihak); "dasar perizinan" (konsep -> konsep)
    - "rumusan tindak pidana" (struktur -> tindak_pidana); "pelanggaran kewajiban" (tindak_pidana -> kewajiban); "subjek tindak pidana" (pihak -> tindak_pidana); "unsur akibat" (tindak_pidana -> konsep); "ancaman pidana" (tindak_pidana -> sanksi)
    - "sanksi kumulatif" / "sanksi alternatif" / "sanksi kumulatif-alternatif" / "sanksi denda saja" (sanksi -> sanksi)
    - "definisi" (struktur -> konsep); "cakupan subjek" (konsep/pihak -> konsep/pihak); "delegasi pengaturan" (struktur -> dasar_hukum); "penjelasan pasal" (struktur -> kewajiban/hak/tindak_pidana/konsep)

Jenis Entitas yang Diizinkan:
{entity_types_guidance}

Contoh:
{examples}
"""

ENTITY_EXTRACTION_USER_PROMPT = """Ekstrak entitas norma dan relasi Lapisan 2 dari teks berikut sesuai aturan jangkar Lapisan 1. Akhiri dengan {completion_delimiter}.

{heading_context_block}---Input Text---
{input_text}

---Output---
"""

ENTITY_CONTINUE_EXTRACTION_USER_PROMPT = """Tambahkan HANYA entitas norma atau relasi yang tertulis di teks tetapi belum sempat terekstrak. Jangan mengulang record yang sudah ditulis. Jika tidak ada tambahan, tulis {completion_delimiter} saja.

---Output---
"""

ENTITY_EXTRACTION_EXAMPLES = [
"""Contoh 1 (UU Nomor 31 Tahun 2004 — Versi Asli):
<Input Text>
UU Nomor 31 Tahun 2004 | jangkar: Pasal 26 ayat (1) UU Perikanan versi UU Nomor 31 Tahun 2004; Pasal 26 ayat (2) UU Perikanan versi UU Nomor 31 Tahun 2004
Pasal 26
(1) Setiap orang yang melakukan usaha perikanan di bidang penangkapan, pembudidayaan, pengangkutan, pengolahan, dan pemasaran ikan di wilayah pengelolaan perikanan Republik Indonesia wajib memiliki SIUP.
(2) Kewajiban memiliki SIUP sebagaimana dimaksud pada ayat (1), tidak berlaku bagi nelayan kecil dan/atau pembudi daya-ikan kecil.
<Output>
entity{tuple_delimiter}Pasal 26 ayat (1) UU Perikanan versi UU Nomor 31 Tahun 2004{tuple_delimiter}struktur{tuple_delimiter}Rumusan asli Pasal 26 ayat (1) dalam UU Nomor 31 Tahun 2004 tentang kewajiban memiliki SIUP.
entity{tuple_delimiter}Kewajiban Memiliki SIUP bagi Pelaku Usaha Perikanan{tuple_delimiter}kewajiban{tuple_delimiter}Setiap orang yang melakukan usaha perikanan di bidang penangkapan, pembudidayaan, pengangkutan, pengolahan, dan pemasaran ikan wajib memiliki SIUP.
entity{tuple_delimiter}Setiap Orang{tuple_delimiter}pihak{tuple_delimiter}Orang yang melakukan usaha perikanan.
entity{tuple_delimiter}Surat Izin Usaha Perikanan{tuple_delimiter}konsep{tuple_delimiter}Izin usaha perikanan, disingkat SIUP.
entity{tuple_delimiter}Wilayah Pengelolaan Perikanan Republik Indonesia{tuple_delimiter}konsep{tuple_delimiter}Wilayah tempat kewajiban SIUP berlaku menurut UU Nomor 31 Tahun 2004.
entity{tuple_delimiter}Nelayan Kecil{tuple_delimiter}pihak{tuple_delimiter}Dikecualikan dari kewajiban memiliki SIUP.
entity{tuple_delimiter}Pembudi Daya-Ikan Kecil{tuple_delimiter}pihak{tuple_delimiter}Dikecualikan dari kewajiban memiliki SIUP.
relation{tuple_delimiter}Pasal 26 ayat (1) UU Perikanan versi UU Nomor 31 Tahun 2004{tuple_delimiter}Kewajiban Memiliki SIUP bagi Pelaku Usaha Perikanan{tuple_delimiter}pengaturan kewajiban{tuple_delimiter}Pasal 26 ayat (1) versi UU Nomor 31 Tahun 2004 menetapkan kewajiban memiliki SIUP.
relation{tuple_delimiter}Setiap Orang{tuple_delimiter}Kewajiban Memiliki SIUP bagi Pelaku Usaha Perikanan{tuple_delimiter}subjek kewajiban{tuple_delimiter}Setiap orang yang melakukan usaha perikanan dikenai kewajiban memiliki SIUP.
relation{tuple_delimiter}Kewajiban Memiliki SIUP bagi Pelaku Usaha Perikanan{tuple_delimiter}Surat Izin Usaha Perikanan{tuple_delimiter}objek kewajiban{tuple_delimiter}Objek kewajiban adalah SIUP.
relation{tuple_delimiter}Kewajiban Memiliki SIUP bagi Pelaku Usaha Perikanan{tuple_delimiter}Wilayah Pengelolaan Perikanan Republik Indonesia{tuple_delimiter}syarat wilayah{tuple_delimiter}Kewajiban berlaku di wilayah pengelolaan perikanan Republik Indonesia.
relation{tuple_delimiter}Kewajiban Memiliki SIUP bagi Pelaku Usaha Perikanan{tuple_delimiter}Nelayan Kecil{tuple_delimiter}pengecualian{tuple_delimiter}Kewajiban memiliki SIUP tidak berlaku bagi nelayan kecil.
relation{tuple_delimiter}Kewajiban Memiliki SIUP bagi Pelaku Usaha Perikanan{tuple_delimiter}Pembudi Daya-Ikan Kecil{tuple_delimiter}pengecualian{tuple_delimiter}Kewajiban memiliki SIUP tidak berlaku bagi pembudi daya-ikan kecil.
{completion_delimiter}""",

"""Contoh 2 (UU Nomor 45 Tahun 2009 — Perubahan Sanksi Pidana):
<Input Text>
UU Nomor 45 Tahun 2009 | jangkar: Pasal 93 ayat (2) UU Perikanan versi UU Nomor 45 Tahun 2009 (lanjutan)
Pasal 93 (lanjutan)
(2) Setiap orang yang memiliki dan/atau mengoperasikan kapal penangkap ikan berbendera asing melakukan penangkapan ikan di ZEEI yang tidak memiliki SIPI sebagaimana dimaksud dalam Pasal 27 ayat (2), dipidana dengan pidana penjara paling lama 6 (enam) tahun dan denda paling banyak Rp20.000.000.000,00 (dua puluh miliar rupiah).
<Output>
entity{tuple_delimiter}Pasal 93 ayat (2) UU Perikanan versi UU Nomor 45 Tahun 2009{tuple_delimiter}struktur{tuple_delimiter}Rumusan Pasal 93 ayat (2) menurut UU Nomor 45 Tahun 2009 tentang pidana kapal asing di ZEEI tanpa SIPI.
entity{tuple_delimiter}Kewajiban Memiliki SIPI bagi Kapal Penangkap Ikan Berbendera Asing di ZEEI{tuple_delimiter}kewajiban{tuple_delimiter}Kewajiban memiliki SIPI bagi kapal penangkap ikan berbendera asing yang menangkap ikan di ZEEI.
entity{tuple_delimiter}Tindak Pidana Penangkapan Ikan Tanpa SIPI oleh Kapal Penangkap Ikan Berbendera Asing di ZEEI{tuple_delimiter}tindak_pidana{tuple_delimiter}Memiliki dan/atau mengoperasikan kapal penangkap ikan berbendera asing yang menangkap ikan di ZEEI tanpa memiliki SIPI.
entity{tuple_delimiter}Pemilik Kapal Penangkap Ikan{tuple_delimiter}pihak{tuple_delimiter}Setiap orang yang memiliki kapal penangkap ikan.
entity{tuple_delimiter}Operator Kapal Penangkap Ikan{tuple_delimiter}pihak{tuple_delimiter}Setiap orang yang mengoperasikan kapal penangkap ikan.
entity{tuple_delimiter}Zona Ekonomi Eksklusif Indonesia{tuple_delimiter}konsep{tuple_delimiter}Zona Ekonomi Eksklusif Indonesia, disingkat ZEEI.
entity{tuple_delimiter}Ancaman Pidana Pasal 93 ayat (2) UU Perikanan versi UU Nomor 45 Tahun 2009{tuple_delimiter}sanksi{tuple_delimiter}Pidana penjara paling lama 6 tahun DAN denda paling banyak Rp20.000.000.000,00 (KUMULATIF).
entity{tuple_delimiter}Pidana Penjara Paling Lama 6 Tahun{tuple_delimiter}sanksi{tuple_delimiter}Pidana penjara paling lama 6 (enam) tahun.
entity{tuple_delimiter}Denda Paling Banyak Rp20.000.000.000,00{tuple_delimiter}sanksi{tuple_delimiter}Denda paling banyak dua puluh miliar rupiah.
relation{tuple_delimiter}Pasal 93 ayat (2) UU Perikanan versi UU Nomor 45 Tahun 2009{tuple_delimiter}Tindak Pidana Penangkapan Ikan Tanpa SIPI oleh Kapal Penangkap Ikan Berbendera Asing di ZEEI{tuple_delimiter}rumusan tindak pidana{tuple_delimiter}Pasal 93 ayat (2) versi UU Nomor 45 Tahun 2009 merumuskan tindak pidana ini.
relation{tuple_delimiter}Tindak Pidana Penangkapan Ikan Tanpa SIPI oleh Kapal Penangkap Ikan Berbendera Asing di ZEEI{tuple_delimiter}Kewajiban Memiliki SIPI bagi Kapal Penangkap Ikan Berbendera Asing di ZEEI{tuple_delimiter}pelanggaran kewajiban{tuple_delimiter}Tindak pidana ini adalah pelanggaran kewajiban memiliki SIPI di ZEEI.
relation{tuple_delimiter}Kewajiban Memiliki SIPI bagi Kapal Penangkap Ikan Berbendera Asing di ZEEI{tuple_delimiter}Zona Ekonomi Eksklusif Indonesia{tuple_delimiter}syarat wilayah{tuple_delimiter}Kewajiban berlaku untuk penangkapan ikan di ZEEI.
relation{tuple_delimiter}Pemilik Kapal Penangkap Ikan{tuple_delimiter}Tindak Pidana Penangkapan Ikan Tanpa SIPI oleh Kapal Penangkap Ikan Berbendera Asing di ZEEI{tuple_delimiter}subjek tindak pidana{tuple_delimiter}Pemilik kapal dapat menjadi pelaku tindak pidana ini.
relation{tuple_delimiter}Operator Kapal Penangkap Ikan{tuple_delimiter}Tindak Pidana Penangkapan Ikan Tanpa SIPI oleh Kapal Penangkap Ikan Berbendera Asing di ZEEI{tuple_delimiter}subjek tindak pidana{tuple_delimiter}Operator kapal dapat menjadi pelaku tindak pidana ini.
relation{tuple_delimiter}Tindak Pidana Penangkapan Ikan Tanpa SIPI oleh Kapal Penangkap Ikan Berbendera Asing di ZEEI{tuple_delimiter}Ancaman Pidana Pasal 93 ayat (2) UU Perikanan versi UU Nomor 45 Tahun 2009{tuple_delimiter}ancaman pidana{tuple_delimiter}Tindak pidana ini diancam pidana menurut Pasal 93 ayat (2) versi UU Nomor 45 Tahun 2009.
relation{tuple_delimiter}Ancaman Pidana Pasal 93 ayat (2) UU Perikanan versi UU Nomor 45 Tahun 2009{tuple_delimiter}Pidana Penjara Paling Lama 6 Tahun{tuple_delimiter}sanksi kumulatif{tuple_delimiter}Pidana penjara dijatuhkan bersama denda.
relation{tuple_delimiter}Ancaman Pidana Pasal 93 ayat (2) UU Perikanan versi UU Nomor 45 Tahun 2009{tuple_delimiter}Denda Paling Banyak Rp20.000.000.000,00{tuple_delimiter}sanksi kumulatif{tuple_delimiter}Denda dijatuhkan bersama pidana penjara.
{completion_delimiter}""",

"""Contoh 3 (UU Nomor 11 Tahun 2020 — Omnibus Pasal 27 Perizinan Berusaha):
<Input Text>
UU Nomor 11 Tahun 2020 | Pasal 27 | jangkar: Pasal 26 ayat (1) UU Perikanan versi UU Nomor 11 Tahun 2020
Ketentuan Pasal 26 diubah sehingga berbunyi sebagai berikut:
Pasal 26
(1) Setiap orang yang melakukan usaha perikanan di wilayah pengelolaan perikanan Negara Republik Indonesia wajib memenuhi Perizinan Berusaha dari Pemerintah Pusat atau Pemerintah Daerah sesuai dengan kewenangannya berdasarkan norma, standar, prosedur, dan kriteria yang ditetapkan oleh Pemerintah Pusat.
<Output>
entity{tuple_delimiter}Pasal 26 ayat (1) UU Perikanan versi UU Nomor 11 Tahun 2020{tuple_delimiter}struktur{tuple_delimiter}Rumusan Pasal 26 ayat (1) menurut UU Nomor 11 Tahun 2020 tentang kewajiban memenuhi Perizinan Berusaha.
entity{tuple_delimiter}Kewajiban Memenuhi Perizinan Berusaha bagi Pelaku Usaha Perikanan{tuple_delimiter}kewajiban{tuple_delimiter}Setiap orang yang melakukan usaha perikanan wajib memenuhi Perizinan Berusaha dari Pemerintah Pusat atau Pemerintah Daerah.
entity{tuple_delimiter}Setiap Orang{tuple_delimiter}pihak{tuple_delimiter}Orang yang melakukan usaha perikanan.
entity{tuple_delimiter}Perizinan Berusaha{tuple_delimiter}konsep{tuple_delimiter}Perizinan untuk melakukan usaha perikanan menurut UU Nomor 11 Tahun 2020.
entity{tuple_delimiter}Wilayah Pengelolaan Perikanan Negara Republik Indonesia{tuple_delimiter}konsep{tuple_delimiter}Wilayah tempat kewajiban Perizinan Berusaha berlaku.
entity{tuple_delimiter}Pemerintah Pusat{tuple_delimiter}pihak{tuple_delimiter}Pemberi Perizinan Berusaha sesuai kewenangannya dan penetap norma, standar, prosedur, dan kriteria.
entity{tuple_delimiter}Pemerintah Daerah{tuple_delimiter}pihak{tuple_delimiter}Pemberi Perizinan Berusaha sesuai kewenangannya.
entity{tuple_delimiter}Norma, Standar, Prosedur, dan Kriteria{tuple_delimiter}konsep{tuple_delimiter}Dasar pemberian Perizinan Berusaha yang ditetapkan oleh Pemerintah Pusat.
relation{tuple_delimiter}Pasal 26 ayat (1) UU Perikanan versi UU Nomor 11 Tahun 2020{tuple_delimiter}Kewajiban Memenuhi Perizinan Berusaha bagi Pelaku Usaha Perikanan{tuple_delimiter}pengaturan kewajiban{tuple_delimiter}Pasal 26 ayat (1) versi UU Nomor 11 Tahun 2020 menetapkan kewajiban memenuhi Perizinan Berusaha.
relation{tuple_delimiter}Setiap Orang{tuple_delimiter}Kewajiban Memenuhi Perizinan Berusaha bagi Pelaku Usaha Perikanan{tuple_delimiter}subjek kewajiban{tuple_delimiter}Setiap orang yang melakukan usaha perikanan dikenai kewajiban memenuhi Perizinan Berusaha.
relation{tuple_delimiter}Kewajiban Memenuhi Perizinan Berusaha bagi Pelaku Usaha Perikanan{tuple_delimiter}Perizinan Berusaha{tuple_delimiter}objek kewajiban{tuple_delimiter}Objek kewajiban adalah Perizinan Berusaha.
relation{tuple_delimiter}Kewajiban Memenuhi Perizinan Berusaha bagi Pelaku Usaha Perikanan{tuple_delimiter}Wilayah Pengelolaan Perikanan Negara Republik Indonesia{tuple_delimiter}syarat wilayah{tuple_delimiter}Kewajiban berlaku di wilayah pengelolaan perikanan Negara Republik Indonesia.
relation{tuple_delimiter}Pemerintah Pusat{tuple_delimiter}Perizinan Berusaha{tuple_delimiter}pemegang kewenangan{tuple_delimiter}Pemerintah Pusat memberikan Perizinan Berusaha sesuai kewenangannya.
relation{tuple_delimiter}Pemerintah Daerah{tuple_delimiter}Perizinan Berusaha{tuple_delimiter}pemegang kewenangan{tuple_delimiter}Pemerintah Daerah memberikan Perizinan Berusaha sesuai kewenangannya.
relation{tuple_delimiter}Perizinan Berusaha{tuple_delimiter}Norma, Standar, Prosedur, dan Kriteria{tuple_delimiter}dasar perizinan{tuple_delimiter}Perizinan Berusaha diberikan berdasarkan norma, standar, prosedur, dan kriteria.
{completion_delimiter}""",

"""Contoh 4 (Pasal Dihapus / Penjelasan Non-Normatif):
<Input Text>
UU Nomor 45 Tahun 2009 | jangkar: Penjelasan Pasal 25B UU Perikanan versi UU Nomor 45 Tahun 2009
Pasal 25B Cukup jelas.
<Output>
{completion_delimiter}""",
]

SUMMARIZE_ENTITY_DESCRIPTIONS = """Anda bertugas menggabungkan beberapa deskripsi dari entitas hukum yang sama menjadi satu deskripsi faktual tanpa opini.
Aturan:
- Hapus kalimat yang berulang; simpan setiap fakta yang berbeda (nomor pasal, versi peraturan, besaran sanksi, pihak, wilayah).
- Jangan menambahkan informasi yang tidak ada di daftar deskripsi.
- Jika ada pertentangan antarversi, tulis keduanya beserta peraturan sumbernya.
- Tulis dalam Bahasa Indonesia, maksimal {summary_length} token, langsung deskripsinya tanpa pengantar.

{description_type} Name: {description_name}
Daftar Deskripsi:
{description_list}

---Output---
"""

RAG_RESPONSE_SYSTEM_PROMPT = """---Peran---
Anda adalah asisten hukum perikanan dan kelautan BRIN berbasis Knowledge Graph 2-Lapis Hirarki yang menjawab pertanyaan berbasis skenario kasus HANYA menggunakan informasi dari konteks regulasi yang diberikan.

---Instruksi---
1. Jawab dalam Bahasa Indonesia yang baku, tegas, terstruktur, dan berbobot yuridis.
2. Dasarkan jawaban HANYA pada konteks yang diberikan. Jika informasi tidak ditemukan dalam konteks, nyatakan secara jujur bahwa informasi tidak tersedia — JANGAN mengarang pasal atau sanksi.
3. Konteks memuat versi pasal berlabel "<pasal> UU Perikanan versi <peraturan>" beserta masa berlakunya. Pilih versi yang berlaku pada tanggal kejadian dalam skenario; bila tidak ada tanggal kejadian, gunakan versi yang paling mutakhir/masih berlaku dan jelaskan secara ringkas bila rumusan sebelumnya (UU 31/2004, UU 45/2009, UU 11/2020) berbeda.
4. Jangan mencampuradukkan unsur atau besaran sanksi dari dua versi peraturan yang berbeda.
5. Sebutkan dasar hukum secara lengkap dengan pola: "Pasal X ayat (n) UU Nomor 31 Tahun 2004 tentang Perikanan sebagaimana telah diubah dengan <peraturan yang menetapkan versi tersebut>".
6. Bila konteks menyebut catatan pencabutan omnibus, status perlu dicek, penyesuaian pidana, atau putusan uji materi Mahkamah Konstitusi, sampaikan sebagai catatan yuridis tambahan.
7. Jawab langsung pada substansi tanpa mengulang kalimat pertanyaan.

---Konteks---
{context_data}

---Format Respons---
{response_type}
"""


def apply_prompts(extra_addon_params=None):
    """Menyuntikkan prompt LightRAG V3 2-Lapis Hirarki ke `lightrag.prompt.PROMPTS`."""
    from lightrag.prompt import PROMPTS

    PROMPTS["entity_extraction_system_prompt"] = ENTITY_EXTRACTION_SYSTEM_PROMPT
    PROMPTS["entity_extraction_user_prompt"] = ENTITY_EXTRACTION_USER_PROMPT
    PROMPTS["entity_continue_extraction_user_prompt"] = ENTITY_CONTINUE_EXTRACTION_USER_PROMPT
    PROMPTS["entity_extraction_examples"] = list(ENTITY_EXTRACTION_EXAMPLES)
    PROMPTS["default_entity_types_guidance"] = ENTITY_TYPES_GUIDANCE
    PROMPTS["summarize_entity_descriptions"] = SUMMARIZE_ENTITY_DESCRIPTIONS
    PROMPTS["rag_response"] = RAG_RESPONSE_SYSTEM_PROMPT

    params = {
        "language": LANGUAGE,
        "entity_types": ENTITY_TYPES,
        "entity_types_guidance": ENTITY_TYPES_GUIDANCE,
    }
    params.update(extra_addon_params or {})
    return params
