#!/usr/bin/env python3
"""
Kepala chunk berjangkar untuk ekstraksi Lapisan 2 (skema_relasi_regulasi.yaml v1.2, layer2.kepala_chunk).

Masukan : chunk hasil rechunk_512_v2.py (kolom header "UU Nomor 45 Tahun 2009 | Pasal 66 ayat (1)-(3), ...")
          + Lapisan 1 hasil bangun_lapisan1.py (lapisan1.json).
Keluaran: chunk yang baris pertamanya diganti kepala berjangkar, mis.
          "UU Nomor 45 Tahun 2009 | jangkar: Pasal 66 ayat (2) UU Perikanan versi UU Nomor 45 Tahun 2009; ..."
          ditambah kolom versi_id, peraturan_id, pasal_pengubah, lapisan2 (False = jangan diekstrak).

Label TIDAK pernah diketik tangan: semuanya label node Lapisan 1, sehingga nama jangkar yang ditulis
LLM bisa dicocokkan kembali ke ID lewat jangkar.json.

Pemakaian:
  python3 kepala_chunk.py --chunks chunks_uu_45_2009.json --lapisan1 keluaran/lapisan1.json \
      --sumber uu/2009/45 --induk uu/2004/31 --out chunks_uu45_berjangkar.json
  # omnibus: --sumber perpu/2022/2 --pasal-pengubah "Pasal 27"
"""
import argparse
import json
import os
import re

SEG = re.compile(r"^(Penjelasan\s+)?Pasal\s+(\d+[A-Z]?)(?:\s+ayat\s+\((\w+)\)(?:-\((\w+)\))?)?"
                 r"(?:\s+angka\s+(\d+)(?:-(\d+))?)?(\s+\(lanjutan\))?$")
TANPA_NORMA = re.compile(r"^(Pembukaan|Penutup|Penjelasan Umum|Konsiderans)", re.I)
CUKUP_JELAS_LINE = re.compile(
    r"^(?:(?:#+\s*|\*\*)?(?:Pasal\s+\d+[A-Z]?|Ayat\s*\(\d+[a-z]?\)|Huruf\s+[a-z]|Angka\s+\d+)(?:\*\*)?\.?\s*)?"
    r"(?:Cukup\s+jelas\.?)\s*$",
    re.I,
)
MAKS_JANGKAR = 6


def is_cukup_jelas_only(body_text: str) -> bool:
    """True jika seluruh isi chunk hanya berisi frasa 'Cukup jelas.' / heading pasal tanpa norma substantif."""
    lines = [ln.strip() for ln in (body_text or "").splitlines() if ln.strip()]
    if not lines:
        return True
    has_cukup_jelas = False
    for ln in lines:
        if CUKUP_JELAS_LINE.match(ln):
            has_cukup_jelas = True
            continue
        if re.match(r"^(?:#+\s*|\*\*)?(?:Pasal\s+\d+[A-Z]?|Ayat\s*\(\d+[a-z]?\)|Huruf\s+[a-z]|Angka\s+\d+)(?:\*\*)?\.?$", ln, re.I):
            continue
        return False
    return has_cukup_jelas


def nkey(s):
    m = re.match(r"(\d+)(\w*)", s)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, s)


class Jangkar:
    def __init__(self, lapisan1, induk, sumber=None):
        data = json.load(open(lapisan1, encoding="utf-8"))
        self.N = {n["id"]: n for n in data["nodes"]}
        self.induk = induk
        self.sumber = sumber
        # Baca peta pasal_pengubah dari node sumber di lapisan1.json (mis. {"uu/2004/31": "Pasal 27", "uu/2007/27": "Pasal 18", ...})
        self.pasal_pengubah_to_induk = {}
        if sumber and sumber in self.N:
            raw_pp = self.N[sumber].get("pasal_pengubah")
            if isinstance(raw_pp, str):
                try:
                    raw_pp = json.loads(raw_pp)
                except Exception:
                    raw_pp = {}
            if isinstance(raw_pp, dict):
                for ind_id, p_lbl in raw_pp.items():
                    self.pasal_pengubah_to_induk[str(p_lbl).strip().lower()] = ind_id

    def label(self, nid):
        return self.N[nid]["label"]

    def versi(self, sumber, nomor, ayat=None, angka=None, induk_id=None):
        ind = induk_id or self.induk
        w = f"{ind}/pasal/{nomor}" + (f"/ayat/{ayat}" if ayat else "") + (f"/angka/{angka}" if angka else "")
        v = f"{w}@{sumber}"
        return v if v in self.N else None

    def sub(self, sumber, nomor, kind, induk_id=None):
        """Semua nomor ayat/angka yang punya VersiPasal sendiri untuk pasal ini."""
        ind = induk_id or self.induk
        pre = f"{ind}/pasal/{nomor}/{kind}/"
        return sorted({k[len(pre):].split("@")[0] for k in self.N if k.startswith(pre) and k.endswith("@" + sumber)}, key=nkey)

    def dihapus(self, nomor, induk_id=None):
        ind = induk_id or self.induk
        w = self.N.get(f"{ind}/pasal/{nomor}")
        return bool(w and str(w.get("dihapus")) in ("True", "true"))


