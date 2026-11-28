import csv
import io
import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
from flask import Flask, Response, jsonify, render_template, request, session

# Pastikan folder src dikenali oleh resolver Python
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

try:
    from database import (
        ambil_kasus, ambil_pengguna, catat_log_audit,
        fetch_pmk_records, fetch_zonasi_geojson_postgis, init_database,
        simpan_kasus, verifikasi_kasus,
    )
    HAS_DB_MODULE = True
except ImportError:
    HAS_DB_MODULE = False
    ambil_kasus = ambil_pengguna = catat_log_audit = None
    simpan_kasus = verifikasi_kasus = None

try:
    from models.predict import FEATURE_COLS, get_ai_engine, predict_and_explain
    HAS_AI_MODULE = True
except ImportError:
    HAS_AI_MODULE = False
    get_ai_engine = None
    FEATURE_COLS = []

try:
    import mcdm
    HAS_MCDM_MODULE = True
except ImportError:
    HAS_MCDM_MODULE = False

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


def catat_audit(aksi: str, rincian: dict = None):
    """Tulis log_audit untuk aksi pengguna yang sedang aktif (best-effort)."""
    if not catat_log_audit:
        return
    user = session.get("user") or {}
    catat_log_audit(
        aksi,
        rincian or {},
        user.get("username"),
        request.remote_addr,
    )


def user_aktif() -> dict:
    return session.get("user") or {}


def punya_akses(peran_diizinkan, izin: str = None):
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
    return render_template("index.html")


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
    Mendukung query parameter: ?periode=YYYY-MM
    """
    periode = request.args.get("periode", "2026-11")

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
                "faktor_penjelas_xai": "Data historis belum tersedia."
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

    # Bungkus dengan metadata resmi
    response_payload = {
        "type": "FeatureCollection",
        "metadata": {
            "periode": periode,
            "total_unit": len(geojson.get("features", [])),
            "jenis_unit": "kecamatan",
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
    pmk_data, _ = load_pmk_data()
    unique_records = [v for k, v in pmk_data.items() if "." in str(k)]
    
    wilayah_list = []
    for r in sorted(unique_records, key=lambda x: x["kode_kec"]):
        wilayah_list.append({
            "unit_id": r["kode_kec"],
            "nama": r["kecamatan"],
            "jenis_unit": "kecamatan"
        })
    return jsonify({
        "total": len(wilayah_list),
        "jenis_unit": "kecamatan",
        "data": wilayah_list
    })


@app.route("/api/v1/summary", methods=["GET"])
def get_summary_v1():
    """Ringkasan statistik Kabupaten Boyolali dengan distribusi 4 Zona."""
    periode = request.args.get("periode", "2026-11")
    pmk_data, source = load_pmk_data(periode)
    unique_records = [v for k, v in pmk_data.items() if "." in str(k)]

    total_populasi = sum(int(r.get("populasi_sapi", 0)) for r in unique_records)
    total_kasus = sum(int(r.get("kasus_pmk", 0)) for r in unique_records)
    avg_vaksin = sum(float(r.get("cakupan_vaksin_pct", 0)) for r in unique_records) / (len(unique_records) or 1)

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
    "kepala_dinas": ["view_all", "view_peta", "view_rekomendasi", "approve_rekomendasi", "view_summary"],
    "admin": ["view_all", "manage_data", "manage_users", "input_kasus", "view_peta", "view_rekomendasi"],
    "petugas_puskeswan": ["view_assigned", "input_kasus", "view_peta", "view_rekomendasi"],
    "analis_data": ["view_all", "export_dataset", "train_model", "view_peta"],
    "peternak": ["view_summary", "view_peta_ringkas"]
}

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
    """Autentikasi role-based sederhana (RBAC 5 Role). Set cookie session otomatis."""
    payload = request.get_json(silent=True) or {}
    role = (payload.get("role") or "").lower().strip()
    username = payload.get("username", role)
    unit_id = payload.get("unit_id", "33.09.01" if role in ["petugas_puskeswan", "peternak"] else None)

    roles_valid = [
        "kepala_dinas",
        "admin",
        "petugas_puskeswan",
        "analis_data",
        "peternak"
    ]

    # Cek pengguna di PostGIS; jika tidak ada, pakai mode demo peran
    db_user = None
    mode = "demo"
    if ambil_pengguna:
        db_user = ambil_pengguna(str(username))
        if db_user:
            mode = "database"
            role = str(db_user.get("peran") or role).lower().strip()
            unit_id = db_user.get("unit_id") or unit_id
            nama = db_user.get("nama_lengkap") or str(username)
        else:
            nama = str(username).replace("_", " ").title()
    else:
        nama = str(username).replace("_", " ").title()

    if role not in roles_valid:
        return jsonify({
            "success": False,
            "error": f"Role '{role}' tidak valid. Pilihan: {', '.join(roles_valid)}"
        }), 400

    user_info = {
        "id": (db_user or {}).get("id"),
        "username": username,
        "role": role,
        "nama": nama,
        "unit_id": unit_id,
        "mode": mode,
        "permissions": ROLE_PERMISSIONS.get(role, [])
    }
    session["user"] = user_info
    catat_audit("LOGIN", {"username": username, "role": role, "mode": mode})
    return jsonify({
        "success": True,
        "message": f"Login berhasil sebagai {role} ({mode})",
        "user": user_info
    })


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
    model, _ = get_ai_engine()
    if model is None:
        return jsonify({"success": False, "error": "Model AI belum tersedia"}), 503

    alpha = float(payload.get("alpha", 0.6))
    mode = str(payload.get("mode", "expected"))
    hasil = mcdm.simulasi_what_if(
        df_baris, model, FEATURE_COLS, perubahan,
        alpha=alpha, mode=mode, reference=df_ref,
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
    payload = get_zonasi_v1().get_json()
    catat_audit("EKSPOR_GEOJSON", {
        "periode": request.args.get("periode", "2026-11"),
        "jumlah_fitur": len(payload.get("features", [])),
    })
    return _unduh(
        json.dumps(payload, ensure_ascii=False),
        "application/geo+json",
        f"zonasi_pmk_{request.args.get('periode', '2026-11')}.geojson",
    )


if __name__ == "__main__":
    app.run(debug=True, port=5000)
