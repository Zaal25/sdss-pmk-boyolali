"""
Skrip Pengujian PostgreSQL & Ekstensi PostGIS
SDSS PMK Boyolali - Tahap 1

Fungsi:
1. Memverifikasi library spasial & database Python (psycopg2/psycopg, geopandas, shapely, sqlalchemy, geoalchemy2).
2. Menguji koneksi ke server PostgreSQL lokal.
3. Membuat database 'sdss_pmk_boyolali' jika belum ada.
4. Memasang dan menguji ekstensi 'postgis'.
5. Memverifikasi fungsionalitas geospasial (ST_Point, Shapely, GeoPandas).
"""

import argparse
import os
import socket
import sys
from pathlib import Path

# Muat variabel environment dari .env jika ada
BASE_DIR = Path(__file__).resolve().parent.parent
env_file = BASE_DIR / ".env"

if env_file.exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(env_file)
    except ImportError:
        pass


def print_banner():
    print("=" * 70)
    print("  🐘 PENGUJIAN POSTGRESQL & EKSTENSI POSTGIS")
    print("  Sistem Pendukung Keputusan Spasial (SDSS) PMK Boyolali")
    print("=" * 70)


def check_python_libraries():
    print("\n[Langkah 1/5] Memeriksa Library Python (GIS & PostgreSQL)...")
    libs = [
        ("psycopg", "psycopg (v3)"),
        ("psycopg2", "psycopg2-binary"),
        ("shapely", "Shapely"),
        ("geopandas", "GeoPandas"),
        ("sqlalchemy", "SQLAlchemy"),
        ("geoalchemy2", "GeoAlchemy2"),
    ]
    
    missing = []
    for mod_name, label in libs:
        try:
            mod = __import__(mod_name)
            ver = getattr(mod, "__version__", "terpasang")
            print(f"  ✅ {label:<20}: Versi {ver}")
        except ImportError:
            print(f"  ❌ {label:<20}: Belum terpasang!")
            missing.append(mod_name)
            
    if missing:
        print("\n  ⚠️  Beberapa library belum terpasang. Jalankan:")
        print("     pip install -r requirements.txt")
        return False
    return True


def check_tcp_connection(host, port):
    print(f"\n[Langkah 2/5] Menguji Port Server PostgreSQL ({host}:{port})...")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(3.0)
    try:
        s.connect((host, int(port)))
        s.close()
        print(f"  ✅ Port {port} aktif dan dapat dihubungi.")
        return True
    except (socket.timeout, ConnectionRefusedError, OSError):
        print(f"  ❌ Gagal terhubung ke {host}:{port}.")
        print("  ℹ️  Penyebab kemungkinan:")
        print("     1. Service PostgreSQL belum dijalankan di Windows Services (services.msc).")
        print("     2. PostgreSQL belum diinstal di komputer.")
        print("     3. Port PostgreSQL bukan 5432.")
        return False


def test_postgresql_and_postgis(host, port, user, password, dbname):
    print(f"\n[Langkah 3/5] Menguji Autentikasi & Koneksi Server PostgreSQL...")
    try:
        import psycopg2
        from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
    except ImportError:
        print("  ❌ psycopg2 tidak tersedia. Instal dengan 'pip install psycopg2-binary'.")
        return False

    # 1. Coba koneksi ke default database 'postgres'
    conn = None
    try:
        conn = psycopg2.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            dbname="postgres",
            connect_timeout=5
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        print(f"  ✅ Berhasil masuk ke server PostgreSQL sebagai user '{user}'.")
    except psycopg2.OperationalError as e:
        print(f"  ❌ Gagal login ke PostgreSQL: {e}")
        print("  💡 Tips: Periksa user/password di file .env atau jalankan dengan argumen:")
        print("     python scripts/test_postgres_postgis.py --password <password_anda>")
        return False

    # 2. Periksa / Buat Database Baru
    print(f"\n[Langkah 4/5] Memeriksa / Membuat Database '{dbname}'...")
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (dbname,))
            exists = cur.fetchone()
            if not exists:
                print(f"  ℹ️  Database '{dbname}' belum ada. Membuat database baru...")
                cur.execute(f'CREATE DATABASE "{dbname}" WITH ENCODING \'UTF8\';')
                print(f"  ✅ Database '{dbname}' berhasil dibuat.")
            else:
                print(f"  ✅ Database '{dbname}' sudah tersedia.")
    except Exception as e:
        print(f"  ❌ Gagal membuat database '{dbname}': {e}")
        conn.close()
        return False
    finally:
        conn.close()

    # 3. Masuk ke database target dan pasang ekstensi PostGIS
    print(f"\n[Langkah 5/5] Mengaktifkan & Menguji Ekstensi PostGIS di '{dbname}'...")
    try:
        conn_db = psycopg2.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            dbname=dbname,
            connect_timeout=5
        )
        conn_db.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        with conn_db.cursor() as cur:
            # Buat ekstensi PostGIS
            cur.execute("CREATE EXTENSION IF NOT EXISTS postgis;")
            
            # Cek versi PostGIS
            cur.execute("SELECT PostGIS_Full_Version();")
            postgis_ver = cur.fetchone()[0]
            print(f"  ✅ Ekstensi PostGIS AKTIF!")
            print(f"     Info Versi: {postgis_ver.splitlines()[0]}")
            
            # Coba query spasial sederhana (Koordinat Boyolali: 110.596 E, -7.534 S)
            cur.execute("SELECT ST_AsText(ST_SetSRID(ST_Point(110.596, -7.534), 4326));")
            geom_text = cur.fetchone()[0]
            print(f"  ✅ Uji Geometri Spasial: Berhasil membuat titik {geom_text} (SRID 4326)")
            
        conn_db.close()
        return True
    except psycopg2.Error as e:
        print(f"  ❌ Terjadi kesalahan saat mengaktifkan PostGIS: {e}")
        print("\n  💡 Solusi Ekstensi PostGIS:")
        print("     Jika muncul error 'extension \"postgis\" is not available':")
        print("     1. Buka 'Application Stack Builder' dari Start Menu.")
        print("     2. Pilih instalasi PostgreSQL Anda.")
        print("     3. Di kategori 'Spatial Extensions', centang 'PostGIS Bundle'.")
        print("     4. Lanjutkan instalasi hingga selesai.")
        return False


