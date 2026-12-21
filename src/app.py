import csv
import io
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from flask import Flask, Response, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

# Pastikan folder src dikenali oleh resolver Python
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

try:
    from database import (
        ambil_kasus, ambil_kasus_unit_periode, ambil_kriteria,
        ambil_pengguna, ambil_peternak_by_user, ambil_semua_pengguna,
        catat_log_audit, daftar_laporan_penyakit, daftar_pengguna_baru,
        daftar_peternak, daftar_populasi, daftar_vaksinasi,
        fetch_pmk_records, fetch_zonasi_geojson_postgis, init_database,
        simpan_kasus, simpan_kriteria_bobot, simpan_laporan_penyakit,
        simpan_pengguna_batch, simpan_peternak, simpan_populasi_jenis,
        simpan_vaksinasi_laporan, update_peternak, verifikasi_kasus,
        verifikasi_laporan_penyakit,
    )
    HAS_DB_MODULE = True
except ImportError:
    HAS_DB_MODULE = False
    ambil_kasus = ambil_pengguna = catat_log_audit = None
    simpan_kasus = verifikasi_kasus = None
    ambil_kasus_unit_periode = ambil_kriteria = ambil_semua_pengguna = None
    simpan_kriteria_bobot = simpan_pengguna_batch = None
    daftar_laporan_penyakit = daftar_pengguna_baru = daftar_peternak = None
    daftar_populasi = daftar_vaksinasi = None
    simpan_laporan_penyakit = simpan_peternak = simpan_populasi_jenis = None
    simpan_vaksinasi_laporan = verifikasi_laporan_penyakit = None
    ambil_peternak_by_user = update_peternak = None

try:
    from models.predict import FEATURE_COLS, get_ai_engine, predict_and_explain
    HAS_AI_MODULE = True
except ImportError:
    HAS_AI_MODULE = False
    get_ai_engine = None
    FEATURE_COLS = []

try:
    from models.predict import (
        global_xai_ringkas, info_model_ringkas, interval_probabilitas,
    )
except ImportError:
    global_xai_ringkas = info_model_ringkas = interval_probabilitas = None

try:
    import mcdm
    HAS_MCDM_MODULE = True
except ImportError:
    HAS_MCDM_MODULE = False

try:
    from rekomendasi import (
        DASAR_ATURAN, butir_rekomendasi, format_faktor_dominan,
        format_identitas_wilayah, format_tren_zona, kualitas_data,
        status_tindak_lanjut,
    )
    HAS_REKOMENDASI_MODULE = True
except ImportError:
    HAS_REKOMENDASI_MODULE = False

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = "sdss_pmk_boyolali_secret_key"

BASE_DIR = Path(__file__).resolve().parent.parent
SPATIAL_FILE = BASE_DIR / "data" / "spatial" / "Kabupaten Boyolali-KECAMATAN.geojson"
DATA_FILE = BASE_DIR / "data" / "raw" / "data_pmk_boyolali_template.csv"


