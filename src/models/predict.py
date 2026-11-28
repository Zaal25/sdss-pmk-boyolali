"""
Mesin prediksi & XAI (SHAP) SDSS PMK Boyolali - Tahap 2.
Model aktif adalah classifier 4 kelas zona (bukan regressor lama).
Kompatibel dengan pemanggilan dari src/app.py.
"""

import json
import sys
import warnings
from pathlib import Path
from typing import Any, Dict, List, TypedDict

import joblib
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent  # .../src
# explainer_utils dipakai saat unpickle SHAP explainer
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
MODEL_DIR = Path(__file__).resolve().parent        # .../src/models
MODEL_FILE = MODEL_DIR / "pmk_model.pkl"
EXPLAINER_FILE = MODEL_DIR / "shap_explainer.pkl"
METRICS_FILE = MODEL_DIR / "evaluation_metrics.json"
DATA_FILE = BASE_DIR.parent / "data" / "processed" / "data_pmk_boyolali_multi_periode.csv"

KELAS = ["Rendah", "Sedang", "Tinggi", "Sangat Tinggi"]

FEATURE_COLS = [
    "populasi_sapi",
    "kasus_pmk",
    "cakupan_vaksin_pct",
    "suhu_c",
    "kelembapan_pct",
    "curah_hujan_mm",
    "kepadatan_ternak_km2",
    "jarak_pasar_hewan_km",
    "jarak_rph_km",
    "neighbour_lag_kasus",
]

FEATURE_LABELS = {
    "populasi_sapi": "Populasi sapi",
    "kasus_pmk": "Riwayat kasus PMK",
    "cakupan_vaksin_pct": "Cakupan vaksinasi",
    "suhu_c": "Suhu udara",
    "kelembapan_pct": "Kelembapan",
    "curah_hujan_mm": "Curah hujan",
    "kepadatan_ternak_km2": "Kepadatan ternak",
    "jarak_pasar_hewan_km": "Jarak ke pasar hewan",
    "jarak_rph_km": "Jarak ke RPH",
    "neighbour_lag_kasus": "Kasus kecamatan tetangga",
}


class ContributionItem(TypedDict):
    feature: str
    label: str
    value: float
    shap_value: float


_cached_model = None
_cached_explainer = None
_cached_metadata: Dict[str, Any] = {}
_cached_dataframe = None


def get_ai_engine():
    """Muat model, explainer, dan metadata sekali saja (cache)."""
    global _cached_model, _cached_explainer, _cached_metadata
    if _cached_model is None and MODEL_FILE.exists():
        try:
            _cached_model = joblib.load(MODEL_FILE)
        except Exception as exc:
            print(f"[WARNING] Gagal memuat model AI: {exc}")
            _cached_model = None
    if _cached_explainer is None and EXPLAINER_FILE.exists():
        try:
            _cached_explainer = joblib.load(EXPLAINER_FILE)
        except Exception as exc:
            print(f"[WARNING] Gagal memuat SHAP explainer: {exc}")
            _cached_explainer = None
    if not _cached_metadata and METRICS_FILE.exists():
        try:
            with open(METRICS_FILE, encoding="utf-8") as f:
                _cached_metadata = json.load(f)
        except Exception:
            _cached_metadata = {}
    return _cached_model, _cached_explainer


def _get_dataframe():
    """Dataset lokalan untuk melengkapi fitur yang tidak dikirim app.py."""
    global _cached_dataframe
    if _cached_dataframe is None and DATA_FILE.exists():
        try:
            _cached_dataframe = pd.read_csv(DATA_FILE)
        except Exception:
            _cached_dataframe = None
    return _cached_dataframe