def test_geopandas_integration():
    print("\n[Pengujian Ekstra] Memverifikasi Integrasi GeoPandas & Shapely...")
    try:
        import geopandas as gpd
        from shapely.geometry import Polygon
        
        # Contoh poligon sederhana
        poly = Polygon([(110.5, -7.5), (110.6, -7.5), (110.6, -7.6), (110.5, -7.6)])
        gdf = gpd.GeoDataFrame([{"kecamatan": "Boyolali Test"}], geometry=[poly], crs="EPSG:4326")
        bounds = gdf.total_bounds
        print(f"  ✅ GeoPandas DataFrame berhasil diuji (CRS: {gdf.crs}, Objek: {gdf.geometry.geom_type.iloc[0]}).")
        return True
    except Exception as e:
        print(f"  ❌ GeoPandas error: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Uji PostgreSQL & PostGIS SDSS PMK Boyolali")
    parser.add_argument("--host", default=os.getenv("DB_HOST", "127.0.0.1"), help="Host PostgreSQL (default: 127.0.0.1)")
    parser.add_argument("--port", default=os.getenv("DB_PORT", "5432"), help="Port PostgreSQL (default: 5432)")
    parser.add_argument("--user", default=os.getenv("DB_USER", "postgres"), help="User PostgreSQL (default: postgres)")
    parser.add_argument("--password", default=os.getenv("DB_PASSWORD", "postgres"), help="Password PostgreSQL")
    parser.add_argument("--dbname", default=os.getenv("DB_NAME", "sdss_pmk_boyolali"), help="Nama Database (default: sdss_pmk_boyolali)")
    args = parser.parse_args()

    print_banner()
    
    # 1. Cek Libs
    libs_ok = check_python_libraries()
    geo_ok = test_geopandas_integration()
    
    if not (libs_ok and geo_ok):
        print("\n❌ Pengujian dependensi Python belum selesai. Silakan periksa kembali.")
        sys.exit(1)

    # 2. Cek Koneksi TCP Port
    tcp_ok = check_tcp_connection(args.host, args.port)
    if not tcp_ok:
        print("\n" + "=" * 70)
        print("  ⚠️  SERVER POSTGRESQL BELUM TERDETEKSI AKTIF")
        print("=" * 70)
        print("  Jika Anda belum menginstal PostgreSQL & PostGIS, silakan ikuti langkah berikut:")
        print("  1. Unduh installer resmi PostgreSQL untuk Windows di:")
        print("     👉 https://www.enterprisedb.com/downloads/postgres-postgresql-downloads")
        print("  2. Jalankan installer (pilih versi 15 atau 16 disarankan).")
        print("  3. Di akhir proses instalasi, centang kotak 'Stack Builder'.")
        print("  4. Di Stack Builder, buka menu 'Spatial Extensions' -> pilih 'PostGIS Bundle'.")
        print("  5. Setelah selesai instal, jalankan kembali skrip ini:")
        print(f"     python scripts/test_postgres_postgis.py --password <password_anda>")
        print("=" * 70)
        sys.exit(2)

    # 3. Uji Database & PostGIS
    db_ok = test_postgresql_and_postgis(args.host, args.port, args.user, args.password, args.dbname)
    
    if db_ok:
        print("\n" + "=" * 70)
        print("  🎉 SELAMAT! TAHAP 1 SELESAI DENGAN SUKSES!")
        print("  PostgreSQL & PostGIS telah aktif dan siap digunakan untuk Tahap 2.")
        print(f"  Database target: '{args.dbname}'")
        print("=" * 70)
    else:
        print("\n" + "=" * 70)
        print("  ⚠️  Pengujian PostgreSQL/PostGIS belum berhasil sepenuhnya.")
        print("  Silakan sesuaikan konfigurasi kredensial di file .env lalu ulangi.")
        print("=" * 70)
        sys.exit(3)


if __name__ == "__main__":
    main()
