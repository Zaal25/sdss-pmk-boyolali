"""
Jalur Pakar MCDM (AHP + SAW) dan Aturan Override - Tahap 2 nomor 2.

Rumus komposit:
    Z(i) = alpha * P(i) + (1 - alpha) * S(i)

  P(i) = skor AI dari model klasifikasi 4 zona (probabilitas/ekspektansi kelas)
  S(i) = skor pakar SAW dari bobot AHP
  Z(i) = skor komposit akhir yang dipakai untuk menetapkan kelas zona

Kelas akhir = max(kelas_from_Z, floor dari aturan override).
Artinya override hanya bisa MENAIKKAN zona, tidak pernah menurunkannya.
"""

from typing import Dict, Tuple

import numpy as np
import pandas as pd

KELAS = ["Rendah", "Sedang", "Tinggi", "Sangat Tinggi"]

# (kolom data, jenis: benefit/cost, label)
KRITERIA = [
    ("kasus_pmk", "benefit", "Riwayat kasus PMK"),
    ("kepadatan_ternak_km2", "benefit", "Kepadatan ternak"),
    ("neighbour_lag_kasus", "benefit", "Kasus kecamatan tetangga"),
    ("cakupan_vaksin_pct", "cost", "Cakupan vaksinasi"),
    ("jarak_pasar_hewan_km", "cost", "Jarak ke pasar hewan"),
]

# Kode yang dipakai frontend admin: C1..C5 mengikuti urutan matriks AHP.
KODE_KRITERIA = {f"C{i + 1}": col for i, (col, _, _) in enumerate(KRITERIA)}
KOLOM_KRITERIA = tuple(col for col, _, _ in KRITERIA)


def normalisasi_bobot(bobot: Dict) -> Dict[str, float]:
    """
    Terima bobot dari frontend berupa {C1: 0.41, ...} maupun
    {kasus_pmk: 0.41, ...} dan kembalikan {kolom: float}.
    Kunci yang tidak dikenal diabaikan.
    """
    hasil = {}
    for kunci, nilai in (bobot or {}).items():
        kunci = str(kunci).strip()
        kolom = KODE_KRITERIA.get(kunci.upper()) or kunci
        if kolom not in KOLOM_KRITERIA:
            continue
        try:
            hasil[kolom] = float(nilai)
        except (ValueError, TypeError):
            continue
    return hasil


def array_bobot(bobot: Dict = None, matrix: np.ndarray = None) -> np.ndarray:
    """Ubah bobot (C1..C5 atau nama kolom) jadi array urutan KRITERIA."""
    if matrix is None:
        matrix = AHP_MATRIX
    default, _ = ahp_weights(matrix)
    if not bobot:
        return default
    norm = normalisasi_bobot(bobot)
    return np.array(
        [norm.get(kolom, default[i]) for i, kolom in enumerate(KOLOM_KRITERIA)],
        dtype=float,
    )

# Matriks perbandingan berpasangan AHP (skala Saaty 1-9).
# Urutan: kasus, kepadatan, neighbour lag, vaksinasi, jarak pasar.
AHP_MATRIX = np.array([
    [1.000, 2.000, 3.000, 3.000, 4.000],
    [0.500, 1.000, 1.500, 1.500, 2.000],
    [0.333, 0.667, 1.000, 1.000, 1.500],
    [0.333, 0.667, 1.000, 1.000, 1.500],
    [0.250, 0.500, 0.667, 0.667, 1.000],
], dtype=float)

RI_TABLE = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32}

BATAS_ZONA = (0.25, 0.50, 0.75)


def ahp_weights(matrix: np.ndarray = AHP_MATRIX) -> Tuple[np.ndarray, Dict]:
    """Hitung bobot AHP dengan geometric mean + uji konsistensi (CR < 0.1)."""
    n = matrix.shape[0]
    geo_mean = np.exp(np.mean(np.log(matrix), axis=1))
    weights = geo_mean / geo_mean.sum()

    aw = matrix @ weights
    lambda_max = float(np.mean(aw / weights))
    ci = (lambda_max - n) / (n - 1) if n > 1 else 0.0
    cr = ci / RI_TABLE.get(n, 1.12)

    info = {
        "metode": "geometric mean (Saaty)",
        "lambda_max": round(lambda_max, 6),
        "CI": round(float(ci), 6),
        "CR": round(float(cr), 6),
        "konsisten": bool(cr < 0.1),
    }
    return weights, info


