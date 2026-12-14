"""
Modul Database Spasial PostGIS SDSS PMK Boyolali
Struktur 17 Entitas Relasional & Spasial (Lampiran B Tabel 22 Dokumen Cetak Biru)

Entitas yang Dikelola:
1. peran (RBAC 5 Role)
2. pengguna (Aktor sistem terintegrasi)
3. log_audit (Jejak audit keamanan & transaksi)
4. wilayah (Poligon spasial geom 22 Kecamatan Boyolali, SRID 4326)
5. grid (Unit pemodelan spasial grid 500m)
6. kasus (Catatan kejadian kasus PMK per periode & tanggal)
7. populasi (Populasi sapi perah, sapi potong, total ternak)
8. vaksinasi (Jumlah tervaksin, jenis vaksin, cakupan %)
9. iklim (Suhu, kelembapan, curah hujan agregat bulanan)
10. fitur_spasial (Matriks fitur: jarak pasar hewan, RPH, neighbour lag)
11. model (Model registry untuk reproduksibilitas AI)
12. prediksi (Keluaran probabilitas AI & penjelasan SHAP)
13. zona (Klasifikasi 4 kelas zona risiko komposit MCDM-AI)
14. rekomendasi (Kartu butir rekomendasi intervensi SOP dinas)
15. desa (Master desa per kecamatan untuk pendataan peternak)
16. peternak (Profil peternak + desa + jenis/jumlah sapi)
17. laporan_penyakit (Laporan sapi sakit: Diajukan / Diverifikasi / Ditolak)

Catatan: tabel vaksinasi diperluas dengan jenis_sapi, jenis_vaksin,
petugas_id, dan status_verifikasi.
"""

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional
import pandas as pd
import psycopg2
from psycopg2.extras import Json, RealDictCursor

BASE_DIR = Path(__file__).resolve().parent.parent
SPATIAL_GEOJSON = BASE_DIR / "data" / "spatial" / "Kabupaten Boyolali-KECAMATAN.geojson"
MULTI_PERIOD_CSV = BASE_DIR / "data" / "processed" / "data_pmk_boyolali_multi_periode.csv"
TEMPLATE_CSV = BASE_DIR / "data" / "raw" / "data_pmk_boyolali_template.csv"

# Muat environment
env_file = BASE_DIR / ".env"
if env_file.exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(env_file)
    except ImportError:
        pass

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", 5432)),
    "dbname": os.getenv("DB_NAME", "sdss_pmk_boyolali"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "postgres")
}


def _password_default() -> str:
    """Hash password awal untuk pengguna baru (login saat ini masih mode demo)."""
    try:
        from werkzeug.security import generate_password_hash
        return generate_password_hash("sdss123")
    except ImportError:
        return "pbkdf2:sha256:default"


def _kriteria_default() -> list:
    """Kriteria AHP/SAW bawaan dari mcdm_report.json (fallback jika DB mati)."""
    bobot = {}
    laporan = BASE_DIR / "src" / "models" / "mcdm_report.json"
    if laporan.exists():
        try:
            with open(laporan, "r", encoding="utf-8") as f:
                bobot = json.load(f).get("ahp", {}).get("bobot", {})
        except Exception:
            bobot = {}

    try:
        import mcdm
        kriteria = mcdm.KRITERIA
    except ImportError:
        kriteria = [
            ("kasus_pmk", "benefit", "Riwayat kasus PMK"),
            ("kepadatan_ternak_km2", "benefit", "Kepadatan ternak"),
            ("neighbour_lag_kasus", "benefit", "Kasus kecamatan tetangga"),
            ("cakupan_vaksin_pct", "cost", "Cakupan vaksinasi"),
            ("jarak_pasar_hewan_km", "cost", "Jarak ke pasar hewan"),
        ]

    hasil = []
    for i, (kolom, jenis, label) in enumerate(kriteria):
        try:
            nilai = float(bobot.get(kolom, 0.0))
        except (ValueError, TypeError):
            nilai = 0.0
        hasil.append({
            "kode": f"C{i + 1}",
            "kolom": kolom,
            "label": label,
            "jenis": jenis,
            "bobot": nilai,
        })
    return hasil


def get_connection(with_db: bool = True):
    """Mendapatkan objek koneksi ke PostgreSQL."""
    dbname = DB_CONFIG["dbname"] if with_db else "postgres"
    return psycopg2.connect(
        host=DB_CONFIG["host"],
        port=DB_CONFIG["port"],
        user=DB_CONFIG["user"],
        password=DB_CONFIG["password"],
        dbname=dbname,
        connect_timeout=5
    )


