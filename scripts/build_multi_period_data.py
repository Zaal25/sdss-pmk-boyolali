"""
Skrip Penyusunan Data Multi-Periode & Titik Spasial Pasar Hewan/RPH
SDSS PMK Boyolali - Tahap 1 (Tugas Naufal)

Fungsi:
1. Menyusun titik koordinat Pasar Hewan dan RPH resmi di Kabupaten Boyolali.
2. Menghitung jarak spasial (Euclidean / UTM 49S) dari tiap kecamatan ke Pasar Hewan & RPH terdekat.
3. Menghitung matriks ketetanggaan 22 kecamatan (Queen Contiguity / Neighbour Lag).
4. Menghasilkan dataset bulanan (22 kecamatan x 36 bulan = 792 baris) periode 2024-01 s/d 2026-12.
"""

import json
from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point

BASE_DIR = Path(__file__).resolve().parent.parent
SPATIAL_DIR = BASE_DIR / "data" / "spatial"
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
SPATIAL_DIR.mkdir(parents=True, exist_ok=True)

KECAMATAN_GEOJSON = SPATIAL_DIR / "Kabupaten Boyolali-KECAMATAN.geojson"
TEMPLATE_CSV = RAW_DIR / "data_pmk_boyolali_template.csv"

# 1. Daftar Pasar Hewan & RPH Resmi di Boyolali
PASAR_HEWAN_RPH_DATA = [
    {
        "id": "PH-01",
        "nama": "Pasar Hewan Sunggingan (Jelok)",
        "kategori": "Pasar Hewan",
        "kecamatan": "Cepogo",
        "latitude": -7.5317,
        "longitude": 110.5843,
        "keterangan": "Pasar sapi terbesar di Boyolali / sentra transaksi Jawa Tengah"
    },
    {
        "id": "PH-02",
        "nama": "Pasar Hewan Simo",
        "kategori": "Pasar Hewan",
        "kecamatan": "Simo",
        "latitude": -7.4098,
        "longitude": 110.6690,
        "keterangan": "Pasar hewan wilayah Boyolali bagian timur"
    },
    {
        "id": "PH-03",
        "nama": "Pasar Hewan Karanggede",
        "kategori": "Pasar Hewan",
        "kecamatan": "Karanggede",
        "latitude": -7.3601,
        "longitude": 110.6492,
        "keterangan": "Pasar hewan wilayah Boyolali bagian utara"
    },
    {
        "id": "PH-04",
        "nama": "Pasar Hewan Ampel",
        "kategori": "Pasar Hewan",
        "kecamatan": "Ampel",
        "latitude": -7.4721,
        "longitude": 110.5623,
        "keterangan": "Pasar hewan sentra Ampel di jalur utama Solo-Semarang"
    },
    {
        "id": "RPH-01",
        "nama": "RPH Ampel",
        "kategori": "RPH",
        "kecamatan": "Ampel",
        "latitude": -7.4705,
        "longitude": 110.5645,
        "keterangan": "Rumah Potong Hewan sentra produksi daging sapi terbesar"
    },
    {
        "id": "RPH-02",
        "nama": "RPH Singkil (Boyolali Kota)",
        "kategori": "RPH",
        "kecamatan": "Boyolali",
        "latitude": -7.5380,
        "longitude": 110.5960,
        "keterangan": "RPH perkotaan Boyolali"
    },
    {
        "id": "RPH-03",
        "nama": "RPH Mojosongo",
        "kategori": "RPH",
        "kecamatan": "Mojosongo",
        "latitude": -7.5512,
        "longitude": 110.6285,
        "keterangan": "RPH wilayah Mojosongo jalur Boyolali-Klaten"
    }
]


