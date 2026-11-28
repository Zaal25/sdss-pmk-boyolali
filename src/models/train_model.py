"""
Training & Komparasi 4 Algoritma AI - Tahap 2 (Tugas Naufal)
SDSS PMK Boyolali: klasifikasi 4 zona risiko dengan spatial cross-validation.

Algoritma dibandingkan:
  1. Regresi Logistik (multinomial)
  2. Random Forest
  3. XGBoost
  4. ANN / MLP (scikit-learn)

Catatan penting:
  - Label = kolom `kelas_zona` (4 kelas). Fitur `risk_score` dan `skor_komposit`
    DIBUANG karena dipakai untuk menyusun label (data leakage).
  - Dataset bawaan adalah DATA SIMULASI (scripts/build_multi_period_data.py,
    seed=42). Metrik di bawah adalah uji pipeline, bukan klaim performa dunia nyata.
  - Spatial CV: kecamatan bertetangga dikelompokkan dulu sebelum StratifiedGroupKFold.
  - Gunakan `--data <path>` untuk mengganti dengan data asli saat sudah tersedia.
"""

import argparse
import json
import math
import shutil
import sys
import warnings
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    cohen_kappa_score,
    confusion_matrix,
    f1_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

SRC_DIR = Path(__file__).resolve().parent.parent  # .../src
BASE_DIR = SRC_DIR.parent                         # root repositori
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from database import get_connection  # noqa: E402
from explainer_utils import PipelinePredictor  # noqa: E402
from psycopg2.extras import Json  # noqa: E402

MODEL_DIR = Path(__file__).resolve().parent  # .../src/models
DEFAULT_DATA = BASE_DIR / "data" / "processed" / "data_pmk_boyolali_multi_periode.csv"
ADJ_FILE = BASE_DIR / "data" / "processed" / "tetangga_kecamatan_boyolali.json"

MODEL_FILE = MODEL_DIR / "pmk_model.pkl"
BACKUP_FILE = MODEL_DIR / "pmk_model_v1_regresi.pkl"
EXPLAINER_FILE = MODEL_DIR / "shap_explainer.pkl"
METRICS_FILE = MODEL_DIR / "evaluation_metrics.json"
REGISTRY_PENDING_FILE = MODEL_DIR / "model_registry_pending.json"

KELAS = ["Rendah", "Sedang", "Tinggi", "Sangat Tinggi"]
KELAS_MAP = {name: idx for idx, name in enumerate(KELAS)}
N_KELAS = len(KELAS)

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


def parse_args():
    parser = argparse.ArgumentParser(description="Latih & bandingkan 4 model AI zonasi risiko PMK")
    parser.add_argument(
        "--data",
        type=Path,
        default=DEFAULT_DATA,
        help="Path CSV dataset (default: data simulasi 36 periode)",
    )
    parser.add_argument("--folds", type=int, default=4, help="Jumlah fold spatial CV")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    return parser.parse_args()


