import json
from pathlib import Path
from typing import TypedDict, List, Dict, Any, Optional
import joblib
import numpy as np
import pandas as pd

class ContributionItem(TypedDict):
    feature: str
    label: str
    value: float
    shap_value: float

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE_DIR / "models"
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

FEATURE_LABELS = {
    "populasi_sapi": "Populasi sapi",
    "kasus_pmk": "Riwayat kasus PMK",
    "cakupan_vaksin_pct": "Cakupan vaksinasi",
    "curah_hujan_mm": "Curah hujan",
    "kepadatan_ternak_km2": "Kepadatan ternak"
}

# Cache model agar tidak me-load ulang terus menerus
_cached_model = None
_cached_explainer = None


def get_ai_engine():
    global _cached_model, _cached_explainer
    if _cached_model is None and MODEL_FILE.exists():
        try:
            _cached_model = joblib.load(MODEL_FILE)
        except Exception:
            _cached_model = None
    if _cached_explainer is None and EXPLAINER_FILE.exists():
        try:
            _cached_explainer = joblib.load(EXPLAINER_FILE)
        except Exception:
            _cached_explainer = None
    return _cached_model, _cached_explainer


def predict_and_explain(feature_dict):
    """
    Menghitung prediksi skor risiko dan penjelasan XAI (SHAP)
    berdasarkan input parameter kecamatan.
    """
    model, explainer = get_ai_engine()
    if model is None:
        return None

    # Siapkan DataFrame 1 baris
    row = {col: [feature_dict.get(col, 0)] for col in FEATURE_COLS}
    df_input = pd.DataFrame(row)

    # 1. Prediksi Skor Risiko AI
    pred_score = float(model.predict(df_input)[0])
    pred_score = max(0.0, min(1.0, pred_score))  # Batasi 0.0 - 1.0

    # Klasifikasi Tingkat Risiko
    if pred_score >= 0.70:
        level = "Tinggi"
    elif pred_score >= 0.40:
        level = "Sedang"
    else:
        level = "Rendah"

    # 2. Hitung SHAP Values jika explainer tersedia
    contributions: List[ContributionItem] = []
    xai_summary = "Prediksi model Random Forest."
    if explainer is not None:
        try:
            shap_vals = explainer.shap_values(df_input)[0]  # Array kontribusi tiap fitur
            for col, val, shap_val in zip(FEATURE_COLS, df_input.iloc[0], shap_vals):
                contributions.append({
                    "feature": str(col),
                    "label": str(FEATURE_LABELS.get(col, col)),
                    "value": float(val),
                    "shap_value": float(shap_val)
                })

            contributions.sort(key=lambda x: abs(float(x["shap_value"])), reverse=True)
            if len(contributions) >= 2:
                top = contributions[0]
                second = contributions[1]
                top_shap = float(top["shap_value"])
                top_label = str(top["label"])
                top_val = float(top["value"])
                second_shap = float(second["shap_value"])
                second_label = str(second["label"])

                if top_shap > 0:
                    xai_summary = f"Risiko didorong naik terutama oleh {top_label.lower()} ({top_val:g}) "
                else:
                    xai_summary = f"Risiko berhasil ditekan oleh {top_label.lower()} ({top_val:g}) "

                if second_shap > 0:
                    xai_summary += f"serta {second_label.lower()} yang tinggi."
                else:
                    xai_summary += f"didukung oleh {second_label.lower()} yang baik."
        except Exception:
            pass

    return {
        "risk_score": round(pred_score, 2),
        "risk_level": level,
        "shap_contributions": contributions,
        "xai_summary": xai_summary
    }


if __name__ == "__main__":
    # Test prediksi mandiri
    sample = {
        "populasi_sapi": 22150,
        "kasus_pmk": 35,
        "cakupan_vaksin_pct": 40,
        "curah_hujan_mm": 210,
        "kepadatan_ternak_km2": 480
    }
    result = predict_and_explain(sample)
    print("\n[TEST PREDIKSI & XAI]")
    print(json.dumps(result, indent=2))
