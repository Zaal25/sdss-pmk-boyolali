/**
 * DISNAKKAN BOYOLALI - SDSS PMK WEB APPLICATION
 * Logika Antarmuka Spasial, Visualisasi AI & Pendukung Keputusan
 */

document.addEventListener("DOMContentLoaded", () => {
  // 1. Inisialisasi Peta Leaflet (Fokus Kabupaten Boyolali)
  const map = L.map("map", {
    center: [-7.53, 110.59],
    zoom: 11,
    zoomControl: false
  });

  // Zoom control di pojok kanan atas
  L.control.zoom({ position: "topright" }).addTo(map);

  // Basemaps Resmi & Andal
  const osm = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: '&copy; OpenStreetMap contributors &bull; Pemkab Boyolali',
    maxZoom: 19
  });

  const esriGray = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
    attribution: 'Tiles &copy; Esri &mdash; Canvas World Light Gray Base',
    maxZoom: 16
  });

  const esriSat = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
    attribution: 'Tiles &copy; Esri &mdash; World Imagery Satellite',
    maxZoom: 18
  });

  // Default basemap: Kanvas Abu Minimalis / OSM
  osm.addTo(map);

  const baseMaps = {
    "Peta Standar Tematik": osm,
    "Kanvas Abu (Kedinasan)": esriGray,
    "Citra Satelit": esriSat
  };
  L.control.layers(baseMaps, null, { position: "topright" }).addTo(map);

  let geojsonLayer;
  let selectedLayer = null;
  let allFeatures = [];
  const layerMap = {};

  // Warna Choropleth resmi sesuai klasifikasi risiko
  function getColor(level) {
    switch (level) {
      case "Tinggi":
        return "#b91c1c";
      case "Sedang":
        return "#b45309";
      case "Rendah":
        return "#15803d";
      default:
        return "#64748b";
    }
  }

  function styleFeature(feature) {
    const level = feature.properties.risk_level;
    return {
      fillColor: getColor(level),
      weight: 1.5,
      opacity: 1,
      color: "#ffffff",
      dashArray: "",
      fillOpacity: 0.72
    };
  }

  function highlightFeature(e) {
    const layer = e.target;
    if (layer !== selectedLayer) {
      layer.setStyle({
        weight: 3,
        color: "#0f2942",
        fillOpacity: 0.88
      });
      layer.bringToFront();
    }
  }

  function resetHighlight(e) {
    const layer = e.target;
    if (layer !== selectedLayer) {
      geojsonLayer.resetStyle(layer);
    }
  }

  // Rekomendasi Resmi Arahan Tindakan Otoritas Veteriner (DSS)
  function generateDSSRecommendation(level, kec) {
    if (level === "Tinggi") {
      return `Prioritas Alokasi 1: Segera laksanakan vaksinasi darurat (Ring 1) dengan target alokasi minimal 2.500 dosis. Tutup sementara aktivitas pasar hewan di radius kecamatan ${kec}, batasi lalu lintas sapi masuk/keluar, dan lakukan disinfeksi kandang komunal harian.`;
    } else if (level === "Sedang") {
      return `Prioritas Alokasi 2 (Buffer Zone): Percepat vaksinasi penguat (booster) dan surveilans serologis aktif pada peternakan rakyat. Perketat verifikasi Surat Keterangan Kesehatan Hewan (SKKH) bagi seluruh ternak yang melintasi wilayah ${kec}.`;
    } else {
      return `Wilayah Terkendali: Pertahankan status zona hijau dengan penerapan biosekuriti ketat pada pintu masuk peternakan, pemantauan berkala, dan koordinasi pelaporan dini melalui sistem iSIKHNAS jika terdeteksi gejala klinis.`;
    }
  }

  // Fungsi saat kecamatan dipilih
  function selectKecamatan(feature, layer) {
    if (selectedLayer) {
      geojsonLayer.resetStyle(selectedLayer);
    }
    selectedLayer = layer;
    layer.setStyle({
      weight: 3.5,
      color: "#0a1c2e",
      fillOpacity: 0.95
    });

    const p = feature.properties;
    const namaKec = p.kecamatan || p.nama;

    // Pastikan tab "Detail" aktif
    switchTab("tab-detail");

    document.getElementById("placeholder-msg").classList.add("hidden");
    const detailBox = document.getElementById("kecamatan-detail");
    detailBox.classList.remove("hidden");

    // Populate data
    document.getElementById("detail-nama").textContent = `Kecamatan ${namaKec}`;
    document.getElementById("detail-kode").textContent = `Kode Kemendagri: ${p.kode_kec || '-'}`;

    const badge = document.getElementById("detail-risk-badge");
    badge.textContent = `Zona ${p.risk_level || 'Rendah'}`;
    badge.className = `gov-badge badge-${(p.risk_level || 'rendah').toLowerCase()}`;

    // Score Bar Meter
    const scoreVal = (p.risk_score || 0).toFixed(2);
    document.getElementById("detail-score").textContent = scoreVal;
    const scoreBar = document.getElementById("score-bar");
    scoreBar.style.width = `${Math.min(scoreVal * 100, 100)}%`;
    scoreBar.style.backgroundColor = getColor(p.risk_level);

    // Param Metrics
    document.getElementById("detail-populasi").textContent = `${(p.populasi_sapi || 0).toLocaleString('id-ID')} Ekor`;
    document.getElementById("detail-kasus").textContent = `${p.kasus_pmk || 0} Kasus`;
    document.getElementById("detail-vaksin").textContent = `${p.cakupan_vaksin_pct || 0}%`;
    document.getElementById("detail-kepadatan").textContent = `${p.kepadatan_ternak_km2 || 0} Ekor/Km²`;
    document.getElementById("detail-hujan").textContent = `${p.curah_hujan_mm || 0} mm/bulan`;

    // Explainable AI (SHAP Driver Narrative)
    document.getElementById("detail-xai").textContent = p.faktor_penjelas_xai || "Analisis faktor determinan risiko sedang dihitung.";

    // Render SHAP Driver Chips
    const shapBox = document.getElementById("detail-shap-container");
    shapBox.innerHTML = "";
    if (p.shap_contributions && p.shap_contributions.length > 0) {
      p.shap_contributions.slice(0, 4).forEach(item => {
        const chip = document.createElement("div");
        chip.className = "shap-chip";
        const isPos = item.shap_value >= 0;
        const sign = isPos ? "+" : "";
        const valClass = isPos ? "shap-val-pos" : "shap-val-neg";
        chip.innerHTML = `<span>${item.label} (${item.value})</span><span class="${valClass}">${sign}${item.shap_value.toFixed(3)} SHAP</span>`;
        shapBox.appendChild(chip);
      });
    }

    // DSS Directives
    document.getElementById("detail-dss").textContent = generateDSSRecommendation(p.risk_level, namaKec);

    // Sinkronkan Dropdown Selector
    const selectElem = document.getElementById("kecamatan-select");
    if (selectElem && p.kode_kec) {
      selectElem.value = p.kode_kec;
    }

    // Sorot baris tabel ranking jika ada
    document.querySelectorAll("#ranking-tbody tr").forEach(tr => {
      tr.classList.toggle("selected", tr.dataset.kode === p.kode_kec);
    });
  }

  // 2. Fetch Ringkasan Statistik Kabupaten
  fetch("/api/summary")
    .then(res => res.json())
    .then(data => {
      document.getElementById("kpi-populasi").textContent = data.total_populasi_sapi.toLocaleString("id-ID");
      document.getElementById("kpi-kasus").textContent = data.total_kasus_pmk.toLocaleString("id-ID");
      document.getElementById("kpi-vaksin").textContent = `${data.rata_cakupan_vaksin}%`;
      document.getElementById("kpi-tinggi").textContent = data.zonasi.tinggi;
      if (data.data_source) {
        document.getElementById("header-db-status").textContent = `Basis Data Terpadu: ${data.data_source}`;
      }
    })
    .catch(err => console.error("Error fetching summary:", err));

  // 3. Fetch GeoJSON 22 Kecamatan & Render ke Leaflet
  fetch("/api/geojson")
    .then(res => res.json())
    .then(data => {
      allFeatures = data.features || [];

      // Sort alphabetically for the dropdown selector
      const sortedAlpha = [...allFeatures].sort((a, b) => {
        const nameA = (a.properties.kecamatan || a.properties.nama || "").toLowerCase();
        const nameB = (b.properties.kecamatan || b.properties.nama || "").toLowerCase();
        return nameA.localeCompare(nameB);
      });

      // Populate dropdown
      const selectElem = document.getElementById("kecamatan-select");
      selectElem.innerHTML = `<option value="">-- Pilih Wilayah Kecamatan (${allFeatures.length} Wilayah) --</option>`;
      sortedAlpha.forEach(f => {
        const p = f.properties;
        const opt = document.createElement("option");
        opt.value = p.kode_kec;
        opt.textContent = `Kec. ${p.kecamatan || p.nama} (${p.risk_level || 'Rendah'})`;
        selectElem.appendChild(opt);
      });

      // Render Leaflet Layer
      geojsonLayer = L.geoJSON(data, {
        style: styleFeature,
        onEachFeature: (feature, layer) => {
          const p = feature.properties;
          const nama = p.kecamatan || p.nama;
          if (p.kode_kec) {
            layerMap[p.kode_kec] = { layer, feature };
          }

          layer.bindTooltip(`<strong>Kec. ${nama}</strong><br>Status: Zona ${p.risk_level}<br>Skor Risiko: ${(p.risk_score || 0).toFixed(2)}`, {
            direction: "top",
            sticky: true
          });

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

      // Fit map ke batas Boyolali
      map.fitBounds(geojsonLayer.getBounds(), { padding: [30, 30] });

      // Render Ranking Table (Sorted by risk_score DESC)
      renderRankingTable(allFeatures);
    })
    .catch(err => console.error("Error loading GeoJSON:", err));

  // 4. Render Tabel Rangking Prioritas Vaksinasi (22 Kecamatan)
  function renderRankingTable(features) {
    const tbody = document.getElementById("ranking-tbody");
    tbody.innerHTML = "";

    const sortedByRisk = [...features].sort((a, b) => {
      return (b.properties.risk_score || 0) - (a.properties.risk_score || 0);
    });

    sortedByRisk.forEach((f, idx) => {
      const p = f.properties;
      const tr = document.createElement("tr");
      tr.dataset.kode = p.kode_kec;

      const badgeClass = `badge-${(p.risk_level || 'rendah').toLowerCase()}`;
      tr.innerHTML = `
        <td class="text-center font-bold">${idx + 1}</td>
        <td><strong>${p.kecamatan || p.nama}</strong></td>
        <td class="text-center"><span class="rank-pill gov-badge ${badgeClass}">${p.risk_level}</span></td>
        <td class="text-right font-mono font-bold">${(p.risk_score || 0).toFixed(2)}</td>
      `;

      tr.addEventListener("click", () => {
        const item = layerMap[p.kode_kec];
        if (item) {
          selectKecamatan(item.feature, item.layer);
          map.fitBounds(item.layer.getBounds(), { maxZoom: 13, padding: [20, 20] });
        }
      });

      tbody.appendChild(tr);
    });
  }

  // 5. Dropdown Selection Handler
  document.getElementById("kecamatan-select").addEventListener("change", (e) => {
    const kode = e.target.value;
    if (kode && layerMap[kode]) {
      const { feature, layer } = layerMap[kode];
      selectKecamatan(feature, layer);
      map.fitBounds(layer.getBounds(), { maxZoom: 13, padding: [20, 20] });
    }
  });

  // 6. Tab Navigation Logic
  function switchTab(tabId) {
    document.querySelectorAll(".tab-btn").forEach(btn => {
      btn.classList.toggle("active", btn.dataset.tab === tabId);
    });
    document.querySelectorAll(".tab-content").forEach(content => {
      content.classList.toggle("hidden", content.id !== tabId);
      content.classList.toggle("active", content.id === tabId);
    });
  }

  document.getElementById("tab-btn-detail").addEventListener("click", () => switchTab("tab-detail"));
  document.getElementById("tab-btn-ranking").addEventListener("click", () => switchTab("tab-ranking"));

  // 7. Cetak Lembar Rekomendasi
  document.getElementById("btn-print-report").addEventListener("click", () => {
    window.print();
  });
});
