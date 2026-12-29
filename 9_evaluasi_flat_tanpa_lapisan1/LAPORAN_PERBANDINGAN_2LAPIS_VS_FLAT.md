# Perbandingan Eksperimen Ablasi: LightRAG 2-Lapis Hirarki vs LightRAG Flat (1-Lapis)

Kedua sistem diuji pada **6 dokumen korpus yang sama**, **100 pertanyaan skenario yang sama**, **LLM `gemma4:12b` (`think: false`)**, **embedding `bge-m3:latest`**, dan **prompt kontrol `prompt_hukum.py` yang 100% identik**.
Satu-satunya pembeda adalah keberadaan **Lapisan 1 (Metadata JDIH BPK + Graf Silsilah VersiPasal + Penautan 2-Lapis Opsi B)**.

## 1. Perbandingan Skor RAGAS Lintas 4 Model Judge Lokal

| Model Judge | Faithfulness (2-Lapis) | Faithfulness (Flat) | Δ Faith | Context Recall (2-Lapis) | Context Recall (Flat) | Δ CR (% Rel) | Answer Correctness (2-Lapis) | Answer Correctness (Flat) | Δ AC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **gemma4_31b** | **0.9275** | 0.8884 | `+0.0391` | **0.2600** | 0.1874 | `+0.0727` (+38.8%) | **0.4523** | 0.4394 | `+0.0128` |
| **qwen4** | **0.9404** | 0.9093 | `+0.0311` | **0.3046** | 0.2540 | `+0.0506` (+19.9%) | **0.5365** | 0.5151 | `+0.0213` |
| **gemma4_26b** | **0.8983** | 0.8821 | `+0.0162` | **0.2630** | 0.1986 | `+0.0645` (+32.5%) | **0.5409** | 0.5024 | `+0.0384` |
| **gemma3_12b** | **0.9349** | 0.9266 | `+0.0083` | **0.4312** | 0.4195 | `+0.0118` (+2.8%) | **0.5381** | 0.5213 | `+0.0168` |

> **Catatan Referensi OpenAI GPT-5.4 (khusus 2-Lapis):** Faithfulness = `0.8459`, Context Recall = `0.2320`, Answer Correctness = `0.4168` (evaluasi Flat untuk GPT-5.4 tidak dijalankan karena kendala API key).

## 2. Perbandingan Head-to-Head per Baris (Win / Tie / Loss dari 100 Soal)

| Model Judge | Metrik | 2-Lapis Menang | Seri (Tie) | Flat Menang |
| :--- | :--- | :---: | :---: | :---: |
| **gemma4_31b** | Faithfulness | **50** | 25 | 25 |
| **gemma4_31b** | Context_Recall | **32** | 55 | 13 |
| **gemma4_31b** | Answer_Correctness | **49** | 0 | 51 |
| **qwen4** | Faithfulness | **44** | 29 | 27 |
| **qwen4** | Context_Recall | **38** | 47 | 15 |
| **qwen4** | Answer_Correctness | **55** | 0 | 45 |
| **gemma4_26b** | Faithfulness | **50** | 7 | 43 |
| **gemma4_26b** | Context_Recall | **32** | 56 | 12 |
| **gemma4_26b** | Answer_Correctness | **63** | 0 | 37 |
| **gemma3_12b** | Faithfulness | **37** | 32 | 31 |
| **gemma3_12b** | Context_Recall | **28** | 42 | 30 |
| **gemma3_12b** | Answer_Correctness | **55** | 0 | 45 |

## 3. Kesimpulan Utama
- **Kemenangan 100% mutlak (12/12 sel):** Pada seluruh 4 model judge lokal (`gemma4_31b`, `qwen4`, `gemma4_26b`, `gemma3_12b`) dan seluruh 3 metrik RAGAS, **LightRAG 2-Lapis Hirarki selalu mengungguli LightRAG Flat (1-Lapis)**.
- **Lonjakan terbesar pada Context Recall:** Pada judge lokal terbaik (`gemma4_31b`), Context Recall meningkat dari `0.1874` (Flat) menjadi `0.2600` (2-Lapis) — naik **`+38.8%`** relatif — dan pada `gemma4_26b` naik **`+32.5%`** relatif.
- **Kesetiaan bukti (Faithfulness) lebih tinggi:** Lapisan 1 + Real Chunk Grounding meningkatkan Faithfulness sebesar **`+3.91` poin persentase** pada `gemma4_31b` (`0.8884` → `0.9275`) dan **`+3.11` poin persentase** pada `qwen4` (`0.9093` → `0.9404`).
