/**
 * DISNAKKAN BOYOLALI - SDSS PMK WEB APPLICATION
 * Peta zonasi 4 kelas, panel rekomendasi, dan pendukung keputusan.
 *
 * Sumber data utama : /api/v1/zonasi + /api/v1/summary
 * Mode kompatibilitas: /api/geojson + /api/summary (selama masa transisi)
 */

document.addEventListener("DOMContentLoaded", async () => {
  // ========================================================
  // 1. KONFIGURASI API & ZONA
  // ========================================================
  const API = {
    zonasi: "/api/v1/zonasi",
    summary: "/api/v1/summary",
    periode: "/api/v1/periode",
    kasus: "/api/v1/kasus",
    rekomendasi: "/api/v1/rekomendasi",
    pengguna: "/api/v1/pengguna",
    kriteria: "/api/v1/kriteria",
    modelInfo: "/api/v1/model/info",
    modelXai: "/api/v1/model/xai/global",
    peternak: "/api/v1/peternak",
    peternakMe: "/api/v1/peternak/me",
    vaksinasi: "/api/v1/vaksinasi",
    laporanPenyakit: "/api/v1/laporan-penyakit",
    login: "/api/v1/auth/login",
    me: "/api/v1/auth/me",
    logout: "/api/v1/auth/logout",
    legacyZonasi: "/api/geojson",
    legacySummary: "/api/summary"
  };

  // ========================================================
  // 1B. PERAN, KAPABILITAS, DAN SESI DEMO
  // ========================================================
  // Catatan keamanan: pembatasan di frontend ini adalah lapisan presentasi.
  // Backend tetap wajib menegakkan RBAC dan memfilter data per unit.
  const AUTH_STORAGE_KEY = "sdss.auth.v1";

  const ROLE_META = {
    kepala_dinas: {
      label: "Kepala Dinas",
      short: "KD",
      desc: "Melihat seluruh peta dan laporan, menyetujui rekomendasi, tanpa hak ubah data.",
      permission: "Baca semua • Setujui"
    },
    admin: {
      label: "Admin Program",
      short: "AD",
      desc: "Mengelola data, pengguna, dan bobot kriteria; input laporan kasus lapangan.",
      permission: "Baca/tulis • Kelola"
    },
    petugas_puskeswan: {
      label: "Petugas Puskeswan",
      short: "PP",
      desc: "Membaca peta wilayah tugas dan menginput laporan kasus hasil validasi lapangan.",
      permission: "Wilayah tugas • Input"
    },
    analis_data: {
      label: "Analis Data",
      short: "AN",
      desc: "Membaca seluruh data, mengevaluasi model AI, dan mengekspor dataset anonim.",
      permission: "Baca semua • Ekspor"
    },
    peternak: {
      label: "Peternak / Koperasi",
      short: "PT",
      desc: "Melihat ringkasan status zona wilayah sendiri tanpa data individu lain.",
      permission: "Baca-saja • Wilayah sendiri"
    }
  };

  const ROLE_CAPABILITIES = {
    kepala_dinas: {
      viewAll: true,
      inputCase: false,
      manageUsers: false,
      exportData: false,
      printReport: true,
      viewRanking: true,
      viewXai: true,
      inputVaccination: false,
      verifyReports: false,
      manageLivestock: false,
      reportDisease: false
    },
    admin: {
      viewAll: true,
      inputCase: true,
      manageUsers: true,
      exportData: true,
      printReport: true,
      viewRanking: true,
      viewXai: true,
      inputVaccination: true,
      verifyReports: true,
      manageLivestock: false,
      reportDisease: false
    },
    petugas_puskeswan: {
      viewAll: false,
      inputCase: true,
      manageUsers: false,
      exportData: false,
      printReport: true,
      viewRanking: false,
      viewXai: true,
      inputVaccination: true,
      verifyReports: true,
      manageLivestock: false,
      reportDisease: false
    },
    analis_data: {
      viewAll: true,
      inputCase: false,
      manageUsers: false,
      exportData: true,
      printReport: false,
      viewRanking: true,
      viewXai: true,
      inputVaccination: false,
      verifyReports: false,
      manageLivestock: false,
      reportDisease: false
    },
    peternak: {
      viewAll: false,
      inputCase: false,
      manageUsers: false,
      exportData: false,
      printReport: false,
      viewRanking: false,
      viewXai: false,
      inputVaccination: false,
      verifyReports: false,
      manageLivestock: true,
      reportDisease: true
    }
  };

  // Data demo untuk UI manajemen. Dipakai hanya jika endpoint backend belum ada.
  const DEMO_PENGGUNA = [
    { id: 1, username: "kadis_pmk", nama: "Dr. Ir. Kepala Dinas", role: "kepala_dinas", unit_id: "", status: "aktif" },
    { id: 2, username: "admin_sdss", nama: "Administrator SDSS", role: "admin", unit_id: "", status: "aktif" },
    { id: 3, username: "petugas_selo", nama: "Budi Lapangan Selo", role: "petugas_puskeswan", unit_id: "33.09.01", status: "aktif" },
    { id: 4, username: "petugas_ampel", nama: "Siti Lapangan Ampel", role: "petugas_puskeswan", unit_id: "33.09.02", status: "aktif" },
    { id: 5, username: "analis_ai", nama: "Analis Data Veteriner", role: "analis_data", unit_id: "", status: "aktif" },
    { id: 6, username: "peternak_contoh", nama: "Kelompok Peternak Boyolali", role: "peternak", unit_id: "33.09.01", status: "aktif" },
    { id: 7, username: "petugas_cepogo", nama: "Abdul Joko", role: "petugas_puskeswan", unit_id: "33.09.03", status: "aktif" },
    { id: 8, username: "petugas_simo", nama: "Naufal", role: "petugas_puskeswan", unit_id: "33.09.13", status: "aktif" }
  ];

  // Bobot mengikuti mcdm_report.json (AHP geometric mean, CR = 0.000495).
  const DEMO_KRITERIA = [
    { kode: "kasus_pmk", nama: "Riwayat kasus PMK", jenis: "benefit", bobot: 0.413047 },
    { kode: "kepadatan_ternak_km2", nama: "Kepadatan ternak", jenis: "benefit", bobot: 0.206524 },
    { kode: "neighbour_lag_kasus", nama: "Kasus kecamatan tetangga", jenis: "benefit", bobot: 0.14095 },
    { kode: "cakupan_vaksin_pct", nama: "Cakupan vaksinasi", jenis: "cost", bobot: 0.14095 },
    { kode: "jarak_pasar_hewan_km", nama: "Jarak ke pasar hewan", jenis: "cost", bobot: 0.098529 }
  ];

  // Nama desa contoh (data simulasi) untuk profil peternak per kecamatan.
  const DESA_CONTOH = {
    "33.09.01": "Lencoh",
    "33.09.02": "Candi",
    "33.09.03": "Cepogo",
    "33.09.04": "Musuk",
    "33.09.05": "Pulisen",
    "33.09.06": "Mojosongo",
    "33.09.07": "Teras",
    "33.09.08": "Sawit",
    "33.09.09": "Banyudono",
    "33.09.10": "Sambi",
    "33.09.11": "Ngemplak",
    "33.09.12": "Nogosari",
    "33.09.13": "Simo",
    "33.09.14": "Karanggede",
    "33.09.15": "Klego",
    "33.09.16": "Andong",
    "33.09.17": "Kemusu",
    "33.09.18": "Wonosegoro",
    "33.09.19": "Juwangi",
    "33.09.20": "Gladagsari",
    "33.09.21": "Tamansari",
    "33.09.22": "Wonosamodro"
  };

  // Laporan penyakit simulasi: dipakai hanya bila endpoint belum tersedia.
  const DEMO_LAPORAN_SEED = [
    {
      id: "demo-lap-1",
      hari: "18",
      unit_id: "33.09.03",
      peternak: "Kelompok Peternak Cepogo",
      desa: "Cepogo",
      jenis_sapi: "sapi_potong",
      jumlah_terinfeksi: 3,
      gejala: "Hipersalivasi",
      status: "Diajukan",
      catatan: "Tiga sapi menunjukkan air liur berlebih sejak dua hari terakhir."
    },
    {
      id: "demo-lap-2",
      hari: "15",
      unit_id: "33.09.02",
      peternak: "Kelompok Tani Ampel",
      desa: "Candi",
      jenis_sapi: "sapi_perah",
      jumlah_terinfeksi: 2,
      gejala: "Lepuh pada kuku",
      status: "Diajukan",
      catatan: "Sapi perah sulit berdiri dan nafsu makan menurun."
    },
    {
      id: "demo-lap-3",
      hari: "11",
      unit_id: "33.09.01",
      peternak: "Kelompok Peternak Selo",
      desa: "Lencoh",
      jenis_sapi: "sapi_potong",
      jumlah_terinfeksi: 5,
      gejala: "Demam tinggi",
      status: "Diverifikasi",
      catatan: "Sudah diverifikasi petugas Puskeswan Selo."
    },
    {
      id: "demo-lap-4",
      hari: "08",
      unit_id: "33.09.03",
      peternak: "Peternak Mandiri Cepogo",
      desa: "Genting",
      jenis_sapi: "sapi_perah",
      jumlah_terinfeksi: 1,
      gejala: "Lepuh pada mulut",
      status: "Ditolak",
      catatan: "Gejala mengarah ke penyakit mulut non-PMK; disarankan pemeriksaan lanjutan."
    }
  ];

  const ACTION_ICONS = {
    plus: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>',
    list: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><line x1="8" y1="6" x2="21" y2="6"></line><line x1="8" y1="12" x2="21" y2="12"></line><line x1="8" y1="18" x2="21" y2="18"></line><line x1="3" y1="6" x2="3.01" y2="6"></line><line x1="3" y1="12" x2="3.01" y2="12"></line><line x1="3" y1="18" x2="3.01" y2="18"></line></svg>',
    download: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="7 10 12 15 17 10"></polyline><line x1="12" y1="15" x2="12" y2="3"></line></svg>',
    users: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path></svg>',
    pin: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"></path><circle cx="12" cy="10" r="3"></circle></svg>',
    shield: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path></svg>',
    cow: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 7l3 2h10l3-2v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5V7z"></path><path d="M8 20v2M16 20v2"></path><circle cx="9.5" cy="12" r="1"></circle><circle cx="14.5" cy="12" r="1"></circle></svg>',
    alert: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>',
    syringe: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 2l4 4M19 3l-7 7M14 6l4 4M6 12l6 6M3 21l3-1 9-9M9 15l-2-2"></path></svg>',
    check: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M22 11.1V12a10 10 0 1 1-5.9-9.1"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>'
  };

  const ROLE_ACTIONS = [
    {
      id: "input-case",
      label: "Input Kasus Baru",
      icon: "plus",
      roles: ["admin", "petugas_puskeswan"],
      primary: true
    },
    {
      id: "input-ternak",
      label: "Data Ternak Saya",
      icon: "cow",
      roles: ["peternak"],
      primary: true
    },
    {
      id: "lapor-penyakit",
      label: "Lapor Penyakit",
      icon: "alert",
      roles: ["peternak"],
      primary: true
    },
    {
      id: "input-vaksinasi",
      label: "Input Vaksinasi",
      icon: "syringe",
      roles: ["petugas_puskeswan", "admin"]
    },
    {
      id: "verifikasi-laporan",
      label: "Verifikasi Laporan",
      icon: "check",
      roles: ["petugas_puskeswan", "admin"]
    },
    {
      id: "ranking",
      label: "Prioritas Vaksinasi",
      icon: "list",
      roles: ["admin", "kepala_dinas", "analis_data"]
    },
    {
      id: "export-data",
      label: "Ekspor Data Anonim",
      icon: "download",
      roles: ["admin", "analis_data"]
    },
    {
      id: "manage-users",
      label: "Manajemen Pengguna",
      icon: "users",
      roles: ["admin"]
    },
    {
      id: "model-info",
      label: "Model &amp; XAI",
      icon: "shield",
      roles: ["analis_data"]
    },
    {
      id: "focus-unit",
      label: "Wilayah Saya",
      icon: "pin",
      roles: ["petugas_puskeswan", "peternak"]
    }
  ];

  const ZONE_ORDER = ["Rendah", "Sedang", "Tinggi", "Sangat Tinggi"];

  const JENIS_SAPI_LABEL = {
    semua: "Semua Jenis Sapi",
    sapi_potong: "Sapi Potong",
    sapi_perah: "Sapi Perah"
  };

  const ZONE_SEVERITY = {
    Rendah: 0,
    Sedang: 1,
    Tinggi: 2,
    "Sangat Tinggi": 3
  };

  const ZONE_CONFIG = {
    Rendah: {
      key: "rendah",
      color: "#2ecc71",
      border: "#1e8449",
      weight: 1.2,
      dashArray: "",
      label: "Rendah",
      description: "Wilayah Terkendali: Pengetatan Biosekuriti Mandiri"
    },
    Sedang: {
      key: "sedang",
      color: "#f1c40f",
      border: "#b7950b",
      weight: 1.5,
      dashArray: "6 3",
      label: "Sedang",
      description: "Prioritas 3: Buffer Zone & Surveilans Aktif"
    },
    Tinggi: {
      key: "tinggi",
      color: "#e67e22",
      border: "#a04000",
      weight: 1.8,
      dashArray: "4 3",
      label: "Tinggi",
      description: "Prioritas 2: Vaksinasi Darurat & Pembatasan Lalu Lintas"
    },
    "Sangat Tinggi": {
      key: "sangat-tinggi",
      color: "#e74c3c",
      border: "#922b21",
      weight: 2.2,
      dashArray: "2 2",
      label: "Sangat Tinggi",
      description: "Prioritas 1: Karantina Lokal & Vaksinasi Darurat Ring 1"
    }
  };

  const DEFAULT_RANGES = [
    [0.0, 0.25],
    [0.25, 0.5],
    [0.5, 0.75],
    [0.75, 1.0]
  ];

  // ========================================================
  // 2. STATE APLIKASI
  // ========================================================
  const state = {
    features: [],
    layerMap: {},
    geojsonLayer: null,
    selectedLayer: null,
    metadata: null,
    zoneRanges: null,
    periode: null,
    periodeList: [],
    periodeTerbaru: null,
    periodeAvailable: false,
    dataSource: "v1",
    loadToken: 0,
    isLoading: false,
    periodeError: null,
    jenisSapi: "semua",
    peternakTotal: null,
    peternakTotalSource: null,
    peternakTotalsByJenis: null,
    peternakTotalsSource: null,
    peternakTotalsScope: null,
    peternakProfile: null,
    peternakProfileSource: null,
    laporanSource: null,
    auth: null,
    hasFitBounds: false,
    recommendationToken: 0
  };

  // ========================================================
  // 3. INISIALISASI PETA LEAFLET
  // ========================================================
  const map = L.map("map", {
    center: [-7.53, 110.59],
    zoom: 11,
    zoomControl: false,
    // Renderer SVG diperlukan agar pola arsir (pattern) bisa diterapkan.
    preferCanvas: false
  });

  L.control.zoom({ position: "topright" }).addTo(map);

  const osm = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "&copy; OpenStreetMap contributors &bull; Pemkab Boyolali",
    maxZoom: 19
  });

  const esriGray = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    {
      attribution: "Tiles &copy; Esri &mdash; Canvas World Light Gray Base",
      maxZoom: 16
    }
  );

  const esriSat = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    {
      attribution: "Tiles &copy; Esri &mdash; World Imagery Satellite",
      maxZoom: 18
    }
  );

  osm.addTo(map);

  L.control
    .layers(
      {
        "Peta Standar Tematik": osm,
        "Kanvas Abu (Kedinasan)": esriGray,
        "Citra Satelit": esriSat
      },
      null,
      { position: "topright" }
    )
    .addTo(map);

  // ========================================================
  // 4. UTILITAS UMUM
  // ========================================================
  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => {
      const entities = {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
      };
      return entities[char] || char;
    });
  }

  function formatNumber(value) {
    const number = Number(value);
    return Number.isFinite(number) ? number.toLocaleString("id-ID") : "0";
  }

  function formatPercent(value) {
    const number = Number(value);
    return Number.isFinite(number) ? `${number.toFixed(1)}%` : "0.0%";
  }

  function formatRange(range) {
    if (!range) return "";
    const [min, max] = range;
    if (!Number.isFinite(min) || !Number.isFinite(max)) return "";
    return `${min.toFixed(2)}\u2013${max.toFixed(2)}`;
  }

  function jenisSapiLabel(value) {
    return JENIS_SAPI_LABEL[value] || JENIS_SAPI_LABEL.semua;
  }

  function hashString(value) {
    let hash = 0;
    const text = String(value ?? "");
    for (let i = 0; i < text.length; i += 1) {
      hash = (hash * 31 + text.charCodeAt(i)) % 1000003;
    }
    return hash;
  }

  function desaForUnit(unitId) {
    return DESA_CONTOH[String(unitId || "")] || "Desa Contoh";
  }

  // Jumlah peternak simulasi per kecamatan; dipakai hanya bila backend belum
  // menyediakan total_peternak pada ringkasan.
  function estimatePeternakCount(features) {
    const total = (features || []).reduce((sum, feature) => {
      const unitKey = feature.properties?._unitKey || "";
      return sum + 16 + (hashString(unitKey) % 38);
    }, 0);

    if (state.jenisSapi === "sapi_perah") return Math.round(total * 0.32);
    if (state.jenisSapi === "sapi_potong") return Math.round(total * 0.86);
    return total;
  }

  async function postJSON(url, payload, method = "POST") {
    const response = await fetch(url, {
      method,
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json"
      },
      body: JSON.stringify(payload)
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      const error = new Error(
        data?.error || data?.message || `HTTP ${response.status} untuk ${url}`
      );
      error.status = response.status;
      error.payload = data;
      throw error;
    }

    return data;
  }

  function isFallbackError(error) {
    return !error?.status || error.status === 404;
  }

  const MONTH_NAMES = [
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember"
  ];

  function formatPeriodeLabel(periode) {
    if (!periode) return "";
    const match = /^(\d{4})-(\d{2})$/.exec(String(periode));
    if (!match) return String(periode);
    const monthIndex = Number(match[2]) - 1;
    return `${MONTH_NAMES[monthIndex] || match[2]} ${match[1]}`;
  }

  function isValidPeriode(value) {
    return /^\d{4}-(0[1-9]|1[0-2])$/.test(String(value ?? ""));
  }

  function getScore(properties) {
    const raw = properties?.skor_komposit ?? properties?.risk_score ?? 0;
    const score = Number(raw);
    if (!Number.isFinite(score)) return 0;
    return Math.min(1, Math.max(0, score));
  }

  function getUnitKey(properties) {
    return String(
      properties?.unit_id ?? properties?.kode_kec ?? properties?.nama ?? properties?.kecamatan ?? ""
    ).trim();
  }

  function getUnitName(properties) {
    const raw = String(properties?.nama ?? properties?.kecamatan ?? "Wilayah").trim();
    // Sebagian sumber data menulis "Kecamatan Sawit", sebagian lagi "Sawit".
    return raw.replace(/^Kecamatan\s+/i, "") || "Wilayah";
  }

  function normalizeZone(value) {
    if (!value) return null;
    const normalized = String(value).trim().toLowerCase();
    if (normalized === "sangat tinggi") return "Sangat Tinggi";
    if (normalized === "tinggi") return "Tinggi";
    if (normalized === "sedang") return "Sedang";
    if (normalized === "rendah") return "Rendah";
    return null;
  }

  function zoneKey(zone) {
    return (ZONE_CONFIG[zone] || ZONE_CONFIG.Rendah).key;
  }

  function getZoneColor(zone) {
    return (ZONE_CONFIG[zone] || ZONE_CONFIG.Rendah).color;
  }

  function getZoneConfig(zone) {
    return ZONE_CONFIG[zone] || ZONE_CONFIG.Rendah;
  }

  // ========================================================
  // 5. KLASIFIKASI ZONA & AMBANG KELAS
  // ========================================================
  function breaksToRanges(breaks) {
    if (!Array.isArray(breaks) || breaks.length !== 3) return null;
    const values = breaks.map(Number);
    if (!values.every(Number.isFinite)) return null;
    values.sort((a, b) => a - b);
    return [
      [0, values[0]],
      [values[0], values[1]],
      [values[1], values[2]],
      [values[2], 1]
    ];
  }

  function normalizeBreaks(metadata) {
    const raw = metadata?.ambang_kelas;
    if (!raw) return null;

    if (Array.isArray(raw)) {
      if (raw.length === 3 && raw.every(Number.isFinite)) {
        return breaksToRanges(raw);
      }
      if (raw.length === 4 && raw.every(Array.isArray)) {
        const ranges = raw.map((pair) => [Number(pair[0]), Number(pair[1])]);
        return ranges.every((pair) => pair.every(Number.isFinite)) ? ranges : null;
      }
      if (raw.length === 4 && raw.every(Number.isFinite)) {
        return breaksToRanges(raw.slice(0, 3));
      }
      return null;
    }

    if (typeof raw === "object") {
      const ranges = ZONE_ORDER.map((label) => {
        const key = Object.keys(raw).find((candidate) => candidate.toLowerCase() === label.toLowerCase());
        if (!key) return null;
        const value = raw[key];
        if (Array.isArray(value) && value.length >= 2) {
          return [Number(value[0]), Number(value[1])];
        }
        if (value && typeof value === "object" && "min" in value && "max" in value) {
          return [Number(value.min), Number(value.max)];
        }
        return null;
      });
      return ranges.every((pair) => pair && pair.every(Number.isFinite)) ? ranges : null;
    }

    return null;
  }

  function quantileBreaks(values, classCount = 4) {
    const sorted = values
      .map(Number)
      .filter(Number.isFinite)
      .sort((a, b) => a - b);

    if (sorted.length < classCount) return [0.25, 0.5, 0.75];

    const breaks = [];
    for (let index = 1; index < classCount; index += 1) {
      const position = (sorted.length - 1) * (index / classCount);
      const base = Math.floor(position);
      const remainder = position - base;
      const lower = sorted[base];
      const upper = sorted[Math.min(base + 1, sorted.length - 1)];
      breaks.push(lower + remainder * (upper - lower));
    }

    // Jika seluruh nilai sama, beri sebaran kecil agar legenda tetap masuk akal.
    if (breaks.every((value) => value === breaks[0])) {
      const value = Math.min(0.98, Math.max(0.02, breaks[0]));
      return [Math.max(0, value - 0.01), value, Math.min(1, value + 0.01)];
    }

    return breaks;
  }

  function resolveZone(properties, ranges) {
    const explicitZone = normalizeZone(properties?.kelas_zona);
    if (explicitZone) return explicitZone;

    const score = getScore(properties);
    if (ranges && ranges.length === 4) {
      if (score < ranges[0][1]) return "Rendah";
      if (score < ranges[1][1]) return "Sedang";
      if (score < ranges[2][1]) return "Tinggi";
      return "Sangat Tinggi";
    }

    if (score >= 0.75) return "Sangat Tinggi";
    if (score >= 0.5) return "Tinggi";
    if (score >= 0.25) return "Sedang";
    return "Rendah";
  }

  // Bila backend menyediakan rincian per jenis sapi, tampilkan angka jenis
  // terpilih tanpa mengubah skor asli yang tersimpan pada properti.
  function jenisSapiSuffix() {
    return state.jenisSapi === "sapi_potong" ? "potong" : "perah";
  }

  function typedMetricKeys(metric, suffix = jenisSapiSuffix()) {
    if (metric === "population") {
      return [`populasi_sapi_${suffix}`, `populasi_${suffix}`, `jumlah_sapi_${suffix}`];
    }
    if (metric === "cases") {
      return [
        `jumlah_terinfeksi_${suffix}`,
        `kasus_pmk_${suffix}`,
        `kasus_${suffix}`
      ];
    }
    if (metric === "vaccine") {
      return [
        `cakupan_vaksin_${suffix}_pct`,
        `cakupan_vaksin_pct_${suffix}`,
        `cakupan_vaksin_${suffix}`,
        `cakupan_vaksinasi_${suffix}_pct`
      ];
    }
    if (metric === "zone") {
      return [`kelas_zona_${suffix}`, `skor_komposit_${suffix}`];
    }
    return [];
  }

  function hasTypedMetric(features, metric) {
    if (state.jenisSapi === "semua") return false;
    const keys = typedMetricKeys(metric);

    return (features || state.features || []).some((feature) =>
      keys.some((key) => {
        const value = feature.properties?.[key];
        return value !== undefined && value !== null && value !== "";
      })
    );
  }

  function applyJenisSapiView(properties) {
    if (!properties || state.jenisSapi === "semua") return;

    const suffix = jenisSapiSuffix();
    const read = (...keys) => {
      for (const key of keys) {
        const value = properties[key];
        if (value !== undefined && value !== null && value !== "") return value;
      }
      return undefined;
    };

    const population = read(...typedMetricKeys("population", suffix));
    if (population !== undefined) properties.populasi_sapi = population;

    const cases = read(...typedMetricKeys("cases", suffix));
    if (cases !== undefined) {
      properties.jumlah_terinfeksi = cases;
      properties.kasus_pmk = cases;
    }

    const vaccine = read(...typedMetricKeys("vaccine", suffix));
    if (vaccine !== undefined) properties.cakupan_vaksin_pct = vaccine;

    const score = read(`skor_komposit_${suffix}`);
    if (score !== undefined) properties.skor_komposit = score;

    const probability = read(`ai_probabilitas_${suffix}`);
    if (probability !== undefined) properties.ai_probabilitas = probability;

    const typedZone = properties[`kelas_zona_${suffix}`];
    if (typedZone) {
      properties.kelas_zona = typedZone;
    } else if (score !== undefined) {
      // Skor jenis sapi dipakai untuk klasifikasi ulang oleh resolveZone.
      delete properties.kelas_zona;
    }

    const typedVaccine = properties[`status_vaksinasi_${suffix}`];
    if (typedVaccine) properties.status_vaksinasi = typedVaccine;
  }

  function prepareFeatures(data) {
    const features = Array.isArray(data?.features) ? data.features : [];
    const metadata = data?.metadata || {
      total_unit: features.length,
      jenis_unit: "kecamatan",
      periode: null,
      ambang_kelas: null,
      metode_zonasi: "Fallback kuartil (mode kompatibilitas)"
    };

    let ranges = normalizeBreaks(metadata);
    let classificationMode = "metadata";

    if (!ranges) {
      if (data?.metadata) {
        ranges = DEFAULT_RANGES;
        classificationMode = "default";
      } else {
        const scores = features.map((feature) => getScore(feature.properties));
        ranges = breaksToRanges(quantileBreaks(scores, 4)) || DEFAULT_RANGES;
        classificationMode = "fallback";
      }
    }

    features.forEach((feature) => {
      if (!feature.properties) feature.properties = {};
      applyJenisSapiView(feature.properties);
      feature.properties._unitKey = getUnitKey(feature.properties);
      feature.properties._zone = resolveZone(feature.properties, ranges);
      feature.properties._zoneKey = zoneKey(feature.properties._zone);
    });

    state.features = features;
    state.metadata = metadata;
    state.zoneRanges = { ranges, mode: classificationMode };
    state.periode = metadata.periode || null;

    return { features, metadata, ranges, classificationMode };
  }

  // ========================================================
  // 6. FETCH DATA & FALLBACK
  // ========================================================
  async function fetchJSON(url, options = {}) {
    const response = await fetch(url, {
      ...options,
      headers: {
        Accept: "application/json",
        ...(options.headers || {})
      }
    });

    if (!response.ok) {
      const error = new Error(`HTTP ${response.status} untuk ${url}`);
      error.status = response.status;
      throw error;
    }

    return response.json();
  }

  async function loadZonasi(periode) {
    const query = new URLSearchParams();
    if (periode) query.set("periode", periode);
    if (state.jenisSapi !== "semua") query.set("jenis_sapi", state.jenisSapi);
    const suffix = query.toString() ? `?${query.toString()}` : "";

    try {
      const data = await fetchJSON(`${API.zonasi}${suffix}`);
      return { data, source: "v1" };
    } catch (error) {
      if (!isFallbackError(error)) throw error;
      console.warn("[SDSS] /api/v1/zonasi gagal, memakai /api/geojson:", error.message);
      const data = await fetchJSON(`${API.legacyZonasi}${suffix}`);
      return { data, source: "legacy" };
    }
  }

  async function loadSummary(periode) {
    const query = new URLSearchParams();
    if (periode) query.set("periode", periode);
    if (state.jenisSapi !== "semua") query.set("jenis_sapi", state.jenisSapi);
    const suffix = query.toString() ? `?${query.toString()}` : "";

    try {
      const data = await fetchJSON(`${API.summary}${suffix}`);
      return { data, source: "v1" };
    } catch (error) {
      if (!isFallbackError(error)) throw error;
      console.warn("[SDSS] /api/v1/summary gagal, memakai /api/summary:", error.message);
      const data = await fetchJSON(`${API.legacySummary}${suffix}`);
      return { data, source: "legacy" };
    }
  }

  // ========================================================
  // 7. RENDER PETA & LEGENDA
  // ========================================================
  function styleFeature(feature) {
    const zone = feature.properties?._zone || "Rendah";
    const config = getZoneConfig(zone);

    return {
      fillColor: config.color,
      weight: config.weight,
      opacity: 1,
      color: config.border,
      dashArray: config.dashArray || "",
      fillOpacity: 0.84,
      lineCap: "round",
      lineJoin: "round",
      className: `zone-path zone-${config.key}`
    };
  }

  function highlightFeature(event) {
    const layer = event.target;
    if (layer !== state.selectedLayer) {
      layer.setStyle({
        weight: 3,
        color: "#0f2942",
        fillOpacity: 0.92
      });
      layer.bringToFront();
    }
  }

  function resetHighlight(event) {
    const layer = event.target;
    if (layer !== state.selectedLayer && state.geojsonLayer) {
      state.geojsonLayer.resetStyle(layer);
    }
  }

  function renderMap(features, metadata) {
    if (state.geojsonLayer) {
      map.removeLayer(state.geojsonLayer);
      state.geojsonLayer = null;
    }

    state.layerMap = {};
    state.selectedLayer = null;

    const collection = { type: "FeatureCollection", features };

    state.geojsonLayer = L.geoJSON(collection, {
      style: styleFeature,
      onEachFeature: (feature, layer) => {
        const properties = feature.properties || {};
        const name = getUnitName(properties);
        const zone = properties._zone || "Rendah";
        const score = getScore(properties);
        const unitKey = properties._unitKey;

        if (unitKey) {
          state.layerMap[unitKey] = { layer, feature };
        }

        layer.bindTooltip(
          `<strong>Kec. ${escapeHtml(name)}</strong><br>` +
            `Zona: <strong>${escapeHtml(zone)}</strong><br>` +
            `Skor Risiko: ${score.toFixed(2)}`,
          {
            direction: "top",
            sticky: true
          }
        );

        layer.on({
          mouseover: highlightFeature,
          mouseout: resetHighlight,
          click: () => {
            selectKecamatan(feature, layer);
            map.fitBounds(layer.getBounds(), { maxZoom: 13, padding: [20, 20] });
          }
        });
      }
    }).addTo(map);

    if (!state.hasFitBounds && state.geojsonLayer.getLayers().length > 0) {
      map.fitBounds(state.geojsonLayer.getBounds(), { padding: [30, 30] });
      state.hasFitBounds = true;
    }

    // Setelah data baru dimuat, kembalikan panel detail ke empty state.
    document.getElementById("placeholder-msg").classList.remove("hidden");
    document.getElementById("kecamatan-detail").classList.add("hidden");

    updateHeader(features, metadata);
  }

  function renderRangeElements(ranges) {
    ZONE_ORDER.forEach((zone, index) => {
      const key = zoneKey(zone);
      const range = ranges?.[index];
      const legendElement = document.getElementById(`legend-range-${key}`);
      const meterElement = document.getElementById(`meter-range-${key}`);

      if (legendElement) {
        legendElement.textContent = range ? `(${formatRange(range)})` : "";
      }
      if (meterElement) {
        meterElement.textContent = range ? formatRange(range) : "\u2014";
      }
    });
  }

  function updateHeader(features, metadata) {
    const scopedUnit = getAuthScopeUnitId();
    const scoped = Boolean(scopedUnit);
    const total = features.length;
    const periodLabel = formatPeriodeLabel(state.periode);
    const metaElement = document.getElementById("map-meta-text");
    const scopeName =
      state.auth?.unit_nama ||
      (scoped ? getUnitName(features[0]?.properties) : null) ||
      "Wilayah Tugas";
    const periodeText = periodLabel
      ? `Periode ${periodLabel}`
      : "Periode belum dipilih";

    if (metaElement) {
      metaElement.textContent = scoped
        ? `${periodeText} \u2022 Kec. ${scopeName}`
        : periodeText;
    }
  }

  // ========================================================
  // 8. KPI & RINGKASAN
  // ========================================================
  function computeSummaryFromFeatures(features) {
    const counts = { rendah: 0, sedang: 0, tinggi: 0, sangat_tinggi: 0 };
    let population = 0;
    let cases = 0;
    let vaccineTotal = 0;
    let vaccineCount = 0;

    features.forEach((feature) => {
      const properties = feature.properties || {};
      // _zoneKey memakai bentuk CSS ("sangat-tinggi"), sedangkan kunci
      // ringkasan backend memakai underscore ("sangat_tinggi").
      const key = String(properties._zoneKey || "").replace(/-/g, "_");

      if (Object.prototype.hasOwnProperty.call(counts, key)) {
        counts[key] += 1;
      }

      population += Number(properties.populasi_sapi || 0);
      cases += Number(properties.jumlah_terinfeksi ?? properties.kasus_pmk ?? 0);

      const vaccine = Number(properties.cakupan_vaksin_pct);
      if (Number.isFinite(vaccine)) {
        vaccineTotal += vaccine;
        vaccineCount += 1;
      }
    });

    return {
      total_kecamatan: features.length,
      total_populasi_sapi: population,
      total_kasus_pmk: cases,
      rata_cakupan_vaksin: vaccineCount ? vaccineTotal / vaccineCount : 0,
      zonasi_4_kelas: counts
    };
  }

  function normalizeZoneCounts(raw) {
    const result = {};

    if (!raw || typeof raw !== "object") return result;

    Object.entries(raw).forEach(([key, value]) => {
      const normalized = String(key)
        .trim()
        .toLowerCase()
        .replace(/[\s-]+/g, "_");
      const canonical = normalized === "sangattinggi" ? "sangat_tinggi" : normalized;

      if (Object.prototype.hasOwnProperty.call(result, canonical)) {
        result[canonical] += Number(value) || 0;
      } else {
        result[canonical] = Number(value) || 0;
      }
    });

    return result;
  }

  function updateKpi(summary, features) {
    const fallback = computeSummaryFromFeatures(features);
    const data = summary || {};
    const typedPopulation = hasTypedMetric(features, "population");
    const typedCases = hasTypedMetric(features, "cases");
    const typedVaccine = hasTypedMetric(features, "vaccine");
    const typedZone = hasTypedMetric(features, "zone");
    const counts = typedZone
      ? { ...fallback.zonasi_4_kelas }
      : {
          ...fallback.zonasi_4_kelas,
          ...normalizeZoneCounts(data.zonasi_4_kelas)
        };

    const population = typedPopulation
      ? fallback.total_populasi_sapi
      : data.total_populasi_sapi ?? data.total_populasi ?? fallback.total_populasi_sapi;
    const cases = typedCases
      ? fallback.total_kasus_pmk
      : data.total_kasus_pmk ??
        data.total_kasus ??
        data.total_terinfeksi ??
        fallback.total_kasus_pmk;
    const vaccine = typedVaccine
      ? fallback.rata_cakupan_vaksin
      : data.rata_cakupan_vaksin ??
        data.rata_rata_cakupan_vaksin ??
        data.cakupan_vaksin_rata ??
        fallback.rata_cakupan_vaksin;

    const summaryPeternak =
      data.total_peternak ?? data.jumlah_peternak ?? data.total_peternak_aktif;
    const hasSummaryPeternak =
      summaryPeternak !== undefined &&
      summaryPeternak !== null &&
      Number.isFinite(Number(summaryPeternak));
    const cachedPeternak =
      state.jenisSapi === "semua"
        ? state.peternakTotal
        : state.peternakTotalsByJenis?.[state.jenisSapi] ?? null;
    const useSummaryPeternak = hasSummaryPeternak && state.jenisSapi === "semua";
    const peternakTotal = useSummaryPeternak
      ? Number(summaryPeternak)
      : cachedPeternak ?? estimatePeternakCount(features);

    if (useSummaryPeternak) {
      state.peternakTotal = Number(summaryPeternak);
      state.peternakTotalSource = "api";
    } else if (cachedPeternak != null) {
      state.peternakTotalSource =
        state.peternakTotalsSource === "api" ? "api" : "simulasi";
    } else {
      state.peternakTotalSource = "simulasi";
    }

    document.getElementById("kpi-populasi").textContent = formatNumber(population);
    document.getElementById("kpi-kasus").textContent = formatNumber(cases);
    document.getElementById("kpi-vaksin").textContent = formatPercent(vaccine);
    document.getElementById("kpi-tinggi").textContent = formatNumber(counts.sangat_tinggi ?? 0);
    document.getElementById("kpi-peternak").textContent = formatNumber(peternakTotal);
    document.getElementById("kpi-peternak-sub").textContent =
      state.peternakTotalSource === "api" ? "Terdaftar aktif" : "Data simulasi";

    updateJenisSapiUi();

  }

  function updateJenisSapiUi() {
    const select = document.getElementById("jenis-sapi-select");
    const status = document.getElementById("jenis-sapi-status");
    const hint = document.getElementById("jenis-sapi-hint");
    const typeLabel = jenisSapiLabel(state.jenisSapi);
    const typedPopulation = hasTypedMetric(state.features, "population");
    const typedCases = hasTypedMetric(state.features, "cases");
    const typedVaccine = hasTypedMetric(state.features, "vaccine");
    const typedZone = hasTypedMetric(state.features, "zone");
    const hasTypedData = typedPopulation || typedCases || typedVaccine || typedZone;

    if (select && select.value !== state.jenisSapi) {
      select.value = state.jenisSapi;
    }

    if (status) {
      status.textContent =
        state.jenisSapi === "semua"
          ? "Semua"
          : state.jenisSapi === "sapi_potong"
            ? "Potong"
            : "Perah";
    }

    if (hint) {
      if (state.jenisSapi === "semua") {
        hint.textContent =
          "Filter populasi, kasus, dan vaksinasi menurut jenis sapi.";
      } else if (!hasTypedData) {
        hint.textContent =
          "Rincian per jenis sapi belum tersedia dari server; KPI, peta, dan tabel masih menampilkan total gabungan.";
      } else if (!typedPopulation || !typedCases || !typedVaccine) {
        hint.textContent = `Sebagian data ${typeLabel.toLowerCase()} tersedia; metrik yang belum tersedia ditandai (total).`;
      } else {
        hint.textContent = `Menampilkan data ${typeLabel.toLowerCase()} pada periode terpilih.`;
      }
    }

    const labels = {
      semua: { populasi: "Populasi Sapi", kasus: "Kasus Terlapor", vaksin: "Rerata Vaksin" },
      sapi_potong: {
        populasi: "Populasi Sapi Potong",
        kasus: "Kasus Sapi Potong",
        vaksin: "Vaksin Sapi Potong"
      },
      sapi_perah: {
        populasi: "Populasi Sapi Perah",
        kasus: "Kasus Sapi Perah",
        vaksin: "Vaksin Sapi Perah"
      }
    };
    const active =
      state.jenisSapi === "semua"
        ? labels.semua
        : {
            populasi: typedPopulation ? labels[state.jenisSapi].populasi : "Populasi Sapi (total)",
            kasus: typedCases ? labels[state.jenisSapi].kasus : "Kasus Terlapor (total)",
            vaksin: typedVaccine ? labels[state.jenisSapi].vaksin : "Rerata Vaksin (total)"
          };

    const populationLabel = document.getElementById("kpi-populasi-label");
    const caseLabel = document.getElementById("kpi-kasus-label");
    const vaccineLabel = document.getElementById("kpi-vaksin-label");

    if (populationLabel) populationLabel.textContent = active.populasi;
    if (caseLabel) caseLabel.textContent = active.kasus;
    if (vaccineLabel) vaccineLabel.textContent = active.vaksin;
  }


  // ========================================================
  // 8B. FILTER PERIODE
  // ========================================================
  function updatePeriodeUi(periode = state.periode) {
    const select = document.getElementById("periode-select");
    const status = document.getElementById("periode-status");
    const hint = document.getElementById("periode-hint");

    if (!select || !status || !hint) return;

    const legacy = state.dataSource === "legacy";
    select.disabled = legacy || !state.periodeAvailable || state.isLoading;

    if (state.isLoading) {
      status.textContent = "Memuat";
      status.className = "period-status is-loading";
      hint.textContent = periode
        ? `Memuat data periode ${formatPeriodeLabel(periode)}\u2026`
        : "Memuat data periode terbaru\u2026";
      return;
    }

    if (legacy) {
      status.textContent = "Legacy";
      status.className = "period-status";
      hint.textContent =
        "Mode kompatibilitas: data terbaru dari endpoint lama. Filter periode aktif setelah API v1 tersedia.";
      return;
    }

    if (!state.periodeAvailable) {
      status.textContent = "Terbaru";
      status.className = "period-status";
      hint.textContent = "Daftar periode belum tersedia. Data periode terbaru tetap ditampilkan.";
      return;
    }

    const isLatest = !state.periodeTerbaru || !periode || periode === state.periodeTerbaru;
    status.textContent = isLatest ? "Terbaru" : "Historis";
    status.className = `period-status${isLatest ? "" : " is-historical"}`;
    hint.textContent = periode
      ? `Data periode ${formatPeriodeLabel(periode)}${isLatest ? " (terbaru)" : ""}.`
      : "Data ditampilkan untuk periode terbaru yang tersedia.";

    if (state.periodeError) {
      hint.textContent = state.periodeError;
    }
  }

  function syncPeriodeSelect(periode) {
    const select = document.getElementById("periode-select");
    if (!select || !state.periodeAvailable || !periode) {
      updatePeriodeUi(periode);
      return;
    }

    const exists = Array.from(select.options).some((option) => option.value === periode);
    if (exists) select.value = periode;
    updatePeriodeUi(periode);
  }

  async function loadPeriodeOptions() {
    const select = document.getElementById("periode-select");
    if (!select) return;

    try {
      const data = await fetchJSON(API.periode);
      let list = Array.isArray(data.daftar_periode)
        ? data.daftar_periode.filter(isValidPeriode)
        : [];

      if (!list.length && isValidPeriode(data.periode_terbaru)) {
        list = [data.periode_terbaru];
      }

      list = Array.from(new Set(list)).sort((a, b) => b.localeCompare(a));
      state.periodeList = list;
      state.periodeTerbaru = isValidPeriode(data.periode_terbaru)
        ? data.periode_terbaru
        : list[0] || null;
      state.periodeAvailable = list.length > 0;

      select.innerHTML = "";

      if (!list.length) {
        select.innerHTML = '<option value="">Periode terbaru</option>';
        updatePeriodeUi();
        return;
      }

      list.forEach((periode) => {
        const option = document.createElement("option");
        option.value = periode;
        option.textContent = `${formatPeriodeLabel(periode)} (${periode})`;
        select.appendChild(option);
      });

      const active =
        state.periode && list.includes(state.periode) ? state.periode : state.periodeTerbaru;
      // Pastikan state mengikuti periode terbaru dari backend. Backend bisa saja
      // memiliki default /api/v1/zonasi yang berbeda dari /api/v1/periode.
      state.periode = active || null;
      if (active) select.value = active;
      updatePeriodeUi(active);
    } catch (error) {
      console.warn("[SDSS] Daftar periode tidak tersedia:", error.message);
      state.periodeAvailable = false;
      select.innerHTML = '<option value="">Periode terbaru</option>';
      updatePeriodeUi();
    }
  }

  // ========================================================
  // 9. DROPDOWN & TABEL PRIORITAS
  // ========================================================
  function populateDropdown(features) {
    const selectElement = document.getElementById("kecamatan-select");
    if (!selectElement) return;

    const scoped = Boolean(getAuthScopeUnitId());
    const labelElement = document.getElementById("kecamatan-select-label");
    if (labelElement) {
      labelElement.textContent = scoped ? "Wilayah Tugas" : "Navigasi Langsung Kecamatan";
    }

    const sorted = [...features].sort((a, b) =>
      getUnitName(a.properties).localeCompare(getUnitName(b.properties), "id", {
        sensitivity: "base"
      })
    );

    selectElement.innerHTML = `<option value="">-- Pilih Wilayah ${
      scoped ? "Tugas" : "Kecamatan"
    } (${features.length} Wilayah) --</option>`;

    sorted.forEach((feature) => {
      const properties = feature.properties || {};
      const unitKey = properties._unitKey;
      if (!unitKey) return;

      const option = document.createElement("option");
      option.value = unitKey;
      option.textContent = `Kec. ${getUnitName(properties)} (${properties._zone || "Rendah"})`;
      selectElement.appendChild(option);
    });
  }

  function renderRankingTable(features) {
    const tbody = document.getElementById("ranking-tbody");
    if (!tbody) return;

    tbody.innerHTML = "";

    if (!features.length) {
      tbody.innerHTML =
        '<tr><td colspan="4" class="text-center">Data zonasi belum tersedia.</td></tr>';
      return;
    }

    const sorted = [...features].sort((a, b) => {
      const severityDelta =
        (ZONE_SEVERITY[b.properties?._zone] ?? 0) - (ZONE_SEVERITY[a.properties?._zone] ?? 0);
      if (severityDelta !== 0) return severityDelta;
      return getScore(b.properties) - getScore(a.properties);
    });

    sorted.forEach((feature, index) => {
      const properties = feature.properties || {};
      const zone = properties._zone || "Rendah";
      const score = getScore(properties);
      const unitKey = properties._unitKey;
      const row = document.createElement("tr");

      row.dataset.unitId = unitKey;
      row.innerHTML = `
        <td class="text-center font-bold">${index + 1}</td>
        <td><strong>${escapeHtml(getUnitName(properties))}</strong></td>
        <td class="text-center"><span class="rank-pill gov-badge badge-${zoneKey(zone)}">${escapeHtml(zone)}</span></td>
        <td class="text-right font-mono font-bold">${score.toFixed(2)}</td>
      `;

      row.addEventListener("click", () => {
        const item = state.layerMap[unitKey];
        if (item) {
          selectKecamatan(item.feature, item.layer);
          map.fitBounds(item.layer.getBounds(), { maxZoom: 13, padding: [20, 20] });
        }
      });

      tbody.appendChild(row);
    });
  }

  // ========================================================
  // 10. PANEL DETAIL & REKOMENDASI
  // ========================================================
  // Struktur kartu mengikuti Tabel 18 Cetak Biru (7 elemen).
  const REKOMENDASI_ZONA = {
    Rendah: [
      "Pertahankan biosekuriti ketat pada pintu masuk kandang.",
      "Lanjutkan surveilans rutin dan pelaporan dini gejala klinis.",
      "Pertahankan jadwal vaksinasi sesuai program dinas.",
      "Perbarui catatan populasi dan status kesehatan ternak secara berkala."
    ],
    Sedang: [
      "Laksanakan vaksinasi penguat (booster) pada ternak rentan.",
      "Perketat verifikasi SKKH dan pengawasan lalu lintas ternak.",
      "Lakukan desinfeksi kandang komunal dan pembatasan kunjungan.",
      "Tingkatkan surveilans serologis dan koordinasi dengan petugas lapangan."
    ],
    Tinggi: [
      "Vaksinasi darurat 1.000 dosis dalam 2 minggu.",
      "Pengawasan lalu lintas ternak di jalan masuk wilayah.",
      "Desinfeksi kandang dan pembatasan kunjungan.",
      "Surveilans aktif mingguan."
    ],
    "Sangat Tinggi": [
      "Aktifkan karantina lokal dan vaksinasi darurat Ring 1.",
      "Tutup sementara pasar hewan terdampak.",
      "Hentikan lalu lintas sapi keluar-masuk dan periksa SKKH.",
      "Disinfeksi kandang harian serta surveilans aktif harian bersama Puskeswan."
    ]
  };

  function normalizeRecommendationList(value, fallback) {
    let items = [];
    if (Array.isArray(value)) {
      items = value;
    } else if (typeof value === "string" && value.trim()) {
      items = value.split(/\n|;\s*(?=\d|[a-z])/i);
    }
    items = items
      .map((item) => String(item ?? "").replace(/^\s*\d+[.)]\s*/, "").trim())
      .filter(Boolean);
    return items.length ? items : fallback;
  }

  // Status vaksinasi adalah informasi tambahan (display-only) dan tidak
  // mengubah skor AHP/SAW maupun kelas zona.
  function vaccinationStatusText(properties, rec) {
    const p = properties || {};
    const explicit = rec.status_vaksinasi ?? p.status_vaksinasi;

    if (explicit && typeof explicit === "object") {
      const parts = [];
      const status = explicit.status || explicit.label;
      if (status) parts.push(String(status));
      const coverage = explicit.cakupan_pct ?? explicit.cakupan_vaksin_pct;
      if (coverage !== undefined && coverage !== null) {
        parts.push(`cakupan ${formatPercent(coverage)}`);
      }
      if (explicit.jenis_vaksin) parts.push(`vaksin ${explicit.jenis_vaksin}`);
      const last = explicit.tanggal_terakhir || explicit.tanggal;
      if (last) parts.push(`terakhir ${last}`);
      if (parts.length) return parts.join("; ");
    } else if (typeof explicit === "string" && explicit.trim()) {
      return explicit.trim();
    }

    const coverageRaw = rec.cakupan_vaksin_pct ?? p.cakupan_vaksin_pct;
    const coverage = Number(coverageRaw);
    if (!Number.isFinite(coverage)) {
      return "Belum ada data vaksinasi untuk periode ini. Status tidak mengubah skor zona.";
    }

    const label =
      coverage >= 80 ? "Cakupan memadai" : coverage >= 50 ? "Cakupan sebagian" : "Cakupan rendah";
    const last = rec.vaksinasi_terakhir ?? p.vaksinasi_terakhir;
    const lastText = last ? `; vaksinasi terakhir ${last}` : "";

    return `${label} (${coverage.toFixed(1)}%${lastText}). Status informasi; tidak mengubah skor zona.`;
  }

  function buildRecommendationCard(properties, backend = {}) {
    const p = properties || {};
    const rec = backend && typeof backend === "object" ? backend : {};
    const zone = p._zone || normalizeZone(p.kelas_zona) || "Rendah";
    const name = getUnitName(p);
    const score = getScore(p);
    const periode = p.periode || state.periode || "-";
    const population = formatNumber(p.populasi_sapi ?? 0);
    const vaccine = formatPercent(p.cakupan_vaksin_pct ?? 0);

    const identitas =
      rec.identitas_wilayah ||
      `Kecamatan ${name}; populasi sapi ${population} ekor; cakupan vaksinasi ${vaccine}`;

    const statusZona =
      `Zona ${zone} (skor risiko komposit ${score.toFixed(2)} dari skala 0\u20131)` +
      (rec.tren_zona ? `; ${rec.tren_zona}` : "");

    const shapFactors = Array.isArray(p.shap_contributions)
      ? p.shap_contributions
          .slice(0, 3)
          .map((item) => item?.label ?? item?.feature ?? item?.fitur)
          .filter(Boolean)
      : [];
    const faktorDominan =
      rec.faktor_dominan ||
      (shapFactors.length
        ? shapFactors.join(", ")
        : p.faktor_penjelas_xai || "Belum tersedia untuk wilayah ini.");

    const prioritas = normalizeRecommendationList(
      rec.rekomendasi_prioritas,
      REKOMENDASI_ZONA[zone] || REKOMENDASI_ZONA.Rendah
    );
    const prioritasHtml = `<ol class="rec-list">${prioritas
      .map((item) => `<li>${escapeHtml(item)}</li>`)
      .join("")}</ol>`;

    const dasarAturan =
      rec.dasar_aturan ||
      "SOP pengendalian PMK Dinas; ketentuan zona risiko dan lalu lintas ternak; bobot kriteria hasil AHP." +
        (state.metadata?.metode_zonasi ? ` Metode zonasi: ${state.metadata.metode_zonasi}.` : "");

    const probRaw =
      rec.probabilitas ?? p.ai_probabilitas ?? p.probabilitas_model ?? score;
    const probabilitas = Number(probRaw);
    const probabilityText = Number.isFinite(probabilitas)
      ? probabilitas.toFixed(2)
      : String(probRaw ?? "-");
    const interval = rec.interval_kepercayaan || p.interval_kepercayaan;
    const kualitas = rec.kualitas_data ?? p.kualitas_data_pct;
    const kualitasText =
      kualitas == null
        ? null
        : typeof kualitas === "string" && kualitas.includes("%")
          ? kualitas
          : formatPercent(kualitas);
    const ketidakpastian =
      `Probabilitas model ${probabilityText}` +
      (interval ? ` (interval kepercayaan ${interval})` : "") +
      (kualitasText ? `; kualitas data ${kualitasText}` : "; kualitas data belum tersedia");

    const updated = rec.tanggal_pembaruan || periode;
    const version = rec.versi_model || state.metadata?.versi_model || "-";
    const tindakLanjut =
      rec.status_tindak_lanjut ||
      p.status_tindak_lanjut ||
      "Belum ada tindak lanjut tercatat";

    return `
      <div class="rec-card">
        <section class="rec-section">
          <div class="rec-label">Identitas Wilayah</div>
          <div class="rec-value">${escapeHtml(identitas)}</div>
        </section>
        <section class="rec-section">
          <div class="rec-label">Status Zona</div>
          <div class="rec-value">${escapeHtml(statusZona)}</div>
        </section>
        <section class="rec-section">
          <div class="rec-label">Status Vaksinasi</div>
          <div class="rec-value rec-value-note">${escapeHtml(vaccinationStatusText(p, rec))}</div>
        </section>
        <section class="rec-section">
          <div class="rec-label">Faktor Dominan (SHAP)</div>
          <div class="rec-value">${escapeHtml(faktorDominan)}</div>
        </section>
        <section class="rec-section">
          <div class="rec-label">Rekomendasi Prioritas</div>
          ${prioritasHtml}
        </section>
        <section class="rec-section">
          <div class="rec-label">Dasar Aturan</div>
          <div class="rec-value">${escapeHtml(dasarAturan)}</div>
        </section>
        <section class="rec-section">
          <div class="rec-label">Ketidakpastian</div>
          <div class="rec-value">${escapeHtml(ketidakpastian)}</div>
        </section>
        <section class="rec-section">
          <div class="rec-label">Riwayat &amp; Tindak Lanjut</div>
          <div class="rec-value">
            Pembaruan terakhir: ${escapeHtml(updated)} &bull; Versi model: ${escapeHtml(version)} &bull; ${escapeHtml(tindakLanjut)}
          </div>
        </section>
      </div>
    `;
  }

  async function renderRecommendationCard(properties) {
    const container = document.getElementById("detail-dss");
    if (!container) return;

    const token = ++state.recommendationToken;
    // Tampilkan versi lokal lebih dulu agar kartu tidak kosong saat API lambat.
    container.innerHTML = buildRecommendationCard(properties);

    const unitId = properties?.unit_id ?? properties?._unitKey;
    if (!unitId) return;

    try {
      const query = new URLSearchParams({ unit_id: String(unitId) });
      if (properties.periode || state.periode) {
        query.set("periode", String(properties.periode || state.periode));
      }
      const data = await fetchJSON(`${API.rekomendasi}?${query.toString()}`);
      if (token !== state.recommendationToken) return;
      const rec = data.rekomendasi ?? data.data ?? data;
      container.innerHTML = buildRecommendationCard(properties, rec);
    } catch (error) {
      // Endpoint belum tersedia: generator lokal sudah cukup untuk Tahap 2.
      console.debug("[SDSS] Rekomendasi backend belum tersedia, memakai generator lokal.");
    }
  }

  function renderShapChips(contributions) {
    const container = document.getElementById("detail-shap-container");
    if (!container) return;

    container.innerHTML = "";

    if (!Array.isArray(contributions) || contributions.length === 0) {
      container.classList.add("hidden");
      return;
    }

    let rendered = 0;

    contributions.slice(0, 4).forEach((item) => {
      const label = item?.label ?? item?.fitur ?? item?.feature ?? item?.nama;
      const shapValue = Number(item?.shap_value ?? item?.shap ?? item?.contribution ?? item?.nilai_shap);
      const rawValue = item?.value ?? item?.nilai ?? "";

      if (!label || !Number.isFinite(shapValue)) return;

      const isPositive = shapValue >= 0;
      const sign = isPositive ? "+" : "";
      const valueText =
        rawValue === "" || rawValue == null
          ? ""
          : ` (${typeof rawValue === "number" ? formatNumber(rawValue) : escapeHtml(rawValue)})`;
      const chip = document.createElement("div");
      chip.className = "shap-chip";
      chip.innerHTML = `
        <span>${escapeHtml(label)}${valueText}</span>
        <span class="${isPositive ? "shap-val-pos" : "shap-val-neg"}">${sign}${shapValue.toFixed(3)} SHAP</span>
      `;
      container.appendChild(chip);
      rendered += 1;
    });

    container.classList.toggle("hidden", rendered === 0);
  }

  function selectKecamatan(feature, layer) {
    if (state.selectedLayer && state.geojsonLayer) {
      state.geojsonLayer.resetStyle(state.selectedLayer);
    }

    state.selectedLayer = layer;
    layer.setStyle({
      weight: 3.5,
      color: "#0a1c2e",
      fillOpacity: 0.96
    });
    layer.bringToFront();

    const properties = feature.properties || {};
    const name = getUnitName(properties);
    const zone = properties._zone || "Rendah";
    const score = getScore(properties);
    const unitKey = properties._unitKey;
    const code = properties.unit_id ?? properties.kode_kec ?? "-";

    switchTab("tab-detail");

    document.getElementById("placeholder-msg").classList.add("hidden");
    document.getElementById("kecamatan-detail").classList.remove("hidden");

    document.getElementById("detail-nama").textContent = `Kecamatan ${name}`;
    document.getElementById("detail-kode").textContent = `Kode Wilayah: ${code}`;

    const badge = document.getElementById("detail-risk-badge");
    badge.textContent = `Zona ${zone}`;
    badge.className = `gov-badge badge-${zoneKey(zone)}`;

    document.getElementById("detail-score").textContent = score.toFixed(2);

    const scoreBar = document.getElementById("score-bar");
    scoreBar.style.width = `${Math.min(score * 100, 100)}%`;
    scoreBar.style.backgroundColor = getZoneColor(zone);

    document.getElementById("detail-populasi").textContent =
      `${formatNumber(properties.populasi_sapi || 0)} Ekor`;
    document.getElementById("detail-kasus").textContent =
      `${formatNumber(properties.jumlah_terinfeksi ?? properties.kasus_pmk ?? 0)} Kasus`;
    const statusValue = String(properties.status_konfirmasi ?? "").trim();
    document.getElementById("detail-status").textContent = statusValue
      ? statusValue.charAt(0).toUpperCase() + statusValue.slice(1)
      : "\u2014";
    document.getElementById("detail-vaksin").textContent =
      `${properties.cakupan_vaksin_pct ?? 0}%`;
    document.getElementById("detail-kepadatan").textContent =
      `${formatNumber(properties.kepadatan_ternak_km2 || 0)} Ekor/Km\u00B2`;
    document.getElementById("detail-hujan").textContent =
      `${formatNumber(properties.curah_hujan_mm || 0)} mm/bulan`;

    document.getElementById("detail-xai").textContent =
      properties.faktor_penjelas_xai ||
      "Analisis faktor determinan risiko belum tersedia untuk wilayah ini.";

    renderShapChips(properties.shap_contributions);

    renderRecommendationCard(properties);

    const selectElement = document.getElementById("kecamatan-select");
    if (selectElement && unitKey) {
      selectElement.value = unitKey;
    }

    document.querySelectorAll("#ranking-tbody tr").forEach((row) => {
      row.classList.toggle("selected", row.dataset.unitId === unitKey);
    });
  }

  // ========================================================
  // 11. TAB NAVIGATION & CETAK
  // ========================================================
  function switchTab(tabId) {
    document.querySelectorAll(".tab-btn").forEach((button) => {
      button.classList.toggle("active", button.dataset.tab === tabId);
    });

    document.querySelectorAll(".tab-content").forEach((content) => {
      content.classList.toggle("hidden", content.id !== tabId);
      content.classList.toggle("active", content.id === tabId);
    });
  }

  document.getElementById("tab-btn-detail").addEventListener("click", () => {
    switchTab("tab-detail");
  });

  document.getElementById("tab-btn-ranking").addEventListener("click", () => {
    switchTab("tab-ranking");
  });

  const PRINT_REKOMENDASI = {
    "Sangat Tinggi": "Karantina lokal & vaksinasi darurat ring 1",
    "Tinggi": "Vaksinasi darurat & pembatasan lalu lintas",
    "Sedang": "Buffer zone & surveilans aktif",
    "Rendah": "Pengetatan biosekuriti mandiri"
  };

  function buildPrintReport() {
    const root = document.getElementById("print-report");
    if (!root) return;

    const features = [...(state.features || [])].sort((a, b) => {
      const delta =
        (ZONE_SEVERITY[b.properties?._zone] ?? 0) -
        (ZONE_SEVERITY[a.properties?._zone] ?? 0);
      return delta !== 0 ? delta : getScore(b.properties) - getScore(a.properties);
    });

    const periode = formatPeriodeLabel(state.periode) || state.periode || "-";
    const jenis =
      state.jenisSapi === "perah"
        ? "Sapi Perah"
        : state.jenisSapi === "potong"
        ? "Sapi Potong"
        : "Semua Jenis Sapi";
    const kpiValue = (id) => document.getElementById(id)?.textContent?.trim() || "-";
    const kpi = [
      ["Populasi Sapi", kpiValue("kpi-populasi")],
      ["Kasus Terlapor", kpiValue("kpi-kasus")],
      ["Rata-rata Vaksinasi", kpiValue("kpi-vaksin")],
      ["Peternak Terdaftar", kpiValue("kpi-peternak")]
    ];

    const rows = features
      .map((feature, index) => {
        const p = feature.properties || {};
        const zone = p._zone || "Rendah";
        const rekomendasi = PRINT_REKOMENDASI[zone] || PRINT_REKOMENDASI.Rendah;
        const kasus = Number(p.kasus_pmk ?? p.jumlah_terinfeksi ?? 0) || 0;
        const vaksin = Number(p.cakupan_vaksin_pct ?? 0) || 0;
        return `<tr>
          <td>${index + 1}</td>
          <td>${escapeHtml(getUnitName(p))}</td>
          <td>${escapeHtml(zone)}</td>
          <td>${getScore(p).toFixed(2)}</td>
          <td>${formatNumber(kasus)}</td>
          <td>${formatPercent(vaksin)}</td>
          <td>${escapeHtml(rekomendasi)}</td>
        </tr>`;
      })
      .join("");

    const tanggal = new Date().toLocaleDateString("id-ID", {
      day: "2-digit", month: "long", year: "numeric"
    });

    root.innerHTML = `
      <div class="print-head">
        <div class="print-eyebrow">Pemerintah Kabupaten Boyolali &bull; Dinas Peternakan dan Perikanan</div>
        <div class="print-title">Lembar Rekomendasi Zonasi Risiko PMK</div>
        <div class="print-subtitle">Periode ${escapeHtml(periode)} &bull; Jenis Sapi: ${escapeHtml(jenis)} &bull; ${features.length} Kecamatan</div>
      </div>
      <div class="print-kpi">
        ${kpi
          .map(
            ([label, value]) => `<div class="print-kpi-cell">
              <div class="print-kpi-label">${escapeHtml(label)}</div>
              <div class="print-kpi-value">${escapeHtml(value)}</div>
            </div>`
          )
          .join("")}
      </div>
      <div class="print-section-title">Rekomendasi per Kecamatan</div>
      <table class="print-table">
        <thead><tr>
          <th>No</th><th>Kecamatan</th><th>Kelas Zona</th><th>Skor</th>
          <th>Kasus</th><th>Vaksinasi</th><th>Tindak Lanjut</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <p class="print-note">
        Kelas zona bersumber dari tabel zonasi resmi (backend). Status vaksinasi hanya informasi tampilan
        dan tidak mengubah perhitungan risiko. Kasus dan populasi pada data simulasi.
      </p>
      <div class="print-foot">
        <span>Dicetak: ${escapeHtml(tanggal)}</span>
        <span>SDSS Risiko PMK &bull; Boyolali</span>
      </div>
    `;
  }

  document.getElementById("btn-print-report").addEventListener("click", () => {
    buildPrintReport();
    window.print();
  });

  document.getElementById("kecamatan-select").addEventListener("change", (event) => {
    const unitKey = event.target.value;
    const item = state.layerMap[unitKey];

    if (item) {
      selectKecamatan(item.feature, item.layer);
      map.fitBounds(item.layer.getBounds(), { maxZoom: 13, padding: [20, 20] });
    }
  });

  // ========================================================
  // 11B. AUTENTIKASI, SESI, DAN RBAC
  // ========================================================
  function getCapabilities(role) {
    return (
      ROLE_CAPABILITIES[role] || {
        viewAll: false,
        inputCase: false,
        manageUsers: false,
        exportData: false,
        printReport: false,
        viewRanking: false,
        viewXai: false,
        inputVaccination: false,
        verifyReports: false,
        manageLivestock: false,
        reportDisease: false
      }
    );
  }

  function normalizeRole(value) {
    const key = String(value ?? "")
      .trim()
      .toLowerCase()
      .replace(/[\s-]+/g, "_");
    const aliases = {
      kepaladinas: "kepala_dinas",
      administrator: "admin",
      petugas: "petugas_puskeswan",
      puskeswan: "petugas_puskeswan",
      analis: "analis_data",
      koperasi: "peternak"
    };
    const normalized = aliases[key] || key;
    return Object.prototype.hasOwnProperty.call(ROLE_META, normalized) ? normalized : null;
  }

  function getAuthScopeUnitId() {
    const capabilities = getCapabilities(state.auth?.role);
    if (!state.auth || capabilities.viewAll) return null;
    // Jangan pernah jatuh ke "semua wilayah" bila unit tugas tidak tersedia.
    return state.auth.unit_id || "__scope_missing__";
  }

  function normalizeAuthUser(payload, fallbackRole, demoMode = false) {
    const root = payload && typeof payload === "object" ? payload : {};
    const candidate =
      root.user && typeof root.user === "object"
        ? root.user
        : root.data?.user && typeof root.data.user === "object"
          ? root.data.user
          : root.data && typeof root.data === "object"
            ? root.data
            : root;
    const rawRole =
      candidate.role ??
      candidate.peran ??
      candidate.role_name ??
      candidate.roleName ??
      root.role ??
      root.peran ??
      fallbackRole;
    const role = normalizeRole(rawRole);

    if (!role) return null;

    const unitId =
      candidate.unit_id ??
      candidate.unitId ??
      candidate.wilayah_id ??
      candidate.kecamatan_id ??
      null;
    const unitName =
      candidate.unit_nama ??
      candidate.unitNama ??
      candidate.wilayah_nama ??
      candidate.kecamatan ??
      null;

    return {
      role,
      username: candidate.username ?? null,
      nama:
        candidate.nama ??
        candidate.name ??
        candidate.nama_lengkap ??
        ROLE_META[role].label,
      unit_id: unitId,
      unit_nama: unitName,
      permissions: Array.isArray(candidate.permissions) ? candidate.permissions : [],
      demo: Boolean(demoMode || root.demo || candidate.demo)
    };
  }

  const AuthService = {
    async login(username, password) {
      const response = await fetch(API.login, {
        method: "POST",
        credentials: "same-origin",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json"
        },
        body: JSON.stringify({ username, password })
      });

      const payload = await response.json().catch(() => ({}));

      if (!response.ok) {
        const error = new Error(
          payload?.error ||
            payload?.message ||
            `Login gagal (HTTP ${response.status}).`
        );
        error.status = response.status;
        throw error;
      }

      const user = normalizeAuthUser(payload, payload?.user?.role, false);
      if (!user) {
        const error = new Error("Response login tidak memuat peran pengguna.");
        error.status = 500;
        throw error;
      }
      return user;
    },

    async me(storedUser = null) {
      try {
        const payload = await fetchJSON(API.me);

        // Backend mengembalikan 200 dengan authenticated:false untuk guest.
        // Itu bukan sesi login: demo session boleh dipertahankan, sesi nyata tidak.
        if (payload && payload.authenticated === false) {
          if (storedUser?.demo) return storedUser;
          const error = new Error("Belum ada sesi login aktif.");
          error.status = 401;
          throw error;
        }

        const user = normalizeAuthUser(payload, payload?.role, false);
        if (!user) {
          const error = new Error("Response /auth/me tidak memuat peran.");
          error.status = 401;
          throw error;
        }
        return user;
      } catch (error) {
        // 401/403 adalah penolakan autentikasi asli: jangan dibypass.
        if (error.status === 401 || error.status === 403) throw error;
        // 404 / network error: endpoint belum tersedia, pakai sesi demo tersimpan.
        console.warn(
          "[SDSS] /api/v1/auth/me belum tersedia, memakai sesi tersimpan:",
          error.message
        );
        if (storedUser) return storedUser;
        throw error;
      }
    },

    async logout() {
      try {
        await fetch(API.logout, {
          method: "POST",
          credentials: "same-origin",
          headers: { Accept: "application/json" }
        });
      } catch (error) {
        console.warn("[SDSS] Logout API tidak tersedia:", error.message);
      }
    }
  };

  function readStoredAuth() {
    try {
      const raw = sessionStorage.getItem(AUTH_STORAGE_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      return normalizeAuthUser(parsed, parsed?.role, Boolean(parsed?.demo));
    } catch (error) {
      console.warn("[SDSS] Sesi tersimpan tidak valid:", error.message);
      return null;
    }
  }

  function persistAuth(user) {
    try {
      sessionStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(user));
    } catch (error) {
      console.warn("[SDSS] Gagal menyimpan sesi:", error.message);
    }
  }

  function clearStoredAuth() {
    try {
      sessionStorage.removeItem(AUTH_STORAGE_KEY);
    } catch (error) {
      console.warn("[SDSS] Gagal menghapus sesi:", error.message);
    }
  }

  function showToast(message, type = "info") {
    const stack = document.getElementById("toast-stack");
    if (!stack) return;

    const toast = document.createElement("div");
    toast.className = `toast is-${type}`;
    toast.textContent = message;
    stack.appendChild(toast);

    window.setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateY(6px)";
      window.setTimeout(() => toast.remove(), 180);
    }, 4200);
  }

  function redirectToLogin() {
    const next = window.location.pathname + window.location.search;
    window.location.assign("/login?next=" + encodeURIComponent(next || "/"));
  }

  function updateSessionCard() {
    const user = state.auth;
    const card = document.getElementById("session-card");
    if (!card) return;

    card.classList.toggle("hidden", !user);
    if (!user) return;

    const meta = ROLE_META[user.role] || { label: user.role, short: "?" };
    const capabilities = getCapabilities(user.role);

    document.getElementById("session-avatar").textContent = meta.short;
    document.getElementById("session-name").textContent = user.nama || meta.label;
    document.getElementById("session-role").textContent = `${meta.label}${
      user.demo ? " \u2022 Demo" : ""
    }`;
    document.getElementById("session-scope").textContent = capabilities.viewAll
      ? "Akses: seluruh Kabupaten Boyolali"
      : `Wilayah: ${user.unit_nama || user.unit_id || "belum ditetapkan"}`;
  }

  function renderRoleActions() {
    const section = document.getElementById("role-actions");
    const grid = document.getElementById("role-actions-grid");
    if (!section || !grid) return;

    const role = state.auth?.role;
    section.classList.toggle("hidden", !role);
    grid.innerHTML = "";
    if (!role) return;

    ROLE_ACTIONS.filter((action) => action.roles.includes(role)).forEach((action) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = `role-action-btn${action.primary ? " is-primary" : ""}`;
      button.dataset.action = action.id;

      const label =
        action.id === "focus-unit"
          ? role === "peternak"
            ? "Ringkasan Wilayah Saya"
            : "Wilayah Tugas Saya"
          : action.label;

      button.innerHTML = `${ACTION_ICONS[action.icon] || ""}<span>${label}</span>`;
      button.addEventListener("click", () => performRoleAction(action.id));
      grid.appendChild(button);
    });
  }

  function updateAuthUi() {
    updateSessionCard();
    renderRoleActions();

    const user = state.auth;
    const capabilities = getCapabilities(user?.role);
    const printButton = document.getElementById("btn-print-report");
    const rankingButton = document.getElementById("tab-btn-ranking");
    const xaiPanel = document.getElementById("xai-panel");
    const selectLabel = document.getElementById("kecamatan-select-label");

    if (printButton) {
      printButton.classList.toggle("hidden", !user || !capabilities.printReport);
    }

    if (rankingButton) {
      rankingButton.classList.toggle(
        "hidden",
        Boolean(user) && !capabilities.viewRanking
      );
    }

    if (xaiPanel) {
      xaiPanel.classList.toggle("hidden", Boolean(user) && !capabilities.viewXai);
    }

    if (selectLabel) {
      selectLabel.textContent = getAuthScopeUnitId()
        ? "Wilayah Tugas"
        : "Navigasi Langsung Kecamatan";
    }

    if (user && !capabilities.viewRanking) {
      document.getElementById("tab-ranking")?.classList.add("hidden");
      if (document.getElementById("tab-btn-ranking")?.classList.contains("active")) {
        switchTab("tab-detail");
      }
    }
  }

  function applyAuthSession(user) {
    const previousUsername = state.auth?.username || null;
    state.auth = user;

    if (previousUsername !== (user?.username || null)) {
      state.peternakProfile = null;
      state.peternakProfileSource = null;
      state.laporanSource = null;
    }

    updateAuthUi();

    if (state.features.length) {
      updateHeader(state.features, state.metadata || {});
    }
  }

  function csvCell(value) {
    return `"${String(value ?? "").replace(/"/g, '""')}"`;
  }

  function exportAnonymizedCsv() {
    const capabilities = getCapabilities(state.auth?.role);
    if (!capabilities.exportData) {
      showToast("Peran Anda tidak memiliki izin ekspor data.", "error");
      return;
    }

    if (!state.features.length) {
      showToast("Belum ada data untuk diekspor.", "error");
      return;
    }

    const header = [
      "unit_id",
      "nama",
      "jenis_unit",
      "periode",
      "kelas_zona",
      "skor_komposit"
    ];
    const rows = state.features.map((feature) => {
      const properties = feature.properties || {};
      return [
        properties.unit_id ?? properties._unitKey ?? "",
        getUnitName(properties),
        properties.jenis_unit ?? "kecamatan",
        properties.periode ?? state.periode ?? "",
        properties._zone ?? "",
        getScore(properties).toFixed(2)
      ];
    });
    const csv = [header, ...rows]
      .map((row) => row.map(csvCell).join(","))
      .join("\r\n");
    const blob = new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = `sdss_zonasi_anonim_${state.periode || "terbaru"}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);

    showToast("Data zonasi anonim berhasil diekspor.", "success");
  }

  function focusUnitSummary() {
    const unitId = getAuthScopeUnitId();
    const item = unitId ? state.layerMap[unitId] : null;

    if (item) {
      selectKecamatan(item.feature, item.layer);
      map.fitBounds(item.layer.getBounds(), { maxZoom: 13, padding: [20, 20] });
      return;
    }

    switchTab("tab-detail");
    showToast("Pilih wilayah pada peta untuk melihat ringkasan.", "info");
  }

  function openCaseModal() {
    const capabilities = getCapabilities(state.auth?.role);
    if (!capabilities.inputCase) {
      showToast("Peran Anda tidak memiliki izin input kasus.", "error");
      return;
    }

    const overlay = document.getElementById("case-overlay");
    const select = document.getElementById("kasus-unit");
    const dateInput = document.getElementById("kasus-tanggal");
    const countInput = document.getElementById("kasus-jumlah");
    const statusSelect = document.getElementById("kasus-status");
    const scopeNote = document.getElementById("kasus-scope-note");
    const msgElement = document.getElementById("kasus-message");
    const periodBtn = document.getElementById("btn-case-period");

    if (!overlay || !select) return;

    msgElement.className = "case-message hidden";
    msgElement.textContent = "";
    periodBtn.classList.add("hidden");

    // Populate unit dropdown for case report
    const scopedUnit = getAuthScopeUnitId();
    const allFeatures = state.features || [];
    const sortedFeatures = [...allFeatures].sort((a, b) =>
      getUnitName(a.properties).localeCompare(getUnitName(b.properties), "id", {
        sensitivity: "base"
      })
    );

    select.innerHTML = "";
    sortedFeatures.forEach((feature) => {
      const p = feature.properties || {};
      const unitId = p.unit_id || p._unitKey || "";
      const unitName = getUnitName(p);
      if (scopedUnit && scopedUnit !== "__scope_missing__" && unitId !== scopedUnit) {
        return;
      }
      const option = document.createElement("option");
      option.value = unitId;
      option.textContent = `Kecamatan ${unitName} (${unitId})`;
      select.appendChild(option);
    });

    if (scopedUnit && scopedUnit !== "__scope_missing__") {
      const match = sortedFeatures.find(
        (f) => (f.properties?.unit_id || f.properties?._unitKey) === scopedUnit
      );
      if (match) {
        select.value = scopedUnit;
        select.disabled = true;
      }
    } else {
      select.disabled = false;
      if (select.options.length > 0 && !select.value) {
        select.selectedIndex = 0;
      }
    }

    if (scopeNote) {
      scopeNote.textContent = scopedUnit
        ? `Wilayah tugas terikat: ${state.auth?.unit_nama || scopedUnit}`
        : "Akses penuh: pilih wilayah kecamatan untuk laporan kasus";
    }

    if (dateInput && !dateInput.value) {
      const today = new Date().toISOString().slice(0, 10);
      dateInput.value = today;
    }

    if (countInput && !countInput.value) {
      countInput.value = "";
    }

    if (statusSelect) {
      statusSelect.value = "suspek";
    }

    overlay.classList.remove("hidden");
    window.setTimeout(() => countInput?.focus(), 50);
  }

  function hideCaseModal() {
    document.getElementById("case-overlay")?.classList.add("hidden");
  }

  async function handleCaseSubmit(event) {
    event.preventDefault();

    // Pertahanan tambahan: backend juga menolak 403, frontend tidak boleh
    // mengirim laporan dari peran baca-saja meski modal sempat terbuka.
    if (!getCapabilities(state.auth?.role).inputCase) {
      showToast("Peran Anda tidak memiliki izin input kasus.", "error");
      return;
    }

    const unitId = document.getElementById("kasus-unit")?.value;
    const tanggal = document.getElementById("kasus-tanggal")?.value;
    const jumlahTerinfeksi = parseInt(
      document.getElementById("kasus-jumlah")?.value,
      10
    );
    const statusKonfirmasi = document.getElementById("kasus-status")?.value;
    const msgElement = document.getElementById("kasus-message");
    const periodBtn = document.getElementById("btn-case-period");

    if (!unitId || !tanggal || !Number.isFinite(jumlahTerinfeksi) || jumlahTerinfeksi < 1 || !statusKonfirmasi) {
      if (msgElement) {
        msgElement.className = "case-message is-error";
        msgElement.textContent = "Mohon lengkapi semua field formulir dengan valid.";
      }
      return;
    }

    const payload = {
      unit_id: unitId,
      tanggal,
      jumlah_terinfeksi: jumlahTerinfeksi,
      status_konfirmasi: statusKonfirmasi
    };

    const submitBtn = document.getElementById("btn-submit-kasus");
    if (submitBtn) submitBtn.disabled = true;

    try {
      let savedViaApi = false;
      let networkError = null;
      let apiError = null;
      try {
        const res = await fetch(API.kasus, {
          method: "POST",
          credentials: "same-origin",
          headers: {
            Accept: "application/json",
            "Content-Type": "application/json"
          },
          body: JSON.stringify(payload)
        });
        if (res.ok) {
          savedViaApi = true;
        } else if (res.status === 404) {
          // Endpoint belum tersedia: fallback lokal masih diperbolehkan.
          networkError = `HTTP ${res.status} (endpoint belum aktif)`;
        } else {
          // 400/401/403/500 adalah penolakan nyata dari backend.
          const detail = await res.json().catch(() => ({}));
          apiError =
            detail.error ||
            detail.message ||
            `Backend menolak laporan (HTTP ${res.status}).`;
        }
      } catch (err) {
        networkError = err.message;
      }

      // Penolakan backend (mis. peternak 403) tidak boleh dibypass ke localStorage.
      if (apiError) {
        if (msgElement) {
          msgElement.className = "case-message is-error";
          msgElement.textContent = apiError;
        }
        showToast(apiError, "error");
        return;
      }

      if (networkError) {
        console.warn(
          "[SDSS] Endpoint /api/v1/kasus belum aktif, memakai localStorage:",
          networkError
        );
      }

      // localStorage hanya dipakai sebagai cadangan jika API tidak tersedia,
      // agar laporan yang sudah tersimpan di server tidak dobel saat sinkronisasi.
      if (!savedViaApi) {
        try {
          const stored = JSON.parse(localStorage.getItem("sdss.cases.v1") || "[]");
          stored.push({ ...payload, savedAt: new Date().toISOString() });
          localStorage.setItem("sdss.cases.v1", JSON.stringify(stored));
        } catch (storageErr) {
          console.warn("[SDSS] Gagal menyimpan ke localStorage:", storageErr.message);
        }
      }

      if (msgElement) {
        msgElement.className = "case-message is-success";
        msgElement.textContent = savedViaApi
          ? "Laporan kasus berhasil disimpan dan dikirim ke server."
          : "Laporan kasus tersimpan secara lokal (prototipe). Menunggu sinkronisasi backend.";
      }

      showToast("Laporan kasus PMK berhasil dicatat.", "success");

      const reportPeriode = tanggal.slice(0, 7);
      if (reportPeriode && reportPeriode !== state.periode) {
        if (periodBtn) {
          periodBtn.classList.remove("hidden");
          periodBtn.dataset.targetPeriode = reportPeriode;
          periodBtn.textContent = `Buka Periode ${formatPeriodeLabel(reportPeriode)}`;
        }
      }

      window.setTimeout(() => {
        hideCaseModal();
        loadData(state.periode);
      }, 1200);
    } catch (error) {
      console.error("[SDSS] Gagal menyimpan laporan kasus:", error);
      if (msgElement) {
        msgElement.className = "case-message is-error";
        msgElement.textContent = "Gagal menyimpan laporan kasus. Coba lagi.";
      }
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
  }

  function bindCaseEvents() {
    document.getElementById("btn-close-kasus")?.addEventListener("click", hideCaseModal);
    document.getElementById("btn-cancel-kasus")?.addEventListener("click", hideCaseModal);
    document.getElementById("kasus-form")?.addEventListener("submit", handleCaseSubmit);
    document.getElementById("btn-case-period")?.addEventListener("click", (event) => {
      const targetPeriode = event.currentTarget.dataset.targetPeriode;
      hideCaseModal();
      if (targetPeriode) {
        syncPeriodeSelect(targetPeriode);
        loadData(targetPeriode);
      }
    });
  }

  // ========================================================
  // 11B. PELAPORAN PETERNAK, VAKSINASI & VERIFIKASI LAPORAN
  // ========================================================
  const PETERNAK_STORAGE_KEY = "sdss.peternak.v1";
  const LAPORAN_STORAGE_KEY = "sdss.laporan.v1";
  const LAPORAN_STATUS_KEY = "sdss.laporan.status.v1";
  const VAKSINASI_STORAGE_KEY = "sdss.vaksinasi.v1";

  function normalizeJenisSapi(value) {
    const key = String(value ?? "")
      .trim()
      .toLowerCase()
      .replace(/[\s-]+/g, "_");
    if (key.includes("perah")) return "sapi_perah";
    return "sapi_potong";
  }

  function normalizeLaporanStatus(value) {
    const key = String(value ?? "").trim().toLowerCase();
    if (key.includes("verif") || key === "acc" || key === "disetujui") {
      return "Diverifikasi";
    }
    if (key.includes("tolak")) return "Ditolak";
    return "Diajukan";
  }

  function unitNameById(unitId) {
    const target = String(unitId || "");
    const match = (state.features || []).find(
      (feature) =>
        String(feature.properties?.unit_id || feature.properties?._unitKey) === target
    );
    return match ? getUnitName(match.properties) : target || "-";
  }

  function formatDateShort(value) {
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(value || ""));
    if (!match) return value ? String(value) : "-";
    const month = MONTH_NAMES[Number(match[2]) - 1] || match[2];
    return `${Number(match[3])} ${month.slice(0, 3)} ${match[1]}`;
  }

  function readStatusOverrides() {
    const raw = readLocalList(LAPORAN_STATUS_KEY, []);
    const map = {};
    raw.forEach((entry) => {
      if (entry && entry.id) {
        map[String(entry.id)] = normalizeLaporanStatus(entry.status);
      }
    });
    return map;
  }

  function applyLaporanStatusOverride(id, status) {
    const raw = readLocalList(LAPORAN_STATUS_KEY, []);
    const index = raw.findIndex((entry) => String(entry?.id) === String(id));
    const record = { id: String(id), status };
    if (index >= 0) raw[index] = record;
    else raw.push(record);
    writeLocalList(LAPORAN_STATUS_KEY, raw);
  }

  function buildDemoPeternakProfile() {
    const unitId = String(state.auth?.unit_id || "33.09.01");
    const username = state.auth?.username || "peternak_demo";
    const beef = 16 + (hashString(username) % 22);
    const dairy = 3 + (hashString(`${username}-perah`) % 9);

    return {
      id: `demo-peternak-${unitId}`,
      username,
      nama: state.auth?.nama || "Peternak Contoh",
      unit_id: unitId,
      desa: desaForUnit(unitId),
      jumlah_sapi_potong: beef,
      jumlah_sapi_perah: dairy,
      status: "Terdaftar",
      demo: true
    };
  }

  function buildDemoPeternakList() {
    const records = (state.features || []).map((feature) => {
      const properties = feature.properties || {};
      const unitId = String(properties.unit_id || properties._unitKey || "");
      const total = 16 + (hashString(unitId) % 38);
      const dairy = Math.max(2, Math.round(total * 0.3));
      return {
        id: `demo-peternak-${unitId}`,
        username: `peternak_${unitId.replace(/\./g, "")}`,
        nama: `Kelompok Peternak ${getUnitName(properties)}`,
        unit_id: unitId,
        desa: desaForUnit(unitId),
        jumlah_sapi_potong: total - dairy,
        jumlah_sapi_perah: dairy,
        status: "Terdaftar",
        demo: true
      };
    });

    if (!records.length) return [buildDemoPeternakProfile()];

    const authUnit = String(state.auth?.unit_id || "");
    if (authUnit) {
      const index = records.findIndex((item) => item.unit_id === authUnit);
      if (index >= 0) {
        records[index] = {
          ...records[index],
          username: state.auth?.username || records[index].username,
          nama: state.auth?.nama || records[index].nama
        };
      }
    }

    return records;
  }

  // Backend menyimpan satu pasangan jenis_sapi + jumlah_sapi per profil.
  // Rincian potong/perah dari formulir dipertahankan di peramban agar tampilan
  // tetap lengkap ketika server belum menyediakan kolom terpisah.
  function resolvePeternakCounts(profile) {
    const raw = profile && typeof profile === "object" ? profile : {};
    const splitAvailable =
      raw.jumlah_sapi_potong !== undefined || raw.jumlah_sapi_perah !== undefined;

    if (splitAvailable) {
      return {
        potong: Math.max(0, Number(raw.jumlah_sapi_potong) || 0),
        perah: Math.max(0, Number(raw.jumlah_sapi_perah) || 0)
      };
    }

    const jumlah = Math.max(0, Number(raw.jumlah_sapi) || 0);
    const jenis = String(raw.jenis_sapi || "campuran").toLowerCase();

    if (jenis === "potong") return { potong: jumlah, perah: 0 };
    if (jenis === "perah") return { potong: 0, perah: jumlah };

    const saved = readLocalList(PETERNAK_STORAGE_KEY, []).find(
      (item) =>
        String(item.username || "").toLowerCase() ===
          String(raw.username || "").toLowerCase() &&
        String(item.unit_id || "") === String(raw.unit_id || "") &&
        Number(item.jumlah_sapi ?? NaN) === jumlah
    );
    if (saved) {
      return {
        potong: Math.max(0, Number(saved.jumlah_sapi_potong) || 0),
        perah: Math.max(0, Number(saved.jumlah_sapi_perah) || 0)
      };
    }

    return { potong: jumlah, perah: 0 };
  }

  function withPeternakCounts(profile) {
    if (!profile || typeof profile !== "object") return profile;
    const { potong, perah } = resolvePeternakCounts(profile);
    return {
      ...profile,
      jumlah_sapi_potong: potong,
      jumlah_sapi_perah: perah
    };
  }

  function hitungTotalPeternak(list) {
    const totals = { semua: list.length, sapi_potong: 0, sapi_perah: 0 };
    list.forEach((item) => {
      const jenis = String(item?.jenis_sapi || "").toLowerCase();
      if (jenis === "potong" || jenis === "campuran") totals.sapi_potong += 1;
      if (jenis === "perah" || jenis === "campuran") totals.sapi_perah += 1;
    });
    return totals;
  }

  function applyPeternakTotals(list, source) {
    const totals = hitungTotalPeternak(list);
    state.peternakTotalsByJenis = totals;
    state.peternakTotalsSource = source;
    state.peternakTotalsScope = getAuthScopeUnitId() || "__all__";
    state.peternakTotal = totals.semua;
    state.peternakTotalSource = source === "api" ? "api" : "simulasi";
    return totals;
  }

  async function loadPeternakList() {
    const scope = getAuthScopeUnitId();
    const suffix =
      scope && scope !== "__scope_missing__"
        ? `?unit_id=${encodeURIComponent(scope)}`
        : "";
    try {
      const data = await fetchJSON(`${API.peternak}${suffix}`);
      const list = (
        Array.isArray(data) ? data : data?.data || data?.peternak || []
      ).map((item) => withPeternakCounts(item));
      applyPeternakTotals(list, "api");
      return { data: list, source: "api" };
    } catch (error) {
      if (!isFallbackError(error)) throw error;
      const list = buildDemoPeternakList();
      applyPeternakTotals(list, "local");
      return { data: list, source: "local" };
    }
  }

  async function loadPeternakProfile(force = false) {
    if (!force && state.peternakProfile) return state.peternakProfile;

    try {
      const data = await fetchJSON(API.peternakMe);
      const profile = data?.peternak || data?.data || data;
      if (profile && typeof profile === "object") {
        const normalized = withPeternakCounts(profile);
        state.peternakProfile = normalized;
        state.peternakProfileSource = "api";
        return normalized;
      }
      throw new Error("Profil peternak tidak ditemukan pada respons server.");
    } catch (error) {
      if (!isFallbackError(error)) throw error;

      const localProfiles = readLocalList(PETERNAK_STORAGE_KEY, []);
      const localMatch = localProfiles.find(
        (item) =>
          String(item.username || "").toLowerCase() ===
            String(state.auth?.username || "").toLowerCase() &&
          String(item.unit_id || "") === String(state.auth?.unit_id || "")
      );
      if (localMatch) {
        const normalized = withPeternakCounts(localMatch);
        state.peternakProfile = normalized;
        state.peternakProfileSource = "local";
        return normalized;
      }

      const { data: list, source } = await loadPeternakList();
      const match =
        list.find(
          (item) =>
            String(item.username || "").toLowerCase() ===
            String(state.auth?.username || "").toLowerCase()
        ) ||
        list.find((item) => String(item.unit_id || "") === String(state.auth?.unit_id || ""));

      if (match) {
        state.peternakProfile = match;
        state.peternakProfileSource = source;
        return match;
      }

      const demo = buildDemoPeternakProfile();
      state.peternakProfile = demo;
      state.peternakProfileSource = "local";
      return demo;
    }
  }

  async function savePeternakProfile(profile, values) {
    const beef = Math.max(0, Number(values.jumlah_sapi_potong) || 0);
    const dairy = Math.max(0, Number(values.jumlah_sapi_perah) || 0);
    const jenisSapi =
      beef > 0 && dairy > 0 ? "campuran" : dairy > 0 ? "perah" : "potong";
    const payload = {
      nama:
        profile.nama ||
        state.auth?.nama ||
        state.auth?.username ||
        "Peternak Contoh",
      unit_id: profile.unit_id || state.auth?.unit_id || null,
      desa: profile.desa || desaForUnit(profile.unit_id || state.auth?.unit_id),
      jenis_sapi: jenisSapi,
      jumlah_sapi: beef + dairy,
      jumlah_sapi_potong: beef,
      jumlah_sapi_perah: dairy
    };

    const persistLocal = (record) => {
      const stored = readLocalList(PETERNAK_STORAGE_KEY, []);
      const index = stored.findIndex(
        (item) =>
          (item.id && record.id && String(item.id) === String(record.id)) ||
          (String(item.username || "").toLowerCase() ===
            String(record.username || "").toLowerCase() &&
            String(item.unit_id || "") === String(record.unit_id || ""))
      );
      if (index >= 0) stored[index] = record;
      else stored.push(record);
      writeLocalList(PETERNAK_STORAGE_KEY, stored);
    };

    try {
      const numericId = Number(profile.id);
      const data =
        Number.isFinite(numericId) && numericId > 0
          ? await postJSON(API.peternak, { id: numericId, ...payload }, "PUT")
          : await postJSON(API.peternak, payload);
      const saved = data?.peternak || data?.data || data;
      const next = withPeternakCounts({
        ...profile,
        ...payload,
        ...(saved && typeof saved === "object" ? saved : {}),
        id: saved?.id ?? profile.id,
        demo: false
      });
      persistLocal({ ...next, jumlah_sapi_potong: beef, jumlah_sapi_perah: dairy });
      state.peternakProfile = next;
      state.peternakProfileSource = "api";
      return { profile: next, source: "api" };
    } catch (error) {
      if (!isFallbackError(error)) throw error;

      const record = withPeternakCounts({
        ...profile,
        ...payload,
        id: profile.id || `local-peternak-${Date.now()}`,
        jumlah_sapi_potong: beef,
        jumlah_sapi_perah: dairy,
        updated_at: new Date().toISOString(),
        demo: true
      });
      persistLocal(record);

      state.peternakProfile = record;
      state.peternakProfileSource = "local";
      return { profile: record, source: "local" };
    }
  }

  function buildDemoLaporanList() {
    const periode = state.periode || new Date().toISOString().slice(0, 7);
    return DEMO_LAPORAN_SEED.map((item) => ({
      ...item,
      tanggal: `${periode}-${item.hari}`,
      kecamatan: unitNameById(item.unit_id),
      sumber: "demo"
    }));
  }

  function normalizeLaporanRecord(item, overrides) {
    const raw = item && typeof item === "object" ? item : {};
    const id = raw.id ?? raw.laporan_id ?? `lap-${hashString(JSON.stringify(raw))}`;
    const unitId = String(raw.unit_id ?? raw.kecamatan_id ?? raw.wilayah_id ?? "");
    const status =
      overrides[String(id)] ||
      normalizeLaporanStatus(raw.status ?? raw.status_laporan);

    return {
      id,
      tanggal: String(
        raw.tanggal ?? raw.tanggal_laporan ?? raw.created_at ?? ""
      ).slice(0, 10),
      peternak:
        raw.peternak ??
        raw.peternak_nama ??
        raw.nama_peternak ??
        raw.nama ??
        raw.username ??
        "Peternak",
      desa: raw.desa ?? raw.nama_desa ?? "-",
      unit_id: unitId,
      kecamatan: raw.kecamatan ?? raw.unit_nama ?? unitNameById(unitId),
      jenis_sapi: normalizeJenisSapi(raw.jenis_sapi ?? raw.jenis_ternak),
      jumlah_terinfeksi: Number(
        raw.jumlah_terinfeksi ?? raw.jumlah_sapi_sakit ?? raw.jumlah ?? 0
      ),
      gejala: raw.gejala ?? raw.gejala_utama ?? "-",
      status,
      catatan: raw.catatan ?? "",
      source: raw.source ?? raw.sumber ?? null
    };
  }

  function applyReportScope(list) {
    const scopeUnit = getAuthScopeUnitId();
    if (!scopeUnit) return list;
    return list.filter((item) => String(item.unit_id) === String(scopeUnit));
  }

  async function loadLaporanList(status = "") {
    const overrides = readStatusOverrides();
    let rawList = [];
    let source = "local";

    try {
      const data = await fetchJSON(API.laporanPenyakit);
      rawList = Array.isArray(data) ? data : data?.data || data?.laporan || [];
      source = "api";
    } catch (error) {
      if (!isFallbackError(error)) throw error;
      const drafts = readLocalList(LAPORAN_STORAGE_KEY, []);
      rawList = [...buildDemoLaporanList(), ...drafts];
    }

    const normalized = rawList.map((item) => normalizeLaporanRecord(item, overrides));
    const filtered = status
      ? normalized.filter((item) => item.status === status)
      : normalized;

    state.laporanSource = source;
    return { data: applyReportScope(filtered), source };
  }

  async function submitDiseaseReport(payload) {
    try {
      const data = await postJSON(API.laporanPenyakit, payload);
      return { data: data?.laporan || data?.data || data, source: "api" };
    } catch (error) {
      if (!isFallbackError(error)) throw error;

      const stored = readLocalList(LAPORAN_STORAGE_KEY, []);
      const record = {
        id: `local-laporan-${Date.now()}`,
        ...payload,
        status: "Diajukan",
        created_at: new Date().toISOString(),
        source: "local"
      };
      stored.push(record);
      writeLocalList(LAPORAN_STORAGE_KEY, stored);
      return { data: record, source: "local" };
    }
  }

  async function submitVaccinationReport(payload) {
    try {
      const data = await postJSON(API.vaksinasi, payload);
      return { data: data?.vaksinasi || data?.data || data, source: "api" };
    } catch (error) {
      if (!isFallbackError(error)) throw error;

      const stored = readLocalList(VAKSINASI_STORAGE_KEY, []);
      stored.push({
        id: `local-vaksinasi-${Date.now()}`,
        ...payload,
        created_at: new Date().toISOString(),
        source: "local"
      });
      writeLocalList(VAKSINASI_STORAGE_KEY, stored);
      return { source: "local" };
    }
  }

  async function verifyDiseaseReport(item, status) {
    try {
      await postJSON(
        `${API.laporanPenyakit}/${encodeURIComponent(item.id)}/verifikasi`,
        { status }
      );
      return "api";
    } catch (error) {
      if (!isFallbackError(error)) throw error;

      if (item.source === "local") {
        const stored = readLocalList(LAPORAN_STORAGE_KEY, []);
        const index = stored.findIndex(
          (entry) => String(entry.id) === String(item.id)
        );
        if (index >= 0) {
          stored[index] = {
            ...stored[index],
            status,
            diverifikasi_at: new Date().toISOString()
          };
          writeLocalList(LAPORAN_STORAGE_KEY, stored);
        }
        applyLaporanStatusOverride(item.id, status);
        return "local";
      }

      if (item.source === "demo") {
        applyLaporanStatusOverride(item.id, status);
        return "local";
      }

      throw error;
    }
  }

  function setFormMessage(id, message, type = "info") {
    const element = document.getElementById(id);
    if (!element) return;
    element.className = `case-message${message ? ` is-${type}` : " hidden"}`;
    element.textContent = message || "";
  }

  function switchTernakTab(tab) {
    document.querySelectorAll("[data-ternak-tab]").forEach((button) => {
      button.classList.toggle("is-active", button.dataset.ternakTab === tab);
    });
    document.getElementById("ternak-tab-profil")?.classList.toggle("hidden", tab !== "profil");
    document.getElementById("ternak-tab-laporan")?.classList.toggle("hidden", tab !== "laporan");
  }

  function renderTernakIdentity(profile) {
    const element = document.getElementById("ternak-identity");
    if (!element) return;
    const unitName = unitNameById(profile.unit_id) || profile.kecamatan || "-";
    element.innerHTML = `
      <strong>${escapeHtml(profile.nama || "Peternak")}</strong>
      <span>Desa ${escapeHtml(profile.desa || "-")} &bull; Kecamatan ${escapeHtml(unitName)}</span>
      <span class="ternak-identity-status">Status: ${escapeHtml(profile.status || "Terdaftar")}${
        state.peternakProfileSource === "local" ? " &bull; data simulasi" : ""
      }</span>
    `;
  }

  function hideTernakModal() {
    document.getElementById("ternak-overlay")?.classList.add("hidden");
  }

  async function openTernakModal(tab = "profil") {
    const capabilities = getCapabilities(state.auth?.role);
    if (!capabilities.manageLivestock && !capabilities.reportDisease) {
      showToast("Peran Anda tidak memiliki akses pelaporan peternak.", "error");
      return;
    }

    const overlay = document.getElementById("ternak-overlay");
    if (!overlay) return;

    const activeTab =
      tab === "profil" && !capabilities.manageLivestock
        ? "laporan"
        : tab === "laporan" && !capabilities.reportDisease
          ? "profil"
          : tab;

    switchTernakTab(activeTab);
    setFormMessage("ternak-message", "");
    setFormMessage("lapor-message", "");
    overlay.classList.remove("hidden");

    const dateInput = document.getElementById("lapor-tanggal");
    if (dateInput && !dateInput.value) {
      dateInput.value = new Date().toISOString().slice(0, 10);
    }
    const reportType = document.getElementById("lapor-jenis-sapi");
    if (reportType && state.jenisSapi !== "semua") {
      reportType.value = state.jenisSapi;
    }

    try {
      const profile = await loadPeternakProfile(true);
      renderTernakIdentity(profile);
      document.getElementById("ternak-scope-note").textContent =
        `Peternak: ${profile.nama || state.auth?.nama || "-"} • Desa ${
          profile.desa || desaForUnit(profile.unit_id)
        }`;
      document.getElementById("ternak-potong").value = Number(
        profile.jumlah_sapi_potong ?? 0
      );
      document.getElementById("ternak-perah").value = Number(
        profile.jumlah_sapi_perah ?? 0
      );
    } catch (error) {
      console.error("[SDSS] Gagal memuat profil peternak:", error);
      if (error.status === 401 || error.status === 403) {
        setFormMessage(
          "ternak-message",
          error.message || "Sesi Anda ditolak server. Silakan masuk kembali.",
          "error"
        );
      } else {
        setFormMessage(
          "ternak-message",
          "Profil peternak belum dapat dimuat. Coba lagi.",
          "error"
        );
      }
    }
  }

  async function handlePeternakSubmit(event) {
    event.preventDefault();
    if (!getCapabilities(state.auth?.role).manageLivestock) {
      showToast("Peran Anda tidak memiliki izin memperbarui data ternak.", "error");
      return;
    }

    const beef = Number.parseInt(document.getElementById("ternak-potong")?.value, 10);
    const dairy = Number.parseInt(document.getElementById("ternak-perah")?.value, 10);

    if (
      !Number.isFinite(beef) ||
      !Number.isFinite(dairy) ||
      beef < 0 ||
      dairy < 0 ||
      beef + dairy < 1
    ) {
      setFormMessage(
        "ternak-message",
        "Isi jumlah sapi potong dan/atau sapi perah dengan angka yang valid.",
        "error"
      );
      return;
    }

    const button = document.getElementById("btn-submit-ternak");
    if (button) button.disabled = true;

    try {
      const profile = state.peternakProfile || (await loadPeternakProfile());
      const result = await savePeternakProfile(profile, {
        jumlah_sapi_potong: beef,
        jumlah_sapi_perah: dairy
      });

      renderTernakIdentity(result.profile);
      setFormMessage(
        "ternak-message",
        result.source === "api"
          ? "Data ternak berhasil disimpan ke server."
          : "Data ternak tersimpan di peramban (mode lokal) dan menunggu sinkronisasi backend.",
        "success"
      );
      showToast(
        result.source === "api"
          ? "Data ternak berhasil diperbarui."
          : "Data ternak tersimpan secara lokal (prototipe).",
        result.source === "api" ? "success" : "info"
      );
    } catch (error) {
      console.error("[SDSS] Gagal menyimpan data ternak:", error);
      setFormMessage(
        "ternak-message",
        error.status === 401 || error.status === 403
          ? error.message || "Sesi Anda ditolak server."
          : error.message || "Gagal menyimpan data ternak. Coba lagi.",
        "error"
      );
    } finally {
      if (button) button.disabled = false;
    }
  }

  async function handleLaporSubmit(event) {
    event.preventDefault();
    if (!getCapabilities(state.auth?.role).reportDisease) {
      showToast("Peran Anda tidak memiliki izin melaporkan penyakit.", "error");
      return;
    }

    const tanggal = document.getElementById("lapor-tanggal")?.value;
    const jenisSapi = document.getElementById("lapor-jenis-sapi")?.value;
    const jumlah = Number.parseInt(document.getElementById("lapor-jumlah")?.value, 10);
    const gejala = document.getElementById("lapor-gejala")?.value || "-";
    const catatan = document.getElementById("lapor-catatan")?.value.trim() || "";

    if (!tanggal || !jenisSapi || !Number.isFinite(jumlah) || jumlah < 1) {
      setFormMessage(
        "lapor-message",
        "Lengkapi tanggal, jenis sapi, dan jumlah ternak terinfeksi.",
        "error"
      );
      return;
    }

    const button = document.getElementById("btn-submit-lapor");
    if (button) button.disabled = true;

    try {
      const profile = state.peternakProfile || (await loadPeternakProfile());
      const numericPeternakId = Number(profile.id);
      const payload = {
        tanggal,
        unit_id: profile.unit_id || state.auth?.unit_id || null,
        desa: profile.desa || desaForUnit(profile.unit_id || state.auth?.unit_id),
        jenis_sapi: jenisSapi === "sapi_perah" ? "perah" : "potong",
        jumlah_terinfeksi: jumlah,
        gejala,
        catatan,
        peternak: profile.nama || state.auth?.nama || null,
        username: state.auth?.username || null
      };
      if (Number.isFinite(numericPeternakId) && numericPeternakId > 0) {
        payload.peternak_id = numericPeternakId;
      }

      const result = await submitDiseaseReport(payload);
      setFormMessage(
        "lapor-message",
        result.source === "api"
          ? "Laporan penyakit terkirim dan menunggu verifikasi Puskeswan."
          : "Laporan tersimpan di peramban (mode lokal). Puskeswan dapat melihatnya pada daftar verifikasi di peramban yang sama.",
        "success"
      );
      showToast(
        result.source === "api"
          ? "Laporan penyakit berhasil dikirim."
          : "Laporan penyakit tersimpan secara lokal (prototipe).",
        result.source === "api" ? "success" : "info"
      );

      document.getElementById("lapor-jumlah").value = "";
      document.getElementById("lapor-catatan").value = "";
    } catch (error) {
      console.error("[SDSS] Gagal mengirim laporan penyakit:", error);
      setFormMessage(
        "lapor-message",
        error.status === 401 || error.status === 403
          ? error.message || "Sesi Anda ditolak server."
          : error.message || "Gagal mengirim laporan penyakit. Coba lagi.",
        "error"
      );
    } finally {
      if (button) button.disabled = false;
    }
  }

  function populateScopedUnitSelect(select, placeholder = "Pilih kecamatan") {
    if (!select) return;

    const scopedUnit = getAuthScopeUnitId();
    const features = [...(state.features || [])].sort((a, b) =>
      getUnitName(a.properties).localeCompare(getUnitName(b.properties), "id", {
        sensitivity: "base"
      })
    );

    select.innerHTML = "";

    if (!features.length) {
      const option = document.createElement("option");
      option.value = scopedUnit && scopedUnit !== "__scope_missing__" ? scopedUnit : "";
      option.textContent = scopedUnit
        ? state.auth?.unit_nama || scopedUnit
        : placeholder;
      select.appendChild(option);
      select.disabled = true;
      return;
    }

    features.forEach((feature) => {
      const properties = feature.properties || {};
      const unitId = properties.unit_id || properties._unitKey || "";
      if (
        scopedUnit &&
        scopedUnit !== "__scope_missing__" &&
        String(unitId) !== String(scopedUnit)
      ) {
        return;
      }
      const option = document.createElement("option");
      option.value = unitId;
      option.textContent = `Kecamatan ${getUnitName(properties)} (${unitId})`;
      select.appendChild(option);
    });

    if (scopedUnit && scopedUnit !== "__scope_missing__") {
      select.value = scopedUnit;
      select.disabled = true;
    } else {
      select.disabled = false;
      if (!select.value && select.options.length) select.selectedIndex = 0;
    }
  }

  function hideVaksinasiModal() {
    document.getElementById("vaksinasi-overlay")?.classList.add("hidden");
  }

  function openVaksinasiModal() {
    const capabilities = getCapabilities(state.auth?.role);
    if (!capabilities.inputVaccination) {
      showToast("Peran Anda tidak memiliki izin input vaksinasi.", "error");
      return;
    }

    const overlay = document.getElementById("vaksinasi-overlay");
    const form = document.getElementById("vaksinasi-form");
    if (!overlay || !form) return;

    form.reset();
    setFormMessage("vaksinasi-message", "");
    populateScopedUnitSelect(
      document.getElementById("vaksinasi-unit"),
      "Pilih kecamatan pelaksanaan"
    );

    const scopedUnit = getAuthScopeUnitId();
    document.getElementById("vaksinasi-scope-note").textContent = scopedUnit
      ? `Wilayah tugas terikat: ${state.auth?.unit_nama || unitNameById(scopedUnit)}`
      : "Akses penuh: pilih wilayah kecamatan pelaksanaan vaksinasi.";

    const dateInput = document.getElementById("vaksinasi-tanggal");
    if (dateInput) dateInput.value = new Date().toISOString().slice(0, 10);

    const typeSelect = document.getElementById("vaksinasi-jenis-sapi");
    if (typeSelect && state.jenisSapi !== "semua") typeSelect.value = state.jenisSapi;

    overlay.classList.remove("hidden");
    window.setTimeout(() => document.getElementById("vaksinasi-jumlah")?.focus(), 50);
  }

  function hitungCakupanVaksinasi(unitId, jenisSapi, jumlahDosis) {
    const feature = (state.features || []).find(
      (item) =>
        String(item.properties?.unit_id || item.properties?._unitKey) ===
        String(unitId)
    );
    const properties = feature?.properties || {};
    const suffix = jenisSapi === "sapi_perah" ? "perah" : "potong";
    const population = Number(
      properties[`populasi_sapi_${suffix}`] ?? properties.populasi_sapi ?? 0
    );
    const current = Number(
      properties[`cakupan_vaksin_${suffix}_pct`] ??
        properties.cakupan_vaksin_pct ??
        0
    );
    if (!Number.isFinite(population) || population <= 0) {
      return Number.isFinite(current) ? current : 0;
    }
    const tambahan = (Math.max(0, Number(jumlahDosis) || 0) / population) * 100;
    return Math.min(100, Math.max(0, current + tambahan));
  }

  async function handleVaksinasiSubmit(event) {
    event.preventDefault();
    if (!getCapabilities(state.auth?.role).inputVaccination) {
      showToast("Peran Anda tidak memiliki izin input vaksinasi.", "error");
      return;
    }

    const unitId = document.getElementById("vaksinasi-unit")?.value;
    const tanggal = document.getElementById("vaksinasi-tanggal")?.value;
    const jumlah = Number.parseInt(
      document.getElementById("vaksinasi-jumlah")?.value,
      10
    );
    const jenisSapi = document.getElementById("vaksinasi-jenis-sapi")?.value;
    const jenisVaksin = document.getElementById("vaksinasi-jenis-vaksin")?.value;
    const catatan = document.getElementById("vaksinasi-catatan")?.value.trim() || "";

    if (
      !unitId ||
      !tanggal ||
      !Number.isFinite(jumlah) ||
      jumlah < 1 ||
      !jenisSapi ||
      !jenisVaksin
    ) {
      setFormMessage(
        "vaksinasi-message",
        "Lengkapi wilayah, tanggal, jumlah dosis, jenis sapi, dan jenis vaksin.",
        "error"
      );
      return;
    }

    const button = document.getElementById("btn-submit-vaksinasi");
    if (button) button.disabled = true;

    try {
      const payload = {
        unit_id: unitId,
        periode: tanggal.slice(0, 7),
        tanggal,
        jenis_sapi: jenisSapi,
        jenis_vaksin: jenisVaksin,
        jumlah_tervaksin: jumlah,
        cakupan_vaksin_pct: Number(
          hitungCakupanVaksinasi(unitId, jenisSapi, jumlah).toFixed(1)
        ),
        catatan
      };

      const result = await submitVaccinationReport(payload);
      setFormMessage(
        "vaksinasi-message",
        result.source === "api"
          ? "Laporan vaksinasi berhasil disimpan. Cakupan wilayah akan diperbarui."
          : "Laporan vaksinasi tersimpan di peramban (mode lokal) dan menunggu sinkronisasi backend.",
        "success"
      );
      showToast(
        result.source === "api"
          ? "Laporan vaksinasi berhasil dicatat."
          : "Laporan vaksinasi tersimpan secara lokal (prototipe).",
        result.source === "api" ? "success" : "info"
      );

      if (result.source === "api") {
        window.setTimeout(() => {
          hideVaksinasiModal();
          loadData(state.periode);
        }, 1200);
      }
    } catch (error) {
      console.error("[SDSS] Gagal menyimpan laporan vaksinasi:", error);
      setFormMessage(
        "vaksinasi-message",
        error.status === 401 || error.status === 403
          ? error.message || "Sesi Anda ditolak server."
          : error.message || "Gagal menyimpan laporan vaksinasi. Coba lagi.",
        "error"
      );
    } finally {
      if (button) button.disabled = false;
    }
  }

  function hideLaporanModal() {
    document.getElementById("laporan-overlay")?.classList.add("hidden");
  }

  function renderLaporanTable(list, source) {
    const tbody = document.getElementById("laporan-body");
    if (!tbody) return;

    tbody.innerHTML = "";

    if (!list.length) {
      const row = document.createElement("tr");
      row.innerHTML =
        '<td colspan="8" class="text-center">Tidak ada laporan pada filter ini.</td>';
      tbody.appendChild(row);
    }

    list.forEach((item) => {
      const row = document.createElement("tr");
      const statusClass =
        item.status === "Diverifikasi"
          ? "is-verified"
          : item.status === "Ditolak"
            ? "is-rejected"
            : "is-pending";
      const canVerify = item.status === "Diajukan";

      row.innerHTML = `
        <td data-label="Tanggal">${escapeHtml(formatDateShort(item.tanggal))}</td>
        <td data-label="Peternak">
          <span class="laporan-cell-stack">
            <strong>${escapeHtml(item.peternak)}</strong>
            <span class="laporan-sub">Desa ${escapeHtml(item.desa)}</span>
          </span>
        </td>
        <td data-label="Wilayah">${escapeHtml(item.kecamatan || unitNameById(item.unit_id))}</td>
        <td data-label="Jenis Sapi">${escapeHtml(jenisSapiLabel(item.jenis_sapi))}</td>
        <td data-label="Terinfeksi" class="text-right">${formatNumber(item.jumlah_terinfeksi)}</td>
        <td data-label="Gejala">${escapeHtml(item.gejala)}</td>
        <td data-label="Status"><span class="laporan-status ${statusClass}">${escapeHtml(item.status)}</span></td>
        <td data-label="Aksi" class="laporan-actions-cell"></td>
      `;

      const actionsCell = row.querySelector(".laporan-actions-cell");
      if (canVerify && actionsCell) {
        const accept = document.createElement("button");
        accept.type = "button";
        accept.className = "btn-acc";
        accept.textContent = "ACC";
        accept.addEventListener("click", () =>
          handleLaporanVerify(item, "Diverifikasi", [accept, reject])
        );

        const reject = document.createElement("button");
        reject.type = "button";
        reject.className = "btn-tolak";
        reject.textContent = "Tolak";
        reject.addEventListener("click", () =>
          handleLaporanVerify(item, "Ditolak", [accept, reject])
        );

        actionsCell.append(accept, reject);
      } else if (actionsCell) {
        actionsCell.innerHTML = '<span class="laporan-sub">-</span>';
      }

      tbody.appendChild(row);
    });

    const note = document.getElementById("laporan-source-note");
    if (note) {
      note.textContent =
        `Sumber data: ${source === "api" ? "API backend" : "mode lokal (simulasi + draf peramban)"}` +
        ` • ${list.length} laporan ditampilkan.`;
    }
  }

  async function refreshLaporanList() {
    const status = document.getElementById("laporan-status-filter")?.value || "";
    const tbody = document.getElementById("laporan-body");
    if (tbody) {
      tbody.innerHTML =
        '<tr><td colspan="8" class="text-center">Memuat laporan&hellip;</td></tr>';
    }
    setManageMessage("laporan-message", "");

    try {
      const { data, source } = await loadLaporanList(status);
      renderLaporanTable(data, source);
    } catch (error) {
      console.error("[SDSS] Gagal memuat laporan penyakit:", error);
      if (tbody) {
        tbody.innerHTML =
          '<tr><td colspan="8" class="text-center">Daftar laporan gagal dimuat.</td></tr>';
      }
      setManageMessage(
        "laporan-message",
        error.status === 401 || error.status === 403
          ? error.message || "Sesi atau peran Anda ditolak server."
          : "Daftar laporan belum dapat dimuat. Coba muat ulang.",
        "error"
      );
    }
  }

  async function handleLaporanVerify(item, status, buttons = []) {
    buttons.forEach((button) => {
      button.disabled = true;
    });

    try {
      const source = await verifyDiseaseReport(item, status);
      await refreshLaporanList();

      // Bila tidak ada lagi laporan yang menunggu, tampilkan semua status agar
      // hasil ACC/Tolak langsung terlihat di tabel.
      const pendingLeft = document.querySelectorAll("#laporan-body .is-pending").length;
      if (pendingLeft === 0) {
        const filter = document.getElementById("laporan-status-filter");
        if (filter && filter.value) {
          filter.value = "";
          await refreshLaporanList();
        }
      }

      setManageMessage(
        "laporan-message",
        `Laporan ${item.peternak || item.id} ${status.toLowerCase()}${
          source === "local" ? " (mode lokal)" : ""
        }.`,
        "success"
      );
      showToast(
        `Laporan ${item.peternak || item.id} ${status.toLowerCase()}.`,
        "success"
      );
    } catch (error) {
      console.error("[SDSS] Gagal memverifikasi laporan:", error);
      setManageMessage(
        "laporan-message",
        error.status === 401 || error.status === 403
          ? error.message || "Sesi atau peran Anda ditolak server."
          : error.status === 404
            ? "Endpoint verifikasi laporan belum tersedia di server."
            : error.message || "Gagal memverifikasi laporan. Coba lagi.",
        "error"
      );
      buttons.forEach((button) => {
        button.disabled = false;
      });
    }
  }

  async function openLaporanModal() {
    const capabilities = getCapabilities(state.auth?.role);
    if (!capabilities.verifyReports) {
      showToast("Peran Anda tidak memiliki akses verifikasi laporan.", "error");
      return;
    }

    const overlay = document.getElementById("laporan-overlay");
    if (!overlay) return;

    overlay.classList.remove("hidden");
    await refreshLaporanList();
  }

  function bindTernakEvents() {
    document.getElementById("btn-close-ternak")?.addEventListener("click", hideTernakModal);
    document.getElementById("btn-cancel-ternak")?.addEventListener("click", hideTernakModal);
    document.getElementById("btn-cancel-lapor")?.addEventListener("click", hideTernakModal);
    document.getElementById("ternak-form")?.addEventListener("submit", handlePeternakSubmit);
    document.getElementById("lapor-form")?.addEventListener("submit", handleLaporSubmit);
    document.querySelectorAll("[data-ternak-tab]").forEach((button) => {
      button.addEventListener("click", () => switchTernakTab(button.dataset.ternakTab));
    });
  }

  function bindVaksinasiEvents() {
    document.getElementById("btn-close-vaksinasi")?.addEventListener("click", hideVaksinasiModal);
    document.getElementById("btn-cancel-vaksinasi")?.addEventListener("click", hideVaksinasiModal);
    document.getElementById("vaksinasi-form")?.addEventListener("submit", handleVaksinasiSubmit);
  }

  function bindLaporanEvents() {
    document.getElementById("btn-close-laporan")?.addEventListener("click", hideLaporanModal);
    document.getElementById("btn-close-laporan-bottom")?.addEventListener("click", hideLaporanModal);
    document.getElementById("btn-refresh-laporan")?.addEventListener("click", refreshLaporanList);
    document.getElementById("laporan-status-filter")?.addEventListener("change", refreshLaporanList);
  }

  // ========================================================
  // 11C. MANAJEMEN PENGGUNA & BOBOT KRITERIA (ADMIN)
  // ========================================================
  const USER_STORAGE_KEY = "sdss.users.v1";
  const CRITERIA_STORAGE_KEY = "sdss.kriteria.v1";

  function readLocalList(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      if (!raw) return JSON.parse(JSON.stringify(fallback));
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : JSON.parse(JSON.stringify(fallback));
    } catch (error) {
      console.warn("[SDSS] Data lokal tidak valid:", error.message);
      return JSON.parse(JSON.stringify(fallback));
    }
  }

  function writeLocalList(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
      return true;
    } catch (error) {
      console.warn("[SDSS] Gagal menyimpan data lokal:", error.message);
      return false;
    }
  }

  async function fetchResource(url, fallbackKey, fallbackValue) {
    try {
      const data = await fetchJSON(url);
      return { data, source: "api" };
    } catch (error) {
      if (!isFallbackError(error)) throw error;
      console.debug(`[SDSS] ${url} belum tersedia, memakai data lokal.`);
      return { data: readLocalList(fallbackKey, fallbackValue), source: "local" };
    }
  }

  function setManageMessage(id, message, type = "info") {
    const element = document.getElementById(id);
    if (!element) return;
    element.className = `manage-message${message ? ` is-${type}` : " hidden"}`;
    element.textContent = message || "";
  }

  function switchManageTab(tab) {
    document.querySelectorAll(".manage-tab-btn").forEach((button) => {
      button.classList.toggle("is-active", button.dataset.manageTab === tab);
    });
    document.getElementById("manage-tab-users")?.classList.toggle("hidden", tab !== "users");
    document.getElementById("manage-tab-criteria")?.classList.toggle("hidden", tab !== "criteria");
  }

  function showManageMessage(source, message) {
    const suffix = source === "api" ? "" : " (mode lokal)";
    showToast(`${message}${suffix}`, source === "api" ? "success" : "info");
  }

  function renderUsersTable(users, source) {
    const tbody = document.getElementById("manage-users-body");
    if (!tbody) return;
    tbody.innerHTML = "";

    users.forEach((user) => {
      const row = document.createElement("tr");
      row.dataset.id = String(user.id ?? "");
      row.dataset.username = String(user.username ?? "");
      row.innerHTML = `
        <td><strong>${escapeHtml(user.username)}</strong></td>
        <td><input type="text" class="user-nama" value="${escapeHtml(user.nama ?? "")}"></td>
        <td>
          <select class="user-role">
            ${Object.entries(ROLE_META)
              .map(
                ([key, meta]) =>
                  `<option value="${key}"${key === user.role ? " selected" : ""}>${meta.label}</option>`
              )
              .join("")}
          </select>
        </td>
        <td><input type="text" class="user-unit" value="${escapeHtml(user.unit_id ?? "")}" placeholder="-"></td>
        <td><button type="button" class="btn-hapus" data-hapus="${escapeHtml(user.username)}">Hapus</button></td>
      `;
      row.querySelector(".btn-hapus").addEventListener("click", () => {
        row.remove();
        setManageMessage("manage-users-message", "Pengguna dihapus dari daftar. Klik Simpan Perubahan.", "info");
      });
      tbody.appendChild(row);
    });

    if (!users.length) {
      tbody.innerHTML = '<tr><td colspan="5">Belum ada pengguna.</td></tr>';
    }
    setManageMessage(
      "manage-users-message",
      source === "api" ? "Data pengguna dimuat dari backend." : "Backend belum tersedia; memakai data demo lokal.",
      source === "api" ? "success" : "info"
    );
  }

  function renderCriteriaTable(items, meta, source) {
    const tbody = document.getElementById("manage-criteria-body");
    if (!tbody) return;
    tbody.innerHTML = "";

    items.forEach((item) => {
      const row = document.createElement("tr");
      row.dataset.kode = String(item.kode ?? "");
      row.innerHTML = `
        <td><strong>${escapeHtml(item.label || item.nama || item.kode)}</strong></td>
        <td><span class="gov-badge">${escapeHtml(item.jenis || "-")}</span></td>
        <td><input type="number" class="criteria-bobot" min="0" max="1" step="0.000001" value="${Number(item.bobot || 0).toFixed(6)}"></td>
      `;
      tbody.appendChild(row);
    });

    const sum = items.reduce((total, item) => total + (Number(item.bobot) || 0), 0);
    const sumElement = document.getElementById("manage-criteria-sum");
    if (sumElement) sumElement.textContent = `Total bobot: ${sum.toFixed(6)}`;

    const metaElement = document.getElementById("manage-criteria-meta");
    if (metaElement) {
      const cr = meta?.ahp?.cr ?? meta?.cr;
      const method = meta?.ahp?.metode || meta?.keterangan || "AHP geometric mean (Saaty)";
      metaElement.textContent =
        `Metode: ${method}${cr != null ? ` • CR: ${Number(cr).toFixed(6)} (konsisten)` : ""}` +
        (source === "api" ? "" : " • data lokal");
    }

    setManageMessage(
      "manage-criteria-message",
      source === "api" ? "Bobot kriteria dimuat dari backend." : "Backend belum tersedia; memakai bobot AHP lokal.",
      source === "api" ? "success" : "info"
    );
  }

  async function openManageModal() {
    if (!getCapabilities(state.auth?.role).manageUsers) {
      showToast("Peran Anda tidak memiliki akses manajemen.", "error");
      return;
    }

    const overlay = document.getElementById("manage-overlay");
    if (!overlay) return;
    overlay.classList.remove("hidden");
    switchManageTab("users");

    try {
      const [usersResult, criteriaResult] = await Promise.all([
        fetchResource(API.pengguna, USER_STORAGE_KEY, DEMO_PENGGUNA),
        fetchResource(API.kriteria, CRITERIA_STORAGE_KEY, DEMO_KRITERIA)
      ]);
      state.manageSource = {
        users: usersResult.source,
        criteria: criteriaResult.source,
        criteriaInfo: Array.isArray(criteriaResult.data)
          ? {}
          : criteriaResult.data?.metadata || criteriaResult.data || {}
      };
      const usersPayload = usersResult.data || {};
      renderUsersTable(
        Array.isArray(usersPayload) ? usersPayload : usersPayload.data || [],
        usersResult.source
      );
      const criteriaPayload = criteriaResult.data || {};
      const criteriaItems = Array.isArray(criteriaPayload)
        ? criteriaPayload
        : criteriaPayload.data || criteriaPayload.kriteria || [];
      const criteriaMeta = Array.isArray(criteriaPayload) ? {} : criteriaPayload.metadata || criteriaPayload;
      renderCriteriaTable(criteriaItems, criteriaMeta, criteriaResult.source);
    } catch (error) {
      showToast("Gagal memuat data manajemen. Periksa hak akses Anda.", "error");
      setManageMessage("manage-users-message", error.message || "Akses ditolak.", "error");
    }
  }

  function closeManageModal() {
    document.getElementById("manage-overlay")?.classList.add("hidden");
  }

  function collectUsers() {
    return Array.from(document.querySelectorAll("#manage-users-body tr[data-id]")).map((row) => ({
      id: Number(row.dataset.id) || null,
      username: row.dataset.username,
      nama: row.querySelector(".user-nama")?.value.trim() || row.dataset.username,
      role: row.querySelector(".user-role")?.value || "peternak",
      unit_id: row.querySelector(".user-unit")?.value.trim() || null
    }));
  }

  async function saveUsers() {
    const users = collectUsers();
    writeLocalList(USER_STORAGE_KEY, users);

    let source = "local";
    try {
      const response = await fetch(API.pengguna, {
        method: "PUT",
        credentials: "same-origin",
        headers: { Accept: "application/json", "Content-Type": "application/json" },
        body: JSON.stringify({ data: users })
      });
      if (response.status === 401 || response.status === 403) {
        throw new Error("Backend menolak perubahan pengguna.");
      }
      if (response.ok) source = "api";
    } catch (error) {
      if (error.message?.startsWith("Backend menolak")) {
        setManageMessage("manage-users-message", error.message, "error");
        showToast(error.message, "error");
        return;
      }
      console.debug("[SDSS] Endpoint pengguna belum tersedia, perubahan disimpan lokal.");
    }

    renderUsersTable(users, source);
    setManageMessage(
      "manage-users-message",
      `Data pengguna berhasil disimpan${source === "api" ? " ke backend." : " secara lokal."}`,
      source === "api" ? "success" : "info"
    );
    showManageMessage(source, "Data pengguna berhasil disimpan.");
  }

  async function saveCriteria() {
    const rows = Array.from(document.querySelectorAll("#manage-criteria-body tr[data-kode]"));
    const bobot = {};
    let total = 0;

    rows.forEach((row) => {
      const value = Number(row.querySelector(".criteria-bobot")?.value);
      if (Number.isFinite(value) && value >= 0) {
        bobot[row.dataset.kode] = value;
        total += value;
      }
    });

    if (Math.abs(total - 1) > 0.01) {
      setManageMessage(
        "manage-criteria-message",
        `Total bobot ${total.toFixed(6)} tidak sama dengan 1,00. Perbaiki sebelum menyimpan.`,
        "error"
      );
      return;
    }

    let stored = DEMO_KRITERIA.map((item) => ({
      ...item,
      bobot: bobot[item.kode] ?? item.bobot
    }));
    writeLocalList(CRITERIA_STORAGE_KEY, stored);

    let source = "local";
    let criteriaMeta = state.manageSource?.criteriaInfo || {};
    try {
      const response = await fetch(API.kriteria, {
        method: "PUT",
        credentials: "same-origin",
        headers: { Accept: "application/json", "Content-Type": "application/json" },
        body: JSON.stringify({ bobot })
      });
      if (response.status === 401 || response.status === 403) {
        throw new Error("Backend menolak perubahan bobot kriteria.");
      }
      if (response.ok) {
        source = "api";
        const payload = await response.json().catch(() => null);
        if (payload && Array.isArray(payload.data)) {
          stored = payload.data;
          criteriaMeta = payload;
          writeLocalList(CRITERIA_STORAGE_KEY, stored);
        }
      }
    } catch (error) {
      if (error.message?.startsWith("Backend menolak")) {
        setManageMessage("manage-criteria-message", error.message, "error");
        showToast(error.message, "error");
        return;
      }
      console.debug("[SDSS] Endpoint kriteria belum tersedia, bobot disimpan lokal.");
    }

    renderCriteriaTable(stored, criteriaMeta, source);
    setManageMessage(
      "manage-criteria-message",
      `Bobot kriteria berhasil disimpan${source === "api" ? " ke backend." : " secara lokal."}`,
      source === "api" ? "success" : "info"
    );
    showManageMessage(source, "Bobot kriteria berhasil disimpan.");
  }

  function bindManageEvents() {
    document.getElementById("btn-close-manage")?.addEventListener("click", closeManageModal);
    document.getElementById("btn-cancel-manage")?.addEventListener("click", closeManageModal);
    document.getElementById("btn-cancel-manage-criteria")?.addEventListener("click", closeManageModal);
    document.getElementById("btn-save-users")?.addEventListener("click", saveUsers);
    document.getElementById("btn-save-criteria")?.addEventListener("click", saveCriteria);

    document.querySelectorAll(".manage-tab-btn").forEach((button) => {
      button.addEventListener("click", () => switchManageTab(button.dataset.manageTab));
    });

    document.getElementById("manage-user-form")?.addEventListener("submit", (event) => {
      event.preventDefault();
      const username = document.getElementById("new-user-username")?.value.trim();
      const nama = document.getElementById("new-user-nama")?.value.trim();
      const role = document.getElementById("new-user-role")?.value;
      const unitId = document.getElementById("new-user-unit")?.value.trim() || null;

      if (!username || !nama || !role) return;

      const tbody = document.getElementById("manage-users-body");
      if (!tbody) return;
      if (Array.from(tbody.querySelectorAll("tr[data-id]")).some((row) => row.dataset.username === username)) {
        setManageMessage("manage-users-message", `Username ${username} sudah ada.`, "error");
        return;
      }

      const users = collectUsers();
      users.push({
        id: users.reduce((max, user) => Math.max(max, Number(user.id) || 0), 0) + 1,
        username,
        nama,
        role,
        unit_id: unitId
      });
      renderUsersTable(users, state.manageSource?.users || "local");
      setManageMessage("manage-users-message", `${username} ditambahkan. Klik Simpan Perubahan.`, "info");

      event.target.reset();
    });
  }

  // ========================================================
  // 11D. MODEL INFO & XAI GLOBAL (ANALIS DATA)
  // ========================================================
  const FALLBACK_MODEL = {
    versi: "v2.0.0",
    tanggal: "2026-11-28T14:57:46",
    task: "klasifikasi 4 kelas zona risiko PMK",
    real_data: false,
    catatan:
      "Metrik adalah uji pipeline pada data simulasi, bukan klaim performa dunia nyata.",
    best_model: {
      algoritma: "Regresi Logistik",
      kode: "logreg",
      versi: "v2.0.0-logreg",
      alasan: "F1-macro tertinggi, tie-break AUC-ROC / Brier / |Moran's I|"
    },
    model_comparison: [
      { algoritma: "Regresi Logistik", kode: "logreg", akurasi: 0.9306, f1_macro: 0.7056, auc_roc: 0.9843, cohen_kappa: 0.8725, brier_score: 0.1173, morans_i: -0.0244 },
      { algoritma: "Random Forest", kode: "rf", akurasi: 0.8523, f1_macro: 0.6147, auc_roc: 0.9782, cohen_kappa: 0.7184, brier_score: 0.1919, morans_i: 0.0852 },
      { algoritma: "XGBoost", kode: "xgb", akurasi: 0.8497, f1_macro: 0.6502, auc_roc: 0.8969, cohen_kappa: 0.7143, brier_score: 0.2269, morans_i: 0.1242 },
      { algoritma: "ANN (MLP)", kode: "mlp", akurasi: 0.8081, f1_macro: 0.4172, auc_roc: 0.6507, cohen_kappa: 0.6262, brier_score: 0.4574, morans_i: 0.1397 },
      { algoritma: "Baseline (Mayoritas)", kode: "baseline_mayoritas", is_baseline: true, akurasi: 0.5505, f1_macro: 0.1775, auc_roc: 0.5, cohen_kappa: 0, brier_score: 0.899, morans_i: 0.1891 },
      { algoritma: "Baseline (Aturan Pakar)", kode: "baseline_pakar", is_baseline: true, akurasi: 1, f1_macro: 1, auc_roc: 1, cohen_kappa: 1, brier_score: 0, morans_i: 0 }
    ],
    feature_labels: {
      populasi_sapi: "Populasi sapi",
      kasus_pmk: "Riwayat kasus PMK",
      cakupan_vaksin_pct: "Cakupan vaksinasi",
      suhu_c: "Suhu udara",
      kelembapan_pct: "Kelembapan",
      curah_hujan_mm: "Curah hujan",
      kepadatan_ternak_km2: "Kepadatan ternak",
      jarak_pasar_hewan_km: "Jarak ke pasar hewan",
      jarak_rph_km: "Jarak ke RPH",
      neighbour_lag_kasus: "Kasus kecamatan tetangga"
    },
    feature_importance: {
      populasi_sapi: 0.057059,
      kasus_pmk: 0.025252,
      cakupan_vaksin_pct: 0.314937,
      suhu_c: 0.009928,
      kelembapan_pct: 0.021255,
      curah_hujan_mm: 0.019813,
      kepadatan_ternak_km2: 0.200836,
      jarak_pasar_hewan_km: 0.195185,
      jarak_rph_km: 0.084325,
      neighbour_lag_kasus: 0.071408
    },
    shap: { explainer: "KernelExplainer" }
  };

  function renderModelSummary(info, source) {
    const element = document.getElementById("model-summary");
    if (!element) return;
    const best = info.best_model || {
      algoritma: info.algoritma,
      kode: info.kode,
      versi: info.versi_model || info.versi
    };
    const realData = info.real_data === true;
    const task = info.task || (Array.isArray(info.kelas) ? `klasifikasi ${info.kelas.length} kelas zona risiko PMK` : "-");
    const evalVersion = info.versi || info.versi_model || "-";
    element.textContent =
      `Model terbaik: ${best.algoritma || "-"} (${best.versi || evalVersion})` +
      `${best.alasan ? ` — ${best.alasan}` : ""}` +
      ` • Tugas: ${task}` +
      ` • Versi evaluasi: ${evalVersion}` +
      ` • Sumber: ${source === "api" ? "backend" : "evaluasi lokal"}` +
      ` • Data: ${realData ? "riil" : "simulasi"}` +
      (info.catatan ? ` • ${info.catatan}` : "");
  }

  function renderModelComparison(models, best, source) {
    const tbody = document.getElementById("model-comparison-body");
    if (!tbody) return;
    tbody.innerHTML = "";

    const bestCode = best?.kode || best?.algoritma;
    const rows = Array.isArray(models) ? models : [];

    rows.forEach((model) => {
      const row = document.createElement("tr");
      if (model.kode === bestCode || model.algoritma === bestCode) {
        row.className = "is-best-row";
      }
      const cells = [
        model.algoritma || "-",
        model.akurasi,
        model.f1_macro,
        model.auc_roc,
        model.cohen_kappa,
        model.brier_score,
        model.morans_i
      ];
      row.innerHTML = cells
        .map((value, index) => {
          if (index === 0) return `<td>${escapeHtml(value)}</td>`;
          const number = Number(value);
          return `<td>${Number.isFinite(number) ? number.toFixed(4) : "-"}</td>`;
        })
        .join("");
      tbody.appendChild(row);
    });

    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="7">Data perbandingan belum tersedia.</td></tr>';
    }
  }

  function renderFeatureBars(importance, labels, source) {
    const container = document.getElementById("model-feature-bars");
    if (!container) return;
    container.innerHTML = "";

    const rawEntries = Array.isArray(importance)
      ? importance.map((item) => ({
          key: item?.feature || item?.fitur || item?.nama || item?.label,
          label: item?.label || labels?.[item?.feature] || item?.feature || item?.fitur || "-",
          value: Number(item?.nilai ?? item?.shap_value ?? item?.value ?? item?.importance)
        }))
      : Object.entries(importance || {}).map(([key, value]) => ({
          key,
          label: labels?.[key] || key,
          value: Number(value)
        }));

    const entries = rawEntries
      .filter((item) => Number.isFinite(item.value))
      .sort((a, b) => b.value - a.value);

    const max = entries.length ? entries[0].value : 1;

    entries.forEach((item) => {
      const row = document.createElement("div");
      row.className = "feature-bar-row";
      const width = max > 0 ? Math.max((item.value / max) * 100, 1) : 0;
      row.innerHTML = `
        <span class="feature-bar-label">${escapeHtml(item.label)}</span>
        <span class="feature-bar-track"><span class="feature-bar-fill" style="width:${width.toFixed(1)}%"></span></span>
        <span class="feature-bar-value">${item.value.toFixed(4)}</span>
      `;
      container.appendChild(row);
    });

    const method = document.getElementById("model-shap-method");
    if (method) {
      method.textContent = `SHAP global • ${entries.length} fitur • sumber ${source === "api" ? "backend" : "evaluasi lokal"}`;
    }
  }

  async function openModelModal() {
    if (state.auth?.role !== "analis_data") {
      showToast("Halaman ini khusus Analis Data.", "error");
      return;
    }

    const overlay = document.getElementById("model-overlay");
    if (!overlay) return;
    overlay.classList.remove("hidden");

    try {
      const [infoResult, xaiResult] = await Promise.all([
        fetchResource(API.modelInfo, "sdss.model.info.v1", FALLBACK_MODEL),
        fetchResource(API.modelXai, "sdss.model.xai.v1", {
          feature_importance: FALLBACK_MODEL.feature_importance,
          feature_labels: FALLBACK_MODEL.feature_labels,
          shap: FALLBACK_MODEL.shap
        })
      ]);

      const infoPayload = infoResult.data || {};
      const info = Array.isArray(infoPayload) ? FALLBACK_MODEL : infoPayload;
      const xaiPayload = xaiResult.data || {};
      const importance = Array.isArray(xaiPayload.data)
        ? xaiPayload.data
        : xaiPayload.feature_importance || xaiPayload.data?.feature_importance || FALLBACK_MODEL.feature_importance;
      const labels = xaiPayload.feature_labels || xaiPayload.data?.feature_labels || info.feature_labels || FALLBACK_MODEL.feature_labels;
      const shap = xaiPayload.shap || xaiPayload.data?.shap || info.shap || FALLBACK_MODEL.shap;
      const comparison = info.model_comparison || info.perbandingan_model || [];
      const bestModel = info.best_model || {
        algoritma: info.algoritma,
        kode: info.kode,
        versi: info.versi_model || info.versi
      };

      renderModelSummary(info, infoResult.source);
      renderModelComparison(comparison, bestModel, infoResult.source);
      renderFeatureBars(importance, labels, xaiResult.source);

      const method = document.getElementById("model-shap-method");
      if (method) {
        const extra = [
          xaiPayload.metode,
          shap?.explainer ? `explainer: ${shap.explainer}` : null
        ].filter(Boolean);
        if (extra.length) {
          method.textContent = `${method.textContent} • ${extra.join(" • ")}`;
        }
      }
    } catch (error) {
      showToast("Gagal memuat metadata model. Periksa hak akses Anda.", "error");
    }
  }

  function closeModelModal() {
    document.getElementById("model-overlay")?.classList.add("hidden");
  }

  function bindModelEvents() {
    document.getElementById("btn-close-model")?.addEventListener("click", closeModelModal);
    document.getElementById("btn-close-model-bottom")?.addEventListener("click", closeModelModal);
  }

  function performRoleAction(actionId) {
    const capabilities = getCapabilities(state.auth?.role);

    if (actionId === "input-case") {
      openCaseModal();
      return;
    }

    if (actionId === "input-ternak") {
      openTernakModal("profil");
      return;
    }

    if (actionId === "lapor-penyakit") {
      openTernakModal("laporan");
      return;
    }

    if (actionId === "input-vaksinasi") {
      openVaksinasiModal();
      return;
    }

    if (actionId === "verifikasi-laporan") {
      openLaporanModal();
      return;
    }

    if (actionId === "ranking") {
      if (!capabilities.viewRanking) {
        showToast("Peran Anda tidak memiliki akses daftar prioritas.", "error");
        return;
      }
      switchTab("tab-ranking");
      return;
    }

    if (actionId === "export-data") {
      exportAnonymizedCsv();
      return;
    }

    if (actionId === "manage-users") {
      if (!capabilities.manageUsers) {
        showToast("Peran Anda tidak memiliki akses manajemen pengguna.", "error");
        return;
      }
      openManageModal();
      return;
    }

    if (actionId === "model-info") {
      openModelModal();
      return;
    }

    if (actionId === "focus-unit") {
      focusUnitSummary();
    }
  }

  async function handleLogout() {
    await AuthService.logout();
    clearStoredAuth();
    state.auth = null;
    redirectToLogin();
  }

  async function verifySession(storedUser) {
    try {
      const user = await AuthService.me(storedUser);
      const changed =
        !storedUser ||
        storedUser.role !== user.role ||
        String(storedUser.unit_id || "") !== String(user.unit_id || "");

      persistAuth(user);
      applyAuthSession(user);

      if (changed) loadData(state.periode);
    } catch (error) {
      // 401/403: sesi ditolak backend, hapus dan minta login ulang.
      if (error.status === 401 || error.status === 403) {
        clearStoredAuth();
        state.auth = null;
        redirectToLogin();
        return;
      }

      // 404/network error tanpa sesi tersimpan: tidak ada kredensial sah.
      if (!storedUser) {
        redirectToLogin();
      }
    }
  }

  function bindAuthEvents() {
    document.getElementById("btn-logout")?.addEventListener("click", handleLogout);
  }

  const SIDEBAR_STORAGE_KEY = "sdss.sidebar.collapsed.v1";

  function applySidebarCollapsed(collapsed) {
    const layout = document.querySelector(".app-layout");
    const toggle = document.getElementById("btn-sidebar-toggle");
    layout?.classList.toggle("sidebar-collapsed", Boolean(collapsed));
    if (toggle) {
      const label = collapsed ? "Buka panel samping" : "Ciutkan panel samping";
      toggle.setAttribute("aria-expanded", String(!collapsed));
      toggle.setAttribute("aria-label", label);
      toggle.setAttribute("title", label);
    }
    try {
      localStorage.setItem(SIDEBAR_STORAGE_KEY, collapsed ? "1" : "0");
    } catch (error) {
      console.warn("[SDSS] Gagal menyimpan preferensi sidebar:", error.message);
    }
    window.setTimeout(() => {
      try { map?.invalidateSize?.(); } catch (error) { console.warn(error); }
    }, 280);
  }

  function bindSidebarEvents() {
    let collapsed = false;
    try {
      collapsed = localStorage.getItem(SIDEBAR_STORAGE_KEY) === "1";
    } catch (error) {
      console.warn("[SDSS] Gagal membaca preferensi sidebar:", error.message);
    }
    applySidebarCollapsed(collapsed);

    document.getElementById("btn-sidebar-toggle")?.addEventListener("click", () => {
      const layout = document.querySelector(".app-layout");
      const nowCollapsed = !layout?.classList.contains("sidebar-collapsed");
      applySidebarCollapsed(nowCollapsed);
      document.getElementById("btn-sidebar-toggle")?.focus();
    });
  }

  function bindLegendEvents() {
    const toggle = document.getElementById("btn-legend-toggle");
    const panel = document.getElementById("map-legend-panel");
    const close = document.getElementById("btn-legend-close");
    if (!toggle || !panel) return;

    const setLegendOpen = (open) => {
      panel.classList.toggle("hidden", !open);
      toggle.setAttribute("aria-expanded", String(open));
      if (open) {
        close?.focus();
      } else {
        toggle.focus();
      }
    };

    toggle.addEventListener("click", () => {
      setLegendOpen(panel.classList.contains("hidden"));
    });
    close?.addEventListener("click", () => setLegendOpen(false));
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !panel.classList.contains("hidden")) {
        setLegendOpen(false);
      }
    });
    document.addEventListener("click", (event) => {
      const wrapper = panel.parentElement;
      if (
        !panel.classList.contains("hidden") &&
        !wrapper?.contains(event.target)
      ) {
        setLegendOpen(false);
      }
    });
  }

  // ========================================================
  // 12. ERROR TOAST & LOAD DATA
  // ========================================================
  function showMapError(message) {
    let element = document.getElementById("map-error-toast");

    if (!element) {
      element = document.createElement("div");
      element.id = "map-error-toast";
      element.className = "map-error-toast";
      document.querySelector(".gov-map-container")?.appendChild(element);
    }

    element.textContent = message;
    element.classList.add("visible");
  }

  function hideMapError() {
    const element = document.getElementById("map-error-toast");
    if (element) element.classList.remove("visible");
  }

  async function loadData(periode) {
    const token = ++state.loadToken;
    state.isLoading = true;
    state.periodeError = null;
    updatePeriodeUi(periode || state.periode);
    document.querySelector(".gov-map-container")?.setAttribute("aria-busy", "true");

    try {
      const { data, source } = await loadZonasi(periode);

      if (token !== state.loadToken) return;

      state.dataSource = source;

      const prepared = prepareFeatures(data);

      if (!prepared.features.length) {
        throw new Error("Response zonasi tidak memiliki feature.");
      }

      const scopeUnit = getAuthScopeUnitId();
      let features = prepared.features;

      if (scopeUnit) {
        if (scopeUnit === "__scope_missing__") {
          throw new Error(
            "Akun Anda belum memiliki wilayah tugas. Hubungi admin untuk penetapan unit."
          );
        }

        const targetUnit = String(scopeUnit).trim();
        const targetName = String(state.auth?.unit_nama || "").trim().toLowerCase();

        features = features.filter((feature) => {
          const properties = feature.properties || {};
          if (String(properties._unitKey || "").trim() === targetUnit) return true;
          return targetName && getUnitName(properties).toLowerCase() === targetName;
        });

        if (!features.length) {
          throw new Error(
            `Wilayah tugas ${
              state.auth?.unit_nama || scopeUnit
            } tidak ditemukan pada data zonasi periode ini.`
          );
        }
      }

      state.features = features;
      state.periode =
        prepared.metadata?.periode || (source === "v1" ? periode : null) || null;

      if (
        !state.peternakTotalsByJenis ||
        state.peternakTotalsScope !== (getAuthScopeUnitId() || "__all__")
      ) {
        try {
          await loadPeternakList();
        } catch (error) {
          console.warn("[SDSS] Daftar peternak gagal dimuat:", error.message);
        }
        if (token !== state.loadToken) return;
      }

      renderMap(features, prepared.metadata);
      populateDropdown(features);
      renderRankingTable(features);
      renderRangeElements(prepared.ranges);

      let summary = null;
      if (!scopeUnit) {
        try {
          const summaryResult = await loadSummary(state.periode || periode);
          summary = summaryResult.data;
        } catch (error) {
          console.warn("[SDSS] Ringkasan gagal dimuat, memakai agregasi frontend:", error.message);
        }
      }

      if (token !== state.loadToken) return;

      updateKpi(summary, features);
      syncPeriodeSelect(state.periode);
      hideMapError();

      if (scopeUnit && features.length === 1) {
        const unitKey = features[0].properties?._unitKey;
        const item = state.layerMap[unitKey];
        if (item) {
          selectKecamatan(item.feature, item.layer);
          map.fitBounds(item.layer.getBounds(), { maxZoom: 13, padding: [20, 20] });
        }
      }
    } catch (error) {
      if (token !== state.loadToken) return;

      console.error("[SDSS] Gagal memuat data zonasi:", error);
      const isScopeError =
        error.message?.startsWith("Akun Anda") || error.message?.startsWith("Wilayah tugas");
      showMapError(
        isScopeError
          ? error.message
          : "Gagal memuat data zonasi. Pastikan backend aktif dan coba muat ulang."
      );

      if (periode) {
        state.periodeError = `Gagal memuat periode ${formatPeriodeLabel(
          periode
        )}. Data sebelumnya tetap ditampilkan.`;
      }
    } finally {
      if (token === state.loadToken) {
        state.isLoading = false;
        updatePeriodeUi();
        document.querySelector(".gov-map-container")?.setAttribute("aria-busy", "false");
      }
    }
  }

  // ========================================================
  // 13. START
  // ========================================================
  document.getElementById("periode-select")?.addEventListener("change", (event) => {
    const periode = event.target.value;
    if (!isValidPeriode(periode) || periode === state.periode) return;
    loadData(periode);
  });

  document.getElementById("jenis-sapi-select")?.addEventListener("change", (event) => {
    const jenisSapi = event.target.value;
    if (jenisSapi === state.jenisSapi) return;
    state.jenisSapi = jenisSapi;
    updateJenisSapiUi();
    loadData(state.periode);
  });

  bindAuthEvents();
  bindLegendEvents();
  bindSidebarEvents();
  bindCaseEvents();
  bindTernakEvents();
  bindVaksinasiEvents();
  bindLaporanEvents();
  bindManageEvents();
  bindModelEvents();
  updateJenisSapiUi();

  const storedUser = readStoredAuth();
  if (storedUser) {
    applyAuthSession(storedUser);
  } else {
    updateAuthUi();
  }

  // Tunggu daftar periode sebelum load pertama agar state.periode sudah
  // mengikuti "periode_terbaru" dari backend, bukan default endpoint zonasi.
  await loadPeriodeOptions();
  loadData(state.periode);
  verifySession(storedUser);
});
