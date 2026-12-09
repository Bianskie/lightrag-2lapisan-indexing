# Laporan Validasi Graf Lapisan 1 (Silsilah Regulasi & Versi Pasal)

## 1. Ringkasan Pemrosesan Naskah
- uu/2004/31 (induk/asli): versi_angka=26, versi_ayat=188, versi_pasal=111
- uu/2009/45: hapus=1, sisip=15, ubah=30, versi_angka=2, versi_ayat=136, versi_pasal=55
- permen-kp/2005/5 (induk/asli): versi_angka=12, versi_ayat=46, versi_pasal=23
- permen-kp/2016/56 (induk/asli): versi_angka=4, versi_ayat=8, versi_pasal=10
- uu-drt/1951/12 (induk/asli): 
- uu/2023/1 (induk/asli): versi_ayat=650, versi_pasal=624

## 2. Statistik Topologi Graf
- **Node per kelas:** `{'Peraturan': 7, 'PutusanPengadilan': 2, 'ButirAmar': 2, 'Pasal': 1811, 'VersiPasal': 1884, 'PeristiwaPerubahan': 46}`
- **Edge per relasi:** `{'diubah_dengan': 2, 'dilaksanakan_dengan': 1, 'disesuaikan_pidananya_oleh': 637, 'memuat_pasal': 793, 'menetapkan_versi': 1884, 'mengubah': 2, 'menghapus_pasal': 1, 'melaksanakan': 1, 'dicabut_sebagian_dengan': 1, 'mencabut_sebagian': 1, 'diuji_dengan': 2, 'menyesuaikan_pidana': 637, 'menguji': 2, 'memuat_amar': 2, 'versi_dari': 1884, 'bagian_dari_pasal': 1018, 'bagian_dari_versi': 1061, 'merujuk': 1160, 'bagian_dari': 46, 'menyasar': 56, 'menghasilkan_versi': 188, 'menggantikan_versi': 101}`
- **Pasal berstatus `perlu_cek` (dirujuk/disasar, teks versinya belum di-index):** 28

## 3. Catatan Validasi & Integritas Silsilah
- [ ] invers tidak tercatat di metadata: uu/2026/1 mengubah uu/2023/1 (ditambahkan otomatis)
- [ ] butir tanpa nomor dianggap angka 29: Ketentuan Pasal 69 diubah sehingga Pasal 69 berbunyi sebagai berikut:
- [ ] uu/2009/45/pasal/I/angka/41: judul Pasal 94A tidak ditemukan; teks dianggap milik Pasal 94A
- [ ] uu/2026/1: 636 versi pidana yang berlaku pada 2026-01-02 ditandai disesuaikan (perlu_cek)
