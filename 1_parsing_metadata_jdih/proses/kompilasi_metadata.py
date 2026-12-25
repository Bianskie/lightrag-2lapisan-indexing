#!/usr/bin/env python3
"""
kompilasi_metadata.py
=====================
Mengompilasi seluruh file teks mentah JDIH BPK di `input/data_mentah/`
(beserta fallback metadata terverifikasi untuk PDF yang belum memiliki `.txt`
atau memiliki `.txt` yang tidak cocok dengan nama filenya) menjadi satu berkas
utuh `hasil/metadata_regulasi.json` sebagai input Lapisan 1.

Korpus Aktif (6 Dokumen Regulasi — Tanpa UU 11/2020):
  1. uu/2004/31      : UU Nomor 31 Tahun 2004 tentang Perikanan (Induk)
  2. uu/2009/45      : UU Nomor 45 Tahun 2009 tentang Perubahan atas UU 31/2004 (Perubahan)
  3. permen-kp/2005/5: Permen KP Nomor PER.05/MEN/2005 tentang Tindakan Karantina Ikan
  4. permen-kp/2016/56: Permen KKP Nomor 56/PERMEN-KP/2016 tentang Larangan Penangkapan/Pengeluaran Lobster, Kepiting, Rajungan
  5. uu-drt/1951/12  : UU Darurat Nomor 12 Tahun 1951 tentang Senjata Api & Bahan Peledak
  6. uu/2023/1       : UU Nomor 1 Tahun 2023 tentang Kitab Undang-Undang Hukum Pidana (KUHP)
"""

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parsing_link_jdih import parse


LINGKUP = {
    "uu/2004/31",
    "uu/2009/45",
    "permen-kp/2005/5",
    "permen-kp/2016/56",
    "uu-drt/1951/12",
    "uu/2023/1",
    "uu/2026/1",
}