def init_database():
    """
    Membuat database, mengaktifkan ekstensi PostGIS, dan
    menyusun skema 12 entitas tabel relasional-spasial cetak biru.
    """
    print("\n[DB INIT] 1. Memeriksa ketersediaan database PostgreSQL...")
    conn_server = get_connection(with_db=False)
    conn_server.autocommit = True
    with conn_server.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (DB_CONFIG["dbname"],))
        if not cur.fetchone():
            cur.execute(f'CREATE DATABASE "{DB_CONFIG["dbname"]}" WITH ENCODING \'UTF8\';')
            print(f"  -> Database '{DB_CONFIG['dbname']}' berhasil dibuat.")
    conn_server.close()

    print("[DB INIT] 2. Mengaktifkan ekstensi PostGIS...")
    conn = get_connection(with_db=True)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS postgis;")
        cur.execute("SELECT PostGIS_Version();")
        row = cur.fetchone()
        ver = row[0] if row else "unknown"
        print(f"  -> PostGIS aktif: versi {ver}")

    print("[DB INIT] 3. Membuat struktur 12 entitas tabel Cetak Biru (Lampiran B)...")
    with conn.cursor() as cur:
        # 1. Tabel Peran (RBAC 5 Role)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS peran (
                id SERIAL PRIMARY KEY,
                nama_peran VARCHAR(50) UNIQUE NOT NULL,
                deskripsi TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # 2. Tabel Pengguna
        cur.execute("""
            CREATE TABLE IF NOT EXISTS pengguna (
                id SERIAL PRIMARY KEY,
                username VARCHAR(50) UNIQUE NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                peran_id INT REFERENCES peran(id) ON DELETE RESTRICT,
                nama_lengkap VARCHAR(100),
                email VARCHAR(100),
                unit_id VARCHAR(20),
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        # Kompatibel dengan database lama yang belum punya kolom is_active
        cur.execute(
            "ALTER TABLE pengguna ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;"
        )

        # 3. Tabel Log Audit
        cur.execute("""
            CREATE TABLE IF NOT EXISTS log_audit (
                id SERIAL PRIMARY KEY,
                pengguna_id INT REFERENCES pengguna(id) ON DELETE SET NULL,
                aksi VARCHAR(100) NOT NULL,
                rincian JSONB,
                ip_address VARCHAR(45),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # 4. Tabel Wilayah (Master Geometri 22 Kecamatan Boyolali, SRID 4326)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS wilayah (
                unit_id VARCHAR(20) PRIMARY KEY,
                nama VARCHAR(100) NOT NULL,
                jenis_unit VARCHAR(20) DEFAULT 'kecamatan',
                luas_km2 NUMERIC(10, 2),
                geom GEOMETRY(MultiPolygon, 4326),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_wilayah_geom ON wilayah USING GIST (geom);
        """)

        # 5. Tabel Grid (Unit pemodelan halus 500m)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS grid (
                grid_id VARCHAR(30) PRIMARY KEY,
                unit_id VARCHAR(20) REFERENCES wilayah(unit_id) ON DELETE CASCADE,
                geom GEOMETRY(Polygon, 4326),
                luas_m2 NUMERIC(10, 2),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_grid_geom ON grid USING GIST (geom);
        """)

        # 6. Tabel Kasus PMK
        cur.execute("""
            CREATE TABLE IF NOT EXISTS kasus (
                id SERIAL PRIMARY KEY,
                unit_id VARCHAR(20) REFERENCES wilayah(unit_id) ON DELETE CASCADE,
                tanggal DATE NOT NULL,
                jumlah_terinfeksi INT DEFAULT 0,
                status_konfirmasi VARCHAR(20) CHECK (status_konfirmasi IN ('suspek', 'probable', 'konfirmasi')) DEFAULT 'suspek',
                dicatat_oleh VARCHAR(50),
                catatan TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_kasus_unit_tgl ON kasus(unit_id, tanggal);
        """)

        # 7. Tabel Populasi Sapi
        cur.execute("""
            CREATE TABLE IF NOT EXISTS populasi (
                id SERIAL PRIMARY KEY,
                unit_id VARCHAR(20) REFERENCES wilayah(unit_id) ON DELETE CASCADE,
                periode VARCHAR(7) NOT NULL,
                sapi_perah INT DEFAULT 0,
                sapi_potong INT DEFAULT 0,
                total_sapi INT GENERATED ALWAYS AS (sapi_perah + sapi_potong) STORED,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (unit_id, periode)
            );
        """)

        # 8. Tabel Vaksinasi
        cur.execute("""
            CREATE TABLE IF NOT EXISTS vaksinasi (
                id SERIAL PRIMARY KEY,
                unit_id VARCHAR(20) REFERENCES wilayah(unit_id) ON DELETE CASCADE,
                periode VARCHAR(7) NOT NULL,
                jumlah_tervaksin INT DEFAULT 0,
                jenis_vaksin VARCHAR(50) DEFAULT 'Aftopor',
                cakupan_vaksin_pct NUMERIC(5, 2) DEFAULT 0.0,
                jenis_sapi VARCHAR(20) DEFAULT 'campuran',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (unit_id, periode, jenis_sapi)
            );
        """)

        # Perpanjangan tabel vaksinasi (N5): aman untuk database lama
        cur.execute("ALTER TABLE vaksinasi ADD COLUMN IF NOT EXISTS jenis_sapi VARCHAR(20) DEFAULT 'campuran';")
        cur.execute("ALTER TABLE vaksinasi ADD COLUMN IF NOT EXISTS jenis_vaksin VARCHAR(50) DEFAULT 'Aftopor';")
        cur.execute("ALTER TABLE vaksinasi ADD COLUMN IF NOT EXISTS petugas_id INT REFERENCES pengguna(id) ON DELETE SET NULL;")
        cur.execute("ALTER TABLE vaksinasi ADD COLUMN IF NOT EXISTS status_verifikasi VARCHAR(20) DEFAULT 'Diajukan';")

        # Migrasi kunci: dulu (unit_id, periode) membuat laporan potong & perah
        # saling menimpa. Sekarang satu baris per jenis sapi per periode.
        cur.execute("""
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'vaksinasi_unit_id_periode_key'
                      AND conrelid = 'vaksinasi'::regclass
                ) THEN
                    ALTER TABLE vaksinasi DROP CONSTRAINT vaksinasi_unit_id_periode_key;
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'vaksinasi_unit_id_periode_jenis_sapi_key'
                      AND conrelid = 'vaksinasi'::regclass
                ) THEN
                    ALTER TABLE vaksinasi
                        ADD CONSTRAINT vaksinasi_unit_id_periode_jenis_sapi_key
                        UNIQUE (unit_id, periode, jenis_sapi);
                END IF;
            END
            $$;
        """)
        # Isi jenis_sapi kosong agar kunci unik konsisten
        cur.execute("UPDATE vaksinasi SET jenis_sapi = 'campuran' WHERE jenis_sapi IS NULL;")

        # 9. Tabel Iklim
        cur.execute("""
            CREATE TABLE IF NOT EXISTS iklim (
                id SERIAL PRIMARY KEY,
                unit_id VARCHAR(20) REFERENCES wilayah(unit_id) ON DELETE CASCADE,
                periode VARCHAR(7) NOT NULL,
                suhu NUMERIC(5, 2),
                kelembapan NUMERIC(5, 2),
                curah_hujan NUMERIC(6, 2),
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (unit_id, periode)
            );
        """)

        # 10. Tabel Fitur Spasial (Matriks fitur untuk Model AI)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS fitur_spasial (
                id SERIAL PRIMARY KEY,
                unit_id VARCHAR(20) REFERENCES wilayah(unit_id) ON DELETE CASCADE,
                periode VARCHAR(7) NOT NULL,
                fitur VARCHAR(50) NOT NULL,
                nilai NUMERIC(12, 4) NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (unit_id, periode, fitur)
            );
            CREATE INDEX IF NOT EXISTS idx_fitur_spasial_lookup ON fitur_spasial(unit_id, periode);
        """)

        # 11. Tabel Model Registry (Penyimpanan Model AI)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS model (
                model_id SERIAL PRIMARY KEY,
                versi VARCHAR(50) UNIQUE NOT NULL,
                algoritma VARCHAR(50) NOT NULL,
                hiperparameter JSONB,
                metrik JSONB,
                file_path VARCHAR(255),
                is_active BOOLEAN DEFAULT FALSE,
                tanggal TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # 12. Tabel Prediksi AI
        cur.execute("""
            CREATE TABLE IF NOT EXISTS prediksi (
                prediksi_id SERIAL PRIMARY KEY,
                unit_id VARCHAR(20) REFERENCES wilayah(unit_id) ON DELETE CASCADE,
                periode VARCHAR(7) NOT NULL,
                model_id INT REFERENCES model(model_id) ON DELETE SET NULL,
                probabilitas NUMERIC(5, 4),
                kelas VARCHAR(20),
                shap_values JSONB,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (unit_id, periode, model_id)
            );
        """)

        # 13. Tabel Zona (Keluaran Mesin Keputusan SDSS 4 Kelas)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS zona (
                id SERIAL PRIMARY KEY,
                unit_id VARCHAR(20) REFERENCES wilayah(unit_id) ON DELETE CASCADE,
                periode VARCHAR(7) NOT NULL,
                skor_komposit NUMERIC(4, 3) NOT NULL,
                kelas_zona VARCHAR(20) CHECK (kelas_zona IN ('Rendah', 'Sedang', 'Tinggi', 'Sangat Tinggi')) NOT NULL,
                ambang JSONB,
                aturan_override TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (unit_id, periode)
            );
            CREATE INDEX IF NOT EXISTS idx_zona_periode ON zona(periode);
        """)

        # 14. Tabel Kriteria (bobot AHP/SAW yang bisa diubah admin)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS kriteria (
                id SERIAL PRIMARY KEY,
                kode VARCHAR(10) UNIQUE NOT NULL,
                kolom VARCHAR(50) UNIQUE NOT NULL,
                label VARCHAR(100) NOT NULL,
                jenis VARCHAR(10) NOT NULL DEFAULT 'benefit',
                bobot NUMERIC(8, 6) NOT NULL DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # 15. Tabel Rekomendasi
        cur.execute("""
            CREATE TABLE IF NOT EXISTS rekomendasi (
                id SERIAL PRIMARY KEY,
                unit_id VARCHAR(20) REFERENCES wilayah(unit_id) ON DELETE CASCADE,
                periode VARCHAR(7) NOT NULL,
                butir TEXT NOT NULL,
                prioritas INT DEFAULT 1,
                dasar_aturan TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        # 16. Tabel Desa (pendataan peternak)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS desa (
                id SERIAL PRIMARY KEY,
                unit_id VARCHAR(20) REFERENCES wilayah(unit_id) ON DELETE CASCADE,
                nama VARCHAR(100) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (unit_id, nama)
            );
        """)

        # 17. Tabel Peternak (N3)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS peternak (
                id SERIAL PRIMARY KEY,
                user_id INT REFERENCES pengguna(id) ON DELETE SET NULL,
                nama VARCHAR(100) NOT NULL,
                desa VARCHAR(100),
                unit_id VARCHAR(20) REFERENCES wilayah(unit_id) ON DELETE CASCADE,
                jenis_sapi VARCHAR(20) CHECK (jenis_sapi IN ('potong', 'perah', 'campuran')) DEFAULT 'campuran',
                jumlah_sapi INT DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_peternak_unit ON peternak(unit_id, jenis_sapi);
        """)

        # 18. Tabel Laporan Penyakit (N4)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS laporan_penyakit (
                id SERIAL PRIMARY KEY,
                peternak_id INT REFERENCES peternak(id) ON DELETE CASCADE,
                unit_id VARCHAR(20) REFERENCES wilayah(unit_id) ON DELETE CASCADE,
                tanggal DATE NOT NULL,
                jumlah_sapi_sakit INT DEFAULT 0,
                status VARCHAR(20) CHECK (status IN ('Diajukan', 'Diverifikasi', 'Ditolak')) DEFAULT 'Diajukan',
                dicatat_oleh VARCHAR(50),
                diverifikasi_oleh VARCHAR(50),
                diverifikasi_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_laporan_status ON laporan_penyakit(status, unit_id);
        """)
        # Perpanjangan laporan penyakit (kompatibel form frontend Rijal)
        cur.execute("ALTER TABLE laporan_penyakit ADD COLUMN IF NOT EXISTS jenis_sapi VARCHAR(20) DEFAULT 'campuran';")
        cur.execute("ALTER TABLE laporan_penyakit ADD COLUMN IF NOT EXISTS gejala TEXT;")
        cur.execute("ALTER TABLE laporan_penyakit ADD COLUMN IF NOT EXISTS catatan TEXT;")
        print("  -> Struktur tabel berhasil diverifikasi!")

    conn.close()

    # Seed data
    seed_database_all()


