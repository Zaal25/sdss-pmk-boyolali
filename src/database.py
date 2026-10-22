import csv
from pathlib import Path
import pymysql
from pymysql.cursors import DictCursor

BASE_DIR = Path(__file__).resolve().parent.parent
CSV_FILE = BASE_DIR / "data" / "raw" / "data_pmk_boyolali_template.csv"

# Konfigurasi Koneksi MySQL (Laragon Default)
DB_CONFIG = {
    "host": "127.0.0.1",
    "port": 3306,
    "user": "root",
    "password": "",
    "charset": "utf8mb4",
    "cursorclass": DictCursor
}

DB_NAME = "sdss_pmk_boyolali"


def get_connection(with_db=True):
    """Mendapatkan objek koneksi ke MySQL."""
    database = DB_NAME if with_db else None
    return pymysql.connect(
        host=str(DB_CONFIG["host"]),
        port=int(DB_CONFIG["port"]),
        user=str(DB_CONFIG["user"]),
        password=str(DB_CONFIG["password"]),
        charset=str(DB_CONFIG["charset"]),
        cursorclass=DictCursor,
        database=database
    )


def init_database():
    """Membuat database dan skema tabel relasional di MySQL Laragon."""
    # 1. Buat Database jika belum ada
    conn_server = get_connection(with_db=False)
    with conn_server.cursor() as cur:
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")
    conn_server.close()

    # 2. Buat Tabel-tabel Relasional
    conn = get_connection(with_db=True)
    with conn.cursor() as cur:
        # Tabel Master: Kecamatan
        cur.execute("""
            CREATE TABLE IF NOT EXISTS `kecamatan` (
                `kode_kec` VARCHAR(10) NOT NULL PRIMARY KEY,
                `nama_kecamatan` VARCHAR(50) NOT NULL,
                `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB;
        """)

        # Tabel Transaksional: Indikator & Hasil Analisis Risiko PMK
        cur.execute("""
            CREATE TABLE IF NOT EXISTS `indikator_pmk` (
                `id` INT AUTO_INCREMENT PRIMARY KEY,
                `kode_kec` VARCHAR(10) NOT NULL,
                `populasi_sapi` INT NOT NULL,
                `kasus_pmk` INT NOT NULL,
                `cakupan_vaksin_pct` INT NOT NULL,
                `curah_hujan_mm` INT NOT NULL,
                `kepadatan_ternak_km2` INT NOT NULL,
                `risk_score` DECIMAL(4, 2) NOT NULL,
                `risk_level` ENUM('Rendah', 'Sedang', 'Tinggi') NOT NULL,
                `faktor_penjelas_xai` TEXT NOT NULL,
                `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                CONSTRAINT `fk_pmk_kecamatan` FOREIGN KEY (`kode_kec`) 
                    REFERENCES `kecamatan` (`kode_kec`) ON DELETE CASCADE
            ) ENGINE=InnoDB;
        """)
        conn.commit()

        # 3. Seed / Migrasi data dari CSV jika tabel masih kosong
        cur.execute("SELECT COUNT(*) AS total FROM `kecamatan`;")
        res = cur.fetchone()
        total_kecamatan = res["total"] if isinstance(res, dict) and "total" in res else 0
        if total_kecamatan == 0 and CSV_FILE.exists():
            print("[INIT] Melakukan seeding data awal 22 kecamatan dari CSV ke MySQL...")
            with open(CSV_FILE, mode="r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    # Insert Master Kecamatan
                    cur.execute(
                        "INSERT INTO `kecamatan` (`kode_kec`, `nama_kecamatan`) VALUES (%s, %s);",
                        (row["kode_kec"].strip(), row["kecamatan"].strip())
                    )
                    # Insert Indikator PMK
                    cur.execute("""
                        INSERT INTO `indikator_pmk` 
                        (`kode_kec`, `populasi_sapi`, `kasus_pmk`, `cakupan_vaksin_pct`, `curah_hujan_mm`, 
                         `kepadatan_ternak_km2`, `risk_score`, `risk_level`, `faktor_penjelas_xai`)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s);
                    """, (
                        row["kode_kec"].strip(),
                        int(row["populasi_sapi"]),
                        int(row["kasus_pmk"]),
                        int(row["cakupan_vaksin_pct"]),
                        int(row["curah_hujan_mm"]),
                        int(row["kepadatan_ternak_km2"]),
                        float(row["risk_score"]),
                        row["risk_level"].strip(),
                        row["faktor_penjelas_xai"].strip()
                    ))
            conn.commit()
            print("[SUCCESS] Seeding 22 kecamatan berhasil masuk ke MySQL!")

    conn.close()


from typing import Any, Dict, Optional


def fetch_pmk_records() -> Optional[Dict[str, Dict[str, Any]]]:
    """Mengambil seluruh data gabungan kecamatan dan indikator PMK dari MySQL."""
    try:
        conn = get_connection(with_db=True)
        with conn.cursor() as cur:
            query = """
                SELECT 
                    k.kode_kec,
                    k.nama_kecamatan AS kecamatan,
                    p.populasi_sapi,
                    p.kasus_pmk,
                    p.cakupan_vaksin_pct,
                    p.curah_hujan_mm,
                    p.kepadatan_ternak_km2,
                    p.risk_score,
                    p.risk_level,
                    p.faktor_penjelas_xai,
                    p.updated_at
                FROM `kecamatan` k
                JOIN `indikator_pmk` p ON k.kode_kec = p.kode_kec;
            """
            cur.execute(query)
            rows = cur.fetchall()
        conn.close()
        # Buat dictionary lookup berdasarkan kode dan nama
        data: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            record = dict(r)
            record["risk_score"] = float(record["risk_score"])
            data[str(record["kode_kec"]).strip()] = record
            data[str(record["kecamatan"]).strip().lower()] = record
        return data
    except Exception as e:
        print(f"[WARNING] Gagal membaca data dari MySQL ({e}), menggunakan fallback CSV...")
        return None


if __name__ == "__main__":
    init_database()
