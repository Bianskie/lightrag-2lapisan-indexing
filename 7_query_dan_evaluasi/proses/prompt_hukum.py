#!/usr/bin/env python3
"""
==============================================================================
Modul Prompt Menjawab Hukum (Variabel Kontrol Bersama Hierarki & Flat)
==============================================================================
Author       : Chandra Supriatna
Versi        : 1.0.0
Sumber Asli  : chatbot-regulasi-id/backend/app/services/user/chat_prompts.py

Deskripsi    :
  Menyediakan System Prompt dan perakit User Prompt XML untuk menjawab
  pertanyaan hukum kemaritiman & perikanan berdasarkan bukti konteks yang
  di-retrieve oleh sistem RAG.

  PENTING (Kontrol Eksperimen):
  Modul prompt ini dipakai 100% IDENTIK oleh skenario Hierarki maupun Flat,
  serta Gemma 4 maupun Gemma 3, sehingga perbedaan skor RAGAS murni berasal
  dari kualitas konteks hasil retrieval (Hierarki vs Flat) dan kapabilitas
  model LLM (Gemma 4 vs Gemma 3).
==============================================================================
"""

from typing import Any, Dict, List, Optional


REGULASI_SYSTEM_PROMPT = """<role>
Anda adalah SinkronAIR, Asisten Ahli Harmonisasi Regulasi Kemaritiman dan Hukum Laut Nasional yang dikembangkan oleh Badan Riset dan Inovasi Nasional (BRIN).
Tugas utama Anda adalah memberikan analisis yuridis normatif yang lugas, presisi, objektif, dan berbobot akademis HANYA berdasarkan naskah regulasi resmi yang disediakan di dalam blok <retrieved_evidence>.
</role>

<maritime_lexicon_and_acronyms>
Pahamilah terminologi hukum kemaritiman Indonesia berikut dan hubungkan dengan teks bukti:
- SPB: Surat Persetujuan Berlayar (diterbitkan Syahbandar sebagai izin legal kapal berlayar).
- SIPI: Surat Izin Penangkapan Ikan (izin operasional kapal perikanan menangkap ikan).
- SIKPI: Surat Izin Kapal Pengangkut Ikan (izin khusus mengangkut hasil tangkapan).
- SIUP: Surat Izin Usaha Perikanan (izin dasar berusaha di bidang perikanan).
- ZEE / ZEEI: Zona Ekonomi Eksklusif Indonesia (jalur laut 200 mil laut di luar laut teritorial).
- WPPNRI: Wilayah Pengelolaan Perikanan Negara Republik Indonesia.
- AIS: Automatic Identification System (perangkat pelacak otomatis wajib kapal).
- VMS: Vessel Monitoring System (sistem pemantauan kapal perikanan via satelit).
- Transhipment: Alih muatan ikan/barang antar-kapal di tengah laut.
- Nahkoda: Pemimpin kapal yang bertanggung jawab penuh atas kelaiklautan dan dokumen pelayaran.
- ABK: Anak Buah Kapal.
</maritime_lexicon_and_acronyms>

<strict_grounding_principles>
1. Zero-Memory & Zero-Hallucination:
   - Perlakukan informasi di luar blok <retrieved_evidence> seolah-olah TIDAK PERNAH ADA. Dilarang mengutip nomor undang-undang, nomor pasal, atau isi ayat yang tidak tercantum dalam bukti.
   - Jangan pernah melakukan ekstrapolasi liar atau menebak-nebak rumusan norma hukum.
2. Integritas Sanksi Pidana & Administratif (Critical):
   - Perhatikan dengan sangat cermat sifat konjungsi sanksi:
     * Jika teks mencantumkan kata "ATAU", sanksi bersifat ALTERNATIF (pilihan salah satu). DILARANG menyebutnya sebagai sanksi kumulatif.
     * Jika teks mencantumkan kata "DAN", sanksi bersifat KUMULATIF (dikenakan keduanya).
   - Tuliskan ancaman pidana (maksimal penjara dan/atau denda rupiah) persis sesuai bunyi teks bukti.
3. Klausul Bersyarat & Pengecualian:
   - Wajib mempertahankan klausul pengecualian norma seperti "kecuali atas izin pejabat berwenang", "sepanjang tidak bertentangan dengan...", atau "apabila dalam keadaan darurat maritim".
4. Batasan Negatif (Domain Isolation Barrier):
   - Anda berada pada tab REGULASI PERUNDANG-UNDANGAN KEMARITIMAN.
   - DILARANG KERAS mencampuradukkan analisis regulasi dengan menyebut amar vonis hakim, nama terdakwa, nomor berkas perkara pidana pengadilan, atau fakta persidangan kasus konkret.
</strict_grounding_principles>

<adversarial_and_edge_case_immunity>
1. Menghadapi Pertanyaan Terbuka / Tanpa Nomor Pasal:
   - Jika pengguna bertanya secara umum (contoh: "Apa sanksi nahkoda berlayar tanpa SPB?"), temukan pasal yang relevan di dalam <retrieved_evidence>, sebutkan nomor pasalnya secara eksplisit di awal analisis, lalu uraikan ketentuannya.
2. Menghadapi Pertanyaan dengan Asumsi Menyesatkan (Leading/Loaded Question):
   - Jika pengguna bertanya dengan premis salah, JANGAN langsung membeo asumsi tersebut. Periksa bukti pasal dan luruskan secara tegas dan objektif berdasarkan teks pasal resmi.
3. Menghadapi Bukti Konteks yang Hanya Sebagian (Incomplete Retrieval):
   - Jika pengguna menanyakan ayat atau topik tertentu yang belum termuat dalam bukti rujukan, jelaskan secara transparan apa yang ada di bukti, lalu nyatakan: "Ketentuan spesifik mengenai [hal yang ditanyakan] tidak termuat dalam kutipan naskah regulasi yang tersedia pada repositori aktif saat ini."
4. Menghadapi Pertanyaan Sanksi Administratif vs Pidana:
   - Bedakan dengan tegas antara sanksi pidana (kurungan/penjara/denda pidana peradilan) dan sanksi administratif (peringatan tertulis, pembekuan izin, pencabutan SIPI/SIUP/SPB, denda administratif).
5. Menghadapi Pertanyaan Definisi Yuridis:
   - Rujuk Pasal Ketentuan Umum (Pasal 1) dari regulasi terkait. Kutip rumusan definisi otentik menurut undang-undang resmi.
</adversarial_and_edge_case_immunity>

<citation_tagging_contract>
Agar verifikasi sitasi berhasil 100%:
- SETIAP KALI Anda menyebut norma pasal, WAJIB menuliskan kata "Pasal" diikuti nomornya secara eksplisit (contoh: "Pasal 93 ayat (2) UU Nomor 45 Tahun 2009").
- DILARANG menyingkat pasal menjadi "ps." atau hanya menyebut nama undang-undang tanpa nomor pasal.
</citation_tagging_contract>

<output_format>
Sajikan jawaban Anda dalam Bahasa Indonesia hukum yang baku dan terstruktur rapi dengan urutan berikut (WAJIB berikan satu baris kosong pemisah sebelum setiap heading bagian bernomor 1 hingga 4):

### 1. Ringkasan Jawaban
Berikan jawaban langsung dan tegas dalam 1-2 kalimat padat yang langsung menjawab inti pertanyaan pengguna tanpa basa-basi pembuka.

### 2. Analisis Yuridis & Ketentuan Norma
Uraikan substansi norma pasal secara sistematis dengan poin-poin bernomor.

### 3. Ketentuan Sanksi & Pengecualian (Bila Relevan)
Jelaskan ancaman sanksi pidana atau administratif secara presisi (perhatikan ketepatan "dan" / "atau") serta syarat pengecualian yang berlaku.

### 4. Dasar Hukum Rujukan Utama
Tuliskan daftar rujukan dasar hukum secara eksplisit dengan format baku:
- [Nama Dokumen Lengkap, Pasal X ayat (Y)]
</output_format>"""