def seed_database_all():
    """Melakukan seeding master peran, pengguna, poligon wilayah 22 kecamatan, dan data multi-periode."""
    conn = get_connection(with_db=True)
    conn.autocommit = True
    with conn.cursor() as cur:
        # A. Seed Peran RBAC
        cur.execute("SELECT COUNT(*) FROM peran;")
        row_peran = cur.fetchone()
        if row_peran and row_peran[0] == 0:
            print("[SEED] Mengisi master peran (RBAC 5 role)...")
            roles = [
                ("kepala_dinas", "Menetapkan kebijakan intervensi dan validasi zona"),
                ("admin", "Pengelolaan data, pengguna, dan konfigurasi kriteria"),
                ("petugas_puskeswan", "Pelaporan kasus lapangan dan tindak lanjut intervensi"),
                ("analis_data", "Pelatihan model AI, evaluasi metrik, dan ekspor data"),
                ("peternak", "Melihat ringkasan status risiko wilayah mandiri (read-only)")
            ]
            for r, d in roles:
                cur.execute("INSERT INTO peran (nama_peran, deskripsi) VALUES (%s, %s);", (r, d))

        # A2. Seed Kriteria AHP/SAW (bisa diubah lewat PUT /api/v1/kriteria)
        cur.execute("SELECT COUNT(*) FROM kriteria;")
        row_kriteria = cur.fetchone()
        if row_kriteria and row_kriteria[0] == 0:
            print("[SEED] Mengisi master kriteria AHP/SAW...")
            for k in _kriteria_default():
                cur.execute(
                    """
                    INSERT INTO kriteria (kode, kolom, label, jenis, bobot)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (kode) DO NOTHING;
                    """,
                    (k["kode"], k["kolom"], k["label"], k["jenis"], k["bobot"]),
                )

        # B. Seed Pengguna Default
        cur.execute("SELECT COUNT(*) FROM pengguna;")
        row_user = cur.fetchone()
        if row_user and row_user[0] == 0:
            print("[SEED] Mengisi pengguna default...")
            users = [
                ("kadis_pmk", "pbkdf2:sha256:default", 1, "Dr. Ir. Kepala Dinas", "kadis@boyolali.go.id", None),
                ("admin_sdss", "pbkdf2:sha256:default", 2, "Administrator SDSS", "admin@boyolali.go.id", None),
                ("petugas_selo", "pbkdf2:sha256:default", 3, "Budi Lapangan Selo", "puskeswan.selo@boyolali.go.id", "33.09.01"),
                ("petugas_ampel", "pbkdf2:sha256:default", 3, "Siti Lapangan Ampel", "puskeswan.ampel@boyolali.go.id", "33.09.02"),
                ("analis_ai", "pbkdf2:sha256:default", 4, "Analis Data Veteriner", "analis@boyolali.go.id", None),
                ("peternak_contoh", "pbkdf2:sha256:default", 5, "Kelompok Peternak Boyolali", "peternak@boyolali.org", "33.09.01")
            ]
            for u in users:
                cur.execute("""
                    INSERT INTO pengguna (username, password_hash, peran_id, nama_lengkap, email, unit_id)
                    VALUES (%s, %s, %s, %s, %s, %s);
                """, u)

        # B1. Pastikan akun demo tambahan (dipakai frontend Rijal) selalu tersedia
        akun_tambahan = [
            ("petugas_cepogo", "Petugas Lapangan Cepogo", "puskeswan.cepogo@boyolali.go.id", "33.09.03"),
            ("petugas_simo", "Petugas Lapangan Simo", "puskeswan.simo@boyolali.go.id", "33.09.13"),
        ]
        for uname, nama, email, unit in akun_tambahan:
            cur.execute(
                """
                INSERT INTO pengguna (username, password_hash, peran_id,
                                      nama_lengkap, email, unit_id, is_active)
                VALUES (%s, %s,
                        (SELECT id FROM peran WHERE nama_peran = 'petugas_puskeswan'),
                        %s, %s, %s, TRUE)
                ON CONFLICT (username) DO NOTHING;
                """,
                (uname, _password_default(), nama, email, unit),
            )

        # B2. Normalisasi password dummy bawaan menjadi hash asli (sdss123)
        cur.execute("SELECT COUNT(*) FROM pengguna WHERE password_hash = 'pbkdf2:sha256:default';")
        row_hash = cur.fetchone()
        if row_hash and row_hash[0]:
            print("[SEED] Memperbarui password_hash dummy ke hash asli (sdss123)...")
            cur.execute(
                "UPDATE pengguna SET password_hash = %s WHERE password_hash = 'pbkdf2:sha256:default';",
                (_password_default(),),
            )

        # C. Seed Poligon Spasial 22 Kecamatan ke Tabel 'wilayah'
        cur.execute("SELECT COUNT(*) FROM wilayah;")
        row_wilayah = cur.fetchone()
        if row_wilayah and row_wilayah[0] == 0 and SPATIAL_GEOJSON.exists():
            print("[SEED] Memuat poligon spasial 22 kecamatan dari GeoJSON ke PostGIS...")
            with open(SPATIAL_GEOJSON, "r", encoding="utf-8") as f:
                gj = json.load(f)

            for feat in gj.get("features", []):
                props = feat.get("properties", {})
                kode = props.get("kode_kec", "").strip()
                nama = props.get("kecamatan", "").strip()
                geom_json = json.dumps(feat.get("geometry", {}))

                cur.execute("""
                    INSERT INTO wilayah (unit_id, nama, jenis_unit, geom)
                    VALUES (%s, %s, 'kecamatan', ST_Multi(ST_Force2D(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))))
                    ON CONFLICT (unit_id) DO NOTHING;
                """, (kode, nama, geom_json))

                # Update luas_km2 otomatis dari ST_Area (geography)
                cur.execute("""
                    UPDATE wilayah 
                    SET luas_km2 = ROUND((ST_Area(geom::geography) / 1000000.0)::numeric, 2)
                    WHERE unit_id = %s;
                """, (kode,))
            print(f"  -> 22 poligon kecamatan PostGIS berhasil disimpan!")

        # D. Seed Data Multi-Periode jika tabel populasi kosong
        cur.execute("SELECT COUNT(*) FROM populasi;")
        row_populasi = cur.fetchone()
        if row_populasi and row_populasi[0] == 0:
            target_csv = MULTI_PERIOD_CSV if MULTI_PERIOD_CSV.exists() else TEMPLATE_CSV
            print(f"[SEED] Memuat data indikator multi-periode dari {target_csv.name}...")
            df_data = pd.read_csv(target_csv)

            for _, row in df_data.iterrows():
                p = str(row.get("periode", "2026-11")).strip()
                uid = str(row.get("unit_id", row.get("kode_kec", ""))).strip()
                sapi_p = int(row.get("sapi_perah", int(row.get("populasi_sapi", 0)) * 0.3))
                sapi_b = int(row.get("sapi_potong", int(row.get("populasi_sapi", 0)) * 0.7))
                kasus = int(row.get("jumlah_terinfeksi", row.get("kasus_pmk", 0)))
                status_k = str(row.get("status_konfirmasi", "suspek" if kasus == 0 else "konfirmasi")).lower()
                vaksin_pct = float(row.get("cakupan_vaksin_pct", 50))
                jml_vaksin = int((sapi_p + sapi_b) * (vaksin_pct / 100.0))
                suhu = float(row.get("suhu_c", 26.5))
                kelembapan = float(row.get("kelembapan_pct", 75.0))
                curah_hujan = float(row.get("curah_hujan_mm", 150))
                skor = float(row.get("skor_komposit", row.get("risk_score", 0.5)))
                kelas_z = str(row.get("kelas_zona", row.get("risk_level", "Sedang"))).strip()
                tgl = str(row.get("tanggal_lapor", f"{p}-28"))

                # 1. Populasi
                cur.execute("""
                    INSERT INTO populasi (unit_id, periode, sapi_perah, sapi_potong)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (unit_id, periode) DO NOTHING;
                """, (uid, p, sapi_p, sapi_b))

                # 2. Vaksinasi (satu baris agregat per kecamatan/periode)
                cur.execute("""
                    INSERT INTO vaksinasi (unit_id, periode, jumlah_tervaksin, cakupan_vaksin_pct)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (unit_id, periode, jenis_sapi) DO NOTHING;
                """, (uid, p, jml_vaksin, vaksin_pct))

                # 3. Iklim
                cur.execute("""
                    INSERT INTO iklim (unit_id, periode, suhu, kelembapan, curah_hujan)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (unit_id, periode) DO NOTHING;
                """, (uid, p, suhu, kelembapan, curah_hujan))

                # 4. Kasus
                cur.execute("""
                    INSERT INTO kasus (unit_id, tanggal, jumlah_terinfeksi, status_konfirmasi, dicatat_oleh)
                    VALUES (%s, %s, %s, %s, 'system_seeder');
                """, (uid, tgl, kasus, status_k))

                # 5. Zona
                cur.execute("""
                    INSERT INTO zona (unit_id, periode, skor_komposit, kelas_zona)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (unit_id, periode) DO NOTHING;
                """, (uid, p, skor, kelas_z))

                # 6. Fitur Spasial
                fiturs = [
                    ("jarak_pasar_hewan_km", float(row.get("jarak_pasar_hewan_km", 10.0))),
                    ("jarak_rph_km", float(row.get("jarak_rph_km", 12.0))),
                    ("kepadatan_ternak_km2", float(row.get("kepadatan_ternak_km2", 200))),
                    ("neighbour_lag_kasus", float(row.get("neighbour_lag_kasus", 5.0)))
                ]
                for f_name, f_val in fiturs:
                    cur.execute("""
                        INSERT INTO fitur_spasial (unit_id, periode, fitur, nilai)
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT (unit_id, periode, fitur) DO NOTHING;
                    """, (uid, p, f_name, f_val))

            print(f"  -> Seeding indikator multi-periode ke database selesai!")

        # E. Seed Desa, Peternak, Laporan Penyakit & contoh Vaksinasi (N12)
        cur.execute("SELECT unit_id, nama FROM wilayah ORDER BY unit_id;")
        wilayah_rows = cur.fetchall()

        cur.execute("SELECT COUNT(*) FROM desa;")
        row_desa = cur.fetchone()
        if row_desa and row_desa[0] == 0 and wilayah_rows:
            print("[SEED] Mengisi desa dummy per kecamatan...")
            for wr in wilayah_rows:
                nama_kec = str(wr[1]).strip()
                for sufik in ("Timur", "Barat"):
                    cur.execute(
                        """
                        INSERT INTO desa (unit_id, nama)
                        VALUES (%s, %s)
                        ON CONFLICT (unit_id, nama) DO NOTHING;
                        """,
                        (wr[0], f"Desa {nama_kec} {sufik}"),
                    )

        cur.execute("SELECT COUNT(*) FROM peternak;")
        row_peternak = cur.fetchone()
        if row_peternak and row_peternak[0] == 0 and wilayah_rows:
            print("[SEED] Mengisi peternak dummy (nama, desa, jenis & jumlah sapi)...")
            cur.execute("SELECT id FROM pengguna WHERE username = 'peternak_contoh';")
            row_pk = cur.fetchone()
            peternak_user_id = row_pk[0] if row_pk else None

            idx = 0
            for wr in wilayah_rows:
                uid = str(wr[0]).strip()
                cur.execute("SELECT nama FROM desa WHERE unit_id = %s ORDER BY id;", (uid,))
                desa_list = [str(r[0]) for r in cur.fetchall()]
                if not desa_list:
                    desa_list = [f"Desa {wr[1]}"]
                for d_nama in desa_list[:2]:
                    cur.execute(
                        """
                        INSERT INTO peternak (user_id, nama, desa, unit_id, jenis_sapi, jumlah_sapi)
                        VALUES (%s, %s, %s, %s, %s, %s);
                        """,
                        (
                            peternak_user_id if idx == 0 else None,
                            f"Peternak {wr[1]} {idx + 1}",
                            d_nama,
                            uid,
                            "perah" if idx % 2 == 0 else "potong",
                            40 + (idx * 7) % 90,
                        ),
                    )
                    idx += 1

        cur.execute("SELECT COUNT(*) FROM laporan_penyakit;")
        row_laporan = cur.fetchone()
        if row_laporan and row_laporan[0] == 0:
            print("[SEED] Mengisi laporan penyakit contoh (Diajukan/Diverifikasi/Ditolak)...")
            cur.execute("SELECT id, unit_id FROM peternak ORDER BY id LIMIT 12;")
            peternak_rows = cur.fetchall()
            status_siklus = ["Diajukan", "Diverifikasi", "Ditolak"]
            for i, pr in enumerate(peternak_rows):
                status = status_siklus[i % 3]
                cur.execute(
                    """
                    INSERT INTO laporan_penyakit
                        (peternak_id, unit_id, tanggal, jumlah_sapi_sakit, status,
                         dicatat_oleh, diverifikasi_oleh, diverifikasi_at)
                    VALUES (%s, %s, CURRENT_DATE, %s, %s, %s, %s,
                            CASE WHEN %s = 'Diajukan' THEN NULL ELSE CURRENT_TIMESTAMP END);
                    """,
                    (
                        pr[0], pr[1], 2 + (i % 5), status,
                        "peternak_contoh",
                        "petugas_selo" if status != "Diajukan" else None,
                        status,
                    ),
                )

        # Perpanjangan vaksinasi (N5): isi kolom baru pada data historis.
        # Guard NOT EXISTS mencegah bentrok dengan kunci unik baru
        # (unit_id, periode, jenis_sapi) bila sudah ada laporan per jenis.
        cur.execute("SELECT id FROM pengguna WHERE username = 'petugas_selo';")
        row_ptgs = cur.fetchone()
        petugas_id = row_ptgs[0] if row_ptgs else None
        cur.execute(
            """
            UPDATE vaksinasi v
            SET jenis_sapi = CASE WHEN (v.id %% 2) = 0 THEN 'perah' ELSE 'potong' END,
                jenis_vaksin = 'Aftopor',
                petugas_id = %s,
                status_verifikasi = 'Diverifikasi'
            WHERE (v.status_verifikasi = 'Diajukan' OR v.status_verifikasi IS NULL)
              AND NOT EXISTS (
                  SELECT 1 FROM vaksinasi x
                  WHERE x.unit_id = v.unit_id
                    AND x.periode = v.periode
                    AND x.id <> v.id
                    AND x.jenis_sapi = CASE WHEN (v.id %% 2) = 0 THEN 'perah' ELSE 'potong' END
              );
            """,
            (petugas_id,),
        )

    conn.close()