def load_pmk_data(periode: str = "2026-11"):
    """Membaca data PMK 22 kecamatan dari PostgreSQL PostGIS, dengan fallback ke CSV."""
    if HAS_DB_MODULE:
        db_data = fetch_pmk_records(periode)
        if db_data:
            return db_data, "PostgreSQL 16 + PostGIS 3.6"

    # Fallback ke CSV jika MySQL tidak terhubung
    data = {}
    if DATA_FILE.exists():
        with open(DATA_FILE, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                kode = row["kode_kec"].strip()
                nama = row["kecamatan"].strip().lower()
                parsed_row = {
                    "kode_kec": row["kode_kec"],
                    "kecamatan": row["kecamatan"],
                    "populasi_sapi": int(row["populasi_sapi"]),
                    "sapi_perah": int(row.get("sapi_perah", 0)),
                    "sapi_potong": int(row.get("sapi_potong", 0)),
                    "kasus_pmk": int(row["kasus_pmk"]),
                    "cakupan_vaksin_pct": int(row["cakupan_vaksin_pct"]),
                    "curah_hujan_mm": int(row["curah_hujan_mm"]),
                    "kepadatan_ternak_km2": int(row["kepadatan_ternak_km2"]),
                    "risk_level": row["risk_level"],
                    "risk_score": float(row["risk_score"]),
                    "faktor_penjelas_xai": row["faktor_penjelas_xai"]
                }
                data[kode] = parsed_row
                data[nama] = parsed_row
    return data, "CSV (Local File)"


ZONA_4 = ("Rendah", "Sedang", "Tinggi", "Sangat Tinggi")


def dari_postgres(source: str) -> bool:
    """Menandakan apakah data berasal dari PostgreSQL/PostGIS (bukan fallback CSV)."""
    return str(source).startswith("PostgreSQL")


def finalisasi_kelas(props: dict, source: str) -> tuple:
    """
    Menentukan kelas zona final (4 kelas cetak biru).

    Jika sumber data adalah PostGIS, `risk_level` berasal langsung dari tabel
    `zona` (skor komposit MCDM + aturan override) dan tidak ditimpa model AI.
    Untuk fallback CSV, klasifikasi 3 kelas lama dipetakan ke 4 kelas.
    """
    kasus = int(props.get("kasus_pmk", props.get("jumlah_terinfeksi", 0)) or 0)
    score = float(props.get("risk_score", 0.0) or 0.0)

    if dari_postgres(source):
        kelas = str(props.get("risk_level") or "Rendah").strip()
        if kelas in ZONA_4:
            return round(score, 2), kelas

    return round(score, 2), map_to_4_zones(score, props.get("risk_level"), kasus)


# =====================================================================
# HELPER KEAMANAN & AUDIT (Tahap 2 nomor 3)
# =====================================================================

DATASET_PATH = BASE_DIR / "data" / "processed" / "data_pmk_boyolali_multi_periode.csv"


def catat_audit(aksi: str, rincian: dict | None = None,
                username: str | None = None):
    """Tulis log_audit untuk aksi pengguna yang sedang aktif (best-effort)."""
    if not catat_log_audit:
        return
    user = session.get("user") or {}
    catat_log_audit(
        aksi,
        rincian or {},
        username or user.get("username"),
        request.remote_addr,
    )


def user_aktif() -> dict:
    return session.get("user") or {}


def punya_akses(peran_diizinkan, izin: str | None = None):
    """Cek session login + role/permission. Mengembalikan user atau None."""
    user = user_aktif()
    if not user.get("username"):
        return None
    if user.get("role") in peran_diizinkan:
        return user
    if izin and izin in (user.get("permissions") or []):
        return user
    return None


def tolak_akses():
    return jsonify({
        "success": False,
        "error": "Akses ditolak: pengguna belum login atau hak tidak mencukupi."
    }), 403


def cari_baris_dataset(unit_id: str, periode: str):
    """Ambil satu baris lengkap dari dataset multi-periode untuk simulasi."""
    if not DATASET_PATH.exists():
        return None
    with open(DATASET_PATH, mode="r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if (str(row.get("unit_id", "")).strip() == str(unit_id).strip()
                    and str(row.get("periode", "")).strip() == str(periode).strip()):
                return row
    return None


@app.route("/")
def index():
    # Dashboard hanya untuk sesi login yang valid.
    if not user_aktif().get("username"):
        next_url = request.path
        if request.query_string:
            next_url += "?" + request.query_string.decode("utf-8", "replace")
        return redirect(url_for("login_page", next=next_url))
    return render_template("index.html")


@app.route("/login", methods=["GET"])
def login_page():
    """Halaman login mandiri; pengguna yang sudah login langsung ke dashboard."""
    if user_aktif().get("username"):
        return redirect(url_for("index"))

    next_url = str(request.args.get("next") or "/")
    # Tolak open redirect: harus relatif dan bukan "//host".
    if not next_url.startswith("/") or next_url.startswith("//"):
        next_url = "/"
    return render_template("login.html", next_url=next_url)


@app.route("/api/geojson")
def get_geojson():
    """Mengembalikan GeoJSON 22 kecamatan yang sudah digabung dengan data risiko PMK."""
    if not SPATIAL_FILE.exists():
        return jsonify({"error": "File GeoJSON tidak ditemukan"}), 404

    with open(SPATIAL_FILE, mode="r", encoding="utf-8") as f:
        geojson = json.load(f)

    periode = request.args.get("periode", "2026-11")
    pmk_data, source = load_pmk_data(periode)

    # Spatial Join sederhana di backend
    for feature in geojson.get("features", []):
        props = feature.get("properties", {})
        kode = props.get("kode_kec", "").strip()
        nama = props.get("kecamatan", "").strip().lower()

        matched = pmk_data.get(kode) or pmk_data.get(nama)
        if matched:
            props.update(matched)
            # Jalankan prediksi AI & SHAP sebagai pendamping (bukan penimpa zona DB)
            if HAS_AI_MODULE:
                ai_res = predict_and_explain(matched)
                if ai_res:
                    if dari_postgres(source):
                        props["ai_risk_score"] = ai_res["risk_score"]
                        props["ai_risk_level"] = ai_res["risk_level"]
                    else:
                        props["risk_score"] = ai_res["risk_score"]
                        props["risk_level"] = ai_res["risk_level"]
                    props["faktor_penjelas_xai"] = ai_res["xai_summary"]
                    props["shap_contributions"] = ai_res["shap_contributions"]
        else:
            props.update({
                "risk_level": "Tidak Diketahui",
                "risk_score": 0.0,
                "populasi_sapi": 0,
                "kasus_pmk": 0,
                "cakupan_vaksin_pct": 0,
                "faktor_penjelas_xai": "Data belum tersedia."
            })

        if matched:
            skor, kelas_4 = finalisasi_kelas(props, source)
            props["risk_score"] = skor
            props["risk_level"] = kelas_4
            props["kelas_zona"] = kelas_4
            props["skor_komposit"] = skor
        else:
            # Wilayah tanpa data tidak boleh otomatis dianggap Rendah
            props["kelas_zona"] = "Tidak Diketahui"
            props["skor_komposit"] = 0.0
        props["unit_id"] = props.get("kode_kec", kode)
        props["periode"] = periode

    return jsonify(geojson)


@app.route("/api/summary")
def get_summary():
    """Menghitung ringkasan statistik Kabupaten Boyolali (4 kelas zona)."""
    periode = request.args.get("periode", "2026-11")
    pmk_data, source = load_pmk_data(periode)
    # Unique records by kode_kec
    unique_records = [v for k, v in pmk_data.items() if "." in str(k)]

    total_populasi = sum(int(r["populasi_sapi"]) for r in unique_records)
    total_kasus = sum(int(r["kasus_pmk"]) for r in unique_records)
    avg_vaksin = sum(float(r["cakupan_vaksin_pct"]) for r in unique_records) / (len(unique_records) or 1)

    zona = {"Rendah": 0, "Sedang": 0, "Tinggi": 0, "Sangat Tinggi": 0}
    for r in unique_records:
        _, kelas = finalisasi_kelas(r, source)
        zona[kelas] = zona.get(kelas, 0) + 1

    return jsonify({
        "periode": periode,
        "total_kecamatan": len(unique_records),
        "total_populasi_sapi": total_populasi,
        "total_kasus_pmk": total_kasus,
        "rata_cakupan_vaksin": round(avg_vaksin, 1),
        "data_source": source,
        "ai_engine": "Random Forest + SHAP XAI (Trained)" if HAS_AI_MODULE else "Simulasi",
        "zonasi": {
            "sangat_tinggi": zona["Sangat Tinggi"],
            "tinggi": zona["Tinggi"],
            "sedang": zona["Sedang"],
            "rendah": zona["Rendah"]
        }
    })


# =====================================================================
# API v1 (KONTRAK STANDAR CETAK BIRU TAHAP 1)
# Kompatibel penuh untuk integrasi Frontend Rijal (Branch Rijal)
# =====================================================================

def map_to_4_zones(score, level="Rendah", kasus=0):
    """
    Memetakan risiko menjadi 4 kelas zona resmi sesuai Cetak Biru:
    - Rendah (Hijau)        : [0.00 - 0.25)
    - Sedang (Kuning)       : [0.25 - 0.50)
    - Tinggi (Oranye)       : [0.50 - 0.75)
    - Sangat Tinggi (Merah) : [0.75 - 1.00] atau kasus aktif tinggi
    """
    if score is not None:
        try:
            s = float(score)
            if s >= 0.75 or kasus >= 35:
                return "Sangat Tinggi"
            elif s >= 0.50:
                return "Tinggi"
            elif s >= 0.25:
                return "Sedang"
            else:
                return "Rendah"
        except (ValueError, TypeError):
            pass

    # Fallback jika hanya ada label teks
    if level == "Tinggi":
        return "Sangat Tinggi" if kasus >= 30 else "Tinggi"
    elif level == "Sedang":
        return "Sedang"
    return "Rendah"


@app.route("/api/v1/periode", methods=["GET"])
def get_periode():
    """Mengembalikan daftar periode yang tersedia (format YYYY-MM) dari dataset multi-periode."""
    csv_path = BASE_DIR / "data" / "processed" / "data_pmk_boyolali_multi_periode.csv"
    periodes = []
    if csv_path.exists():
        with open(csv_path, mode="r", encoding="utf-8") as f:
            periodes = sorted({
                row["periode"].strip()
                for row in csv.DictReader(f)
                if row.get("periode", "").strip()
            })

    # Fallback jika dataset belum dibangun: 36 bulan (2024-01 s/d 2026-12)
    if not periodes:
        periodes = [
            f"{th}-{bl:02d}"
            for th in range(2024, 2027)
            for bl in range(1, 13)
        ]

    return jsonify({
        "periode_terbaru": periodes[-1],
        "total_periode": len(periodes),
        "daftar_periode": periodes
    })


@app.route("/api/v1/zonasi", methods=["GET"])
def get_zonasi_v1():
    """
    Endpoint utama zonasi peta WebGIS (FeatureCollection GeoJSON lengkap).
    Mendukung query parameter: ?periode=YYYY-MM &jenis_sapi=potong|perah
    """
    periode = request.args.get("periode", "2026-11")
    jenis_sapi, err = jenis_sapi_dari_request()
    if err:
        return err

    if not SPATIAL_FILE.exists():
        return jsonify({"error": "File batas spasial tidak ditemukan"}), 404

    with open(SPATIAL_FILE, mode="r", encoding="utf-8") as f:
        geojson = json.load(f)

    pmk_data, source = load_pmk_data(periode)

    for feature in geojson.get("features", []):
        props = feature.get("properties", {})
        kode = props.get("kode_kec", "").strip()
        nama = props.get("kecamatan", "").strip().lower()

        matched = pmk_data.get(kode) or pmk_data.get(nama)
        if matched:
            props.update(matched)
            if jenis_sapi:
                props["populasi_sapi"] = jumlah_sapi_jenis(matched, jenis_sapi)
                props["jenis_sapi"] = jenis_sapi
            if HAS_AI_MODULE:
                ai_res = predict_and_explain(matched)
                if ai_res:
                    if dari_postgres(source):
                        props["ai_risk_score"] = ai_res["risk_score"]
                        props["ai_risk_level"] = ai_res["risk_level"]
                    else:
                        props["risk_score"] = ai_res["risk_score"]
                        props["risk_level"] = ai_res["risk_level"]
                    props["faktor_penjelas_xai"] = ai_res["xai_summary"]
                    props["shap_contributions"] = ai_res["shap_contributions"]
        else:
            props.update({
                "populasi_sapi": 0,
                "kasus_pmk": 0,
                "cakupan_vaksin_pct": 0,
                "curah_hujan_mm": 0,
                "kepadatan_ternak_km2": 0,
                "risk_score": 0.0,
                "risk_level": "Rendah",
                "faktor_penjelas_xai": "Data historis belum tersedia.",
                "jenis_sapi": jenis_sapi or "campuran"
            })

        # Standarisasi Kontrak Resmi Cetak Biru (Lampiran B)
        # Sumber kelas zona: tabel `zona` di PostGIS (bukan hasil model AI lama)
        skor, kelas_4 = finalisasi_kelas(props, source)
        kasus = int(props.get("kasus_pmk", props.get("jumlah_terinfeksi", 0)) or 0)

        props["unit_id"] = props.get("kode_kec", kode)
        props["nama"] = props.get("kecamatan", props.get("WADMKC", nama.title()))
        props["jenis_unit"] = "kecamatan"
        props["periode"] = periode
        props["kelas_zona"] = kelas_4
        props["skor_komposit"] = skor
        props["jumlah_terinfeksi"] = kasus
        props["cakupan_vaksin_pct"] = int(props.get("cakupan_vaksin_pct", 0) or 0)
        props["status_konfirmasi"] = (
            props.get("status_konfirmasi")
            or ("konfirmasi" if kasus > 0 else "suspek")
        )

        # Alias kompatibilitas mundur
        props["risk_level"] = kelas_4
        props["risk_score"] = skor

        # Field per jenis sapi untuk tampilan (tidak mengubah skor/zona)
        sisipkan_field_per_jenis(props)

    # Bungkus dengan metadata resmi
    response_payload = {
        "type": "FeatureCollection",
        "metadata": {
            "periode": periode,
            "total_unit": len(geojson.get("features", [])),
            "jenis_unit": "kecamatan",
            "jenis_sapi": jenis_sapi or "campuran",
            "ambang_kelas": {
                "Rendah": [0.00, 0.25],
                "Sedang": [0.25, 0.50],
                "Tinggi": [0.50, 0.75],
                "Sangat Tinggi": [0.75, 1.00]
            },
            "versi_model": "v2.0.0 - komparasi 4 algoritma (lihat tabel model)",
            "metode_zonasi": "AHP/SAW + AI komposit Z(i)=alpha*P(i)+(1-alpha)*S(i) + aturan override",
            "data_source": source
        },
        "features": geojson.get("features", [])
    }
    return jsonify(response_payload)


@app.route("/api/v1/wilayah", methods=["GET"])
def get_wilayah_v1():
    """Mengembalikan daftar master 22 unit wilayah (kecamatan)."""
    jenis_sapi, err = jenis_sapi_dari_request()
    if err:
        return err
    pmk_data, _ = load_pmk_data()
    unique_records = [v for k, v in pmk_data.items() if "." in str(k)]

    wilayah_list = []
    for r in sorted(unique_records, key=lambda x: x["kode_kec"]):
        item = {
            "unit_id": r["kode_kec"],
            "nama": r["kecamatan"],
            "jenis_unit": "kecamatan"
        }
        if jenis_sapi:
            item["jenis_sapi"] = jenis_sapi
            item["populasi_sapi"] = jumlah_sapi_jenis(r, jenis_sapi)
        wilayah_list.append(item)
    return jsonify({
        "total": len(wilayah_list),
        "jenis_unit": "kecamatan",
        "jenis_sapi": jenis_sapi or "campuran",
        "data": wilayah_list
    })


@app.route("/api/v1/summary", methods=["GET"])
def get_summary_v1():
    """Ringkasan statistik Kabupaten Boyolali dengan distribusi 4 Zona."""
    periode = request.args.get("periode", "2026-11")
    jenis_sapi, err = jenis_sapi_dari_request()
    if err:
        return err
    pmk_data, source = load_pmk_data(periode)
    unique_records = [v for k, v in pmk_data.items() if "." in str(k)]

    if jenis_sapi:
        total_populasi = sum(jumlah_sapi_jenis(r, jenis_sapi) for r in unique_records)
    else:
        total_populasi = sum(int(r.get("populasi_sapi", 0)) for r in unique_records)
    total_kasus = sum(int(r.get("kasus_pmk", 0)) for r in unique_records)
    avg_vaksin = sum(float(r.get("cakupan_vaksin_pct", 0)) for r in unique_records) / (len(unique_records) or 1)

    # Rincian per jenis sapi (display-only; tidak mengubah skor/zona)
    total_perah = sum(int(r.get("sapi_perah", 0) or 0) for r in unique_records)
    total_potong = sum(int(r.get("sapi_potong", 0) or 0) for r in unique_records)
    total_semua = total_perah + total_potong
    porsi_perah = (total_perah / total_semua) if total_semua else 0.0
    kasus_perah = int(round(total_kasus * porsi_perah))
    kasus_potong = max(0, total_kasus - kasus_perah)

    counts = {"Rendah": 0, "Sedang": 0, "Tinggi": 0, "Sangat Tinggi": 0}
    for r in unique_records:
        _, z = finalisasi_kelas(r, source)
        counts[z] = counts.get(z, 0) + 1

    return jsonify({
        "periode": periode,
        "total_kecamatan": len(unique_records),
        "total_populasi_sapi": total_populasi,
        "total_kasus_pmk": total_kasus,
        "rata_cakupan_vaksin": round(avg_vaksin, 1),
        "data_source": source,
        "jenis_sapi": jenis_sapi or "campuran",
        "total_populasi_sapi_perah": total_perah,
        "total_populasi_sapi_potong": total_potong,
        "total_kasus_pmk_perah": kasus_perah,
        "total_kasus_pmk_potong": kasus_potong,
        "rata_cakupan_vaksin_perah": round(avg_vaksin, 1),
        "rata_cakupan_vaksin_potong": round(avg_vaksin, 1),
        "catatan_per_jenis": (
            "Kasus per jenis dialokasikan proporsional dari pangsa populasi "
            "(data simulasi); kelas zona tetap berlaku untuk unit kecamatan."
        ),
        "zonasi_4_kelas": {
            "sangat_tinggi": counts["Sangat Tinggi"],
            "tinggi": counts["Tinggi"],
            "sedang": counts["Sedang"],
            "rendah": counts["Rendah"]
        }
    })


# Storage sementara in-memory untuk laporan kasus baru di Tahap 1
_CASES_CACHE = []

ROLE_PERMISSIONS = {
    "kepala_dinas": [
        "view_all", "view_peta", "view_rekomendasi", "approve_rekomendasi", "view_summary",
    ],
    "admin": [
        "view_all", "manage_data", "manage_users", "input_kasus", "view_peta",
        "view_rekomendasi", "input_populasi", "lapor_penyakit",
        "lapor_vaksinasi", "verifikasi_laporan",
    ],
    "petugas_puskeswan": [
        "view_assigned", "input_kasus", "view_peta", "view_rekomendasi",
        "lapor_vaksinasi", "verifikasi_laporan",
    ],
    "analis_data": ["view_all", "export_dataset", "train_model", "view_peta"],
    "peternak": [
        "view_summary", "view_peta_ringkas", "input_populasi", "lapor_penyakit",
    ],
}

JENIS_SAPI_VALID = ("potong", "perah")
# Alias yang dikirim frontend (Rijal) maupun format lama
JENIS_SAPI_ALIAS = {
    "potong": "potong",
    "sapi_potong": "potong",
    "sapi potong": "potong",
    "perah": "perah",
    "sapi_perah": "perah",
    "sapi perah": "perah",
}


def normalisasi_jenis_sapi(nilai) -> str | None:
    """Normalisasi 'potong'/'perah'/'sapi_potong'/'sapi_perah' menjadi potong|perah."""
    teks = str(nilai or "").strip().lower().replace("-", "_")
    return JENIS_SAPI_ALIAS.get(teks)


def jenis_sapi_dari_request():
    """Ambil & validasi filter ?jenis_sapi=potong|perah (atau sapi_potong|sapi_perah)."""
    mentah = request.args.get("jenis_sapi", "").strip()
    if not mentah:
        return None, None
    nilai = normalisasi_jenis_sapi(mentah)
    if not nilai:
        return None, (jsonify({
            "success": False,
            "error": "jenis_sapi harus 'potong'/'perah' atau 'sapi_potong'/'sapi_perah'",
        }), 400)
    return nilai, None


def jumlah_sapi_jenis(rec: dict, jenis_sapi: str) -> int:
    """Ambil jumlah sapi sesuai jenis dari baris data (DB/CSV)."""
    kunci = f"sapi_{jenis_sapi}"
    nilai = rec.get(kunci)
    if nilai in (None, ""):
        nilai = rec.get("populasi_sapi", 0)
    try:
        return max(0, int(float(nilai or 0)))
    except (ValueError, TypeError):
        return 0


def status_vaksinasi(cakupan_pct) -> str:
    """Status ringkas cakupan vaksinasi: >=80% Sudah, >=50% Sebagian, selainnya Belum."""
    try:
        pct = float(cakupan_pct or 0)
    except (ValueError, TypeError):
        pct = 0.0
    if pct >= 80:
        return "Sudah"
    if pct >= 50:
        return "Sebagian"
    return "Belum"


def sisipkan_field_per_jenis(props: dict) -> None:
    """
    Tambahkan alias field per jenis sapi untuk kebutuhan tampilan frontend.

    Hanya untuk DISPLAY (KPI/filter). Tidak mengubah skor komposit, AHP/SAW,
    maupun kelas zona yang sudah dihitung backend (`kelas_zona` tetap otoritatif).

    Catatan: jumlah kasus per jenis belum dicatat terpisah di lapangan, sehingga
    dialokasikan proporsional menurut pangsa populasi (data simulasi).
    """
    try:
        perah = max(0, int(props.get("sapi_perah") or 0))
    except (ValueError, TypeError):
        perah = 0
    try:
        potong = max(0, int(props.get("sapi_potong") or 0))
    except (ValueError, TypeError):
        potong = 0
    total = perah + potong
    porsi_perah = (perah / total) if total else 0.0
    porsi_potong = (potong / total) if total else 0.0

    try:
        kasus = max(0, int(props.get("kasus_pmk", props.get("jumlah_terinfeksi", 0)) or 0))
    except (ValueError, TypeError):
        kasus = 0
    cakupan = props.get("cakupan_vaksin_pct", 0) or 0

    props["populasi_sapi_perah"] = perah
    props["populasi_sapi_potong"] = potong
    props["pangsa_populasi_perah_pct"] = round(porsi_perah * 100, 1)
    props["pangsa_populasi_potong_pct"] = round(porsi_potong * 100, 1)
    for jenis, porsi in (("perah", porsi_perah), ("potong", porsi_potong)):
        alokasi = int(round(kasus * porsi))
        props[f"kasus_pmk_{jenis}"] = alokasi
        props[f"jumlah_terinfeksi_{jenis}"] = alokasi
        props[f"cakupan_vaksin_{jenis}_pct"] = cakupan
        props[f"status_vaksinasi_{jenis}"] = status_vaksinasi(cakupan)
    props["catatan_per_jenis"] = (
        "Kasus per jenis dialokasikan proporsional dari pangsa populasi "
        "(data simulasi); kelas zona tetap berlaku untuk unit kecamatan."
    )

@app.route("/api/v1/kasus", methods=["GET", "POST"])
def manage_kasus():
    """Pencatatan dan pembacaan kasus PMK (Tahap 2: tersimpan di PostGIS)."""
    if request.method == "POST":
        user = punya_akses(["admin", "petugas_puskeswan"], izin="manage_data")
        if not user:
            return tolak_akses()

        payload = request.get_json(silent=True) or {}
        unit_id = payload.get("unit_id")
        tanggal = payload.get("tanggal")
        jumlah = payload.get("jumlah_terinfeksi", 0)
        status = (payload.get("status_konfirmasi") or "suspek").lower()
        catatan = payload.get("catatan", "")

        if not unit_id or not tanggal:
            return jsonify({"success": False, "error": "unit_id dan tanggal wajib diisi"}), 400
        if status not in ["suspek", "probable", "konfirmasi"]:
            status = "suspek"

        new_case = None
        if simpan_kasus:
            new_case = simpan_kasus(
                str(unit_id), str(tanggal), int(jumlah), status,
                user.get("username", "petugas_lapangan"), str(catatan),
            )

        if new_case is None:  # fallback saat DB tidak aktif
            new_case = {
                "id": len(_CASES_CACHE) + 1,
                "unit_id": str(unit_id),
                "tanggal": str(tanggal),
                "jumlah_terinfeksi": int(jumlah),
                "status_konfirmasi": status,
                "dicatat_oleh": user.get("username", "petugas_lapangan"),
                "catatan": str(catatan),
                "mode": "cache",
            }
            _CASES_CACHE.append(new_case)

        catat_audit("INPUT_KASUS", {
            "kasus_id": new_case.get("id"),
            "unit_id": new_case.get("unit_id"),
            "jumlah_terinfeksi": new_case.get("jumlah_terinfeksi"),
            "status_konfirmasi": new_case.get("status_konfirmasi"),
        })
        return jsonify({
            "success": True,
            "message": "Laporan kasus PMK berhasil dicatat",
            "data": new_case
        }), 201

    data = ambil_kasus() if ambil_kasus else []
    if not data:
        data = list(_CASES_CACHE)
    return jsonify({"total": len(data), "data": data})


@app.route("/api/v1/kasus/<int:kasus_id>/verifikasi", methods=["POST"])
def verifikasi_kasus_endpoint(kasus_id):
    """Verifikasi status kasus oleh admin/kepala dinas + audit."""
    user = punya_akses(["kepala_dinas", "admin"], izin="manage_data")
    if not user:
        return tolak_akses()

    payload = request.get_json(silent=True) or {}
    status = (payload.get("status_konfirmasi") or "").lower()
    if status not in ["suspek", "probable", "konfirmasi"]:
        return jsonify({
            "success": False,
            "error": "status_konfirmasi wajib: suspek | probable | konfirmasi"
        }), 400

    jumlah = payload.get("jumlah_terinfeksi")
    catatan = payload.get("catatan")
    before, after = (None, None)
    if verifikasi_kasus:
        before, after = verifikasi_kasus(
            kasus_id, status,
            int(jumlah) if jumlah is not None else None,
            str(catatan) if catatan is not None else None,
        )

    if before is None:  # fallback cache
        cached = next((c for c in _CASES_CACHE if c.get("id") == kasus_id), None)
        if not cached:
            return jsonify({"success": False, "error": f"Kasus {kasus_id} tidak ditemukan"}), 404
        before = dict(cached)
        after = dict(cached)
        after["status_konfirmasi"] = status
        if jumlah is not None:
            after["jumlah_terinfeksi"] = int(jumlah)
        if catatan is not None:
            after["catatan"] = str(catatan)
        cached.update(after)

    catat_audit("VERIFIKASI_KASUS", {
        "kasus_id": kasus_id,
        "sebelum": before,
        "sesudah": after,
        "diverifikasi_oleh": user.get("username"),
    })
    return jsonify({
        "success": True,
        "message": "Status kasus berhasil diverifikasi",
        "data": {"sebelum": before, "sesudah": after}
    })


@app.route("/api/v1/auth/login", methods=["POST"])
def auth_login():
    """Login asli: username + password dicocokkan dengan password_hash di DB."""
    payload = request.get_json(silent=True) or {}
    username = str(payload.get("username") or "").strip()
    password = str(payload.get("password") or "")

    if not username or not password:
        return jsonify({
            "success": False, "error": "username dan password wajib diisi"
        }), 400
    if not ambil_pengguna:
        return jsonify({
            "success": False, "error": "Modul database tidak tersedia"
        }), 503

    db_user = ambil_pengguna(username)
    hash_tersimpan = str((db_user or {}).get("password_hash") or "")
    try:
        cocok = (
            bool(db_user) and bool(hash_tersimpan)
            and check_password_hash(hash_tersimpan, password)
        )
    except (ValueError, TypeError):
        cocok = False

    if not cocok:
        catat_audit(
            "LOGIN_GAGAL",
            {"username": username, "alasan": "kredensial tidak cocok"},
            username=username,
        )
        return jsonify({
            "success": False, "error": "Username atau password salah"
        }), 401
    if not (db_user or {}).get("is_active", True):
        return jsonify({
            "success": False, "error": "Akun tidak aktif"
        }), 401

    role = str(db_user.get("peran") or "").lower().strip()
    if role not in ROLE_PERMISSIONS:
        return jsonify({
            "success": False, "error": f"Peran '{role}' tidak dikenal"
        }), 403

    user_info = {
        "id": db_user.get("id"),
        "username": db_user.get("username"),
        "role": role,
        "nama": db_user.get("nama_lengkap") or username,
        "unit_id": db_user.get("unit_id"),
        "permissions": list(ROLE_PERMISSIONS[role]),
    }
    session["user"] = user_info
    catat_audit(
        "LOGIN",
        {"username": user_info["username"], "role": role},
        username=user_info["username"],
    )
    return jsonify({
        "success": True,
        "message": f"Login berhasil sebagai {role}",
        "user": user_info,
    })


@app.route("/api/v1/auth/register", methods=["POST"])
def auth_register():
    """Registrasi akun baru (hanya peternak & petugas_puskeswan)."""
    payload = request.get_json(silent=True) or {}
    username = str(payload.get("username") or "").strip()
    password = str(payload.get("password") or "")
    role = str(payload.get("role") or "").strip().lower()
    nama = str(payload.get("nama") or username).strip()
    unit_id = payload.get("unit_id") or None
    if unit_id is not None:
        unit_id = str(unit_id).strip() or None

    if not username or not password:
        return jsonify({
            "success": False, "error": "username dan password wajib diisi"
        }), 400
    if len(password) < 6:
        return jsonify({
            "success": False, "error": "password minimal 6 karakter"
        }), 400
    if role not in ("peternak", "petugas_puskeswan"):
        return jsonify({
            "success": False,
            "error": "Registrasi hanya untuk role peternak atau petugas_puskeswan",
        }), 400
    if not daftar_pengguna_baru:
        return jsonify({
            "success": False, "error": "Modul database tidak tersedia"
        }), 503

    if ambil_pengguna and ambil_pengguna(username):
        return jsonify({
            "success": False, "error": "Username sudah terdaftar"
        }), 409

    pengguna = daftar_pengguna_baru(username, password, role, nama, unit_id)
    if not pengguna:
        return jsonify({
            "success": False, "error": "Gagal membuat akun (peran/unit_id tidak valid)"
        }), 400

    profil = None
    if role == "peternak" and simpan_peternak:
        profil = simpan_peternak({
            "user_id": pengguna.get("id"),
            "nama": nama,
            "desa": payload.get("desa"),
            "unit_id": unit_id,
            "jenis_sapi": payload.get("jenis_sapi", "campuran"),
            "jumlah_sapi": payload.get("jumlah_sapi", 0),
        })

    catat_audit(
        "REGISTER",
        {"username": username, "role": role, "unit_id": unit_id},
        username=username,
    )
    return jsonify({
        "success": True,
        "message": "Akun berhasil dibuat",
        "user": {
            "id": pengguna.get("id"),
            "username": pengguna.get("username"),
            "nama": pengguna.get("nama_lengkap"),
            "role": role,
            "unit_id": unit_id,
        },
        "peternak": profil,
    }), 201


@app.route("/api/v1/auth/me", methods=["GET"])
def auth_me():
    """Mengembalikan informasi user yang sedang aktif."""
    user = session.get("user")
    if not user:
        # Default guest view (peternak read-only)
        return jsonify({
            "authenticated": False,
            "user": {
                "username": "guest",
                "role": "peternak",
                "nama": "Tamu (Peternak)",
                "unit_id": None,
                "permissions": ROLE_PERMISSIONS.get("peternak", [])
            }
        })
    return jsonify({"authenticated": True, "user": user})


@app.route("/api/v1/auth/logout", methods=["POST"])
def auth_logout():
    catat_audit("LOGOUT", {"username": user_aktif().get("username")})
    session.clear()
    return jsonify({"success": True, "message": "Logout berhasil, session telah dihapus"})


# =====================================================================
# N8-N11 - PETERNAK, POPULASI, LAPORAN PENYAKIT & VAKSINASI
# =====================================================================

@app.route("/api/v1/peternak/me", methods=["GET"])
def get_peternak_me():
    """Profil peternak milik akun yang sedang login (kontrak frontend Rijal)."""
    user = punya_akses(
        ["peternak", "petugas_puskeswan", "admin", "kepala_dinas", "analis_data"]
    )
    if not user:
        return tolak_akses()
    if not ambil_peternak_by_user:
        return jsonify({
            "success": False, "error": "Modul database tidak tersedia"
        }), 503
    profil = ambil_peternak_by_user(user.get("id"))
    if not profil:
        return jsonify({
            "success": False,
            "error": "Profil peternak belum terdaftar untuk akun ini",
        }), 404
    return jsonify({"success": True, "data": profil})


@app.route("/api/v1/peternak", methods=["GET", "POST", "PUT"])
def manage_peternak():
    """Daftar/tambah/ubah peternak (lengkap dengan desa & jenis sapi)."""
    if request.method == "GET":
        jenis_sapi, err = jenis_sapi_dari_request()
        if err:
            return err
        unit_id = request.args.get("unit_id", "").strip() or None
        data = daftar_peternak(unit_id, jenis_sapi) if daftar_peternak else []
        return jsonify({
            "total": len(data),
            "jenis_sapi": jenis_sapi or "campuran",
            "data": data,
        })

    if request.method == "PUT":
        user = punya_akses(
            ["admin", "petugas_puskeswan", "peternak"], izin="input_populasi"
        )
        if not user:
            return tolak_akses()
        if not update_peternak:
            return jsonify({
                "success": False, "error": "Modul database tidak tersedia"
            }), 503

        payload = request.get_json(silent=True) or {}
        target_id = payload.get("id")
        if user["role"] == "peternak":
            profil = ambil_peternak_by_user(user.get("id")) if ambil_peternak_by_user else None
            if not profil:
                return jsonify({
                    "success": False,
                    "error": "Profil peternak belum terdaftar untuk akun ini",
                }), 404
            target_id = profil.get("id")
            unit_saya = str(user.get("unit_id") or "").strip()
            if payload.get("unit_id") and unit_saya and str(payload["unit_id"]).strip() != unit_saya:
                return tolak_akses()
            payload.pop("unit_id", None)  # peternak tidak boleh memindah unit

        try:
            target_id = int(target_id)
        except (ValueError, TypeError):
            return jsonify({
                "success": False, "error": "id peternak wajib diisi/valid"
            }), 400
        if payload.get("jenis_sapi") is not None:
            payload["jenis_sapi"] = (
                normalisasi_jenis_sapi(payload.get("jenis_sapi")) or "campuran"
            )

        row = update_peternak(target_id, payload)
        if not row:
            return jsonify({
                "success": False,
                "error": f"Peternak {target_id} tidak ditemukan",
            }), 404
        catat_audit(
            "UPDATE_PETERNAK",
            {"id": row.get("id"), "unit_id": row.get("unit_id")},
            username=user.get("username"),
        )
        return jsonify({"success": True, "data": row})

    user = punya_akses(
        ["admin", "petugas_puskeswan", "peternak"], izin="input_populasi"
    )
    if not user:
        return tolak_akses()
    if not simpan_peternak:
        return jsonify({
            "success": False, "error": "Modul database tidak tersedia"
        }), 503

    payload = request.get_json(silent=True) or {}
    if user["role"] == "peternak":
        unit_saya = str(user.get("unit_id") or "").strip()
        if not unit_saya:
            return tolak_akses()
        if payload.get("unit_id") and str(payload["unit_id"]).strip() != unit_saya:
            return tolak_akses()
        payload["unit_id"] = unit_saya
        payload.setdefault("user_id", user.get("id"))
    if not str(payload.get("nama") or "").strip():
        return jsonify({"success": False, "error": "nama peternak wajib diisi"}), 400
    if payload.get("jenis_sapi") is not None:
        payload["jenis_sapi"] = (
            normalisasi_jenis_sapi(payload.get("jenis_sapi")) or "campuran"
        )

    row = simpan_peternak(payload)
    if not row:
        return jsonify({
            "success": False, "error": "Gagal menyimpan peternak (unit_id tidak valid)"
        }), 400
    catat_audit(
        "TAMBAH_PETERNAK",
        {"id": row.get("id"), "unit_id": row.get("unit_id")},
        username=user.get("username"),
    )
    return jsonify({"success": True, "data": row}), 201


@app.route("/api/v1/peternak/populasi", methods=["GET", "POST"])
def manage_populasi_peternak():
    """Input & baca populasi sapi per kecamatan (perah / potong)."""
    if request.method == "GET":
        periode = request.args.get("periode", "2026-11").strip()
        jenis_sapi, err = jenis_sapi_dari_request()
        if err:
            return err
        data = daftar_populasi(periode) if daftar_populasi else []
        if jenis_sapi:
            for r in data:
                r["jenis_sapi"] = jenis_sapi
                r["populasi_sapi"] = int(r.get(f"sapi_{jenis_sapi}") or 0)
        return jsonify({
            "periode": periode,
            "jenis_sapi": jenis_sapi or "campuran",
            "total": len(data),
            "data": data,
        })

    user = punya_akses(
        ["admin", "petugas_puskeswan", "peternak"], izin="input_populasi"
    )
    if not user:
        return tolak_akses()
    if not simpan_populasi_jenis:
        return jsonify({
            "success": False, "error": "Modul database tidak tersedia"
        }), 503

    payload = request.get_json(silent=True) or {}
    unit_id = str(payload.get("unit_id") or user.get("unit_id") or "").strip()
    if user["role"] == "peternak":
        unit_saya = str(user.get("unit_id") or "").strip()
        if not unit_saya or (unit_id and unit_id != unit_saya):
            return tolak_akses()
        unit_id = unit_saya
    jenis_sapi = normalisasi_jenis_sapi(payload.get("jenis_sapi"))
    if not unit_id or not jenis_sapi:
        return jsonify({
            "success": False,
            "error": "unit_id dan jenis_sapi (potong|perah) wajib diisi",
        }), 400
    try:
        jumlah_sapi = max(0, int(payload.get("jumlah_sapi") or 0))
    except (ValueError, TypeError):
        return jsonify({"success": False, "error": "jumlah_sapi harus angka"}), 400

    periode = str(payload.get("periode") or datetime.now().strftime("%Y-%m")).strip()
    row = simpan_populasi_jenis(unit_id, periode, jenis_sapi, jumlah_sapi)
    if not row:
        return jsonify({
            "success": False, "error": "Gagal menyimpan populasi (unit_id tidak valid)"
        }), 400
    catat_audit(
        "INPUT_POPULASI",
        {"unit_id": unit_id, "jenis_sapi": jenis_sapi, "jumlah_sapi": jumlah_sapi},
        username=user.get("username"),
    )
    return jsonify({"success": True, "data": row}), 201


@app.route("/api/v1/laporan-penyakit", methods=["GET", "POST"])
def manage_laporan_penyakit():
    """Daftar/kirim laporan sapi sakit (status awal: Diajukan)."""
    if request.method == "GET":
        unit_id = request.args.get("unit_id", "").strip() or None
        status = request.args.get("status", "").strip() or None
        data = daftar_laporan_penyakit(unit_id, status) if daftar_laporan_penyakit else []
        return jsonify({"total": len(data), "data": data})

    user = punya_akses(
        ["peternak", "petugas_puskeswan", "admin"], izin="lapor_penyakit"
    )
    if not user:
        return tolak_akses()
    if not simpan_laporan_penyakit:
        return jsonify({
            "success": False, "error": "Modul database tidak tersedia"
        }), 503

    payload = request.get_json(silent=True) or {}

    # Alias payload frontend Rijal: jumlah_terinfeksi -> jumlah_sapi_sakit
    if payload.get("jumlah_sapi_sakit") in (None, "") and payload.get("jumlah_terinfeksi") not in (None, ""):
        payload["jumlah_sapi_sakit"] = payload.get("jumlah_terinfeksi")

    peternak_id = payload.get("peternak_id")
    if not peternak_id and user["role"] == "peternak":
        profil = ambil_peternak_by_user(user.get("id")) if ambil_peternak_by_user else None
        if not profil and simpan_peternak:
            # Akun peternak lama belum punya profil: buat otomatis agar bisa melapor
            profil = simpan_peternak({
                "user_id": user.get("id"),
                "nama": user.get("nama") or user.get("username"),
                "desa": payload.get("desa"),
                "unit_id": user.get("unit_id"),
                "jenis_sapi": payload.get("jenis_sapi", "campuran"),
                "jumlah_sapi": 0,
            })
        peternak_id = profil.get("id") if profil else None
        if not payload.get("unit_id") and profil:
            payload["unit_id"] = profil.get("unit_id")
    try:
        peternak_id = int(peternak_id)
    except (ValueError, TypeError):
        return jsonify({
            "success": False, "error": "peternak_id wajib diisi/valid"
        }), 400

    unit_id = str(payload.get("unit_id") or user.get("unit_id") or "").strip()
    if user["role"] == "peternak":
        unit_saya = str(user.get("unit_id") or "").strip()
        if not unit_saya or (unit_id and unit_id != unit_saya):
            return tolak_akses()
        unit_id = unit_saya
    if not unit_id:
        return jsonify({"success": False, "error": "unit_id wajib diisi"}), 400

    tanggal = str(payload.get("tanggal") or datetime.now().strftime("%Y-%m-%d"))
    try:
        jumlah_sakit = max(0, int(payload.get("jumlah_sapi_sakit") or 0))
    except (ValueError, TypeError):
        return jsonify({
            "success": False, "error": "jumlah_sapi_sakit harus angka"
        }), 400

    jenis_sapi_laporan = normalisasi_jenis_sapi(payload.get("jenis_sapi")) or "campuran"
    row = simpan_laporan_penyakit(
        peternak_id, unit_id, tanggal, jumlah_sakit, user.get("username") or "",
        jenis_sapi_laporan,
        str(payload.get("gejala") or ""),
        str(payload.get("catatan") or ""),
    )
    if not row:
        return jsonify({
            "success": False,
            "error": "Gagal menyimpan laporan (peternak_id/unit_id tidak valid)",
        }), 400
    catat_audit(
        "LAPOR_PENYAKIT",
        {"id": row.get("id"), "unit_id": unit_id},
        username=user.get("username"),
    )
    return jsonify({"success": True, "data": row}), 201


@app.route(
    "/api/v1/laporan-penyakit/<int:laporan_id>/verifikasi", methods=["POST"]
)
def verifikasi_laporan_endpoint(laporan_id):
    """Verifikasi/tolak laporan penyakit — khusus petugas puskeswan."""
    user = punya_akses(
        ["petugas_puskeswan", "admin", "kepala_dinas"],
        izin="verifikasi_laporan",
    )
    if not user:
        return tolak_akses()
    if not verifikasi_laporan_penyakit:
        return jsonify({
            "success": False, "error": "Modul database tidak tersedia"
        }), 503

    payload = request.get_json(silent=True) or {}
    status = str(payload.get("status") or "Diverifikasi").strip()
    if status not in ("Diverifikasi", "Ditolak"):
        return jsonify({
            "success": False,
            "error": "status harus 'Diverifikasi' atau 'Ditolak'",
        }), 400

    row = verifikasi_laporan_penyakit(
        laporan_id, status, user.get("username") or ""
    )
    if not row:
        return jsonify({
            "success": False, "error": f"Laporan {laporan_id} tidak ditemukan"
        }), 404
    catat_audit(
        "VERIFIKASI_LAPORAN",
        {"id": laporan_id, "status": status},
        username=user.get("username"),
    )
    return jsonify({"success": True, "data": row})


@app.route("/api/v1/vaksinasi", methods=["GET", "POST"])
def manage_vaksinasi():
    """Daftar/kirim laporan vaksinasi (jenis sapi + jenis vaksin)."""
    if request.method == "GET":
        unit_id = request.args.get("unit_id", "").strip() or None
        periode = request.args.get("periode", "").strip() or None
        data = daftar_vaksinasi(unit_id, periode) if daftar_vaksinasi else []
        return jsonify({"total": len(data), "data": data})

    user = punya_akses(
        ["petugas_puskeswan", "admin"], izin="lapor_vaksinasi"
    )
    if not user:
        return tolak_akses()
    if not simpan_vaksinasi_laporan:
        return jsonify({
            "success": False, "error": "Modul database tidak tersedia"
        }), 503

    payload = request.get_json(silent=True) or {}
    unit_id = str(payload.get("unit_id") or user.get("unit_id") or "").strip()
    if not unit_id:
        return jsonify({"success": False, "error": "unit_id wajib diisi"}), 400

    # Alias payload frontend Rijal: tanggal (YYYY-MM-DD) -> periode (YYYY-MM)
    periode_mentah = payload.get("periode") or payload.get("tanggal")
    if not periode_mentah:
        periode = datetime.now().strftime("%Y-%m")
    else:
        periode = str(periode_mentah).strip()[:7]
        if len(periode) != 7 or periode[4] != "-":
            return jsonify({
                "success": False,
                "error": "periode harus format YYYY-MM (atau kirim tanggal YYYY-MM-DD)",
            }), 400

    jenis_sapi_mentah = payload.get("jenis_sapi")
    if jenis_sapi_mentah in (None, "") or str(jenis_sapi_mentah).strip().lower() == "campuran":
        jenis_sapi = "campuran"
    else:
        jenis_sapi = normalisasi_jenis_sapi(jenis_sapi_mentah)
        if not jenis_sapi:
            return jsonify({
                "success": False,
                "error": "jenis_sapi harus potong|perah|campuran",
            }), 400
    jenis_vaksin = str(payload.get("jenis_vaksin") or "Aftopor").strip()

    # Alias payload frontend Rijal: dosis -> jumlah_tervaksin
    jumlah_mentah = payload.get("jumlah_tervaksin")
    if jumlah_mentah in (None, ""):
        jumlah_mentah = payload.get("dosis")
    try:
        jumlah = max(0, int(jumlah_mentah or 0))
        cakupan = float(payload.get("cakupan_vaksin_pct") or 0)
    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "error": "jumlah_tervaksin (atau dosis) dan cakupan_vaksin_pct harus angka",
        }), 400

    row = simpan_vaksinasi_laporan(
        unit_id, periode, jumlah, jenis_sapi, jenis_vaksin, cakupan, user.get("id")
    )
    if not row:
        return jsonify({
            "success": False, "error": "Gagal menyimpan laporan vaksinasi"
        }), 400
    catat_audit(
        "LAPOR_VAKSINASI",
        {"id": row.get("id"), "unit_id": unit_id, "jenis_sapi": jenis_sapi},
        username=user.get("username"),
    )
    return jsonify({"success": True, "data": row}), 201