def segments(header):
    body = header.split(" | ", 1)[1] if " | " in header else ""
    if TANPA_NORMA.match(body):
        return None
    out, penjelasan = [], body.startswith("Penjelasan")
    for s in body.split(", "):
        s = s.strip()
        if penjelasan and not s.startswith("Penjelasan"):
            s = "Penjelasan " + s
        m = SEG.match(s)
        if m:
            out.append(dict(penjelasan=bool(m.group(1)), nomor=m.group(2).upper(), a_lo=m.group(3), a_hi=m.group(4) or m.group(3),
                            n_lo=m.group(5), n_hi=m.group(6) or m.group(5), lanjutan=bool(m.group(7))))
    return out


def in_range(x, lo, hi):
    return lo is None or nkey(lo) <= nkey(x) <= nkey(hi)


def anchors_for(seg, J, sumber, ringkas, induk_id=None):
    ind = induk_id or J.induk
    nomor = seg["nomor"]
    if J.dihapus(nomor, induk_id=ind) and not J.versi(sumber, nomor, induk_id=ind):
        return [(f"{J.label(f'{ind}/pasal/{nomor}')} (dihapus)", f"{ind}/pasal/{nomor}")]
    pasal_v = J.versi(sumber, nomor, induk_id=ind)
    if seg["penjelasan"] or ringkas:
        return [("Penjelasan " + J.label(pasal_v) if seg["penjelasan"] else J.label(pasal_v), pasal_v)] if pasal_v else []
    res = []
    ayat = [a for a in J.sub(sumber, nomor, "ayat", induk_id=ind) if in_range(a, seg["a_lo"], seg["a_hi"])]
    angka = [n for n in J.sub(sumber, nomor, "angka", induk_id=ind) if in_range(n, seg["n_lo"], seg["n_hi"])]
    for a in ayat:
        v = J.versi(sumber, nomor, ayat=a, induk_id=ind)
        res.append((J.label(v), v))
    for n in angka:
        v = J.versi(sumber, nomor, angka=n, induk_id=ind)
        res.append((J.label(v), v))
    if not ayat and pasal_v:
        res.insert(0, (J.label(pasal_v), pasal_v))   # pasal tanpa ayat, atau angka lain di Pasal 1
    return res


def _resolve_chunk_pengubah_and_induk(chunk, J, pasal_pengubah_list):
    """Menentukan pasal_pengubah aktif & target UU induk untuk sebuah chunk (mendukung multi-pasal omnibus)."""
    chunk_pp = chunk.get("pasal_pengubah")
    chunk_induk = chunk.get("target_induk")

    if not chunk_pp and pasal_pengubah_list:
        if len(pasal_pengubah_list) == 1:
            chunk_pp = pasal_pengubah_list[0]
        else:
            # Cek apakah teks chunk menyebut salah satu pasal pengubah dari daftar
            txt = chunk.get("content", "")
            for pp in pasal_pengubah_list:
                if re.search(rf"\b{re.escape(pp)}\b", txt, re.I):
                    chunk_pp = pp
                    break
            if not chunk_pp:
                chunk_pp = pasal_pengubah_list[0]

    if not chunk_induk and chunk_pp:
        chunk_induk = J.pasal_pengubah_to_induk.get(str(chunk_pp).strip().lower())

    return chunk_pp, (chunk_induk or J.induk)