def fetch_pmk_records(periode: str = "2026-11") -> Optional[Dict[str, Dict[str, Any]]]:
    """
    Mengambil seluruh data gabungan kecamatan dan indikator PMK dari PostgreSQL PostGIS.
    Kompatibel dengan pemanggilan dari src/app.py.
    """
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Query agregasi multi-tabel 12 entitas untuk periode tertentu
            query = """
                SELECT 
                    w.unit_id AS kode_kec,
                    w.nama AS kecamatan,
                    COALESCE(p.total_sapi, 0) AS populasi_sapi,
                    COALESCE(p.sapi_perah, 0) AS sapi_perah,
                    COALESCE(p.sapi_potong, 0) AS sapi_potong,
                    COALESCE(k.jumlah_terinfeksi, 0) AS kasus_pmk,
                    COALESCE(v.cakupan_vaksin_pct, 0) AS cakupan_vaksin_pct,
                    COALESCE(i.curah_hujan, 0) AS curah_hujan_mm,
                    COALESCE(fs.nilai, 0)::int AS kepadatan_ternak_km2,
                    COALESCE(z.skor_komposit, 0.0) AS risk_score,
                    COALESCE(z.kelas_zona, 'Rendah') AS risk_level,
                    CONCAT('Zona risiko ', COALESCE(z.kelas_zona, 'Rendah'), 
                           ' dengan kasus: ', COALESCE(k.jumlah_terinfeksi, 0), 
                           ' ekor, cakupan vaksin: ', COALESCE(v.cakupan_vaksin_pct, 0), '%%') AS faktor_penjelas_xai
                FROM wilayah w
                LEFT JOIN populasi p ON w.unit_id = p.unit_id AND p.periode = %s
                LEFT JOIN (
                    -- Agregasi per kecamatan/periode: laporan per jenis sapi
                    -- (potong/perah) digabung; baris 'campuran' hanya dipakai
                    -- bila tidak ada laporan per jenis.
                    SELECT unit_id, periode,
                           SUM(jumlah_tervaksin) AS jumlah_tervaksin,
                           COALESCE(
                               ROUND(SUM(cakupan_vaksin_pct * bobot) / NULLIF(SUM(bobot), 0), 2),
                               ROUND(AVG(cakupan_vaksin_pct), 2)
                           ) AS cakupan_vaksin_pct
                    FROM (
                        SELECT v.unit_id, v.periode, v.jumlah_tervaksin,
                               v.cakupan_vaksin_pct,
                               CASE
                                   WHEN v.jenis_sapi = 'perah' THEN COALESCE(pv.sapi_perah, 0)
                                   WHEN v.jenis_sapi = 'potong' THEN COALESCE(pv.sapi_potong, 0)
                                   ELSE COALESCE(pv.sapi_perah, 0) + COALESCE(pv.sapi_potong, 0)
                               END AS bobot
                        FROM vaksinasi v
                        LEFT JOIN populasi pv ON pv.unit_id = v.unit_id AND pv.periode = v.periode
                        WHERE v.periode = %s
                          AND (
                              v.jenis_sapi IN ('perah', 'potong')
                              OR NOT EXISTS (
                                  SELECT 1 FROM vaksinasi v2
                                  WHERE v2.unit_id = v.unit_id
                                    AND v2.periode = v.periode
                                    AND v2.jenis_sapi IN ('perah', 'potong')
                              )
                          )
                    ) q
                    GROUP BY unit_id, periode
                ) v ON w.unit_id = v.unit_id
                LEFT JOIN iklim i ON w.unit_id = i.unit_id AND i.periode = %s
                LEFT JOIN zona z ON w.unit_id = z.unit_id AND z.periode = %s
                LEFT JOIN (
                    SELECT unit_id,
                           SUM(jumlah_terinfeksi) AS jumlah_terinfeksi,
                           CASE
                               WHEN BOOL_OR(status_konfirmasi = 'konfirmasi') THEN 'konfirmasi'
                               WHEN BOOL_OR(status_konfirmasi = 'probable') THEN 'probable'
                               ELSE 'suspek'
                           END AS status_konfirmasi
                    FROM kasus
                    WHERE TO_CHAR(tanggal, 'YYYY-MM') = %s
                    GROUP BY unit_id
                ) k ON w.unit_id = k.unit_id
                LEFT JOIN fitur_spasial fs ON w.unit_id = fs.unit_id AND fs.periode = %s AND fs.fitur = 'kepadatan_ternak_km2';
            """
            cur.execute(query, (periode, periode, periode, periode, periode, periode))
            rows = cur.fetchall()
        conn.close()

        if not rows:
            return None

        data: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            record = dict(r)
            record["risk_score"] = float(record["risk_score"])
            data[str(record["kode_kec"]).strip()] = record
            data[str(record["kecamatan"]).strip().lower()] = record
        return data
    except Exception as e:
        print(f"[WARNING] Gagal membaca data dari PostgreSQL ({e}), menggunakan fallback lokal...")
        return None


