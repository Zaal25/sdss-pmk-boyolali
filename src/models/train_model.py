import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import shap

# Tambahkan path src agar bisa import database
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from database import fetch_pmk_records

MODEL_DIR = BASE_DIR / "models"
MODEL_DIR.mkdir(exist_ok=True)

MODEL_FILE = MODEL_DIR / "pmk_model.pkl"
EXPLAINER_FILE = MODEL_DIR / "shap_explainer.pkl"
METRICS_FILE = MODEL_DIR / "evaluation_metrics.json"

FEATURE_COLS = [
    "populasi_sapi",
    "kasus_pmk",
    "cakupan_vaksin_pct",
    "curah_hujan_mm",
    "kepadatan_ternak_km2"
]


def load_dataset():
    """Mengambil data dari MySQL untuk pelatihan model."""
    records = fetch_pmk_records()
    if not records:
        print("[ERROR] Gagal mengambil data dari MySQL. Pastikan Laragon berjalan.")
        sys.exit(1)

    # Ambil baris unik berdasarkan kode_kec (karena dict punya key nama dan kode)
    unique_data = [v for k, v in records.items() if "." in str(k)]
    df = pd.DataFrame(unique_data)

    print(f"[DATA] Berhasil memuat {len(df)} data kecamatan dari MySQL.")
    return df


def train_and_evaluate():
    """Melatih model Random Forest dan menghitung Explainable AI via SHAP."""
    df = load_dataset()

    X = df[FEATURE_COLS].copy()
    y = df["risk_score"].astype(float).values

    print("\n[TRAINING] Melatih model Random Forest Regressor (100 Decision Trees)...")
    model = RandomForestRegressor(
        n_estimators=100,
        max_depth=5,
        random_state=42
    )
    model.fit(X, y)

    # Prediksi untuk evaluasi
    y_pred = model.predict(X)
    mae = mean_absolute_error(y, y_pred)
    mse = mean_squared_error(y, y_pred)
    rmse = np.sqrt(mse)
    r2 = r2_score(y, y_pred)

    print("\n" + "=" * 50)
    print("  HASIL EVALUASI MODEL AI (Untuk Bab 4 Skripsi)")
    print("=" * 50)
    print(f"  * R-squared (R2) Score : {r2:.4f}  (Mendekati 1.0 = Sangat Presisi)")
    print(f"  * Mean Absolute Error  : {mae:.4f}")
    print(f"  * Root Mean Sq Error   : {rmse:.4f}")
    print("=" * 50)

    # Feature Importance dari Random Forest
    importances = model.feature_importances_
    ranked_features = sorted(zip(FEATURE_COLS, importances), key=lambda x: x[1], reverse=True)
    print("\n[FEATURE IMPORTANCE] Urutan Pengaruh Variabel terhadap Risiko PMK:")
    for rank, (feat, imp) in enumerate(ranked_features, 1):
        print(f"  {rank}. {feat:<22} : {imp*100:.2f}%")

    # Inisialisasi SHAP TreeExplainer
    print("\n[XAI] Menghitung Explainable AI menggunakan SHAP (SHapley Additive exPlanations)...")
    explainer = shap.TreeExplainer(model)
    shap_values = explainer.shap_values(X)

    # Simpan Artefak Model
    joblib.dump(model, MODEL_FILE)
    joblib.dump(explainer, EXPLAINER_FILE)

    metrics = {
        "r2_score": round(float(r2), 4),
        "mae": round(float(mae), 4),
        "rmse": round(float(rmse), 4),
        "feature_importance": {feat: round(float(imp), 4) for feat, imp in ranked_features},
        "features": FEATURE_COLS
    }
    with open(METRICS_FILE, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    print(f"\n[SAVED] Model tersimpan di: {MODEL_FILE}")
    print(f"[SAVED] SHAP Explainer tersimpan di: {EXPLAINER_FILE}")
    print(f"[SAVED] Laporan Metrik tersimpan di: {METRICS_FILE}")
    return model, explainer, df


if __name__ == "__main__":
    train_and_evaluate()