def build(chunk, J, sumber, label_sumber, pasal_pengubah_list):
    header, _, rest = chunk["content"].partition("\n")
    segs = segments(header)
    chunk_pp, active_induk = _resolve_chunk_pengubah_and_induk(chunk, J, pasal_pengubah_list)
    base = dict(chunk, versi_id=[], peraturan_id=sumber, pasal_pengubah=chunk_pp, target_induk=active_induk)
    if segs is None or is_cukup_jelas_only(rest):
        return dict(base, lapisan2=False, kepala_jangkar=None)
    pairs = [anchors_for(s, J, sumber, False, induk_id=active_induk) for s in segs]
    # Fallback ke daftar induk lain milik `sumber` jika segmen tidak ketemu di active_induk
    if not any(pairs) and J.pasal_pengubah_to_induk:
        for alt_ind in dict.fromkeys(J.pasal_pengubah_to_induk.values()):
            if alt_ind == active_induk:
                continue
            alt_pairs = [anchors_for(s, J, sumber, False, induk_id=alt_ind) for s in segs]
            if any(alt_pairs):
                pairs = alt_pairs
                active_induk = alt_ind
                base["target_induk"] = alt_ind
                break
    if sum(len(p) for p in pairs) > MAKS_JANGKAR:          # pasal utuh diringkas ke tingkat pasal
        pairs = [anchors_for(s, J, sumber, not s["lanjutan"], induk_id=active_induk) for s in segs]
    labels, ids = [], []
    for s, p in zip(segs, pairs):
        for i, (lab, vid) in enumerate(p):
            if lab in labels:
                continue
            labels.append(lab + (" (lanjutan)" if s["lanjutan"] and i == 0 else ""))
            ids.append(vid)
    if not labels:
        return dict(base, lapisan2=False, kepala_jangkar=None)
    kepala = " | ".join([label_sumber] + ([chunk_pp] if chunk_pp else []) + ["jangkar: " + "; ".join(labels)])
    return dict(base, content=kepala + "\n" + rest, versi_id=ids, lapisan2=True, kepala_jangkar=kepala, kepala_lama=header)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunks", required=True)
    ap.add_argument("--lapisan1", required=True)
    ap.add_argument("--sumber", required=True)
    ap.add_argument("--induk", default="uu/2004/31")
    ap.add_argument(
        "--pasal-pengubah",
        action="append",
        default=None,
        help="Satu atau beberapa pasal pengubah omnibus (boleh dipisah koma, mis. 'Pasal 18,Pasal 19,Pasal 27', atau diulang).",
    )
    ap.add_argument("--laporan-md", default=None, help="Path output laporan ringkasan injeksi chunk (.md)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    pasal_pengubah_list = []
    if a.pasal_pengubah:
        for raw_item in a.pasal_pengubah:
            for part in str(raw_item).split(","):
                part = part.strip()
                if part and part not in pasal_pengubah_list:
                    pasal_pengubah_list.append(part)

    J = Jangkar(a.lapisan1, a.induk, sumber=a.sumber)
    label_sumber = J.label(a.sumber)
    chunks = json.load(open(a.chunks, encoding="utf-8"))
    out = [build(c, J, a.sumber, label_sumber, pasal_pengubah_list) for c in chunks]
    json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    n2 = sum(c["lapisan2"] for c in out)
    nj = [len(c["versi_id"]) for c in out if c["lapisan2"]]
    print(f"chunk: {len(out)} | diekstrak Lapisan 2: {n2} | dilewati: {len(out) - n2} | "
          f"jangkar per chunk: rata-rata {sum(nj) / max(1, len(nj)):.1f}, maks {max(nj or [0])}")

    rep_md_path = a.laporan_md or os.path.join(os.path.dirname(os.path.abspath(a.out)), "laporan_injeksi_chunk.md")
    md_lines = [
        "# Laporan Injeksi Header Jangkar Chunk (Persiapan Lapisan 2)",
        "",
        "## Ringkasan Injeksi Chunk",
        f"- **Total Chunk Masukan:** {len(out)}",
        f"- **Chunk Memuat Norma (Diekstrak Lapisan 2):** {n2} ({n2/max(1,len(out)):.1%})",
        f"- **Chunk Dilewati (Non-Substantif: Pembukaan/Konsiderans/Penutup):** {len(out) - n2}",
        f"- **Rata-rata Jangkar per Chunk:** {sum(nj) / max(1, len(nj)):.1f}",
        f"- **Maksimum Jangkar dalam Satu Chunk:** {max(nj or [0])}",
        f"- **File Chunk Berjangkar:** `{os.path.abspath(a.out)}`",
        ""
    ]
    try:
        open(rep_md_path, "w", encoding="utf-8").write("\n".join(md_lines))
        print(f"Laporan injeksi chunk tersimpan di: {rep_md_path}")
    except Exception:
        pass


if __name__ == "__main__":
    main()