def fetch_zonasi_geojson_postgis(periode: str = "2026-11") -> Optional[Dict[str, Any]]:
    """
    Mengambil data zonasi langsung dari PostGIS dalam format GeoJSON FeatureCollection
    menggunakan fungsi ST_AsGeoJSON(w.geom).
    """
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            query = """
                SELECT 
                    w.unit_id,
                    w.nama,
                    w.jenis_unit,
                    w.luas_km2,
                    COALESCE(p.total_sapi, 0) AS populasi_sapi,
                    COALESCE(p.sapi_perah, 0) AS sapi_perah,
                    COALESCE(p.sapi_potong, 0) AS sapi_potong,
                    COALESCE(k.jumlah_terinfeksi, 0) AS jumlah_terinfeksi,
                    COALESCE(k.status_konfirmasi, 'suspek') AS status_konfirmasi,
                    COALESCE(v.cakupan_vaksin_pct, 0) AS cakupan_vaksin_pct,
                    COALESCE(i.suhu, 26.5) AS suhu,
                    COALESCE(i.kelembapan, 75.0) AS kelembapan,
                    COALESCE(i.curah_hujan, 150) AS curah_hujan_mm,
                    COALESCE(z.skor_komposit, 0.0) AS skor_komposit,
                    COALESCE(z.kelas_zona, 'Rendah') AS kelas_zona,
                    ST_AsGeoJSON(w.geom) AS geometry_json
                FROM wilayah w
                LEFT JOIN populasi p ON w.unit_id = p.unit_id AND p.periode = %s
                LEFT JOIN (
                    -- Agregasi per kecamatan/periode: laporan per jenis sapi
                    -- (potong/perah) digabung; baris 'campuran' hanya dipakai
                    -- bila tidak ada laporan per jenis.
                    SELECT unit_id, periode,
                           SUM(jumlah_tervaksin) AS jumlah_tervaksin,
                           COALESCE(
                               ROUND(SUM(cakupan_vaksin_pct * bobot) / NULLIF(SUM(bobot), 0), 2),
                               ROUND(AVG(cakupan_vaksin_pct), 2)
                           ) AS cakupan_vaksin_pct
                    FROM (
                        SELECT v.unit_id, v.periode, v.jumlah_tervaksin,
                               v.cakupan_vaksin_pct,
                               CASE
                                   WHEN v.jenis_sapi = 'perah' THEN COALESCE(pv.sapi_perah, 0)
                                   WHEN v.jenis_sapi = 'potong' THEN COALESCE(pv.sapi_potong, 0)
                                   ELSE COALESCE(pv.sapi_perah, 0) + COALESCE(pv.sapi_potong, 0)
                               END AS bobot
                        FROM vaksinasi v
                        LEFT JOIN populasi pv ON pv.unit_id = v.unit_id AND pv.periode = v.periode
                        WHERE v.periode = %s
                          AND (
                              v.jenis_sapi IN ('perah', 'potong')
                              OR NOT EXISTS (
                                  SELECT 1 FROM vaksinasi v2
                                  WHERE v2.unit_id = v.unit_id
                                    AND v2.periode = v.periode
                                    AND v2.jenis_sapi IN ('perah', 'potong')
                              )
                          )
                    ) q
                    GROUP BY unit_id, periode
                ) v ON w.unit_id = v.unit_id
                LEFT JOIN iklim i ON w.unit_id = i.unit_id AND i.periode = %s
                LEFT JOIN zona z ON w.unit_id = z.unit_id AND z.periode = %s
                LEFT JOIN (
                    SELECT unit_id,
                           SUM(jumlah_terinfeksi) AS jumlah_terinfeksi,
                           -- Prioritas status, bukan MAX() leksikografis
                           -- ('suspek' > 'probable' > 'konfirmasi' secara alfabet)
                           CASE
                               WHEN BOOL_OR(status_konfirmasi = 'konfirmasi') THEN 'konfirmasi'
                               WHEN BOOL_OR(status_konfirmasi = 'probable') THEN 'probable'
                               ELSE 'suspek'
                           END AS status_konfirmasi
                    FROM kasus
                    WHERE TO_CHAR(tanggal, 'YYYY-MM') = %s
                    GROUP BY unit_id
                ) k ON w.unit_id = k.unit_id;
            """
            cur.execute(query, (periode, periode, periode, periode, periode))
            rows = cur.fetchall()
        conn.close()

        if not rows:
            return None

        features = []
        for r in rows:
            geom = json.loads(r["geometry_json"])
            props = {
                "unit_id": r["unit_id"],
                "nama": r["nama"],
                "jenis_unit": r["jenis_unit"],
                "periode": periode,
                "kelas_zona": r["kelas_zona"],
                "skor_komposit": float(r["skor_komposit"]),
                "populasi_sapi": int(r["populasi_sapi"]),
                "sapi_perah": int(r["sapi_perah"]),
                "sapi_potong": int(r["sapi_potong"]),
                "jumlah_terinfeksi": int(r["jumlah_terinfeksi"]),
                "cakupan_vaksin_pct": float(r["cakupan_vaksin_pct"]),
                "status_konfirmasi": r["status_konfirmasi"],
                "curah_hujan_mm": float(r["curah_hujan_mm"]),
                "suhu_c": float(r["suhu"]),
                "kelembapan_pct": float(r["kelembapan"]),
                "luas_km2": float(r["luas_km2"]) if r["luas_km2"] else 0.0,
                # Alias kompatibilitas
                "kode_kec": r["unit_id"],
                "kecamatan": r["nama"],
                "risk_level": r["kelas_zona"],
                "risk_score": float(r["skor_komposit"]),
                "kasus_pmk": int(r["jumlah_terinfeksi"])
            }
            features.append({
                "type": "Feature",
                "properties": props,
                "geometry": geom
            })

        return {
            "type": "FeatureCollection",
            "metadata": {
                "periode": periode,
                "total_unit": len(features),
                "jenis_unit": "kecamatan",
                "ambang_kelas": {
                    "Rendah": [0.00, 0.25],
                    "Sedang": [0.25, 0.50],
                    "Tinggi": [0.50, 0.75],
                    "Sangat Tinggi": [0.75, 1.00]
                },
                "versi_model": "v2.0.0 - komparasi 4 algoritma (lihat tabel model)",
                "metode_zonasi": "PostGIS Query + AHP/SAW + AI komposit + aturan override",
                "data_source": "PostgreSQL 16 + PostGIS 3.6 (sdss_pmk_boyolali)"
            },
            "features": features
        }
    except Exception as e:
        print(f"[WARNING] Gagal mengambil GeoJSON dari PostGIS ({e})")
        return None