# =====================================================================
# TAHAP 2 / NOMOR 3 - SIMULASI WHAT-IF & EKSPOR LAPORAN
# =====================================================================

@app.route("/api/v1/simulasi/what-if", methods=["POST"])
def simulasi_what_if_endpoint():
    """
    Simulasi "what-if" tanpa menulis ke database.
    Contoh body:
      {"unit_id": "33.09.03", "periode": "2026-11",
       "perubahan": {"cakupan_vaksin_pct": 20, "kasus_pmk": -10}}
    """
    user = punya_akses(["kepala_dinas", "admin", "analis_data", "petugas_puskeswan"])
    if not user:
        return tolak_akses()
    if not (HAS_AI_MODULE and HAS_MCDM_MODULE):
        return jsonify({"success": False, "error": "Modul AI/MCDM tidak tersedia"}), 503

    payload = request.get_json(silent=True) or {}
    unit_id = payload.get("unit_id")
    periode = payload.get("periode")
    perubahan = payload.get("perubahan") or payload.get("changes") or {}

    if not unit_id or not periode:
        return jsonify({"success": False, "error": "unit_id dan periode wajib diisi"}), 400
    if not isinstance(perubahan, dict) or not perubahan:
        return jsonify({"success": False, "error": "perubahan harus berisi minimal satu pasangan kolom: delta"}), 400

    baris = cari_baris_dataset(unit_id, periode)
    if not baris:
        return jsonify({"success": False, "error": f"Data {unit_id} periode {periode} tidak ditemukan"}), 404

    def ke_numeric(row):
        out = {}
        for k, v in row.items():
            try:
                out[k] = float(v)
            except (ValueError, TypeError):
                out[k] = v
        return out

    # Batas normalisasi SAW diambil dari seluruh kecamatan pada periode sama
    referensi = []
    if DATASET_PATH.exists():
        with open(DATASET_PATH, mode="r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if str(row.get("periode", "")).strip() == str(periode).strip():
                    referensi.append(ke_numeric(row))

    df_baris = pd.DataFrame([ke_numeric(baris)])
    df_ref = pd.DataFrame(referensi) if referensi else df_baris
    if get_ai_engine is None:
        return jsonify({"success": False, "error": "Modul AI tidak tersedia"}), 503
    model, _ = get_ai_engine()
    if model is None:
        return jsonify({"success": False, "error": "Model AI belum tersedia"}), 503

    alpha = float(payload.get("alpha", 0.6))
    mode = str(payload.get("mode", "expected"))

    # Bobot kriteria dari tabel `kriteria` (diubah admin via PUT /kriteria).
    bobot_kriteria = None
    if ambil_kriteria:
        bobot_kriteria = {
            k["kolom"]: k["bobot"] for k in ambil_kriteria() if k.get("kolom")
        }

    hasil = mcdm.simulasi_what_if(
        df_baris, model, FEATURE_COLS, perubahan,
        alpha=alpha, mode=mode, reference=df_ref, bobot=bobot_kriteria,
    )

    if hasil["kelas_berubah"]:
        rekomendasi = (
            f"Simulasi mengubah zona {hasil['sebelum']['kelas_zona']} menjadi "
            f"{hasil['sesudah']['kelas_zona']}. "
            + ("Pertimbangkan penyesuaian alokasi vaksin/intervensi."
               if hasil["delta_skor_komposit"] < 0 else
               "Perlu pengetatan pengawasan lalu lintas ternak.")
        )
    else:
        rekomendasi = (
            f"Zona tetap {hasil['sesudah']['kelas_zona']}; "
            "perubahan belum cukup menggeser ambang kelas."
        )

    catat_audit("SIMULASI_WHATIF", {
        "unit_id": unit_id,
        "periode": periode,
        "perubahan": perubahan,
        "kelas_sebelum": hasil["sebelum"]["kelas_zona"],
        "kelas_sesudah": hasil["sesudah"]["kelas_zona"],
    })
    return jsonify({
        "success": True,
        "unit_id": unit_id,
        "periode": periode,
        "alpha": alpha,
        "mode": mode,
        **hasil,
        "rekomendasi": rekomendasi,
    })


def _baris_laporan(periode: str):
    """Baris laporan ekspor: data Tahap 1 + kelas final + skor AI/XAI."""
    pmk_data, source = load_pmk_data(periode)
    rows = []
    for key, rec in pmk_data.items():
        if "." not in str(key):
            continue
        skor, kelas = finalisasi_kelas(rec, source)
        ai = predict_and_explain(rec) if HAS_AI_MODULE else None
        rows.append({
            "periode": periode,
            "unit_id": rec.get("kode_kec", key),
            "kecamatan": rec.get("kecamatan", ""),
            "populasi_sapi": rec.get("populasi_sapi", 0),
            "kasus_pmk": rec.get("kasus_pmk", 0),
            "cakupan_vaksin_pct": rec.get("cakupan_vaksin_pct", 0),
            "skor_komposit": skor,
            "kelas_zona": kelas,
            "skor_ai": (ai or {}).get("risk_score", ""),
            "probabilitas_ai": (ai or {}).get("probabilitas", ""),
            "faktor_penjelas_xai": (ai or {}).get("xai_summary", rec.get("faktor_penjelas_xai", "")),
            "sumber_data": source,
        })
    return rows


def _unduh(konten, mimetype, nama_file):
    return Response(
        konten,
        mimetype=mimetype,
        headers={"Content-Disposition": f'attachment; filename="{nama_file}"'},
    )


def _izin_ekspor():
    return punya_akses(["kepala_dinas", "admin", "analis_data"], izin="export_dataset")


@app.route("/api/v1/ekspor/csv", methods=["GET"])
def ekspor_csv():
    user = _izin_ekspor()
    if not user:
        return tolak_akses()
    periode = request.args.get("periode", "2026-11")
    rows = _baris_laporan(periode)
    if not rows:
        return jsonify({"success": False, "error": "Tidak ada data untuk diekspor"}), 404

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    catat_audit("EKSPOR_CSV", {"periode": periode, "jumlah_baris": len(rows)})
    return _unduh(buf.getvalue(), "text/csv", f"zonasi_pmk_{periode}.csv")


@app.route("/api/v1/ekspor/excel", methods=["GET"])
def ekspor_excel():
    user = _izin_ekspor()
    if not user:
        return tolak_akses()
    periode = request.args.get("periode", "2026-11")
    rows = _baris_laporan(periode)
    if not rows:
        return jsonify({"success": False, "error": "Tidak ada data untuk diekspor"}), 404

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame(rows).to_excel(writer, index=False, sheet_name="Zonasi PMK")
    catat_audit("EKSPOR_EXCEL", {"periode": periode, "jumlah_baris": len(rows)})
    return _unduh(
        buf.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        f"zonasi_pmk_{periode}.xlsx",
    )


@app.route("/api/v1/ekspor/geojson", methods=["GET"])
def ekspor_geojson():
    user = _izin_ekspor()
    if not user:
        return tolak_akses()
    zonasi_res = get_zonasi_v1()
    if isinstance(zonasi_res, tuple):
        return zonasi_res
    payload = zonasi_res.get_json()
    catat_audit("EKSPOR_GEOJSON", {
        "periode": request.args.get("periode", "2026-11"),
        "jumlah_fitur": len(payload.get("features", [])),
    })
    return _unduh(
        json.dumps(payload, ensure_ascii=False),
        "application/geo+json",
        f"zonasi_pmk_{request.args.get('periode', '2026-11')}.geojson",
    )


# =====================================================================
# TAHAP 2 LANJUTAN - REKOMENDASI, PENGGUNA, KRITERIA & MODEL INFO/XAI
# =====================================================================

def daftar_periode_dataset():
    """Daftar periode YYYY-MM yang tersedia, terurut menaik."""
    periodes = []
    if DATASET_PATH.exists():
        with open(DATASET_PATH, mode="r", encoding="utf-8") as f:
            periodes = sorted({
                row["periode"].strip()
                for row in csv.DictReader(f)
                if row.get("periode", "").strip()
            })
    if not periodes:
        periodes = [
            f"{th}-{bl:02d}"
            for th in range(2024, 2027)
            for bl in range(1, 13)
        ]
    return periodes


def cr_bawaan():
    """CR AHP bawaan (tidak dihitung ulang saat admin mengubah bobot)."""
    laporan = BASE_DIR / "src" / "models" / "mcdm_report.json"
    if laporan.exists():
        try:
            with open(laporan, mode="r", encoding="utf-8") as f:
                return float(json.load(f)["ahp"]["CR"])
        except Exception:
            pass
    try:
        return float(mcdm.ahp_weights()[1]["CR"])
    except Exception:
        return 0.000495


def bobot_ahp_bawaan():
    laporan = BASE_DIR / "src" / "models" / "mcdm_report.json"
    try:
        with open(laporan, mode="r", encoding="utf-8") as f:
            return json.load(f)["ahp"]["bobot"]
    except Exception:
        try:
            return {
                k: float(v) for k, v in mcdm.ahp_weights()[1]["bobot"].items()
            }
        except Exception:
            return {}


def kriteria_payload():
    data = ambil_kriteria() if ambil_kriteria else []
    total = round(sum(float(k.get("bobot") or 0) for k in data), 6)
    return {
        "data": data,
        "total_bobot": total,
        "cr": cr_bawaan(),
        "keterangan": (
            "Penyesuaian bobot berbasis AHP (geometric mean); "
            "CR bawaan tidak dihitung ulang."
        ),
    }


def model_info_fallback():
    path = BASE_DIR / "src" / "models" / "evaluation_metrics.json"
    try:
        with open(path, mode="r", encoding="utf-8") as f:
            meta = json.load(f)
        best = meta.get("best_model") or {}
        return {
            "versi": best.get("versi") or meta.get("versi") or "v2.0.0",
            "versi_model": best.get("versi") or meta.get("versi") or "v2.0.0",
            "algoritma": best.get("algoritma", "Model AI"),
            "kode": best.get("kode"),
            "tanggal": meta.get("tanggal"),
            "metrik": next(
                (
                    {k: m.get(k) for k in (
                        "akurasi", "f1_macro", "auc_roc", "cohen_kappa",
                        "brier_score", "morans_i",
                    )}
                    for m in meta.get("model_comparison", [])
                    if m.get("kode") == best.get("kode")
                ),
                {},
            ),
            "perbandingan_model": meta.get("model_comparison", []),
            "spatial_cv": meta.get("spatial_cv", {}),
            "kelas": list(ZONA_4),
            "fitur": meta.get("features", []),
            "feature_labels": meta.get("feature_labels", {}),
            "real_data": bool(meta.get("real_data", False)),
            "data_source": meta.get("data_source"),
            "catatan": meta.get("catatan", ""),
            "registry_status": meta.get("registry_status"),
            "shap": meta.get("shap", {}),
        }
    except Exception:
        return {"versi": "v2.0.0", "versi_model": "v2.0.0", "metrik": {}}


@app.route("/api/v1/rekomendasi", methods=["GET"])
def get_rekomendasi_v1():
    """Rekomendasi intervensi satu kecamatan (kontrak frontend Rijal)."""
    unit_id = request.args.get("unit_id", "").strip()
    periode = request.args.get("periode", "").strip()
    if not unit_id or not periode:
        return jsonify({
            "success": False, "error": "unit_id dan periode wajib diisi"
        }), 400
    if not HAS_REKOMENDASI_MODULE:
        return jsonify({
            "success": False, "error": "Modul rekomendasi tidak tersedia"
        }), 503

    baris = cari_baris_dataset(unit_id, periode)
    pmk_data, source = load_pmk_data(periode)
    matched = pmk_data.get(unit_id) or pmk_data.get(unit_id.lower())
    if matched is None:
        for key, rec in pmk_data.items():
            if "." in str(key) and str(rec.get("kecamatan", "")).strip().lower() == unit_id.lower():
                matched = rec
                break
    if matched is None and baris is None:
        return jsonify({
            "success": False,
            "error": f"Data {unit_id} periode {periode} tidak ditemukan",
        }), 404

    rec = dict(matched or baris or {})
    if baris:
        for k, v in baris.items():
            if rec.get(k) in (None, "", 0) and v not in (None, ""):
                rec[k] = v
        if not dari_postgres(source):
            try:
                rec["risk_score"] = float(baris.get("skor_komposit") or 0)
            except (ValueError, TypeError):
                pass
            rec["risk_level"] = baris.get("kelas_zona") or rec.get("risk_level")

    nama = rec.get("kecamatan") or (baris or {}).get("kecamatan") or unit_id
    _, kelas = finalisasi_kelas(rec, source)
    if kelas not in ZONA_4 and baris:
        kelas = baris.get("kelas_zona") or "Rendah"

    # Prediksi AI + SHAP untuk faktor dominan & probabilitas
    payload_ai = {**rec, "unit_id": unit_id, "periode": periode}
    ai = None
    if HAS_AI_MODULE and predict_and_explain:
        try:
            ai = predict_and_explain(payload_ai)
        except Exception as exc:
            print(f"[WARNING] Prediksi rekomendasi gagal: {exc}")

    skor, _ = finalisasi_kelas(rec, source)
    probabilitas = float((ai or {}).get("probabilitas", skor) or 0.0)
    kontribusi = (ai or {}).get("shap_contributions") or []

    label_fitur = {}
    try:
        from models.predict import FEATURE_LABELS
        label_fitur = FEATURE_LABELS
    except ImportError:
        pass

    # CI 95% probabilitas model: bootstrap deterministik, fallback Brier/SE
    ci = None
    if interval_probabilitas and ai and ai.get("kelas") in ZONA_4:
        try:
            ci = interval_probabilitas(payload_ai, ZONA_4.index(ai["kelas"]))
        except Exception:
            ci = None
    if not ci:
        brier = 0.1173
        if info_model_ringkas:
            try:
                metrik = (info_model_ringkas() or {}).get("metrik") or {}
                brier = float(metrik.get("brier_score") or brier)
            except Exception:
                pass
        se = np.sqrt(max(brier, 0.0)) / np.sqrt(22.0)
        rendah = max(0.0, probabilitas - 1.96 * se)
        tinggi = min(1.0, probabilitas + 1.96 * se)
        ci = f"{rendah:.2f}\u2013{tinggi:.2f}"

    # Tren zona dibanding bulan sebelumnya
    periodes = daftar_periode_dataset()
    try:
        idx = periodes.index(periode)
    except ValueError:
        idx = len(periodes) - 1
    sebelumnya = periodes[idx - 1] if idx > 0 else None
    baris_sebelum = cari_baris_dataset(unit_id, sebelumnya) if sebelumnya else None
    kelas_sebelum = (baris_sebelum or {}).get("kelas_zona")

    # Status tindak lanjut dari tabel kasus (fallback: dataset)
    kasus_info = None
    if ambil_kasus_unit_periode:
        kasus_info = ambil_kasus_unit_periode(unit_id, periode)
    jumlah_kasus = 0
    ada_konfirmasi = False
    if kasus_info and kasus_info.get("jumlah_baris"):
        jumlah_kasus = int(kasus_info.get("jumlah_kasus") or 0)
        ada_konfirmasi = bool(kasus_info.get("ada_konfirmasi"))
    else:
        baris_kasus = []
        if DATASET_PATH.exists():
            with open(DATASET_PATH, mode="r", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    if (str(row.get("unit_id", "")).strip() == unit_id
                            and str(row.get("periode", "")).strip() == periode):
                        baris_kasus.append(row)
        jumlah_kasus = sum(int(r.get("jumlah_terinfeksi") or 0) for r in baris_kasus)
        ada_konfirmasi = any(
            str(r.get("status_konfirmasi", "")).strip().lower() == "konfirmasi"
            for r in baris_kasus
        )

    cakupan_vaksin = (
        rec.get("cakupan_vaksin_pct")
        or (baris or {}).get("cakupan_vaksin_pct")
        or 0
    )
    status_vaksin = status_vaksinasi(cakupan_vaksin)

    versi_model = "v2.0.0-logreg"
    if info_model_ringkas:
        try:
            versi_model = (info_model_ringkas() or {}).get("versi_model") or versi_model
        except Exception:
            pass

    return jsonify({
        "identitas_wilayah": format_identitas_wilayah(
            nama,
            rec.get("populasi_sapi") or (baris or {}).get("populasi_sapi"),
            rec.get("cakupan_vaksin_pct") or (baris or {}).get("cakupan_vaksin_pct"),
        ),
        "tren_zona": format_tren_zona(kelas, kelas_sebelum),
        "faktor_dominan": format_faktor_dominan(
            kontribusi, bobot_ahp_bawaan(), label_fitur
        ),
        "rekomendasi_prioritas": butir_rekomendasi(kelas),
        "dasar_aturan": DASAR_ATURAN,
        "probabilitas": round(probabilitas, 2),
        "interval_kepercayaan": ci,
        "kualitas_data": kualitas_data(baris or rec),
        "tanggal_pembaruan": periode,
        "versi_model": versi_model,
        "status_tindak_lanjut": status_tindak_lanjut(jumlah_kasus, ada_konfirmasi),
        "status_vaksinasi": status_vaksin,
        "cakupan_vaksin_pct": round(float(cakupan_vaksin or 0), 1),
    })


@app.route("/api/v1/pengguna", methods=["GET", "PUT"])
def manage_pengguna_v1():
    """Manajemen pengguna (admin only). PUT terima { data: [...] }."""
    user = punya_akses(["admin"])
    if not user:
        return tolak_akses()

    if request.method == "PUT":
        payload = request.get_json(silent=True) or {}
        data = payload.get("data")
        if not isinstance(data, list):
            return jsonify({
                "success": False,
                "error": "Body harus berupa { data: [...] }",
            }), 400

        roles_valid = sorted(ROLE_PERMISSIONS.keys())
        bersih = []
        for item in data:
            if not isinstance(item, dict):
                continue
            username = str(item.get("username") or "").strip()
            role = str(item.get("role") or "").strip().lower()
            if not username or role not in ROLE_PERMISSIONS:
                return jsonify({
                    "success": False,
                    "error": (
                        "Username wajib dan role harus salah satu dari: "
                        + ", ".join(roles_valid)
                    ),
                }), 400
            bersih.append(item)

        if not (ambil_semua_pengguna and simpan_pengguna_batch):
            return jsonify({
                "success": False, "error": "Modul database tidak tersedia"
            }), 503

        hasil = simpan_pengguna_batch(bersih, user.get("username"))
        catat_audit("UPDATE_PENGGUNA", {
            "jumlah_dikirim": len(bersih),
            "jumlah_tersimpan": len(hasil or []),
            "oleh": user.get("username"),
        })
        return jsonify({
            "success": True,
            "total": len(hasil or []),
            "data": hasil or [],
        })

    data = ambil_semua_pengguna() if ambil_semua_pengguna else []
    return jsonify({"total": len(data), "data": data})


@app.route("/api/v1/kriteria", methods=["GET", "PUT"])
def manage_kriteria_v1():
    """Bobot kriteria AHP/SAW (admin only). PUT terima { bobot: {C1: ...} }."""
    user = punya_akses(["admin"])
    if not user:
        return tolak_akses()

    if request.method == "PUT":
        payload = request.get_json(silent=True) or {}
        bobot = payload.get("bobot")
        if not isinstance(bobot, dict):
            return jsonify({
                "success": False,
                "error": "Body harus berupa { bobot: { C1: 0.41, ... } }",
            }), 400
        if not (mcdm and ambil_kriteria and simpan_kriteria_bobot):
            return jsonify({
                "success": False, "error": "Modul kriteria tidak tersedia"
            }), 503

        norm = mcdm.normalisasi_bobot(bobot)
        if not norm:
            return jsonify({
                "success": False,
                "error": "Tidak ada bobot yang dikenali (pakai C1..C5 atau nama kolom)",
            }), 400

        gabung = {
            k["kolom"]: float(k.get("bobot") or 0)
            for k in ambil_kriteria()
            if k.get("kolom")
        }
        gabung.update(norm)
        total = round(sum(gabung.values()), 6)
        if abs(total - 1.0) > 0.01:
            return jsonify({
                "success": False,
                "error": f"Jumlah bobot harus 1.0 (diterima {total})",
            }), 400

        simpan_kriteria_bobot(norm)
        catat_audit("UPDATE_KRITERIA", {
            "bobot": norm, "total_bobot": total, "oleh": user.get("username")
        })
        respons = kriteria_payload()
        respons["success"] = True
        return jsonify(respons)

    return jsonify(kriteria_payload())


@app.route("/api/v1/model/info", methods=["GET"])
def model_info_v1():
    """Informasi model aktif (analis_data / admin)."""
    user = punya_akses(["analis_data", "admin"])
    if not user:
        return tolak_akses()
    if info_model_ringkas:
        return jsonify(info_model_ringkas())
    return jsonify(model_info_fallback())


@app.route("/api/v1/model/xai/global", methods=["GET"])
def model_xai_global_v1():
    """Kontribusi fitur global (analis_data / admin)."""
    user = punya_akses(["analis_data", "admin"])
    if not user:
        return tolak_akses()
    if not global_xai_ringkas:
        return jsonify({
            "success": False, "error": "Modul XAI global tidak tersedia"
        }), 503
    return jsonify(global_xai_ringkas())


if __name__ == "__main__":
    app.run(debug=True, port=5000)
