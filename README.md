# SDSS PMK Boyolali

> **Judul Tugas Akhir:**  
> *"Perancangan Sistem Pendukung Keputusan Spasial (SDSS) Berbasis AI untuk Zonasi Risiko PMK pada Sapi di Kabupaten Boyolali"*

---

## 📌 Ringkasan Proyek
Proyek ini mengimplementasikan artefak Sistem Informasi berupa **Spatial Decision Support System (SDSS)** yang mengintegrasikan:
1. **Analitik Prediktif (Machine Learning)**: Memodelkan risiko penyebaran Penyakit Mulut dan Kuku (PMK).
2. **Analitik Geospasial (GIS)**: Memetakan zonasi risiko per wilayah administratif.
3. **Explainable AI (XAI)**: Menyajikan faktor pendorong risiko (*feature importance / SHAP*) agar keputusan dapat dipertanggungjawabkan.
4. **Dukungan Keputusan (DSS)**: Memberikan rekomendasi intervensi (prioritas alokasi vaksin, pengetatan lalu lintas ternak, dan tindakan karantina).

---

## 📁 Struktur Repositori

```text
SDSS/
├── docs/                 # Naskah proposal, bab skripsi, dan script penyusun naskah
├── data/
│   ├── raw/              # Data mentah (iSIKHNAS, BMKG, BPS)
│   ├── spatial/          # Batas administrasi resmi (GeoJSON/SHP 22 Kecamatan)
│   └── processed/        # Dataset hasil praproses & feature engineering
├── notebooks/            # Eksperimen data science, training model ML, dan XAI (SHAP)
├── src/
│   ├── backend/          # REST API & logika bisnis SDSS
│   ├── frontend/         # Antarmuka peta interaktif & visualisasi rekomendasi
│   └── models/           # Bobot/model AI yang telah dilatih (.pkl / .onnx)
├── archive/
│   └── poc_v1/           # Arsip mock-up awal dari folder GIS (referensi)
├── .gitignore
├── requirements.txt
└── README.md
```

---

## 🗺️ Catatan Wilayah Spasial
Kabupaten Boyolali resmi terdiri dari **22 Kecamatan** (termasuk Gladagsari, Tamansari, dan Wonosamodro). Pastikan data spasial yang digunakan di folder `data/spatial/` adalah data terbaru 22 kecamatan.

---

## 🚀 Alur Pengembangan (Design Science Research)
1. **Fase 1 (Data & Spasial)**: Pengumpulan data iSIKHNAS, BPS, cuaca BMKG, serta batas resmi Boyolali.
2. **Fase 2 (Modeling & XAI)**: Pelatihan model klasifikasi/regresi risiko PMK dan analisis kontribusi fitur via SHAP.
3. **Fase 3 (Mesin Keputusan & Backend)**: Formulasi aturan pendukung keputusan (prioritas vaksinasi) dan pembuatan API.
4. **Fase 4 (Antarmuka SDSS)**: Visualisasi peta tematik zonasi risiko interaktif dan panel rekomendasi kebijakan.
