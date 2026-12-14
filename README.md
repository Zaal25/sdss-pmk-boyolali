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

---

## 🧠 Tahap 2 — Komparasi 4 Model AI & XAI (Tugas Naufal)

Status: **nomor 1, 2 & 3 selesai** (branch `naufal`).

- [x] Klasifikasi **4 kelas zona** (bukan regresi): `Rendah`, `Sedang`, `Tinggi`, `Sangat Tinggi`.
- [x] Komparasi 4 algoritma: **Regresi Logistik, Random Forest, XGBoost, ANN (MLP)**.
- [x] **Spatial cross-validation**: cluster kontigu dari `tetangga_kecamatan_boyolali.json` + `StratifiedGroupKFold` (kecamatan bertetangga tidak terpisah train/test).
- [x] 6 metrik: **Akurasi, F1-macro, AUC-ROC, Cohen's kappa, Brier score, Moran's I** + 2 baseline (mayoritas & aturan pakar).
- [x] Model terbaik disimpan ke `src/models/pmk_model.pkl`; keempat model dicatat ke tabel PostGIS `model` (fallback: `model_registry_pending.json`).
- [x] SHAP `TreeExplainer`/`KernelExplainer` → `src/models/shap_explainer.pkl`, ringkasan XAI tampil di popup peta.
- [x] Notebook reproducible: `notebooks/01_modeling_dan_xai_pmk.ipynb`.
- [x] **Nomor 2 — Jalur Pakar MCDM**: bobot AHP (CR < 0.1), skor SAW, komposit `Z(i) = α·P(i) + (1−α)·S(i)`, dan aturan override. Hasil ditulis ke tabel PostGIS `zona` (fallback `zona_pending.json`), detail ke `data/processed/zonasi_mcdm.csv`, metode ke `src/models/mcdm_report.json`.
- [x] **Nomor 3 — API Backend & Keamanan**: login RBAC terhubung tabel `pengguna`/`peran`, jejak `log_audit` untuk login/logout/input/verifikasi/simulasi/ekspor, input & verifikasi kasus ke tabel `kasus`, simulasi what-if, serta ekspor CSV/Excel/GeoJSON.
- [x] **Nomor 4 — Auth asli & data lapangan**: login `username + password` (`check_password_hash`, jalur demo dihapus), registrasi peternak/puskeswan, tabel `desa`, `peternak`, `laporan_penyakit`, perpanjangan `vaksinasi`, filter `?jenis_sapi=potong|perah`, endpoint peternak/populasi/laporan/vaksinasi, RBAC peternak & puskeswan, serta seed dummy.

### Endpoint baru (nomor 3)

| Method | Endpoint | Hak akses |
|---|---|---|
| POST | `/api/v1/auth/login` | publik (`{username, password}`, hash asli) |
| POST | `/api/v1/auth/logout` | pengguna login |
| GET/POST | `/api/v1/kasus` | GET: login; POST: `admin`, `petugas_puskeswan` |
| POST | `/api/v1/kasus/<id>/verifikasi` | `admin`, `kepala_dinas` |
| POST | `/api/v1/simulasi/what-if` | `admin`, `kepala_dinas`, `analis_data`, `petugas_puskeswan` |
| GET | `/api/v1/ekspor/csv`, `/excel`, `/geojson` | `admin`, `kepala_dinas`, `analis_data` |

Contoh simulasi:
```json
{"unit_id": "33.09.03", "periode": "2026-11",
 "perubahan": {"cakupan_vaksin_pct": 25, "kasus_pmk": -15}}
```
`perubahan` adalah **delta** terhadap nilai saat ini; respons berisi skor & kelas sebelum/sesudah beserta rekomendasi (tidak disimpan ke DB).

### Endpoint data lapangan (nomor 4)