def saw_score(df: pd.DataFrame, weights: np.ndarray,
              reference: pd.DataFrame = None) -> Tuple[np.ndarray, Dict]:
    """
    Simple Additive Weighting (SAW).
    Benefit: (x - min) / (max - min); Cost: (max - x) / (max - min).
    Batas min/max diambil dari `reference` (default: df sendiri).

    Untuk simulasi what-if, `reference` diisi seluruh baris satu periode supaya
    normalisasi tidak berubah hanya karena kita mengubah satu kecamatan.
    """
    n = len(df)
    if n == 0:
        return np.zeros(0), {}

    ref = reference if reference is not None and len(reference) > 0 else df
    total = np.zeros(n, dtype=float)
    detail: Dict[str, np.ndarray] = {}
    for (col, typ, label), w in zip(KRITERIA, weights):
        vals = df[col].astype(float).to_numpy()
        ref_vals = ref[col].astype(float).to_numpy()
        lo, hi = float(ref_vals.min()), float(ref_vals.max())
        if hi - lo < 1e-9:
            norm = np.full(n, 0.5)
        elif typ == "benefit":
            norm = (vals - lo) / (hi - lo)
        else:
            norm = (hi - vals) / (hi - lo)
        detail[col] = norm
        total += w * norm
    return total, detail


def ai_score(dataframe: pd.DataFrame, model, feature_cols, mode: str = "expected") -> np.ndarray:
    """
    Skor AI P(i) dalam [0, 1].

    mode='prob_high' : P(Tinggi) + P(Sangat Tinggi)
    mode='expected'  : E[k] / 3 dengan k = 0..3 (memakai seluruh distribusi)
    """
    proba_raw = np.asarray(model.predict_proba(dataframe[feature_cols]))
    classes = [int(c) for c in model.classes_]
    proba = np.zeros((len(dataframe), len(KELAS)), dtype=float)
    for col, kelas_idx in enumerate(classes):
        if 0 <= kelas_idx < len(KELAS):
            proba[:, kelas_idx] = proba_raw[:, col]

    if mode == "prob_high":
        return proba[:, 2] + proba[:, 3]
    if mode == "expected":
        return proba @ np.arange(len(KELAS), dtype=float) / (len(KELAS) - 1)
    raise ValueError(f"Mode P(i) tidak dikenali: {mode}")


def klasifikasi(final_z: float, kasus: int, status: str) -> Tuple[str, str]:
    """Kelas dari Z + aturan override. Override hanya menaikkan kelas."""
    if final_z >= BATAS_ZONA[2]:
        base, alasan = 3, f"Z={final_z:.3f} >= 0.750"
    elif final_z >= BATAS_ZONA[1]:
        base, alasan = 2, f"Z={final_z:.3f} >= 0.500"
    elif final_z >= BATAS_ZONA[0]:
        base, alasan = 1, f"Z={final_z:.3f} >= 0.250"
    else:
        base, alasan = 0, f"Z={final_z:.3f} < 0.250"

    status = str(status or "").strip().lower()
    kasus = int(kasus or 0)
    akhir = base
    aturan = []

    if kasus >= 35:
        akhir = 3
        aturan.append(f"kasus aktif {kasus} >= 35 -> Sangat Tinggi")
    elif status == "konfirmasi" and kasus >= 15:
        akhir = max(akhir, 2)
        aturan.append(f"kasus terkonfirmasi {kasus} >= 15 -> minimal Tinggi")
    elif kasus >= 18:
        akhir = max(akhir, 2)
        aturan.append(f"kasus aktif {kasus} >= 18 -> minimal Tinggi")

    if aturan:
        if akhir > base:
            reason = f"{alasan}; override: " + "; ".join(aturan)
        else:
            reason = f"{alasan}; aturan ditambahkan (tidak mengubah kelas): " + "; ".join(aturan)
    else:
        reason = alasan

    return KELAS[akhir], reason