# Metadata fallback terverifikasi langsung dari naskah PDF & JDIH BPK
# untuk dokumen yang belum memiliki .txt di input/data_mentah/ atau .txt-nya tidak cocok.
FALLBACK_PERATURAN = {
    "uu/2009/45": {
        "tipe_dokumen": "Peraturan Perundang-undangan",
        "judul": "Undang-undang (UU) Nomor 45 Tahun 2009 tentang Perubahan Atas Undang-Undang Nomor 31 Tahun 2004 Tentang Perikanan",
        "teu": "Indonesia, Pemerintah Pusat",
        "nomor": "45",
        "bentuk": "Undang-undang (UU)",
        "bentuk_singkat": "UU",
        "tahun": 2009,
        "tempat_penetapan": "Jakarta",
        "tanggal_penetapan": "2009-10-29",
        "tanggal_pengundangan": "2009-10-29",
        "tanggal_berlaku": "2009-10-29",
        "sumber": "LN. 2009/ No. 154, TLN NO. 5073, LL SETNEG : 33 HLM",
        "subjek": ["PERIKANAN DAN KELAUTAN"],
        "status": "Berlaku",
        "bahasa": "Bahasa Indonesia",
        "lokasi": "Pemerintah Pusat",
        "bidang": [],
        "alias": ["UU No. 45 Tahun 2009", "UU 45/2009", "UU Nomor 45 Tahun 2009"],
        "sumber_terurai": {
            "ln_tahun": 2009,
            "ln_nomor": 154,
            "tln": 5073,
            "penerbit": "LL SETNEG",
            "halaman": 33,
        },
        "id": "uu/2009/45",
        "label": "UU Nomor 45 Tahun 2009",
        "url_sumber": "https://peraturan.bpk.go.id/Details/38790/uu-no-45-tahun-2009",
        "bpk_id": 38790,
        "relasi": {
            "mengubah": ["uu/2004/31"],
        },
        "jenis_perubahan": "perubahan",
    },
    "permen-kp/2005/5": {
        "tipe_dokumen": "Peraturan Perundang-undangan",
        "judul": "Peraturan Menteri Kelautan dan Perikanan Nomor PER. 05/MEN/2005 tentang Tindakan Karantina Ikan untuk Pengeluaran Media Pembawa Hama dan Penyakit Ikan Karantina",
        "teu": "Indonesia, Kementerian Kelautan dan Perikanan",
        "nomor": "PER. 05/MEN/2005",
        "bentuk": "Peraturan Menteri Kelautan dan Perikanan",
        "bentuk_singkat": "Permen KP",
        "tahun": 2005,
        "tempat_penetapan": "Jakarta",
        "tanggal_penetapan": None,
        "tanggal_pengundangan": None,
        "tanggal_berlaku": None,
        "sumber": "jdih.kkp.go.id : 13 hlm.",
        "subjek": ["PERIKANAN DAN KELAUTAN", "KARANTINA IKAN"],
        "status": "Berlaku",
        "bahasa": "Bahasa Indonesia",
        "lokasi": "Kementerian Kelautan dan Perikanan",
        "bidang": [],
        "alias": [
            "Permen KP Nomor PER.05/MEN/2005",
            "Permen KP No. PER. 05/MEN/2005",
            "Permen KP 5/2005",
            "PER. 05/MEN/2005",
        ],
        "id": "permen-kp/2005/5",
        "label": "Permen KP Nomor PER.05/MEN/2005",
        "url_sumber": "https://jdih.kkp.go.id/Homedev/DetailPeraturan/203",
        "bpk_id": None,
        "relasi": {},
        "jenis_perubahan": "induk",
        "induk_alias": "Permen KP Karantina Ikan 05/2005",
    },
    "uu-drt/1951/12": {
        "tipe_dokumen": "Peraturan Perundang-undangan",
        "judul": 'Undang-Undang Darurat Republik Indonesia Nomor 12 Tahun 1951 tentang Mengubah "Ordonnantie Tijdelijke Bijzondere Strafbepalingen" (Stbl. 1948 No. 17) dan Undang-Undang R.I. Dahulu NR 8 Tahun 1948',
        "teu": "Indonesia, Pemerintah Pusat",
        "nomor": "12",
        "bentuk": "Undang-undang Darurat (UU Drt)",
        "bentuk_singkat": "UU Darurat",
        "tahun": 1951,
        "tempat_penetapan": "Jakarta",
        "tanggal_penetapan": "1951-09-01",
        "tanggal_pengundangan": "1951-09-04",
        "tanggal_berlaku": "1951-09-04",
        "sumber": "LN. 1951/ No. 78",
        "subjek": ["HUKUM PIDANA", "SENJATA API DAN BAHAN PELEDAK"],
        "status": "Dicabut Sebagian",
        "bahasa": "Bahasa Indonesia",
        "lokasi": "Pemerintah Pusat",
        "bidang": ["HUKUM PIDANA"],
        "alias": [
            "UU Darurat No. 12 Tahun 1951",
            "UU Darurat 12/1951",
            "UUDrt No. 12 Tahun 1951",
            "UU Drt 12/1951",
            "UU Darurat Nomor 12 Tahun 1951",
        ],
        "id": "uu-drt/1951/12",
        "label": "UU Darurat Nomor 12 Tahun 1951",
        "url_sumber": "https://peraturan.bpk.go.id/Details/51959/uudrt-no-12-tahun-1951",
        "bpk_id": 51959,
        "relasi": {
            "dicabut_sebagian_dengan": [
                {
                    "id": "uu/2023/1",
                    "catatan": "Pasal 1 dan Pasal 2 dicabut oleh Pasal 622 ayat (1) huruf c UU Nomor 1 Tahun 2023 (KUHP), berlaku 2 Januari 2026",
                }
            ]
        },
        "jenis_perubahan": "induk",
        "induk_alias": "UU Darurat 12/1951",
    },
}


