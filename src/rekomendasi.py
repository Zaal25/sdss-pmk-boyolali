"""
Penyusun payload `GET /api/v1/rekomendasi` (kontrak frontend Rijal).

Semua field dikirim sebagai tipe sederhana (string / angka / string[]),
bukan objek bertingkat, sesuai contoh response yang disepakati.
"""

from typing import Dict, List, Optional

KELAS = ("Rendah", "Sedang", "Tinggi", "Sangat Tinggi")
SEVERITY = {nama: i for i, nama in enumerate(KELAS)}

DASAR_ATURAN = (
    "SOP pengendalian PMK Dinas; ketentuan zona risiko & lalu lintas ternak; bobot AHP."
)

# Butir SOP per zona. Diambil dari narasi rekomendasi panel detail frontend
# supaya pesan backend dan frontend identik.
SOP_REKOMENDASI: Dict[str, List[str]] = {
    "Sangat Tinggi": [
        "Vaksinasi darurat 1.000 dosis dalam 2 minggu.",
        "Pengawasan lalu lintas ternak di jalan masuk wilayah.",
        "Desinfeksi kandang dan pembatasan kunjungan.",
        "Surveilans aktif mingguan.",
    ],
    "Tinggi": [
        "Percepat vaksinasi darurat dan penguatan biosekuriti.",
        "Batasi lalu lintas ternak dan perketat pemeriksaan SKKH.",
        "Tingkatkan frekuensi pemantauan kasus aktif.",
        "Surveilans aktif mingguan di wilayah tugas.",
    ],
    "Sedang": [
        "Lanjutkan vaksinasi penguat (booster) dan surveilans serologis.",
        "Perketat verifikasi dokumen lalu lintas ternak.",
        "Koordinasikan pelaporan dini dengan petugas lapangan.",
        "Pertahankan biosekuriti ketat di pintu masuk peternakan.",
    ],
    "Rendah": [
        "Pertahankan status zona hijau melalui biosekuriti ketat.",
        "Lakukan pemantauan berkala pada pintu masuk peternakan.",
        "Laporkan gejala klinis lebih awal melalui iSIKHNAS.",
        "Sosialisikan prosedur biosekuriti kepada peternak.",
    ],
}

# Kolom yang dianggap wajib ada untuk penilaian kualitas data.
KOLOM_KUALITAS = (
    "periode",
    "unit_id",
    "kecamatan",
    "jenis_unit",
    "tanggal_lapor",
    "populasi_sapi",
    "jumlah_terinfeksi",
    "kasus_pmk",
    "status_konfirmasi",
    "cakupan_vaksin_pct",
    "suhu_c",
    "kelembapan_pct",
    "curah_hujan_mm",
    "luas_wilayah_km2",
    "kepadatan_ternak_km2",
    "jarak_pasar_hewan_km",
    "jarak_rph_km",
    "neighbour_lag_kasus",
    "skor_komposit",
    "kelas_zona",
)

FAKTOR_POSITIF = {
    "kepadatan_ternak_km2": "Kepadatan ternak tinggi",
    "cakupan_vaksin_pct": "Cakupan vaksinasi rendah",
    "neighbour_lag_kasus": "Kasus tetangga meningkat",
    "kasus_pmk": "Riwayat kasus PMK tinggi",
    "jarak_pasar_hewan_km": "Jarak ke pasar hewan dekat",
    "jarak_rph_km": "Jarak ke RPH dekat",
    "populasi_sapi": "Populasi sapi besar",
    "curah_hujan_mm": "Curah hujan tinggi",
    "suhu_c": "Suhu udara tinggi",
    "kelembapan_pct": "Kelembapan tinggi",
}

FAKTOR_NEGATIF = {
    "kepadatan_ternak_km2": "Kepadatan ternak rendah",
    "cakupan_vaksin_pct": "Cakupan vaksinasi tinggi",
    "neighbour_lag_kasus": "Kasus tetangga menurun",
    "kasus_pmk": "Riwayat kasus PMK rendah",
    "jarak_pasar_hewan_km": "Jarak ke pasar hewan jauh",
    "jarak_rph_km": "Jarak ke RPH jauh",
    "populasi_sapi": "Populasi sapi kecil",
    "curah_hujan_mm": "Curah hujan rendah",
    "suhu_c": "Suhu udara rendah",
    "kelembapan_pct": "Kelembapan rendah",
}


