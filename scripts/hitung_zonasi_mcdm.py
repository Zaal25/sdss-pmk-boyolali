"""
Menjalankan jalur pakar MCDM (AHP + SAW) + aturan override - Tahap 2 nomor 2.

Alur:
  CSV multi-periode -> skor AI P(i) dari pmk_model.pkl
                    -> skor pakar S(i) dari AHP/SAW
                    -> Z(i) = alpha*P(i) + (1-alpha)*S(i)
                    -> kelas 4 zona + aturan override
                    -> tabel PostGIS `zona` (fallback JSON/CSV)

Cara pakai:
  python scripts/hitung_zonasi_mcdm.py
  python scripts/hitung_zonasi_mcdm.py --data <csv> --alpha 0.6 --mode expected
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "models"))

import joblib  # noqa: E402
import pandas as pd  # noqa: E402
from psycopg2.extras import Json  # noqa: E402

import mcdm  # noqa: E402
import train_model as tm  # noqa: E402
from database import get_connection  # noqa: E402

MODEL_FILE = ROOT / "src" / "models" / "pmk_model.pkl"
REPORT_FILE = ROOT / "src" / "models" / "mcdm_report.json"
PENDING_FILE = ROOT / "src" / "models" / "zona_pending.json"
CSV_OUT = ROOT / "data" / "processed" / "zonasi_mcdm.csv"


def parse_args():
    p = argparse.ArgumentParser(description="Hitung zona komposit AHP/SAW + AI")
    p.add_argument("--data", type=Path, default=tm.DEFAULT_DATA, help="CSV dataset")
    p.add_argument("--alpha", type=float, default=0.6, help="Bobot skor AI pada Z(i)")
    p.add_argument("--mode", choices=["expected", "prob_high"], default="expected")
    p.add_argument("--skip-db", action="store_true", help="Jangan menulis ke PostGIS")
    return p.parse_args()


def simpan_ke_postgis(result, metadata):
    ambang = {
        "alpha": metadata["alpha"],
        "mode_P": metadata["mode_P"],
        "batas": metadata["batas_zona"],
        "bobot_ahp": metadata["ahp"]["bobot"],
        "CR": metadata["ahp"]["CR"],
    }
    conn = get_connection(with_db=True)
    with conn.cursor() as cur:
        for row in result.itertuples(index=False):
            cur.execute(
                """
                INSERT INTO zona (unit_id, periode, skor_komposit, kelas_zona,
                                  ambang, aturan_override)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (unit_id, periode) DO UPDATE SET
                    skor_komposit = EXCLUDED.skor_komposit,
                    kelas_zona = EXCLUDED.kelas_zona,
                    ambang = EXCLUDED.ambang,
                    aturan_override = EXCLUDED.aturan_override,
                    created_at = CURRENT_TIMESTAMP
                """,
                (
                    row.unit_id,
                    row.periode,
                    float(row.skor_komposit),
                    row.kelas_zona,
                    Json(ambang),
                    str(row.aturan_override),
                ),
            )
    conn.commit()
    conn.close()
    print(f"[DB] {len(result)} baris zona tersimpan/diperbarui di tabel PostGIS `zona`.")


def main():
    args = parse_args()
    print("=" * 72)
    print("  TAHAP 2 / NOMOR 2 - JALUR PAKAR MCDM (AHP + SAW) + OVERRIDE")
    print("=" * 72)

    if not MODEL_FILE.exists():
        raise FileNotFoundError(f"Model aktif tidak ditemukan: {MODEL_FILE}. Jalankan train_model.py dulu.")

    df = pd.read_csv(args.data)
    required = tm.FEATURE_COLS + ["unit_id", "periode", "kasus_pmk", "status_konfirmasi"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Kolom wajib tidak ada: {missing}")

    df["status_konfirmasi"] = df["status_konfirmasi"].fillna("").astype(str)

    model = joblib.load(MODEL_FILE)
    result, metadata = mcdm.hitung_zonasi(
        df,
        model,
        tm.FEATURE_COLS,
        alpha=args.alpha,
        mode=args.mode,
    )

    print("\n[AHP] Bobot kriteria:")
    for col, w in metadata["ahp"]["bobot"].items():
        print(f"  {col:<24}: {w*100:6.2f}%")
    print(f"  Consistency Ratio (CR): {metadata['ahp']['CR']} "
          f"({'konsisten' if metadata['ahp']['konsisten'] else 'TIDAK konsisten'})")
    print(f"\n[KOMPOSIT] Z(i) = {args.alpha}*P(i) + {1-args.alpha:.2f}*S(i), mode P={args.mode}")

    distribusi = result["kelas_zona"].value_counts().to_dict()
    print("\n[DISTRIBUSI ZONA]")
    for kelas in mcdm.KELAS:
        n = int(distribusi.get(kelas, 0))
        print(f"  {kelas:<15}: {n:>4} baris ({n/len(result)*100:5.1f}%)")

    n_override = sum(
        1 for a in result["aturan_override"] if "override:" in str(a)
    )
    print(f"[OVERRIDE] {n_override} baris dinaikkan kelasnya oleh aturan pakar.")

    result.to_csv(CSV_OUT, index=False)
    print(f"[SAVED] Detail per kecamatan/periode: {CSV_OUT.relative_to(ROOT)}")

    laporan = {
        "versi": "v2.0.0-mcdm",
        "tanggal": datetime.now().isoformat(timespec="seconds"),
        "data_source": str(args.data),
        "jumlah_baris": len(result),
        "distribusi_zona": distribusi,
        "jumlah_override_aktif": n_override,
        **metadata,
    }
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        json.dump(laporan, f, indent=2, ensure_ascii=False)
    print(f"[SAVED] Laporan metode: {REPORT_FILE.relative_to(ROOT)}")

    if not args.skip_db:
        try:
            simpan_ke_postgis(result, metadata)
        except Exception as exc:
            print(f"[DB] PostGIS tidak tersedia ({exc}). Fallback ke zona_pending.json.")
            with open(PENDING_FILE, "w", encoding="utf-8") as f:
                json.dump({
                    "catatan": "Import ke tabel zona saat PostGIS aktif.",
                    "records": result.to_dict(orient="records"),
                }, f, indent=2, ensure_ascii=False)

    print("\n" + "=" * 72)
    print("  SELESAI - Tahap 2 nomor 2 (AHP/SAW + aturan override)")
    print("=" * 72)


if __name__ == "__main__":
    main()