| Method | Endpoint | Hak akses / fungsi |
|---|---|---|
| POST | `/api/v1/auth/register` | publik; hanya `peternak` atau `petugas_puskeswan` |
| GET/POST/PUT | `/api/v1/peternak` | GET publik; POST/PUT: `peternak`, `petugas_puskeswan`, `admin` (`input_populasi`) |
| GET | `/api/v1/peternak/me` | profil peternak milik akun yang login (kontrak frontend) |
| GET/POST | `/api/v1/peternak/populasi` | GET publik; POST: `peternak` (`input_populasi`), puskeswan, admin |
| GET/POST | `/api/v1/laporan-penyakit` | GET publik; POST: `peternak` (`lapor_penyakit`), puskeswan, admin |
| POST | `/api/v1/laporan-penyakit/<id>/verifikasi` | `petugas_puskeswan` (`verifikasi_laporan`), admin, kepala_dinas |
| GET/POST | `/api/v1/vaksinasi` | GET publik; POST: `petugas_puskeswan` (`lapor_vaksinasi`), admin |

Contoh registrasi & laporan:

```json
// POST /api/v1/auth/register
{"username": "peternak_baru", "password": "sdss123", "role": "peternak",
 "nama": "Pak Tani", "unit_id": "33.09.03", "desa": "Desa Contoh",
 "jenis_sapi": "perah", "jumlah_sapi": 25}

// POST /api/v1/laporan-penyakit
{"peternak_id": 1, "unit_id": "33.09.03", "tanggal": "2026-12-14",
 "jumlah_sapi_sakit": 3, "jenis_sapi": "perah",
 "gejala": "Lesi mulut, demam", "catatan": "Sapi kurang nafsu makan"}

// POST /api/v1/vaksinasi (khusus puskeswan)
{"unit_id": "33.09.03", "periode": "2026-12", "jenis_sapi": "perah",
 "jenis_vaksin": "Aftopor", "jumlah_tervaksin": 120,
 "cakupan_vaksin_pct": 82.5}
```

Status laporan penyakit: `Diajukan` → `Diverifikasi` / `Ditolak` (diverifikasi oleh puskeswan).
Status vaksinasi di `/api/v1/rekomendasi`: `Sudah` (≥80%), `Sebagian` (≥50%), `Belum` (<50%).
`status_vaksinasi` bersifat **tampilan saja** dan tidak mengubah skor AHP/SAW, `mcdm.py`, maupun 792 baris `zona`.

Laporan vaksinasi disimpan **satu baris per `(unit_id, periode, jenis_sapi)`**, sehingga laporan
`sapi potong` dan `sapi perah` pada kecamatan & periode yang sama **tidak saling menimpa**.
Saat membaca `/zonasi`, `/summary`, dan `/rekomendasi`, baris per jenis diagregasi kembali per
kecamatan/periode: `jumlah_tervaksin` dijumlahkan dan `cakupan_vaksin_pct` dirata-ratakan
berbobot populasi jenis tersebut. Hasilnya peta tetap **22 kecamatan** (tidak dobel). Migrasi
kunci dijalankan otomatis oleh `python src/database.py` dan aman untuk database lama.

### Kompatibilitas kontrak frontend (Rijal)

Backend menerima dua gaya penulisan agar frontend tidak perlu diubah:

| Frontend mengirim | Backend menerima sebagai |
|---|---|
| `?jenis_sapi=sapi_potong` / `sapi_perah` | dinormalisasi ke `potong` / `perah` (format lama tetap didukung) |
| `GET /api/v1/peternak/me` | profil peternak dari akun yang login |
| `PUT /api/v1/peternak` `{jumlah_sapi, jenis_sapi}` | update profil sendiri (peternak) atau `{id, ...}` (admin/puskeswan) |
| POST vaksinasi `{tanggal, dosis}` | `periode` = `YYYY-MM` dari `tanggal`, `jumlah_tervaksin` = `dosis` |
| POST laporan `{jumlah_terinfeksi, gejala, catatan}` | `jumlah_sapi_sakit` = `jumlah_terinfeksi`; `gejala`/`catatan` disimpan; `peternak_id` otomatis dari akun peternak |

Field per jenis sapi (khusus tampilan, bukan perhitungan zona):
- `/api/v1/zonasi`: `populasi_sapi_perah`, `populasi_sapi_potong`, `kasus_pmk_perah`,
  `kasus_pmk_potong`, `cakupan_vaksin_perah_pct`, `cakupan_vaksin_potong_pct`,
  `status_vaksinasi_perah`, `status_vaksinasi_potong`.
