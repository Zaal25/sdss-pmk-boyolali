import csv
import json
from pathlib import Path
from flask import Flask, jsonify, render_template

app = Flask(__name__, template_folder="templates", static_folder="static")

BASE_DIR = Path(__file__).resolve().parent.parent
SPATIAL_FILE = BASE_DIR / "data" / "spatial" / "Kabupaten Boyolali-KECAMATAN.geojson"
DATA_FILE = BASE_DIR / "data" / "raw" / "data_pmk_boyolali_template.csv"


def load_pmk_data():
    """Membaca data atribut PMK 22 kecamatan dari file CSV."""
    data = {}
    if DATA_FILE.exists():
        with open(DATA_FILE, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Key by kode_kec and normalized kecamatan name for flexible matching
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
    return data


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

    pmk_data = load_pmk_data()

    # Spatial Join sederhana di backend
    for feature in geojson.get("features", []):
        props = feature.get("properties", {})
        kode = props.get("kode_kec", "").strip()
        nama = props.get("kecamatan", "").strip().lower()

        matched = pmk_data.get(kode) or pmk_data.get(nama)
        if matched:
            props.update(matched)
        else:
            props.update({
                "risk_level": "Tidak Diketahui",
                "risk_score": 0.0,
                "populasi_sapi": 0,
                "kasus_pmk": 0,
                "cakupan_vaksin_pct": 0,
                "faktor_penjelas_xai": "Data belum tersedia."
            })

    return jsonify(geojson)


@app.route("/api/summary")
def get_summary():
    """Menghitung ringkasan statistik Kabupaten Boyolali."""
    pmk_data = load_pmk_data()
    # Unique records by kode_kec
    unique_records = {v["kode_kec"]: v for k, v in pmk_data.items() if "." in str(k)}.values()

    total_populasi = sum(r["populasi_sapi"] for r in unique_records)
    total_kasus = sum(r["kasus_pmk"] for r in unique_records)
    avg_vaksin = sum(r["cakupan_vaksin_pct"] for r in unique_records) / (len(unique_records) or 1)
    
    zona_tinggi = sum(1 for r in unique_records if r["risk_level"] == "Tinggi")
    zona_sedang = sum(1 for r in unique_records if r["risk_level"] == "Sedang")
    zona_rendah = sum(1 for r in unique_records if r["risk_level"] == "Rendah")

    return jsonify({
        "total_kecamatan": len(unique_records),
        "total_populasi_sapi": total_populasi,
        "total_kasus_pmk": total_kasus,
        "rata_cakupan_vaksin": round(avg_vaksin, 1),
        "zonasi": {
            "tinggi": zona_tinggi,
            "sedang": zona_sedang,
            "rendah": zona_rendah
        }
    })


if __name__ == "__main__":
    app.run(debug=True, port=5000)