def load_dataset(path: Path) -> pd.DataFrame:
    """Muat CSV multi-periode dan siapkan label ordinal 4 kelas."""
    if not path.exists():
        raise FileNotFoundError(
            f"Dataset tidak ditemukan: {path}\n"
            "Gunakan --data <path CSV> dengan kolom minimal: "
            + ", ".join(FEATURE_COLS + ["unit_id", "kelas_zona", "skor_komposit"])
        )

    df = pd.read_csv(path)
    required = FEATURE_COLS + ["unit_id", "kelas_zona", "skor_komposit", "kasus_pmk"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Kolom wajib tidak ada di dataset: {missing}")

    df = df.dropna(subset=required).reset_index(drop=True)
    df["y"] = df["kelas_zona"].map(KELAS_MAP)
    if df["y"].isna().any():
        bad = sorted(df.loc[df["y"].isna(), "kelas_zona"].unique().astype(str))
        raise ValueError(f"Nilai kelas_zona di luar 4 zona resmi: {bad}")
    df["y"] = df["y"].astype(int)
    return df


def build_spatial_clusters(adjacency: dict, n_clusters: int = 4, rare_scores: dict = None):
    """
    Bentuk cluster kecamatan bertetangga (contiguous) dari graph ketetanggaan.
    Cluster inilah yang dipakai sebagai `groups` pada StratifiedGroupKFold,
    sehingga kecamatan yang saling berbatasan tidak terpisah train/test.

    `rare_scores` (jumlah baris kelas langka per kecamatan) dipakai untuk memilih
    seed cluster secara stratified: kecamatan kaya kelas langka disebar ke cluster
    berbeda supaya tiap fold training tetap punya contoh Tinggi/Sangat Tinggi.
    """
    remaining = set(str(k) for k in adjacency.keys())
    n = len(remaining)
    if n == 0:
        raise ValueError("File ketetanggaan kosong.")
    n_clusters = min(n_clusters, n)

    sizes = [n // n_clusters + (1 if i < n % n_clusters else 0) for i in range(n_clusters)]

    # Seed: prioritaskan kecamatan dengan kelas langka terbanyak, beda cluster
    if rare_scores:
        seeds = sorted(
            sorted(remaining),
            key=lambda k: (-float(rare_scores.get(k, 0)), k),
        )[:n_clusters]
    else:
        seeds = sorted(
            sorted(remaining),
            key=lambda k: (
                -sum(nb in remaining for nb in adjacency.get(k, {}).get("tetangga", [])),
                k,
            ),
        )[:n_clusters]

    # Kunci semua seed lebih dulu agar tidak tersedot sebagai tetangga cluster lain
    seeds = [s for s in seeds if s in remaining]
    for s in seeds:
        remaining.remove(s)

    clusters = []
    for i, target in enumerate(sizes):
        if not remaining and i >= len(seeds):
            break
        if i < len(seeds):
            seed = seeds[i]
        else:
            seed = min(sorted(remaining))
            remaining.remove(seed)
        cluster = {seed}
        frontier = [seed]

        while len(cluster) < target and frontier:
            nxt = []
            for node in frontier:
                for nb in adjacency.get(node, {}).get("tetangga", []):
                    nb = str(nb)
                    if nb in remaining and len(cluster) < target:
                        cluster.add(nb)
                        remaining.remove(nb)
                        nxt.append(nb)
            frontier = nxt

        # Fallback bila graph terputus: ambil kecamatan tersisa terdekat (urutan kode)
        while len(cluster) < target and remaining:
            node = min(sorted(remaining))
            cluster.add(node)
            remaining.remove(node)

        clusters.append(sorted(cluster))

    group_map = {unit: i for i, cluster in enumerate(clusters) for unit in cluster}
    return clusters, group_map


def build_models(seed: int):
    """4 algoritma + pipeline scaling hanya untuk model yang membutuhkannya."""
    return {
        "logreg": (
            "Regresi Logistik",
            Pipeline([
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(max_iter=2000, class_weight="balanced", random_state=seed)),
            ]),
            True,
        ),
        "rf": (
            "Random Forest",
            Pipeline([
                ("clf", RandomForestClassifier(
                    n_estimators=300,
                    max_depth=6,
                    class_weight="balanced_subsample",
                    random_state=seed,
                    n_jobs=-1,
                )),
            ]),
            True,
        ),
        "xgb": (
            "XGBoost",
            Pipeline([
                ("clf", XGBClassifier(
                    n_estimators=300,
                    max_depth=4,
                    learning_rate=0.05,
                    subsample=0.8,
                    colsample_bytree=0.8,
                    eval_metric="mlogloss",
                    verbosity=0,
                    random_state=seed,
                    n_jobs=-1,
                )),
            ]),
            True,
        ),
        "mlp": (
            "ANN (MLP)",
            Pipeline([
                ("scaler", StandardScaler()),
                ("clf", MLPClassifier(
                    hidden_layer_sizes=(64, 32),
                    max_iter=500,
                    early_stopping=True,
                    random_state=seed,
                )),
            ]),
            True,
        ),
    }


def oof_predictions(models, X, y, groups, cv):
    """Kumpulkan prediksi out-of-fold (label + probabilitas 4 kelas)."""
    preds = {
        key: {
            "y": np.zeros(len(y), dtype=int),
            "proba": np.zeros((len(y), N_KELAS), dtype=float),
        }
        for key in models
    }

    for fold, (train_idx, test_idx) in enumerate(cv.split(X, y, groups), start=1):
        print(f"  Fold {fold}: train={len(train_idx)} baris, test={len(test_idx)} baris")
        for key, (name, estimator, _) in models.items():
            model = clone(estimator)
            model.fit(X.iloc[train_idx], y[train_idx])
            y_pred = np.asarray(model.predict(X.iloc[test_idx])).astype(int)

            proba_raw = np.asarray(model.predict_proba(X.iloc[test_idx]))
            classes = [int(c) for c in model.classes_]
            proba = np.zeros((len(test_idx), N_KELAS), dtype=float)
            for col, kelas_idx in enumerate(classes):
                if 0 <= kelas_idx < N_KELAS:
                    proba[:, kelas_idx] = proba_raw[:, col]

            preds[key]["y"][test_idx] = y_pred
            preds[key]["proba"][test_idx] = proba
        print(f"    selesai: {', '.join(v[0] for v in models.values())}")
    return preds


def multiclass_brier(y_true, proba):
    """Brier score multiclass: rata-rata ||one_hot(y) - p||^2 per baris."""
    onehot = np.eye(N_KELAS)[np.asarray(y_true, dtype=int)]
    return float(np.mean(np.sum((onehot - proba) ** 2, axis=1)))


def global_morans_i(residual_by_unit, adjacency):
    """Moran's I global dari residual per kecamatan (bobot queen contiguity)."""
    units = sorted(str(k) for k in adjacency.keys())
    index = {u: i for i, u in enumerate(units)}
    n = len(units)
    values = np.array([float(residual_by_unit.get(u, 0.0)) for u in units], dtype=float)
    z = values - values.mean()

    W = np.zeros((n, n), dtype=float)
    S0 = 0.0
    for i, u in enumerate(units):
        nbs = [str(nb) for nb in adjacency.get(u, {}).get("tetangga", []) if str(nb) in index]
        if nbs:
            for nb in nbs:
                W[i, index[nb]] = 1.0 / len(nbs)
            S0 += len(nbs)

    if S0 == 0 or float(z @ z) == 0:
        return 0.0
    return float((n / S0) * (z @ W @ z) / (z @ z))


def rule_based_class(score, kasus):
    """Baseline aturan pakar yang dipakai generator data simulasi."""
    if kasus >= 35 or score >= 0.75:
        return 3
    if kasus >= 18 or score >= 0.50:
        return 2
    if score >= 0.25:
        return 1
    return 0


def evaluate(y_true, y_pred, proba, residual_by_unit, adjacency):
    return {
        "akurasi": round(float(accuracy_score(y_true, y_pred)), 4),
        "f1_macro": round(float(f1_score(
            y_true, y_pred, average="macro", labels=list(range(N_KELAS)), zero_division=0
        )), 4),
        "auc_roc": round(float(roc_auc_score(
            y_true, proba, multi_class="ovr", average="macro", labels=list(range(N_KELAS))
        )), 4),
        "cohen_kappa": round(float(cohen_kappa_score(
            y_true, y_pred, labels=list(range(N_KELAS))
        )), 4),
        "brier_score": round(multiclass_brier(y_true, proba), 4),
        "morans_i": round(global_morans_i(residual_by_unit, adjacency), 4),
    }


def shap_matrix(sv, n_samples, n_features, n_classes):
    """Normalisasi keluaran SHAP ke (n_samples, n_features, n_classes)."""
    if isinstance(sv, list):
        stacked = np.stack([np.asarray(s, dtype=float) for s in sv])
        if stacked.ndim == 3 and stacked.shape[0] == n_classes:
            return np.transpose(stacked, (1, 2, 0))  # (kelas, sampel, fitur)
        return stacked

    arr = np.asarray(sv, dtype=float)
    if arr.ndim == 3:
        if arr.shape == (n_samples, n_features, n_classes):
            return arr
        if arr.shape == (n_classes, n_samples, n_features):
            return np.transpose(arr, (1, 2, 0))
        if arr.shape[2] == n_samples and arr.shape[1] == n_classes:
            return np.transpose(arr, (2, 0, 1))
    if arr.ndim == 2:
        return arr[:, :, None]
    raise ValueError(f"Bentuk SHAP tidak dikenali: {arr.shape}")


def build_explainer(model, X, algo_key, seed):
    """TreeExplainer untuk RF/XGB; KernelExplainer untuk model non-tree."""
    if algo_key in ("rf", "xgb"):
        return shap.TreeExplainer(model.named_steps["clf"])

    # KernelExplainer memakai skala fitur asli, supaya kontribusi SHAP antar
    # algoritma bisa dibandingkan (LinearExplainer bekerja di ruang scaler).
    background = X.sample(n=min(100, len(X)), random_state=seed)
    return shap.KernelExplainer(PipelinePredictor(model), background.values, silent=True)


def json_safe_params(estimator):
    params = {}
    for key, value in estimator.get_params().items():
        if value is None or isinstance(value, (str, int, bool)):
            params[key] = value
        elif isinstance(value, float):
            # NaN / Infinity bukan JSON valid -> postgres JSONB menolak
            params[key] = value if math.isfinite(value) else None
        else:
            params[key] = str(value)
    return params


def save_to_registry(rows, best, fitted_models, data_path):
    """Catat keempat model ke tabel `model` (model registry PostGIS)."""
    records = []
    for row in rows:
        key = row["kode"]
        algo_key = key if key in fitted_models else None
        params = {}
        if algo_key:
            params = json_safe_params(fitted_models[algo_key].named_steps["clf"])
        records.append({
            "versi": f"v2.0.0-{key}",
            "algoritma": row["algoritma"],
            "hiperparameter": params,
            "metrik": {k: v for k, v in row.items() if k not in ("kode", "algoritma", "is_baseline")},
            "file_path": f"src/models/pmk_model_{key}.pkl" if algo_key else None,
            "is_active": (key == best["kode"] and not row["is_baseline"]),
        })

    try:
        conn = get_connection(with_db=True)
        with conn.cursor() as cur:
            for rec in records:
                cur.execute(
                    """
                    INSERT INTO model (versi, algoritma, hiperparameter, metrik, file_path, is_active)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (versi) DO UPDATE SET
                        algoritma = EXCLUDED.algoritma,
                        hiperparameter = EXCLUDED.hiperparameter,
                        metrik = EXCLUDED.metrik,
                        file_path = EXCLUDED.file_path,
                        is_active = EXCLUDED.is_active,
                        tanggal = CURRENT_TIMESTAMP
                    """,
                    (
                        rec["versi"],
                        rec["algoritma"],
                        Json(rec["hiperparameter"]),
                        Json(rec["metrik"]),
                        rec["file_path"],
                        rec["is_active"],
                    ),
                )
        conn.commit()
        conn.close()
        print("[REGISTRY] 4 baris berhasil ditulis ke tabel PostGIS `model`.")
        return "postgis"
    except Exception as exc:
        print(f"[REGISTRY] PostGIS tidak tersedia ({exc}). Fallback ke file JSON.")
        with open(REGISTRY_PENDING_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "catatan": "Import ke tabel model saat PostGIS aktif.",
                "dataset": str(data_path),
                "records": records,
            }, f, indent=2, ensure_ascii=False)
        return "json_pending"