def format_identitas_wilayah(nama, populasi, cakupan_vaksin) -> str:
    """Contoh: Kecamatan Mojosongo; populasi sapi 8.420 ekor; cakupan vaksinasi 64%"""
    try:
        pop = f"{int(float(populasi or 0)):,}".replace(",", ".")
    except (ValueError, TypeError):
        pop = "0"
    try:
        vaksin = f"{float(cakupan_vaksin or 0):g}%"
    except (ValueError, TypeError):
        vaksin = "0%"
    return (
        f"Kecamatan {str(nama or 'Wilayah').strip()}; "
        f"populasi sapi {pop} ekor; cakupan vaksinasi {vaksin}"
    )


def format_tren_zona(kelas_saat_ini: str, kelas_sebelumnya: Optional[str]) -> str:
    """Kalimat perbandingan zona dengan bulan sebelumnya."""
    if not kelas_sebelumnya:
        return "Belum ada data periode sebelumnya untuk perbandingan."
    sebelum = SEVERITY.get(str(kelas_sebelumnya).strip(), 0)
    sekarang = SEVERITY.get(str(kelas_saat_ini).strip(), 0)
    if sekarang > sebelum:
        return (
            f"Naik dari {kelas_sebelumnya} ke {kelas_saat_ini} dibanding bulan lalu"
        )
    if sekarang < sebelum:
        return (
            f"Turun dari {kelas_sebelumnya} ke {kelas_saat_ini} dibanding bulan lalu"
        )
    return f"Stabil di {kelas_saat_ini} dibanding bulan lalu"


def format_faktor_dominan(kontribusi=None, bobot_ahp=None, label_fitur=None) -> str:
    """
    Contoh: Kepadatan ternak tinggi, Cakupan vaksinasi rendah, Kasus tetangga meningkat
    `kontribusi` berasal dari SHAP (sudah terurut by |shap_value|).
    """
    frasa = []
    for item in (kontribusi or [])[:3]:
        if not isinstance(item, dict):
            continue
        fitur = str(item.get("feature") or "")
        shap = 0.0
        try:
            shap = float(item.get("shap_value") or 0)
        except (ValueError, TypeError):
            pass
        pemetaan = FAKTOR_POSITIF if shap >= 0 else FAKTOR_NEGATIF
        kalimat = pemetaan.get(fitur)
        if not kalimat:
            label = (
                item.get("label")
                or (label_fitur or {}).get(fitur, fitur)
                or fitur.replace("_", " ")
            )
            kalimat = f"{label} {'meningkat' if shap >= 0 else 'menurun'}"
        frasa.append(kalimat)

    if not frasa and bobot_ahp:
        items = sorted(bobot_ahp.items(), key=lambda kv: kv[1], reverse=True)[:3]
        for fitur, _ in items:
            frasa.append(FAKTOR_POSITIF.get(fitur, fitur.replace("_", " ")))

    return ", ".join(frasa) if frasa else "Faktor penjelas belum tersedia."


def status_tindak_lanjut(jumlah_kasus: int = 0, ada_konfirmasi: bool = False) -> str:
    """Status diturunkan dari tabel `kasus`, tanpa kolom baru."""
    try:
        jumlah = int(jumlah_kasus or 0)
    except (ValueError, TypeError):
        jumlah = 0
    if jumlah <= 0:
        return "Belum ada tindak lanjut tercatat"
    if ada_konfirmasi:
        return "Kasus terkonfirmasi; penanganan perlu ditindaklanjuti"
    return "Kasus tercatat; menunggu verifikasi petugas"


def kualitas_data(baris: Optional[Dict]) -> int:
    """Persentase kelengkapan kolom wajib (0-100)."""
    if not baris:
        return 0
    terisi = 0
    for kolom in KOLOM_KUALITAS:
        nilai = baris.get(kolom)
        if nilai is None:
            continue
        if str(nilai).strip().lower() in ("", "none", "nan", "null"):
            continue
        terisi += 1
    return int(round(100.0 * terisi / len(KOLOM_KUALITAS)))


def butir_rekomendasi(kelas_zona: str) -> List[str]:
    return list(SOP_REKOMENDASI.get(str(kelas_zona).strip(), SOP_REKOMENDASI["Rendah"]))