# =====================================================================
# HELPERS TAHAP 2 / NOMOR 3 - Keamanan, Audit & Kasus
# =====================================================================

def ambil_pengguna(username: str) -> Optional[Dict[str, Any]]:
    """Ambil data pengguna + peran dari PostGIS untuk login RBAC."""
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT u.id, u.username, u.password_hash, u.nama_lengkap,
                       u.email, u.unit_id, COALESCE(u.is_active, TRUE) AS is_active,
                       p.nama_peran AS peran
                FROM pengguna u
                LEFT JOIN peran p ON u.peran_id = p.id
                WHERE u.username = %s;
                """,
                (username,),
            )
            row = cur.fetchone()
        conn.close()
        return dict(row) if row else None
    except Exception as e:
        print(f"[WARNING] Gagal membaca pengguna dari DB ({e})")
        return None


def catat_log_audit(aksi: str, rincian: Dict[str, Any] | None = None,
                    username: str | None = None, ip_address: str | None = None) -> bool:
    """Tulis jejak audit ke tabel log_audit (best-effort)."""
    try:
        conn = get_connection(with_db=True)
        with conn.cursor() as cur:
            pengguna_id = None
            if username:
                cur.execute("SELECT id FROM pengguna WHERE username = %s;", (username,))
                found = cur.fetchone()
                pengguna_id = found[0] if found else None
            cur.execute(
                """
                INSERT INTO log_audit (pengguna_id, aksi, rincian, ip_address)
                VALUES (%s, %s, %s, %s);
                """,
                (pengguna_id, aksi, Json(rincian or {}), ip_address),
            )
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"[WARNING] Gagal menulis log_audit ({e})")
        return False


def simpan_kasus(unit_id: str, tanggal: str, jumlah_terinfeksi: int,
                 status_konfirmasi: str, dicatat_oleh: str, catatan: str = "") -> Optional[Dict[str, Any]]:
    """Simpan laporan kasus baru ke tabel PostGIS `kasus`."""
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO kasus (unit_id, tanggal, jumlah_terinfeksi,
                                   status_konfirmasi, dicatat_oleh, catatan)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id, unit_id, TO_CHAR(tanggal, 'YYYY-MM-DD') AS tanggal,
                          jumlah_terinfeksi, status_konfirmasi, dicatat_oleh, catatan;
                """,
                (unit_id, tanggal, int(jumlah_terinfeksi), status_konfirmasi, dicatat_oleh, catatan),
            )
            row = cur.fetchone()
        conn.commit()
        conn.close()
        return dict(row) if row else None
    except Exception as e:
        print(f"[WARNING] Gagal menyimpan kasus ke DB ({e})")
        return None


def verifikasi_kasus(kasus_id: int, status_konfirmasi: str,
                     jumlah_terinfeksi: int | None = None, catatan: str | None = None):
    """Verifikasi kasus. Mengembalikan (data_sebelum, data_sesudah)."""
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, unit_id, TO_CHAR(tanggal, 'YYYY-MM-DD') AS tanggal,
                       jumlah_terinfeksi, status_konfirmasi, dicatat_oleh, catatan
                FROM kasus WHERE id = %s;
                """,
                (kasus_id,),
            )
            before = cur.fetchone()
            if not before:
                conn.close()
                return None, None
            cur.execute(
                """
                UPDATE kasus
                SET status_konfirmasi = %s,
                    jumlah_terinfeksi = COALESCE(%s, jumlah_terinfeksi),
                    catatan = COALESCE(%s, catatan)
                WHERE id = %s
                RETURNING id, unit_id, TO_CHAR(tanggal, 'YYYY-MM-DD') AS tanggal,
                          jumlah_terinfeksi, status_konfirmasi, dicatat_oleh, catatan;
                """,
                (status_konfirmasi, jumlah_terinfeksi, catatan, kasus_id),
            )
            after = cur.fetchone()
        conn.commit()
        conn.close()
        return dict(before), dict(after or {})
    except Exception as e:
        print(f"[WARNING] Gagal verifikasi kasus di DB ({e})")
        return None, None


def ambil_kasus(limit: int = 100) -> list:
    """Ambil daftar kasus terbaru dari PostGIS."""
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, unit_id, TO_CHAR(tanggal, 'YYYY-MM-DD') AS tanggal,
                       jumlah_terinfeksi, status_konfirmasi, dicatat_oleh, catatan
                FROM kasus ORDER BY created_at DESC LIMIT %s;
                """,
                (int(limit),),
            )
            rows = cur.fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception as e:
        print(f"[WARNING] Gagal membaca kasus dari DB ({e})")
        return []


# =====================================================================
# HELPERS TAHAP 2 LANJUTAN - Pengguna, Kriteria & Status Tindak Lanjut
# =====================================================================

def ambil_semua_pengguna(aktif_saja: bool = True) -> list:
    """Daftar pengguna untuk GET /api/v1/pengguna."""
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            filter_aktif = (
                "WHERE COALESCE(u.is_active, TRUE) = TRUE" if aktif_saja else ""
            )
            cur.execute(f"""
                SELECT u.id, u.username, u.nama_lengkap AS nama, u.email, u.unit_id,
                       COALESCE(p.nama_peran, '') AS role,
                       COALESCE(u.is_active, TRUE) AS is_active
                FROM pengguna u
                LEFT JOIN peran p ON u.peran_id = p.id
                {filter_aktif}
                ORDER BY u.id;
            """)
            rows = cur.fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception as e:
        print(f"[WARNING] Gagal membaca daftar pengguna ({e})")
        return []


def simpan_pengguna_batch(data: list, admin_username: str | None = None) -> list:
    """
    Upsert seluruh daftar pengguna dari frontend.
    - password_hash lama tidak disentuh; user baru dapat password default
    - pengguna yang tidak ada di `data` dinonaktifkan (soft-delete),
      kecuali admin yang sedang login
    """
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT id, nama_peran FROM peran;")
            peran_map = {
                str(r["nama_peran"]).strip().lower(): r["id"] for r in cur.fetchall()
            }

            cur.execute("SELECT id, username FROM pengguna;")
            existing = cur.fetchall()
            by_username = {str(r["username"]).strip(): r["id"] for r in existing}
            by_id = {r["id"]: str(r["username"]).strip() for r in existing}

            dipertahankan = set()
            for item in data or []:
                if not isinstance(item, dict):
                    continue
                username = str(item.get("username") or "").strip()
                if not username:
                    continue
                role = str(item.get("role") or "").strip().lower()
                peran_id = peran_map.get(role)
                if peran_id is None:
                    print(f"[WARNING] Peran '{role}' tidak dikenal; {username} dilewati.")
                    continue

                nama = str(
                    item.get("nama") or item.get("nama_lengkap") or username
                ).strip()
                unit_id = item.get("unit_id") or None
                if unit_id is not None:
                    unit_id = str(unit_id).strip() or None

                target_id = None
                try:
                    if item.get("id") is not None and int(item["id"]) in by_id:
                        target_id = int(item["id"])
                except (ValueError, TypeError):
                    pass
                if target_id is None:
                    target_id = by_username.get(username)

                if target_id is not None:
                    cur.execute(
                        """
                        UPDATE pengguna
                        SET username = %s, nama_lengkap = %s, peran_id = %s,
                            unit_id = %s, is_active = TRUE
                        WHERE id = %s;
                        """,
                        (username, nama, peran_id, unit_id, target_id),
                    )
                    dipertahankan.add(by_id.get(target_id, username))
                else:
                    cur.execute(
                        """
                        INSERT INTO pengguna (username, password_hash, peran_id,
                                              nama_lengkap, unit_id, is_active)
                        VALUES (%s, %s, %s, %s, %s, TRUE);
                        """,
                        (username, _password_default(), peran_id, nama, unit_id),
                    )
                dipertahankan.add(username)

            for username, uid in by_username.items():
                if username in dipertahankan:
                    continue
                if admin_username and username == str(admin_username).strip():
                    continue
                cur.execute(
                    "UPDATE pengguna SET is_active = FALSE WHERE id = %s;", (uid,)
                )
        conn.commit()
        conn.close()
        return ambil_semua_pengguna()
    except Exception as e:
        print(f"[WARNING] Gagal menyimpan daftar pengguna ({e})")
        return []