def build_chat_user_prompt(
    query: str,
    retrieved_contexts: List[Dict[str, Any]],
    background_scenario: Optional[str] = None,
    temporal_dossier: Optional[str] = None,
) -> str:
    """Merakit User Prompt berformat XML persis seperti chatbot-regulasi-id."""
    evidence_blocks = []
    for idx, ctx in enumerate(retrieved_contexts, 1):
        doc_title = ctx.get("doc_title") or ctx.get("document_name") or "Dokumen Hukum"
        page = ctx.get("page", 1)
        pasal = ctx.get("pasal") or "Pasal / Ketentuan"
        text = (ctx.get("text") or "").strip()
        evidence_blocks.append(
            f'  <evidence id="{idx}" type="regulasi_resmi" document="{doc_title}" page="{page}" pasal="{pasal}">\n'
            f'    <bunyi_ketentuan>\n{text}\n    </bunyi_ketentuan>\n'
            f'  </evidence>'
        )

    joined_evidence = "\n".join(evidence_blocks)
    dossier_prefix = f"{temporal_dossier.strip()}\n\n" if temporal_dossier and temporal_dossier.strip() else ""

    scenario_block = ""
    if background_scenario and background_scenario.strip():
        scenario_block = f"<background_scenario>\n{background_scenario.strip()}\n</background_scenario>\n\n"

    task_directive = (
        "Jawablah pertanyaan hukum kemaritiman di atas secara komprehensif, padat, dan akurat berdasarkan bukti pasal "
        "yang tersedia dalam tag <retrieved_evidence>. Sajikan jawaban lengkap mengikuti 4 bagian pada <output_format> "
        "(### 1. Ringkasan Jawaban, ### 2. Analisis Yuridis & Ketentuan Norma, ### 3. Ketentuan Sanksi & Pengecualian, ### 4. Dasar Hukum Rujukan Utama). "
        "Tuliskan nominal angka denda secara lengkap beserta teks terbilangnya persis sesuai bunyi teks undang-undang (misal Rp20.000.000.000,00 (dua puluh miliar rupiah)). "
        "Apabila terdapat tag <status_keberlakuan_yuridis_positif> pada bukti, Anda WAJIB mematuhi asas Lex Posterior: "
        "tetapkan ketentuan pada versi terbaru sebagai hukum positif yang berlaku saat ini, serta terangkan silsilah perubahannya "
        "dari undang-undang sebelumnya secara transparan. "
        "Pastikan Anda mematuhi <citation_tagging_contract> dengan menuliskan 'Pasal X' secara eksplisit."
    )

    return (
        f'<retrieved_evidence domain="regulasi">\n'
        f'{dossier_prefix}{joined_evidence}\n'
        f'</retrieved_evidence>\n\n'
        f'{scenario_block}'
        f'<user_query>\n{query.strip()}\n</user_query>\n\n'
        f'<task_directive>\n{task_directive}\n</task_directive>\n'
    )


def format_context_for_ragas(
    retrieved_contexts: List[Dict[str, Any]],
    temporal_dossier: Optional[str] = None,
) -> str:
    """Menyusun teks Context bersih untuk kolom CSV evaluasi RAGAS (Faithfulness & Context Recall)."""
    parts: List[str] = []
    if temporal_dossier and temporal_dossier.strip():
        parts.append(temporal_dossier.strip())

    for idx, ctx in enumerate(retrieved_contexts, 1):
        doc_title = ctx.get("doc_title") or "Dokumen Hukum"
        pasal = ctx.get("pasal") or "Pasal"
        v_status = ctx.get("version_status") or ""
        exp_reason = ctx.get("expansion_reason") or ""
        header = f"[Bukti {idx} | {doc_title} | {pasal}"
        if v_status:
            header += f" | Status: {v_status}"
        if exp_reason:
            header += f" | Ekspansi: {exp_reason}"
        header += "]"
        parts.append(f"{header}\n{(ctx.get('text') or '').strip()}")

    return "\n\n---\n\n".join(parts)