ENTRI_INPUT = [
    {
        "expected_id": "uu/2004/31",
        "file_candidates": [
            "Undang-undang (UU) No. 31 Tahun 2004.txt",
            "UU_31_tahun_2004.txt",
        ],
        "url": "https://peraturan.bpk.go.id/Details/40763/uu-no-31-tahun-2004",
        "jenis_perubahan": "induk",
        "induk_alias": "UU Perikanan",
    },
    {
        "expected_id": "uu/2009/45",
        "file_candidates": [
            "Undang-undang (UU) No.45 2009.txt",
            "Undang-undang (UU) No. 45 Tahun 2009.txt",
            "Undang-undang (UU) Nomor 45 Tahun 2009.txt",
            "UU_45_tahun_2009.txt",
        ],
        "url": "https://peraturan.bpk.go.id/Details/38790/uu-no-45-tahun-2009",
        "jenis_perubahan": "perubahan",
    },
    {
        "expected_id": "permen-kp/2005/5",
        "file_candidates": [
            "Peraturan Menteri Kelautan dan Perikanan 05 2005.txt",
            "Peraturan Menteri Kelautan dan Perikanan Nomor 05 Tahun 2005.txt",
            "2005permenkp005.txt",
        ],
        "url": "https://jdih.kkp.go.id/Homedev/DetailPeraturan/203",
        "label_override": "Permen KP Nomor PER.05/MEN/2005",
        "jenis_perubahan": "induk",
        "induk_alias": "Permen KP Karantina Ikan 05/2005",
    },
    {
        "expected_id": "permen-kp/2016/56",
        "file_candidates": [
            "Peraturan Menteri Kelautan dan Perikanan Nomor 56-PERMEN-KP-2016 Tahun 2016.txt",
            "Permen_KKP_56_2016.txt",
        ],
        "url": "https://peraturan.bpk.go.id/Details/158644/permen-kkp-no-56permen-kp2016-tahun-2016",
        "jenis_perubahan": "induk",
        "induk_alias": "Permen KKP 56/2016",
        "relasi_manual": {
            "melaksanakan": [
                {
                    "id": "uu/2004/31",
                    "catatan": "Melaksanakan Pasal 7 ayat (1) huruf q dan huruf t UU 31/2004 jo. UU 45/2009",
                }
            ]
        },
    },
    {
        "expected_id": "uu-drt/1951/12",
        "file_candidates": [
            "Undang-undang Darurat Nomor 12 Tahun 1951.txt",
            "UU_Darurat_12_1951.txt",
        ],
        "url": "https://peraturan.bpk.go.id/Details/51959/uudrt-no-12-tahun-1951",
        "label_override": "UU Darurat Nomor 12 Tahun 1951",
        "jenis_perubahan": "induk",
        "induk_alias": "UU Darurat 12/1951",
    },
    {
        "expected_id": "uu/2023/1",
        "file_candidates": [
            "Undang-undang (UU) Nomor 1 Tahun 2023.txt",
            "UU_1_tahun_2023.txt",
        ],
        "url": "https://peraturan.bpk.go.id/Details/234935/uu-no-1-tahun-2023",
        "jenis_perubahan": "induk",
        "induk_alias": "KUHP (UU 1/2023)",
    },
]


# Peraturan penyesuaian pidana KUHP baru (entri rujukan skema v1.2)
UU_2026_1 = {
    "id": "uu/2026/1",
    "label": "UU Nomor 1 Tahun 2026",
    "bentuk_singkat": "UU",
    "nomor": "1",
    "tahun": 2026,
    "judul": "Penyesuaian Pidana",
    "teu": "Indonesia, Pemerintah Pusat",
    "tanggal_penetapan": "2026-01-02",
    "tanggal_pengundangan": "2026-01-02",
    "tanggal_berlaku": "2026-01-02",
    "status": "Berlaku",
    "jenis_perubahan": "penyesuaian_umum",
    "alias": ["UU Penyesuaian Pidana", "UU 1/2026"],
    "relasi_manual": {
        "menyesuaikan_pidana": [
            {"id": "uu/2004/31", "berlaku": "2026-01-02"}
        ]
    },
}


def _find_txt(data_dir: Path, candidates):
    for name in candidates:
        p = data_dir / name
        if p.is_file():
            return p
    return None


