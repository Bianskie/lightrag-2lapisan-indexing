# Laporan Perbandingan 4 Model LLM Judge RAGAS (LightRAG 2-Lapis — `hasil_3`)

## 1. Ringkasan Skor & Stabilitas per Model

| Peringkat | Model | Faithfulness | Context Recall | Answer Correctness | AC F1 | AC Sim (BGE-M3) | Error/Skip | Rata2 Korelasi Konsensus (r) | Rata2 MAE Konsensus |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | **gemma4_31b** | 0.9275 | 0.2600 | 0.4523 | 0.3266 | 0.8294 | 0/0 | **0.6886** | 0.0965 |
| 2 | **qwen4** | 0.9404 | 0.3046 | 0.5365 | 0.4388 | 0.8294 | 0/0 | **0.6824** | 0.0837 |
| 3 | **gemma4_26b** | 0.8983 | 0.2630 | 0.5409 | 0.4447 | 0.8294 | 0/0 | **0.6123** | 0.0979 |
| 4 | **gemma3_12b** | 0.9349 | 0.4312 | 0.5381 | 0.4410 | 0.8294 | 0/0 | **0.4567** | 0.1390 |

## 2. Granularitas Pemecahan Statement & Ketelitian Penilaian

| Model | Avg Faith Statements | Avg Recall Claims | Avg AC TP | Avg AC FP | Avg AC FN | Zero Faith | Zero Recall | Avg Faith Reason (chars) | Avg Recall Reason (chars) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **gemma4_31b** | 17.28 | 8.45 | 1.52 | 3.35 | 2.26 | 0 | 33 | 4790 | 2289 |
| **qwen4** | 14.13 | 7.57 | 2.72 | 3.66 | 3.12 | 0 | 23 | 5579 | 3655 |
| **gemma4_26b** | 20.53 | 8.50 | 1.60 | 2.03 | 1.60 | 1 | 26 | 5316 | 2253 |
| **gemma3_12b** | 15.77 | 8.08 | 2.00 | 2.43 | 1.86 | 0 | 12 | 4331 | 2685 |

## 3. Kesepakatan Antar-Model per Metrik (Leave-One-Out vs 3 Model Lain)

| Metrik | Model | Pearson r | Spearman rho | MAE |
| :--- | :--- | :---: | :---: | :---: |
| Faithfulness | gemma3_12b | 0.1023 | 0.0757 | 0.0877 |
| Faithfulness | gemma4_26b | 0.2743 | 0.3944 | 0.0797 |
| Faithfulness | gemma4_31b | 0.4587 | 0.4350 | 0.0663 |
| Faithfulness | qwen4 | 0.4653 | 0.4227 | 0.0649 |
| Context_Recall | gemma3_12b | 0.6129 | 0.6512 | 0.2147 |
| Context_Recall | gemma4_26b | 0.7571 | 0.7786 | 0.1267 |
| Context_Recall | gemma4_31b | 0.7725 | 0.7819 | 0.1280 |
| Context_Recall | qwen4 | 0.7498 | 0.7625 | 0.1215 |
| Answer_Correctness | gemma3_12b | 0.6551 | 0.4855 | 0.1147 |
| Answer_Correctness | gemma4_26b | 0.8054 | 0.6965 | 0.0872 |
| Answer_Correctness | gemma4_31b | 0.8347 | 0.7808 | 0.0952 |
| Answer_Correctness | qwen4 | 0.8320 | 0.7917 | 0.0649 |
| AC_F1 | gemma3_12b | 0.6237 | 0.4698 | 0.1530 |
| AC_F1 | gemma4_26b | 0.7878 | 0.6758 | 0.1163 |
| AC_F1 | gemma4_31b | 0.8176 | 0.7565 | 0.1269 |
| AC_F1 | qwen4 | 0.8111 | 0.7798 | 0.0865 |

## 4. Kesimpulan Awal Otomatis
- **Model paling konsisten dengan konsensus 3 judge lain:** **`gemma4_31b`** (rata-rata Pearson r = `0.6886`, MAE = `0.0965`).
- **Catatan penting tentang `Context_Recall` & `Answer_Correctness` yang rendah:**
  Karena *Ground Truth* pada dataset asli `Scenario-Perikanan-QA` mengandung beberapa rujukan pasal/narasi yang tidak akurat (mis. mencampur Pasal 93 ayat (2) jo. Pasal 27 ayat (2) atau narasi praktik hakim di luar teks UU), judge yang **lebih ketat dan patuh bukti** secara wajar memberi skor *Context Recall* lebih rendah (bukan berarti sistem retrieval buruk!).
  Sebaliknya, metrik **`Faithfulness`** (0.90–0.94 di semua 4 model) adalah indikator paling jujur untuk mengukur seberapa setia jawaban LightRAG 2-Lapis terhadap teks regulasi resmi.