def ambil_kriteria() -> list:
    """Baca bobot kriteria; fallback ke nilai AHP bawaan kalau DB tidak aktif."""
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT kode, kolom, label, jenis, bobot FROM kriteria ORDER BY id;"
            )
            rows = cur.fetchall()
        conn.close()
        if rows:
            return [
                {**dict(r), "bobot": float(r["bobot"])} for r in rows
            ]
    except Exception as e:
        print(f"[WARNING] Gagal membaca kriteria ({e})")
    return _kriteria_default()


def simpan_kriteria_bobot(bobot: dict) -> list:
    """Simpan bobot kriteria (kunci C1..C5 atau nama kolom)."""
    try:
        import mcdm
        norm = mcdm.normalisasi_bobot(bobot)
    except ImportError:
        norm = {}
    if norm:
        try:
            conn = get_connection(with_db=True)
            with conn.cursor() as cur:
                for kolom, nilai in norm.items():
                    cur.execute(
                        """
                        UPDATE kriteria
                        SET bobot = %s, updated_at = CURRENT_TIMESTAMP
                        WHERE kolom = %s;
                        """,
                        (float(nilai), kolom),
                    )
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"[WARNING] Gagal menyimpan bobot kriteria ({e})")
    return ambil_kriteria()


def ambil_kasus_unit_periode(unit_id: str, periode: str) -> dict:
    """Ringkasan kasus untuk status tindak lanjut (tanpa kolom baru)."""
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT COALESCE(SUM(jumlah_terinfeksi), 0) AS jumlah_kasus,
                       BOOL_OR(status_konfirmasi = 'konfirmasi') AS ada_konfirmasi,
                       COUNT(*) AS jumlah_baris
                FROM kasus
                WHERE unit_id = %s AND TO_CHAR(tanggal, 'YYYY-MM') = %s;
                """,
                (str(unit_id).strip(), str(periode).strip()),
            )
            row = cur.fetchone()
        conn.close()
        return dict(row) if row else {}
    except Exception as e:
        print(f"[WARNING] Gagal membaca kasus unit/periode ({e})")
        return {}


# =====================================================================
# HELPERS N1-N12 - Auth asli, Peternak, Laporan Penyakit & Vaksinasi
# =====================================================================

def daftar_pengguna_baru(username: str, password: str, role: str,
                         nama: str, unit_id: str | None = None) -> Optional[Dict[str, Any]]:
    """Daftarkan pengguna baru dengan password hash asli. None jika gagal/username dipakai."""
    try:
        from werkzeug.security import generate_password_hash
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT id FROM peran WHERE LOWER(nama_peran) = LOWER(%s);", (role,)
            )
            peran = cur.fetchone()
            if not peran:
                conn.close()
                return None
            cur.execute(
                """
                INSERT INTO pengguna (username, password_hash, peran_id,
                                      nama_lengkap, unit_id, is_active)
                VALUES (%s, %s, %s, %s, %s, TRUE)
                RETURNING id, username, nama_lengkap, unit_id;
                """,
                (username, generate_password_hash(password), peran["id"], nama, unit_id),
            )
            row = cur.fetchone()
        conn.commit()
        conn.close()
        return dict(row) if row else None
    except Exception as e:
        print(f"[WARNING] Gagal mendaftarkan pengguna ({e})")
        return None


def daftar_peternak(unit_id: str | None = None, jenis_sapi: str | None = None,
                    limit: int = 200) -> list:
    """Daftar peternak beserta desa, kecamatan, jenis dan jumlah sapi."""
    try:
        klausa, params = [], []
        if unit_id:
            klausa.append("pt.unit_id = %s")
            params.append(str(unit_id).strip())
        if jenis_sapi:
            klausa.append("pt.jenis_sapi = %s")
            params.append(str(jenis_sapi).strip().lower())
        where = ("WHERE " + " AND ".join(klausa)) if klausa else ""
        params.append(int(limit))
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(f"""
                SELECT pt.id, pt.user_id, pt.nama, pt.desa, pt.unit_id,
                       pt.jenis_sapi, pt.jumlah_sapi,
                       COALESCE(u.username, '') AS username,
                       COALESCE(w.nama, pt.unit_id) AS kecamatan
                FROM peternak pt
                LEFT JOIN pengguna u ON pt.user_id = u.id
                LEFT JOIN wilayah w ON pt.unit_id = w.unit_id
                {where}
                ORDER BY pt.id
                LIMIT %s;
            """, params)
            rows = cur.fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception as e:
        print(f"[WARNING] Gagal membaca daftar peternak ({e})")
        return []


def simpan_peternak(data: dict) -> Optional[Dict[str, Any]]:
    """Tambah profil peternak baru."""
    try:
        jenis = str(data.get("jenis_sapi") or "campuran").strip().lower()
        if jenis not in ("potong", "perah", "campuran"):
            jenis = "campuran"
        nama = str(data.get("nama") or "").strip()
        if not nama:
            return None
        unit_id = data.get("unit_id") or None
        unit_id = str(unit_id).strip() if unit_id else None
        cur_user = data.get("user_id")
        try:
            user_id = int(cur_user) if cur_user not in (None, "") else None
        except (ValueError, TypeError):
            user_id = None
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO peternak (user_id, nama, desa, unit_id, jenis_sapi, jumlah_sapi)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id, user_id, nama, desa, unit_id, jenis_sapi, jumlah_sapi;
                """,
                (
                    user_id, nama, str(data.get("desa") or "").strip() or None,
                    unit_id, jenis, int(data.get("jumlah_sapi") or 0),
                ),
            )
            row = cur.fetchone()
        conn.commit()
        conn.close()
        return dict(row) if row else None
    except Exception as e:
        print(f"[WARNING] Gagal menyimpan peternak ({e})")
        return None


def ambil_peternak_by_user(user_id: int) -> Optional[Dict[str, Any]]:
    """Ambil profil peternak milik akun pengguna (GET /api/v1/peternak/me)."""
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT pt.id, pt.user_id, pt.nama, pt.desa, pt.unit_id,
                       pt.jenis_sapi, pt.jumlah_sapi,
                       COALESCE(u.username, '') AS username,
                       COALESCE(w.nama, pt.unit_id) AS kecamatan
                FROM peternak pt
                LEFT JOIN pengguna u ON pt.user_id = u.id
                LEFT JOIN wilayah w ON pt.unit_id = w.unit_id
                WHERE pt.user_id = %s
                ORDER BY pt.id
                LIMIT 1;
                """,
                (int(user_id),),
            )
            row = cur.fetchone()
        conn.close()
        return dict(row) if row else None
    except Exception as e:
        print(f"[WARNING] Gagal membaca profil peternak pengguna ({e})")
        return None


def update_peternak(peternak_id: int, data: dict) -> Optional[Dict[str, Any]]:
    """Perbarui profil peternak (PUT /api/v1/peternak). Hanya field yang dikirim."""
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM peternak WHERE id = %s;", (int(peternak_id),))
            lama = cur.fetchone()
            if not lama:
                conn.close()
                return None

            nama = str(data.get("nama") or lama["nama"]).strip()
            desa = data.get("desa")
            desa = lama["desa"] if desa is None else (str(desa).strip() or None)
            unit_id = data.get("unit_id")
            unit_id = lama["unit_id"] if unit_id is None else (str(unit_id).strip() or None)
            jenis = data.get("jenis_sapi")
            jenis = lama["jenis_sapi"] if jenis is None else str(jenis).strip().lower()
            if jenis not in ("potong", "perah", "campuran"):
                jenis = "campuran"
            try:
                jumlah = int(
                    lama["jumlah_sapi"] if data.get("jumlah_sapi") is None
                    else data.get("jumlah_sapi")
                )
            except (ValueError, TypeError):
                jumlah = int(lama["jumlah_sapi"] or 0)

            cur.execute(
                """
                UPDATE peternak
                SET nama = %s, desa = %s, unit_id = %s, jenis_sapi = %s, jumlah_sapi = %s
                WHERE id = %s
                RETURNING id, user_id, nama, desa, unit_id, jenis_sapi, jumlah_sapi;
                """,
                (nama, desa, unit_id, jenis, max(0, jumlah), int(peternak_id)),
            )
            row = cur.fetchone()
        conn.commit()
        conn.close()
        return dict(row) if row else None
    except Exception as e:
        print(f"[WARNING] Gagal memperbarui peternak ({e})")
        return None


def daftar_populasi(periode: str = "2026-11") -> list:
    """Populasi sapi per kecamatan untuk periode tertentu (perah/potong/total)."""
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT unit_id, periode, sapi_perah, sapi_potong, total_sapi
                FROM populasi WHERE periode = %s ORDER BY unit_id;
                """,
                (str(periode).strip(),),
            )
            rows = cur.fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception as e:
        print(f"[WARNING] Gagal membaca populasi ({e})")
        return []