def main():
    ap = argparse.ArgumentParser(
        description="Kompilasi metadata regulasi JDIH BPK dari input/data_mentah/ untuk Lapisan 1 (6 Dokumen)"
    )
    ap.add_argument(
        "--data-dir",
        default="../input/data_mentah",
        help="Folder berisi berkas .txt salinan halaman JDIH BPK (default: ../input/data_mentah)",
    )
    ap.add_argument(
        "--out",
        default="../hasil/metadata_regulasi.json",
        help="Path keluaran JSON metadata regulasi (default: ../hasil/metadata_regulasi.json)",
    )
    args = ap.parse_args()

    script_dir = Path(__file__).resolve().parent
    data_dir = Path(args.data_dir)
    if not data_dir.is_absolute():
        data_dir = data_dir.resolve() if data_dir.exists() else (script_dir / data_dir).resolve()

    out_file = Path(args.out)
    if not out_file.is_absolute():
        out_file = (
            (Path.cwd() / out_file).resolve()
            if not str(args.out).startswith("..")
            else (script_dir / out_file).resolve()
        )

    print("=" * 72)
    print("MEMULAI KOMPILASI METADATA JDIH BPK (6 DOKUMEN KORPUS — TANPA UU 11/2020)")
    print(f"  Folder Data Mentah : {data_dir}")
    print(f"  Output Metadata    : {out_file}")
    print("=" * 72)

    daftar_peraturan = []
    daftar_putusan = []
    seen_putusan = set()
    warnings = []

    for item in ENTRI_INPUT:
        exp_id = item["expected_id"]
        txt_path = _find_txt(data_dir, item["file_candidates"])
        per = None
        put = []

        if txt_path is not None:
            print(f"-> Memproses {txt_path.name} (target: {exp_id})...")
            teks = txt_path.read_text(encoding="utf-8")
            parsed_per, parsed_put = parse(teks, item.get("url"), LINGKUP)
            parsed_id = parsed_per.get("id")

            if parsed_id != exp_id:
                msg = (
                    f"[PERINGATAN] Isi file '{txt_path.name}' tidak cocok dengan target '{exp_id}' "
                    f"(terdeteksi sebagai '{parsed_id}' / '{parsed_per.get('judul', '?')[:70]}'). "
                    f"Menggunakan metadata fallback terverifikasi untuk '{exp_id}'!"
                )
                print(msg)
                warnings.append(msg)
            else:
                per = parsed_per
                put = parsed_put
        else:
            print(f"[INFO] File .txt untuk '{exp_id}' belum tersedia di {data_dir.name}; memakai metadata fallback terverifikasi.")

        if per is None:
            if exp_id not in FALLBACK_PERATURAN:
                raise RuntimeError(f"Tidak ada .txt valid maupun fallback metadata untuk {exp_id}!")
            per = json.loads(json.dumps(FALLBACK_PERATURAN[exp_id]))

        # Tambahkan atribut spesifik skema v1.2
        if item.get("label_override"):
            per["label"] = item["label_override"]
        if item.get("jenis_perubahan"):
            per["jenis_perubahan"] = item["jenis_perubahan"]
        if item.get("induk_alias"):
            per["induk_alias"] = item["induk_alias"]
        if item.get("pasal_pengubah"):
            per["pasal_pengubah"] = item["pasal_pengubah"]
        if item.get("isi_lampiran"):
            per["isi_lampiran"] = item["isi_lampiran"]
        if item.get("relasi_manual"):
            rm = per.setdefault("relasi_manual", {})
            for rk, rv in item["relasi_manual"].items():
                rm.setdefault(rk, []).extend(rv)

        daftar_peraturan.append(per)

        for pt in put:
            if pt["id"] not in seen_putusan:
                daftar_putusan.append(pt)
                seen_putusan.add(pt["id"])

    # Tambahkan UU 1/2026 sebagai node rujukan penyesuaian pidana (tanpa PDF di korpus)
    daftar_peraturan.append(UU_2026_1)

    metadata_final = {
        "diambil_pada": datetime.date.today().isoformat(),
        "ruang_lingkup": {
            "induk": "uu/2004/31",
            "peraturan": [p["id"] for p in daftar_peraturan],
        },
        "peraturan": daftar_peraturan,
        "putusan": daftar_putusan,
    }

    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(metadata_final, ensure_ascii=False, indent=1), encoding="utf-8")

    print("=" * 72)
    print("[SUKSES] Kompilasi metadata JDIH BPK selesai!")
    print(f"  Total Peraturan : {len(daftar_peraturan)} ({', '.join(p['id'] for p in daftar_peraturan)})")
    print(f"  Total Putusan   : {len(daftar_putusan)}")
    if warnings:
        print(f"  Peringatan      : {len(warnings)} file .txt bermasalah (ditangani fallback)")
    print(f"  File Hasil      : {out_file}")
    print("=" * 72)


if __name__ == "__main__":
    main()