- `/api/v1/summary`: `total_populasi_sapi_perah`, `total_populasi_sapi_potong`,
  `total_kasus_pmk_perah`, `total_kasus_pmk_potong`, `rata_cakupan_vaksin_perah`,
  `rata_cakupan_vaksin_potong`.

Catatan: kasus per jenis dialokasikan proporsional dari pangsa populasi karena pencatatan
lapangan masih agregat per kecamatan (data simulasi). `kelas_zona` tetap otoritatif backend.

### Akun dummy

Semua akun di bawah memakai password **`sdss123`** (hash asli, dibuat oleh `python src/database.py`):

| Username | Role | unit_id |
|---|---|---|
| `admin_sdss` | admin | — |
| `kadis_pmk` | kepala_dinas | — |
| `petugas_selo` | petugas_puskeswan | 33.09.01 |
| `petugas_ampel` | petugas_puskeswan | 33.09.02 |
| `petugas_cepogo` | petugas_puskeswan | 33.09.03 |
| `petugas_simo` | petugas_puskeswan | 33.09.13 |
| `analis_ai` | analis_data | — |
| `peternak_contoh` | peternak | 33.09.01 |

Login salah / password salah → **401**. Jalur "demo role" sudah dihapus.

### Endpoint Tahap 2 lanjutan (integrasi frontend Rijal)

| Method | Endpoint | Hak akses |
|---|---|---|
| GET | `/api/v1/rekomendasi?unit_id=&periode=` | publik |
| GET/PUT | `/api/v1/pengguna` | admin (403 selain admin) |
| GET/PUT | `/api/v1/kriteria` | admin (403 selain admin) |
| GET | `/api/v1/model/info` | `analis_data`, `admin` |
| GET | `/api/v1/model/xai/global` | `analis_data`, `admin` |

- `PUT /api/v1/pengguna` terima `{ data: [{ id, username, nama, role, unit_id }] }`. Upsert by id/username, password lama dipertahankan, user baru mendapat password default; yang tidak ada di list dinonaktifkan kecuali admin yang sedang login.
- `PUT /api/v1/kriteria` terima `{ bobot: { C1: ..., C2: ..., C3: ..., C4: ..., C5: ... } }` dengan total `1.0`. CR bawaan `0.000495` dikembalikan apa adanya (tidak dihitung ulang). Bobot ini dipakai oleh `/api/v1/simulasi/what-if`; `/api/v1/zonasi` belum dihitung ulang.
- `GET /api/v1/rekomendasi` mengembalikan field flat: `identitas_wilayah`, `tren_zona`, `faktor_dominan`, `rekomendasi_prioritas[]`, `dasar_aturan`, `probabilitas`, `interval_kepercayaan`, `kualitas_data`, `tanggal_pembaruan`, `versi_model`, `status_tindak_lanjut`.

### Cara menjalankan

```bash
# 1. Install dependency (termasuk xgboost, shap, matplotlib)
pip install -r requirements.txt

# 2. Latih + bandingkan 4 model, lalu simpan artefak & registry
python src/models/train_model.py

# 3. Saat data asli sudah tersedia, cukup ganti path dataset:
python src/models/train_model.py --data data/processed/data_asli.csv

# 4. Hitung ulang zona dengan AHP/SAW + skor AI + override
python scripts/hitung_zonasi_mcdm.py                 # alpha default 0.6
python scripts/hitung_zonasi_mcdm.py --alpha 0.7     # kubur bobot AI

# 5. Uji prediksi/XAI satu kecamatan & jalankan aplikasi
python src/models/predict.py
python run.py
```

### ⚠️ Keterbatasan data (baca sebelum menulis laporan)

Dataset bawaan `data/processed/data_pmk_boyolali_multi_periode.csv` adalah **data simulasi** yang dibuat oleh `scripts/build_multi_period_data.py` dengan `seed=42`. Label `kelas_zona` dihitung dari aturan bobot + override yang sama dengan baseline pakar, sehingga baseline tersebut bernilai sempurna. Seluruh metrik yang dilaporkan saat ini adalah **uji pipeline**, **bukan bukti performa pada data nyata**. Lakukan training ulang dengan data iSIKHNAS/BPS/BMKG asli sebelum menyusun Bab 4/5.
