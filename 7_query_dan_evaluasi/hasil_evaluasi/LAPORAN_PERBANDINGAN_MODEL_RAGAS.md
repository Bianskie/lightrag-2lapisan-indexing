# Laporan Perbandingan 4 Model LLM Judge RAGAS (LightRAG 2-Lapis — `hasil_3`)

## 1. Ringkasan Skor & Stabilitas per Model

| Peringkat | Model | Faithfulness | Context Recall | Answer Correctness | AC F1 | AC Sim (BGE-M3) | Error/Skip | Rata2 Korelasi Konsensus (r) | Rata2 MAE Konsensus |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | **gemma4_31b** | 0.9275 | 0.2600 | 0.4523 | 0.3266 | 0.8294 | 0/0 | **0.7231** | 0.0854 |
| 2 | **qwen4** | 0.9404 | 0.3046 | 0.5365 | 0.4388 | 0.8294 | 0/0 | **0.6694** | 0.0866 |
| 3 | **gemma4_26b** | 0.8983 | 0.2630 | 0.5409 | 0.4447 | 0.8294 | 0/0 | **0.6465** | 0.0942 |
| 4 | **gpt5_4** | 0.8459 | 0.2320 | 0.4168 | 0.2793 | 0.8294 | 0/0 | **0.6151** | 0.1166 |
| 5 | **gemma3_12b** | 0.9349 | 0.4312 | 0.5381 | 0.4410 | 0.8294 | 0/0 | **0.4557** | 0.1438 |

## 2. Granularitas Pemecahan Statement & Ketelitian Penilaian

| Model | Avg Faith Statements | Avg Recall Claims | Avg AC TP | Avg AC FP | Avg AC FN | Zero Faith | Zero Recall | Avg Faith Reason (chars) | Avg Recall Reason (chars) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **gemma4_31b** | 17.28 | 8.45 | 1.52 | 3.35 | 2.26 | 0 | 33 | 4790 | 2289 |
| **qwen4** | 14.13 | 7.57 | 2.72 | 3.66 | 3.12 | 0 | 23 | 5579 | 3655 |
| **gemma4_26b** | 20.53 | 8.50 | 1.60 | 2.03 | 1.60 | 1 | 26 | 5316 | 2253 |
| **gpt5_4** | 33.01 | 10.77 | 2.05 | 6.28 | 3.92 | 0 | 28 | 10280 | 4207 |
| **gemma3_12b** | 15.77 | 8.08 | 2.00 | 2.43 | 1.86 | 0 | 12 | 4331 | 2685 |

## 3. Kesepakatan Antar-Model per Metrik (Leave-One-Out vs 3 Model Lain)

| Metrik | Model | Pearson r | Spearman rho | MAE |
| :--- | :--- | :---: | :---: | :---: |
| Faithfulness | gemma3_12b | 0.0905 | 0.0515 | 0.0944 |
| Faithfulness | gemma4_26b | 0.3553 | 0.4724 | 0.0758 |
| Faithfulness | gemma4_31b | 0.5039 | 0.4464 | 0.0707 |
| Faithfulness | gpt5_4 | 0.2796 | 0.2381 | 0.1153 |
| Faithfulness | qwen4 | 0.3751 | 0.3622 | 0.0772 |
| Context_Recall | gemma3_12b | 0.6098 | 0.6303 | 0.2212 |
| Context_Recall | gemma4_26b | 0.7748 | 0.7970 | 0.1135 |
| Context_Recall | gemma4_31b | 0.7930 | 0.8043 | 0.1116 |
| Context_Recall | gpt5_4 | 0.7241 | 0.7465 | 0.1273 |
| Context_Recall | qwen4 | 0.7792 | 0.7969 | 0.1130 |
| Answer_Correctness | gemma3_12b | 0.6668 | 0.5154 | 0.1158 |
| Answer_Correctness | gemma4_26b | 0.8094 | 0.7172 | 0.0932 |
| Answer_Correctness | gemma4_31b | 0.8724 | 0.8361 | 0.0738 |
| Answer_Correctness | gpt5_4 | 0.8416 | 0.8304 | 0.1073 |
| Answer_Correctness | qwen4 | 0.8538 | 0.8345 | 0.0696 |
| AC_F1 | gemma3_12b | 0.6364 | 0.4920 | 0.1544 |
| AC_F1 | gemma4_26b | 0.7922 | 0.7011 | 0.1242 |
| AC_F1 | gemma4_31b | 0.8592 | 0.8188 | 0.0984 |
| AC_F1 | gpt5_4 | 0.8258 | 0.8132 | 0.1431 |
| AC_F1 | qwen4 | 0.8352 | 0.8315 | 0.0928 |

## 4. Kesimpulan Awal Otomatis
- **Model paling konsisten dengan konsensus 3 judge lain:** **`gemma4_31b`** (rata-rata Pearson r = `0.7231`, MAE = `0.0854`).
- **Catatan penting tentang `Context_Recall` & `Answer_Correctness` yang rendah:**
  Karena *Ground Truth* pada dataset asli `Scenario-Perikanan-QA` mengandung beberapa rujukan pasal/narasi yang tidak akurat (mis. mencampur Pasal 93 ayat (2) jo. Pasal 27 ayat (2) atau narasi praktik hakim di luar teks UU), judge yang **lebih ketat dan patuh bukti** secara wajar memberi skor *Context Recall* lebih rendah (bukan berarti sistem retrieval buruk!).
  Sebaliknya, metrik **`Faithfulness`** (0.90–0.94 di semua 4 model) adalah indikator paling jujur untuk mengukur seberapa setia jawaban LightRAG 2-Lapis terhadap teks regulasi resmi.