def print_comparison(rows):
    df_cmp = pd.DataFrame(rows)[
        ["algoritma", "akurasi", "f1_macro", "auc_roc", "cohen_kappa", "brier_score", "morans_i"]
    ]
    print("\n" + "=" * 92)
    print("  TABEL PERBANDINGAN MODEL - UJI PIPELINE DENGAN DATA SIMULASI")
    print("=" * 92)
    print(df_cmp.to_string(index=False))
    print("=" * 92)


def main():
    args = parse_args()
    np.random.seed(args.seed)

    print("=" * 70)
    print("  TAHAP 2 - KOMPARASI 4 MODEL AI (KLASIFIKASI 4 ZONA)")
    print("=" * 70)
    print(f"[DATA] {args.data}")
    print("[DATA] SUMBER: simulasi (seed=42). Metrik = uji pipeline, bukan validasi nyata.")

    df = load_dataset(args.data)
    X = df[FEATURE_COLS].astype(float)
    y = df["y"].to_numpy(dtype=int)

    with open(ADJ_FILE, encoding="utf-8") as f:
        adjacency = json.load(f)
    rare_scores = (
        df.assign(_langka=(df["y"] >= 2).astype(int))
        .groupby(df["unit_id"].astype(str))["_langka"]
        .sum()
        .to_dict()
    )
    clusters, group_map = build_spatial_clusters(adjacency, args.folds, rare_scores)
    groups = df["unit_id"].astype(str).map(group_map)
    if groups.isna().any():
        unknown = sorted(df.loc[groups.isna(), "unit_id"].astype(str).unique())
        raise ValueError(f"unit_id tidak ada di file ketetanggaan: {unknown}")
    groups = groups.to_numpy()

    print(f"[DATA] {len(df)} baris, {df['unit_id'].nunique()} kecamatan, {df['periode'].nunique()} periode")
    print(f"[SPATIAL CV] {len(clusters)} cluster kontigu: {[(c[0], len(c)) for c in clusters]}")
    for kelas in KELAS:
        print(f"  - {kelas:<15}: {(y == KELAS_MAP[kelas]).sum()} baris")

    cv = StratifiedGroupKFold(n_splits=args.folds, shuffle=True, random_state=args.seed)
    models = build_models(args.seed)

    print("\n[TRAINING] Spatial cross-validation (out-of-fold)...")
    preds = oof_predictions(models, X, y, groups, cv)

    # Baseline 1: kelas mayoritas. Baseline 2: aturan pakar generator.
    y_majority = int(pd.Series(y).mode().iloc[0])
    y_pred_majority = np.full(len(y), y_majority, dtype=int)
    proba_majority = np.eye(N_KELAS)[y_pred_majority]

    y_pred_rule = np.array([
        rule_based_class(s, k)
        for s, k in zip(df["skor_komposit"].to_numpy(), df["kasus_pmk"].to_numpy())
    ], dtype=int)
    proba_rule = np.eye(N_KELAS)[y_pred_rule]

    residual_ratio = np.arange(N_KELAS, dtype=float)
    rows = []
    confusions = {}

    for key, (name, _, _) in models.items():
        p = preds[key]
        residual = y.astype(float) - (p["proba"] @ residual_ratio)
        res_by_unit = (
            pd.DataFrame({"unit_id": df["unit_id"].astype(str), "res": residual})
            .groupby("unit_id")["res"].mean().to_dict()
        )
        metrik = evaluate(y, p["y"], p["proba"], res_by_unit, adjacency)
        rows.append({"algoritma": name, "kode": key, "is_baseline": False, **metrik})
        confusions[key] = confusion_matrix(y, p["y"], labels=list(range(N_KELAS))).tolist()

    for label, yp, pr in (
        ("Baseline (Mayoritas)", y_pred_majority, proba_majority),
        ("Baseline (Aturan Pakar)", y_pred_rule, proba_rule),
    ):
        res_by_unit = (
            pd.DataFrame({"unit_id": df["unit_id"].astype(str), "res": y - (pr @ residual_ratio)})
            .groupby("unit_id")["res"].mean().to_dict()
        )
        rows.append({
            "algoritma": label,
            "kode": label,
            "is_baseline": True,
            **evaluate(y, yp, pr, res_by_unit, adjacency),
        })

    print_comparison(rows)

    candidates = [r for r in rows if not r["is_baseline"]]
    best = max(
        candidates,
        key=lambda r: (r["f1_macro"], r["auc_roc"], -r["brier_score"], -abs(r["morans_i"])),
    )
    print(f"\n[BEST] {best['algoritma']} (F1-macro={best['f1_macro']}, AUC={best['auc_roc']})")

    # Backup model regresi lama sebelum ditimpa
    if not BACKUP_FILE.exists() and MODEL_FILE.exists():
        shutil.copy2(MODEL_FILE, BACKUP_FILE)
        print(f"[BACKUP] Model lama -> {BACKUP_FILE.name}")

    # Fit ulang keempat model pada seluruh data, simpan artefak
    print("\n[SAVED] Menyimpan artefak model...")
    fitted_models = {}
    for key, (name, estimator, _) in models.items():
        model = clone(estimator)
        model.fit(X, y)
        fitted_models[key] = model
        path = MODEL_DIR / f"pmk_model_{key}.pkl"
        joblib.dump(model, path)
        print(f"  - {name:<18}: {path.name}")

    best_model = fitted_models[best["kode"]]
    joblib.dump(best_model, MODEL_FILE)
    print(f"  - MODEL AKTIF      : {MODEL_FILE.name}")

    # SHAP explainer + feature importance
    print("\n[XAI] Membangun SHAP explainer untuk model terbaik...")
    explainer = build_explainer(best_model, X, best["kode"], args.seed)
    joblib.dump(explainer, EXPLAINER_FILE)

    n_sample = 50 if best["kode"] in ("logreg", "mlp") else min(200, len(X))
    X_sample = X.sample(n=min(n_sample, len(X)), random_state=args.seed)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)  # feature names dari KernelExplainer
        try:
            sv = explainer.shap_values(X_sample, silent=True)
        except TypeError:
            sv = explainer.shap_values(X_sample)
    mat = shap_matrix(sv, len(X_sample), len(FEATURE_COLS), N_KELAS)
    imp = np.abs(mat).mean(axis=(0, 2))
    total = imp.sum() or 1.0
    feature_importance = {
        col: round(float(v / total), 6) for col, v in zip(FEATURE_COLS, imp)
    }
    print("[XAI] Feature importance (SHAP):")
    for col, val in sorted(feature_importance.items(), key=lambda kv: -kv[1]):
        print(f"  {col:<24}: {val*100:6.2f}%")

    metrics = {
        "versi": "v2.0.0",
        "tanggal": datetime.now().isoformat(timespec="seconds"),
        "task": "klasifikasi 4 kelas zona risiko PMK",
        "data_source": "simulasi: scripts/build_multi_period_data.py (seed=42)",
        "real_data": False,
        "dataset_path": str(args.data),
        "catatan": "Metrik adalah uji pipeline pada DATA SIMULASI, bukan klaim performa dunia nyata. "
                   "Ganti --data dengan dataset asli untuk evaluasi sebenarnya.",
        "features": FEATURE_COLS,
        "feature_labels": FEATURE_LABELS,
        "kelas_mapping": KELAS_MAP,
        "spatial_cv": {
            "metode": "Cluster kontigu ketetanggaan + StratifiedGroupKFold",
            "n_splits": args.folds,
            "seed": args.seed,
            "cluster": [
                {"fold": i, "unit_id": c, "kecamatan": [
                    adjacency.get(u, {}).get("kecamatan", u) for u in c
                ]}
                for i, c in enumerate(clusters)
            ],
            "ukuran_cluster": [len(c) for c in clusters],
        },
        "baseline": {
            "kelas_mayoritas": KELAS[y_majority],
            "aturan_override": "kasus>=35/skor>=0.75 -> Sangat Tinggi; "
                               "kasus>=18/skor>=0.50 -> Tinggi; skor>=0.25 -> Sedang",
        },
        "model_comparison": rows,
        "best_model": {
            "algoritma": best["algoritma"],
            "kode": best["kode"],
            "versi": f"v2.0.0-{best['kode']}",
            "file": MODEL_FILE.name,
            "alasan": "F1-macro tertinggi, tie-break AUC-ROC / Brier / |Moran's I|",
        },
        "confusion_matrix": {
            "labels": KELAS,
            "per_model": confusions,
        },
        "feature_importance": feature_importance,
        "shap": {
            "explainer": type(explainer).__name__,
            "file": EXPLAINER_FILE.name,
        },
    }
    with open(METRICS_FILE, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2, ensure_ascii=False)
    print(f"[SAVED] Metrik -> {METRICS_FILE.name}")

    registry_status = save_to_registry(rows, best, fitted_models, args.data)
    metrics["registry_status"] = registry_status
    with open(METRICS_FILE, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2, ensure_ascii=False)

    print("\n" + "=" * 70)
    print("  SELESAI - Tahap 2 nomor 1 (komparasi 4 model AI)")
    print("=" * 70)


if __name__ == "__main__":
    main()