def _enrich_features(feature_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    app.py hanya mengirim 5 fitur dari PostGIS. Lengkapi sisanya dari dataset
    multi-periode berdasarkan unit_id + periode, tanpa menimpa nilai yang ada.
    """
    enriched = dict(feature_dict)
    df = _get_dataframe()
    if df is None:
        return enriched

    unit = str(enriched.get("unit_id") or enriched.get("kode_kec") or "").strip()
    periode = str(enriched.get("periode") or "").strip()
    if not unit:
        return enriched

    subset = df[df["unit_id"].astype(str).str.strip() == unit]
    if subset.empty:
        return enriched
    if periode:
        scoped = subset[subset["periode"].astype(str).str.strip() == periode]
        if not scoped.empty:
            subset = scoped

    row = subset.iloc[-1]
    for col in FEATURE_COLS:
        current = enriched.get(col)
        if current is None or current == "":
            try:
                enriched[col] = float(row[col])
            except (ValueError, TypeError, KeyError):
                pass
    return enriched


def _shap_vector_for_class(sv, class_index: int, n_features: int):
    """Ambil vektor SHAP satu baris untuk kelas tertentu dariVarious SHAP format."""
    if isinstance(sv, list):
        arr = np.stack([np.asarray(s, dtype=float) for s in sv])
        if arr.ndim == 3 and arr.shape[0] == len(KELAS):
            vec = np.transpose(arr, (1, 2, 0))[0, :, class_index]
        elif arr.ndim == 2 and arr.shape[0] == len(KELAS):
            vec = arr[class_index]
        else:
            vec = np.asarray(sv[0], dtype=float).reshape(-1)
    else:
        arr = np.asarray(sv, dtype=float)
        if arr.ndim == 3:
            if arr.shape[0] == 1 and arr.shape[1] == n_features and arr.shape[2] == len(KELAS):
                vec = arr[0, :, class_index]
            elif arr.shape[0] == len(KELAS) and arr.shape[1] == 1 and arr.shape[2] == n_features:
                vec = arr[class_index, 0, :]
            else:
                vec = arr.reshape(-1)[:n_features]
        elif arr.ndim == 2:
            if arr.shape[0] == len(KELAS) and arr.shape[1] == n_features:
                vec = arr[class_index]
            else:
                vec = arr[0] if arr.shape[0] == 1 else arr.reshape(-1)[:n_features]
        else:
            vec = arr.reshape(-1)[:n_features]

    vec = np.asarray(vec, dtype=float).reshape(-1)
    if len(vec) < n_features:
        vec = np.pad(vec, (0, n_features - len(vec)))
    return vec[:n_features]


def predict_and_explain(feature_dict: Dict[str, Any]):
    """
    Prediksi skor risiko + penjelasan XAI (SHAP) untuk satu kecamatan.

    Return:
      kelas, risk_level, risk_score, probabilitas, probabilitas_per_kelas,
      shap_contributions, xai_summary
    """
    model, explainer = get_ai_engine()
    if model is None:
        return None

    feats = _enrich_features(feature_dict)
    df_input = pd.DataFrame([{col: float(feats.get(col, 0) or 0) for col in FEATURE_COLS}])

    # 1. Prediksi kelas 4 zona + probabilitas
    if hasattr(model, "predict_proba"):
        proba_raw = np.asarray(model.predict_proba(df_input))[0]
        classes = [int(c) for c in model.classes_]
        proba = np.zeros(len(KELAS), dtype=float)
        for col, kelas_idx in enumerate(classes):
            if 0 <= kelas_idx < len(KELAS):
                proba[kelas_idx] = proba_raw[col]
        class_index = int(np.argmax(proba))
        kelas = KELAS[class_index]
        probabilitas = float(proba[class_index])

        # Fallback untuk model regresi lama (pmk_model_v1_regresi.pkl)
    else:
        raw = float(model.predict(df_input)[0])
        probabilitas = max(0.0, min(1.0, raw))
        class_index = 3 if probabilitas >= 0.75 else 2 if probabilitas >= 0.50 else 1 if probabilitas >= 0.25 else 0
        kelas = KELAS[class_index]
        proba = np.zeros(len(KELAS), dtype=float)
        proba[class_index] = probabilitas

    # 2. Kontribusi SHAP untuk kelas hasil prediksi
    contributions: List[ContributionItem] = []
    if explainer is not None:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                if hasattr(explainer, "shap_values"):
                    try:
                        sv = explainer.shap_values(df_input, silent=True)
                    except TypeError:
                        sv = explainer.shap_values(df_input)
                else:
                    sv = explainer(df_input).values
            vec = _shap_vector_for_class(sv, class_index, len(FEATURE_COLS))
            for col, value, shap_val in zip(FEATURE_COLS, df_input.iloc[0], vec):
                contributions.append({
                    "feature": col,
                    "label": FEATURE_LABELS.get(col, col),
                    "value": float(value),
                    "shap_value": float(shap_val),
                })
            contributions.sort(key=lambda c: abs(c["shap_value"]), reverse=True)
        except Exception:
            contributions = []

    # 3. Ringkasan XAI yang bisa dibaca petugas
    algo = _cached_metadata.get("best_model", {}).get("algoritma", "Model AI")
    if contributions:
        top = contributions[0]
        top_shap = float(top["shap_value"])
        if top_shap > 0:
            xai_summary = (
                f"Zona {kelas.lower()} didorong naik terutama oleh "
                f"{top['label'].lower()} ({top['value']:g})"
            )
        else:
            xai_summary = (
                f"Risiko ditekan oleh {top['label'].lower()} ({top['value']:g})"
            )
        if len(contributions) >= 2:
            second = contributions[1]
            if float(second["shap_value"]) > 0:
                xai_summary += f", diperkuat {second['label'].lower()}."
            else:
                xai_summary += f", didukung {second['label'].lower()}."
        else:
            xai_summary += "."
    else:
        xai_summary = (
            f"{algo} memprediksi zona {kelas} dengan probabilitas {probabilitas:.0%}."
        )

    return {
        "kelas": kelas,
        "risk_level": kelas,  # alias untuk app.py
        "risk_score": round(probabilitas, 2),
        "probabilitas": round(probabilitas, 4),
        "probabilitas_per_kelas": {
            name: round(float(proba[i]), 4) for i, name in enumerate(KELAS)
        },
        "shap_contributions": contributions,
        "xai_summary": xai_summary,
    }


if __name__ == "__main__":
    sample = {
        "unit_id": "33.09.03",
        "periode": "2026-11",
        "populasi_sapi": 22150,
        "kasus_pmk": 35,
        "cakupan_vaksin_pct": 40,
        "curah_hujan_mm": 210,
        "kepadatan_ternak_km2": 480,
    }
    print("\n[TEST PREDIKSI & XAI - MODEL KLASIFIKASI 4 ZONA]")
    print(json.dumps(predict_and_explain(sample), indent=2, ensure_ascii=False))