def simpan_populasi_jenis(unit_id: str, periode: str, jenis_sapi: str,
                          jumlah_sapi: int) -> Optional[Dict[str, Any]]:
    """Input populasi peternak: update sapi_perah atau sapi_potong secara upsert."""
    try:
        jenis = str(jenis_sapi).strip().lower()
        if jenis not in ("perah", "potong"):
            return None
        jumlah = max(0, int(jumlah_sapi or 0))
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO populasi (unit_id, periode, sapi_perah, sapi_potong)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (unit_id, periode) DO UPDATE
                SET sapi_perah = CASE WHEN %s = 'perah'
                                      THEN EXCLUDED.sapi_perah ELSE populasi.sapi_perah END,
                    sapi_potong = CASE WHEN %s = 'potong'
                                       THEN EXCLUDED.sapi_potong ELSE populasi.sapi_potong END,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING unit_id, periode, sapi_perah, sapi_potong, total_sapi;
                """,
                (
                    str(unit_id).strip(), str(periode).strip(),
                    jumlah if jenis == "perah" else 0,
                    jumlah if jenis == "potong" else 0,
                    jenis, jenis,
                ),
            )
            row = cur.fetchone()
        conn.commit()
        conn.close()
        return dict(row) if row else None
    except Exception as e:
        print(f"[WARNING] Gagal menyimpan populasi ({e})")
        return None


def daftar_laporan_penyakit(unit_id: str | None = None, status: str | None = None,
                            limit: int = 200) -> list:
    """Daftar laporan sapi sakit beserta nama peternak dan desa."""
    try:
        klausa, params = [], []
        if unit_id:
            klausa.append("l.unit_id = %s")
            params.append(str(unit_id).strip())
        if status:
            klausa.append("l.status = %s")
            params.append(str(status).strip())
        where = ("WHERE " + " AND ".join(klausa)) if klausa else ""
        params.append(int(limit))
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(f"""
                SELECT l.id, l.peternak_id, l.unit_id,
                       TO_CHAR(l.tanggal, 'YYYY-MM-DD') AS tanggal,
                       l.jumlah_sapi_sakit, l.status, l.dicatat_oleh,
                       l.diverifikasi_oleh,
                       COALESCE(l.jenis_sapi, 'campuran') AS jenis_sapi,
                       COALESCE(l.gejala, '') AS gejala,
                       COALESCE(l.catatan, '') AS catatan,
                       TO_CHAR(l.diverifikasi_at, 'YYYY-MM-DD HH24:MI') AS diverifikasi_at,
                       COALESCE(pt.nama, '') AS peternak_nama,
                       COALESCE(pt.desa, '') AS desa,
                       COALESCE(w.nama, l.unit_id) AS kecamatan
                FROM laporan_penyakit l
                LEFT JOIN peternak pt ON l.peternak_id = pt.id
                LEFT JOIN wilayah w ON l.unit_id = w.unit_id
                {where}
                ORDER BY l.id DESC
                LIMIT %s;
            """, params)
            rows = cur.fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception as e:
        print(f"[WARNING] Gagal membaca laporan penyakit ({e})")
        return []


def simpan_laporan_penyakit(peternak_id: int, unit_id: str, tanggal: str,
                            jumlah_sapi_sakit: int, dicatat_oleh: str,
                            jenis_sapi: str = "campuran", gejala: str = "",
                            catatan: str = "") -> Optional[Dict[str, Any]]:
    """Buat laporan penyakit baru dengan status Diajukan."""
    try:
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO laporan_penyakit
                    (peternak_id, unit_id, tanggal, jumlah_sapi_sakit, status,
                     dicatat_oleh, jenis_sapi, gejala, catatan)
                VALUES (%s, %s, %s, %s, 'Diajukan', %s, %s, %s, %s)
                RETURNING id, peternak_id, unit_id,
                          TO_CHAR(tanggal, 'YYYY-MM-DD') AS tanggal,
                          jumlah_sapi_sakit, status, dicatat_oleh,
                          jenis_sapi, COALESCE(gejala, '') AS gejala,
                          COALESCE(catatan, '') AS catatan;
                """,
                (
                    int(peternak_id), str(unit_id).strip(), str(tanggal),
                    max(0, int(jumlah_sapi_sakit or 0)), str(dicatat_oleh),
                    str(jenis_sapi or "campuran").strip().lower() or "campuran",
                    str(gejala or "").strip() or None,
                    str(catatan or "").strip() or None,
                ),
            )
            row = cur.fetchone()
        conn.commit()
        conn.close()
        return dict(row) if row else None
    except Exception as e:
        print(f"[WARNING] Gagal menyimpan laporan penyakit ({e})")
        return None


def verifikasi_laporan_penyakit(laporan_id: int, status: str,
                                diverifikasi_oleh: str) -> Optional[Dict[str, Any]]:
    """Verifikasi/tolak laporan penyakit oleh petugas puskeswan."""
    try:
        status = str(status).strip()
        if status not in ("Diverifikasi", "Ditolak"):
            return None
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                UPDATE laporan_penyakit
                SET status = %s, diverifikasi_oleh = %s, diverifikasi_at = CURRENT_TIMESTAMP
                WHERE id = %s
                RETURNING id, peternak_id, unit_id, status, diverifikasi_oleh;
                """,
                (status, str(diverifikasi_oleh), int(laporan_id)),
            )
            row = cur.fetchone()
        conn.commit()
        conn.close()
        return dict(row) if row else None
    except Exception as e:
        print(f"[WARNING] Gagal verifikasi laporan penyakit ({e})")
        return None


def daftar_vaksinasi(unit_id: str | None = None, periode: str | None = None,
                     limit: int = 200) -> list:
    """Daftar laporan vaksinasi lengkap dengan jenis sapi/vaksin & status verifikasi."""
    try:
        klausa, params = [], []
        if unit_id:
            klausa.append("v.unit_id = %s")
            params.append(str(unit_id).strip())
        if periode:
            klausa.append("v.periode = %s")
            params.append(str(periode).strip())
        where = ("WHERE " + " AND ".join(klausa)) if klausa else ""
        params.append(int(limit))
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(f"""
                SELECT v.id, v.unit_id, v.periode, v.jumlah_tervaksin,
                       v.jenis_sapi, v.jenis_vaksin, v.cakupan_vaksin_pct,
                       v.status_verifikasi, v.petugas_id,
                       COALESCE(w.nama, v.unit_id) AS kecamatan,
                       COALESCE(u.username, '') AS petugas
                FROM vaksinasi v
                LEFT JOIN wilayah w ON v.unit_id = w.unit_id
                LEFT JOIN pengguna u ON v.petugas_id = u.id
                {where}
                ORDER BY v.periode DESC, v.unit_id
                LIMIT %s;
            """, params)
            rows = cur.fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception as e:
        print(f"[WARNING] Gagal membaca daftar vaksinasi ({e})")
        return []


def simpan_vaksinasi_laporan(unit_id: str, periode: str, jumlah_tervaksin: int,
                             jenis_sapi: str, jenis_vaksin: str,
                             cakupan_pct: float, petugas_id: int | None = None):
    """Catat laporan vaksinasi dari puskeswan (satu baris per unit+periode+jenis sapi)."""
    try:
        jenis = str(jenis_sapi).strip().lower()
        if jenis not in ("potong", "perah", "campuran"):
            jenis = "campuran"
        conn = get_connection(with_db=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO vaksinasi (unit_id, periode, jumlah_tervaksin, jenis_sapi,
                                       jenis_vaksin, cakupan_vaksin_pct, petugas_id,
                                       status_verifikasi)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'Diajukan')
                ON CONFLICT (unit_id, periode, jenis_sapi) DO UPDATE
                SET jumlah_tervaksin = EXCLUDED.jumlah_tervaksin,
                    jenis_vaksin = EXCLUDED.jenis_vaksin,
                    cakupan_vaksin_pct = EXCLUDED.cakupan_vaksin_pct,
                    petugas_id = EXCLUDED.petugas_id,
                    status_verifikasi = 'Diajukan',
                    updated_at = CURRENT_TIMESTAMP
                RETURNING id, unit_id, periode, jumlah_tervaksin, jenis_sapi,
                          jenis_vaksin, cakupan_vaksin_pct, status_verifikasi;
                """,
                (
                    str(unit_id).strip(), str(periode).strip(),
                    max(0, int(jumlah_tervaksin or 0)), jenis,
                    str(jenis_vaksin or "Aftopor").strip(),
                    float(cakupan_pct or 0), petugas_id,
                ),
            )
            row = cur.fetchone()
        conn.commit()
        conn.close()
        return dict(row) if row else None
    except Exception as e:
        print(f"[WARNING] Gagal menyimpan laporan vaksinasi ({e})")
        return None


if __name__ == "__main__":
    init_database()