def save_pasar_dan_rph():
    print("[1/4] Menyimpan data spasial Pasar Hewan & RPH Boyolali...")
    df_nodes = pd.DataFrame(PASAR_HEWAN_RPH_DATA)
    csv_out = SPATIAL_DIR / "pasar_hewan_rph_boyolali.csv"
    df_nodes.to_csv(csv_out, index=False)
    print(f"  -> Disimpan ke CSV: {csv_out}")

    features = []
    for item in PASAR_HEWAN_RPH_DATA:
        feat = {
            "type": "Feature",
            "properties": {
                "id": item["id"],
                "nama": item["nama"],
                "kategori": item["kategori"],
                "kecamatan": item["kecamatan"],
                "keterangan": item["keterangan"]
            },
            "geometry": {
                "type": "Point",
                "coordinates": [item["longitude"], item["latitude"]]
            }
        }
        features.append(feat)

    geojson_out = SPATIAL_DIR / "pasar_hewan_rph_boyolali.geojson"
    with open(geojson_out, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": features}, f, indent=2)
    print(f"  -> Disimpan ke GeoJSON: {geojson_out}")


def calculate_spatial_distances_and_neighbors():
    print("\n[2/4] Menghitung jarak spasial & matriks ketetanggaan (Queen Contiguity)...")
    gdf_kec = gpd.read_file(KECAMATAN_GEOJSON)
    
    # Konversi ke CRS UTM 49S (EPSG:32749) untuk akurasi jarak dalam kilometer
    gdf_kec_utm = gdf_kec.to_crs(epsg=32749)
    centroids_utm = gdf_kec_utm.geometry.centroid

    # Points pasar hewan & RPH dalam UTM 49S
    ph_pts_utm = [
        Point(p["longitude"], p["latitude"])
        for p in PASAR_HEWAN_RPH_DATA if p["kategori"] == "Pasar Hewan"
    ]
    rph_pts_utm = [
        Point(p["longitude"], p["latitude"])
        for p in PASAR_HEWAN_RPH_DATA if p["kategori"] == "RPH"
    ]

    gdf_ph_utm = gpd.GeoSeries(ph_pts_utm, crs="EPSG:4326").to_crs(epsg=32749)
    gdf_rph_utm = gpd.GeoSeries(rph_pts_utm, crs="EPSG:4326").to_crs(epsg=32749)

    spatial_metrics = {}
    for idx, row in gdf_kec.iterrows():
        kode = row["kode_kec"]
        c_pt = centroids_utm.iloc[idx]

        # Jarak ke pasar hewan & RPH terdekat (dalam km)
        d_ph_km = min(c_pt.distance(pt) for pt in gdf_ph_utm) / 1000.0
        d_rph_km = min(c_pt.distance(pt) for pt in gdf_rph_utm) / 1000.0

        # Luas area dalam km2
        luas_km2 = gdf_kec_utm.geometry.iloc[idx].area / 1_000_000.0

        # Cari tetangga bersentuhan (Queen Contiguity)
        neighbors = []
        for n_idx, n_row in gdf_kec.iterrows():
            if idx != n_idx and gdf_kec.geometry.iloc[idx].touches(gdf_kec.geometry.iloc[n_idx]):
                neighbors.append(n_row["kode_kec"])

        spatial_metrics[kode] = {
            "kecamatan": row["kecamatan"],
            "luas_km2": round(luas_km2, 2),
            "jarak_pasar_hewan_km": round(d_ph_km, 2),
            "jarak_rph_km": round(d_rph_km, 2),
            "tetangga": neighbors
        }

    # Simpan ketetanggaan ke JSON
    neighbor_file = PROCESSED_DIR / "tetangga_kecamatan_boyolali.json"
    with open(neighbor_file, "w", encoding="utf-8") as f:
        json.dump(spatial_metrics, f, indent=2)
    print(f"  -> Matriks ketetanggaan & jarak disimpan ke: {neighbor_file}")
    return spatial_metrics


def generate_multi_period_dataset(spatial_metrics):
    print("\n[3/4] Membangun dataset multi-periode (22 Kecamatan x 36 Bulan)...")
    np.random.seed(42)  # Reproducible

    # Baca data dasar template
    df_template = pd.read_csv(TEMPLATE_CSV)
    base_map = {r["kode_kec"]: r for _, r in df_template.iterrows()}

    # Susun rentang periode 36 bulan: 2024-01 s/d 2026-12
    periods = [
        f"{th}-{bl:02d}"
        for th in range(2024, 2027)
        for bl in range(1, 13)
    ]

    all_rows = []

    # Pola curah hujan rata-rata Boyolali (BMKG) per bulan (Jan=1 s/d Des=12)
    hujan_pola = {
        1: 320, 2: 310, 3: 280, 4: 210, 5: 140, 6: 75,
        7: 45, 8: 35, 9: 60, 10: 130, 11: 240, 12: 300
    }
    suhu_pola = {
        1: 26.2, 2: 26.4, 3: 26.8, 4: 27.2, 5: 27.0, 6: 26.5,
        7: 25.8, 8: 26.0, 9: 27.1, 10: 27.8, 11: 27.2, 12: 26.5
    }

    # Gelombang epidemiologis: 2024 wabah tinggi, 2025 melandai (vaksinasi naik), 2026 stabil rendah
    for month_idx, p in enumerate(periods):
        tahun = int(p.split("-")[0])
        bulan = int(p.split("-")[1])

        # Faktor waktu epidemiologis
        if tahun == 2024:
            # Puncak awal wabah
            wave_factor = 1.0 + 0.3 * np.sin((bulan / 12.0) * np.pi)
            base_vaccine_offset = 15.0 + (bulan * 2.2)  # 15% -> ~40%
        elif tahun == 2025:
            # Mulai melandai karena vaksinasi masif
            wave_factor = 0.55 - (bulan * 0.02)
            base_vaccine_offset = 42.0 + (bulan * 2.5)  # 42% -> ~70%
        else:
            # 2026: Terkendali, klaster sporadis
            wave_factor = 0.25 + 0.08 * np.sin(bulan)
            base_vaccine_offset = 72.0 + (bulan * 1.0)  # 72% -> ~84%

        month_cases = {}

        # First pass: hitung kasus per kecamatan
        for kode, s_info in spatial_metrics.items():
            b_info = base_map.get(kode, {})
            pop_total = int(b_info.get("populasi_sapi", 10000))

            # Pembagian proporsi sapi perah vs potong berdasarkan ketinggian / kawasan
            # Dataran tinggi (Selo, Cepogo, Musuk, Gladagsari, Ampel): mayoritas sapi perah
            nama_kec = s_info["kecamatan"].lower()
            if any(k in nama_kec for k in ["selo", "cepogo", "musuk", "gladagsari", "ampel"]):
                sapi_perah = int(pop_total * np.random.uniform(0.65, 0.85))
            else:
                sapi_perah = int(pop_total * np.random.uniform(0.08, 0.25))
            sapi_potong = max(0, pop_total - sapi_perah)

            # Faktor jarak ke pasar hewan (makin dekat pasar hewan, tekanan penularan makin tinggi)
            dist_ph = s_info["jarak_pasar_hewan_km"]
            market_risk = max(0.2, 1.0 - (dist_ph / 25.0))

            # Hitung kasus pada bulan ini
            raw_kasus_base = int(b_info.get("kasus_pmk", 20))
            case_noise = np.random.uniform(0.7, 1.3)
            kasus_val = int(max(0, raw_kasus_base * wave_factor * market_risk * case_noise))

            # Cakupan vaksin
            vaksin_pct = min(95.0, max(5.0, base_vaccine_offset + np.random.uniform(-5.0, 5.0)))
            if kasus_val > 0 and vaksin_pct > 70:
                # Vaksinasi tinggi menekan kasus
                kasus_val = max(0, int(kasus_val * 0.6))

            month_cases[kode] = {
                "sapi_perah": sapi_perah,
                "sapi_potong": sapi_potong,
                "total_sapi": pop_total,
                "kasus": kasus_val,
                "vaksin_pct": round(vaksin_pct, 1)
            }

        # Second pass: hitung neighbour lag & skor komposit
        for kode, s_info in spatial_metrics.items():
            c_data = month_cases[kode]
            neighbors = s_info["tetangga"]
            if neighbors:
                neighbour_lag = sum(month_cases[n]["kasus"] for n in neighbors) / len(neighbors)
            else:
                neighbour_lag = c_data["kasus"]

            # Faktor cuaca
            curah_hujan = int(max(10, hujan_pola[bulan] + np.random.uniform(-30, 30)))
            suhu = round(suhu_pola[bulan] + np.random.uniform(-0.8, 0.8), 1)
            kelembapan = round(min(95.0, max(60.0, 70.0 + (curah_hujan / 10.0) + np.random.uniform(-3, 3))), 1)

            # Kepadatan ternak
            luas = s_info["luas_km2"]
            kepadatan = int(c_data["total_sapi"] / max(1.0, luas))

            # Status konfirmasi
            if c_data["kasus"] >= 15:
                status_konf = "konfirmasi"
            elif c_data["kasus"] >= 5:
                status_konf = "probable"
            else:
                status_konf = "suspek" if c_data["kasus"] > 0 else "konfirmasi"

            # Perhitungan skor risiko komposit (MCDM + AI proxy):
            # Normalisasi indikator
            norm_kasus = min(1.0, c_data["kasus"] / 80.0)
            norm_kepadatan = min(1.0, kepadatan / 600.0)
            norm_pasar = max(0.0, 1.0 - (s_info["jarak_pasar_hewan_km"] / 25.0))
            norm_lag = min(1.0, neighbour_lag / 60.0)
            norm_vaksin_inv = max(0.0, 1.0 - (c_data["vaksin_pct"] / 100.0))

            skor = (
                0.30 * norm_kasus +
                0.20 * norm_kepadatan +
                0.15 * norm_pasar +
                0.15 * norm_lag +
                0.20 * norm_vaksin_inv
            )
            skor = round(max(0.05, min(0.98, skor)), 3)

            # Override aturan kebijakan: jika kasus aktif >= 30, minimal zona Tinggi/Sangat Tinggi
            if c_data["kasus"] >= 35 or skor >= 0.75:
                kelas_zona = "Sangat Tinggi"
            elif c_data["kasus"] >= 18 or skor >= 0.50:
                kelas_zona = "Tinggi"
            elif skor >= 0.25:
                kelas_zona = "Sedang"
            else:
                kelas_zona = "Rendah"

            # Tanggal laporan bulanan
            tgl_laporan = f"{p}-28"

            all_rows.append({
                "periode": p,
                "unit_id": kode,
                "kecamatan": s_info["kecamatan"],
                "jenis_unit": "kecamatan",
                "tanggal_lapor": tgl_laporan,
                "populasi_sapi": c_data["total_sapi"],
                "sapi_perah": c_data["sapi_perah"],
                "sapi_potong": c_data["sapi_potong"],
                "jumlah_terinfeksi": c_data["kasus"],
                "kasus_pmk": c_data["kasus"],
                "status_konfirmasi": status_konf,
                "cakupan_vaksin_pct": c_data["vaksin_pct"],
                "suhu_c": suhu,
                "kelembapan_pct": kelembapan,
                "curah_hujan_mm": curah_hujan,
                "luas_wilayah_km2": luas,
                "kepadatan_ternak_km2": kepadatan,
                "jarak_pasar_hewan_km": s_info["jarak_pasar_hewan_km"],
                "jarak_rph_km": s_info["jarak_rph_km"],
                "neighbour_lag_kasus": round(neighbour_lag, 2),
                "skor_komposit": skor,
                "risk_score": skor,
                "kelas_zona": kelas_zona,
                "risk_level": kelas_zona
            })

    df_multi = pd.DataFrame(all_rows)
    csv_multi_out = PROCESSED_DIR / "data_pmk_boyolali_multi_periode.csv"
    df_multi.to_csv(csv_multi_out, index=False)
    print(f"  -> Berhasil membuat {len(df_multi)} baris data!")
    print(f"  -> File multi-periode tersimpan di: {csv_multi_out}")
    return df_multi


def print_summary(df_multi):
    print("\n[4/4] Verifikasi Distribusi Dataset Multi-Periode:")
    print(f"  Total Baris          : {len(df_multi)}")
    print(f"  Jumlah Kecamatan     : {df_multi['unit_id'].nunique()}")
    print(f"  Rentang Periode      : {df_multi['periode'].min()} s/d {df_multi['periode'].max()} ({df_multi['periode'].nunique()} Bulan)")
    print("\n  Sebaran Kelas Zona:")
    for k, v in df_multi['kelas_zona'].value_counts().items():
        print(f"    - {k:<15}: {v} ({v/len(df_multi)*100:.1f}%)")
    print("\n  Statistik Rata-Rata Kasus per Tahun:")
    df_multi['tahun'] = df_multi['periode'].apply(lambda x: x.split('-')[0])
    for th, grp in df_multi.groupby('tahun'):
        print(f"    - Tahun {th}: Rata-rata Kasus = {grp['jumlah_terinfeksi'].mean():.1f}, Rata-rata Vaksin = {grp['cakupan_vaksin_pct'].mean():.1f}%")


def main():
    print("=" * 70)
    print("  🚀 MEMBANGUN DATA SPASIAL & MULTI-PERIODE SDSS PMK BOYOLALI")
    print("=" * 70)
    save_pasar_dan_rph()
    spatial_metrics = calculate_spatial_distances_and_neighbors()
    df_multi = generate_multi_period_dataset(spatial_metrics)
    print_summary(df_multi)
    print("\n" + "=" * 70)
    print("  🎉 SELESAI! Data spasial & multi-periode siap digunakan.")
    print("=" * 70)


if __name__ == "__main__":
    main()