def hitung_zonasi(
    df: pd.DataFrame,
    model,
    feature_cols,
    alpha: float = 0.6,
    mode: str = "expected",
    matrix: np.ndarray = AHP_MATRIX,
) -> Tuple[pd.DataFrame, Dict]:
    """
    Hitung S(i), P(i), Z(i), dan kelas zona akhir untuk semua baris.
    """
    if not 0.0 <= alpha <= 1.0:
        raise ValueError("alpha harus di range [0, 1]")

    weights, ahp_info = ahp_weights(matrix)
    S, _ = saw_score(df, weights)
    P = ai_score(df, model, feature_cols, mode)
    Z = alpha * P + (1.0 - alpha) * S

    kelas, alasan = [], []
    for z, kasus, status in zip(
        Z,
        df.get("kasus_pmk", pd.Series([0] * len(df))),
        df.get("status_konfirmasi", pd.Series([""] * len(df))),
    ):
        k, a = klasifikasi(float(z), int(kasus or 0), str(status or ""))
        kelas.append(k)
        alasan.append(a)

    result = pd.DataFrame({
        "unit_id": df["unit_id"].astype(str),
        "periode": df["periode"].astype(str),
        "skor_ai": np.round(P, 4),
        "skor_pakar": np.round(S, 4),
        "skor_komposit": np.round(Z, 4),
        "kelas_zona": kelas,
        "aturan_override": alasan,
    })

    metadata = {
        "rumus": "Z(i) = alpha * P(i) + (1 - alpha) * S(i)",
        "alpha": alpha,
        "mode_P": mode,
        "ahp": {
            "bobot": {str(col): round(float(w), 6) for (col, _, _), w in zip(KRITERIA, weights)},
            **ahp_info,
        },
        "saw": {
            "kriteria": [
                {"kolom": col, "jenis": typ, "label": label}
                for col, typ, label in KRITERIA
            ],
            "normalisasi": "min-max per scope data; benefit=(x-min)/(max-min), cost=(max-x)/(max-min)",
        },
        "batas_zona": {
            "Rendah": [0.0, BATAS_ZONA[0]],
            "Sedang": [BATAS_ZONA[0], BATAS_ZONA[1]],
            "Tinggi": [BATAS_ZONA[1], BATAS_ZONA[2]],
            "Sangat Tinggi": [BATAS_ZONA[2], 1.0],
        },
        "override": [
            "kasus >= 35 -> Sangat Tinggi",
            "status konfirmasi DAN kasus >= 15 -> minimal Tinggi",
            "kasus >= 18 -> minimal Tinggi",
            "override hanya menaikkan kelas (max dengan kelas dari Z)",
        ],
    }
    return result, metadata


def simulasi_what_if(
    baris: pd.DataFrame,
    model,
    feature_cols,
    perubahan: Dict[str, float],
    alpha: float = 0.6,
    mode: str = "expected",
    reference: pd.DataFrame = None,
    matrix: np.ndarray = AHP_MATRIX,
    bobot: Dict = None,
) -> Dict:
    """
    Simulasi what-if untuk SATU kecamatan tanpa menyimpan ke database.

    `perubahan` berupa DELTA pada kolom, mis. {"cakupan_vaksin_pct": 20,
    "kasus_pmk": -10}. Batas normalisasi SAW memakai `reference` (periode yang sama).

    `bobot` opsional dari tabel `kriteria` ({C1..C5} atau nama kolom). Kalau tidak
    diberikan, bobot AHP bawaan yang dipakai.
    """
    weights = array_bobot(bobot, matrix)

    P0 = ai_score(baris, model, feature_cols, mode)[0]
    skor_pakar_0, _ = saw_score(baris, weights, reference)
    S0 = skor_pakar_0[0]
    Z0 = alpha * P0 + (1.0 - alpha) * S0

    after = baris.copy()
    for col, delta in perubahan.items():
        if col not in after.columns:
            continue
        nilai = float(after[col].iloc[0]) + float(delta)

        # Jaga nilai simulasi tetap masuk akal agar normalisasi SAW tidak negatif
        if reference is not None and col in reference.columns and len(reference):
            ref_vals = reference[col].astype(float)
            lo, hi = float(ref_vals.min()), float(ref_vals.max())
            if col == "cakupan_vaksin_pct":
                lo, hi = max(lo, 0.0), min(hi, 100.0)
            nilai = float(np.clip(nilai, lo, hi))
        elif col in ("kasus_pmk", "jumlah_terinfeksi", "populasi_sapi",
                     "kepadatan_ternak_km2", "neighbour_lag_kasus"):
            nilai = max(0.0, nilai)

        after[col] = nilai

    P1 = ai_score(after, model, feature_cols, mode)[0]
    skor_pakar_1, _ = saw_score(after, weights, reference)
    S1 = skor_pakar_1[0]
    Z1 = alpha * P1 + (1.0 - alpha) * S1

    kasus0 = int(baris["kasus_pmk"].iloc[0]) if "kasus_pmk" in baris else 0
    kasus1 = int(after["kasus_pmk"].iloc[0]) if "kasus_pmk" in after else 0
    status = str(baris["status_konfirmasi"].iloc[0]) if "status_konfirmasi" in baris else ""

    kelas0, alasan0 = klasifikasi(float(Z0), kasus0, status)
    kelas1, alasan1 = klasifikasi(float(Z1), kasus1, status)

    return {
        "perubahan": perubahan,
        "sebelum": {
            "skor_ai": round(float(P0), 4),
            "skor_pakar": round(float(S0), 4),
            "skor_komposit": round(float(Z0), 4),
            "kelas_zona": kelas0,
            "alasan": alasan0,
        },
        "sesudah": {
            "skor_ai": round(float(P1), 4),
            "skor_pakar": round(float(S1), 4),
            "skor_komposit": round(float(Z1), 4),
            "kelas_zona": kelas1,
            "alasan": alasan1,
        },
        "delta_skor_komposit": round(float(Z1 - Z0), 4),
        "kelas_berubah": kelas0 != kelas1,
    }
