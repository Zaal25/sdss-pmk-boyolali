document.addEventListener("DOMContentLoaded", () => {
  // 1. Inisialisasi Peta Leaflet (Fokus Kabupaten Boyolali)
  const map = L.map("map", {
    center: [-7.53, 110.59],
    zoom: 11,
    zoomControl: false
  });

  // Zoom control di pojok kanan atas
  L.control.zoom({ position: "topright" }).addTo(map);

  // Basemaps (Bebas API Key)
  const osm = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    maxZoom: 19
  });

  const esriGray = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
    attribution: 'Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ',
    maxZoom: 16
  });

  const esriSat = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
    attribution: 'Tiles &copy; Esri &mdash; Source: Esri, i-cubed, USDA, USGS, AEX, GeoEye, Getmapping, Aerogrid, IGN, IGP, UPR-EGP, and the GIS User Community',
    maxZoom: 18
  });

  // Default basemap: OpenStreetMap
  osm.addTo(map);

  // Basemap Control di pojok kanan atas
  const baseMaps = {
    "Peta Standar (OSM)": osm,
    "Kanvas Abu (Minimalis)": esriGray,
    "Citra Satelit": esriSat
  };
  L.control.layers(baseMaps, null, { position: "topright" }).addTo(map);

  let geojsonLayer;
  let selectedLayer = null;

  // Warna Choropleth berdasarkan Level Risiko PMK
  function getColor(level) {
    switch (level) {
      case "Tinggi":
        return "#ef4444";
      case "Sedang":
        return "#f59e0b";
      case "Rendah":
        return "#10b981";
      default:
        return "#94a3b8";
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
        color: "#1e293b",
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

  function generateDSSRecommendation(level, kec) {
    if (level === "Tinggi") {
      return `Alokasikan vaksin darurat prioritas Ring 1 (minimal 2.500 dosis). Tutup sementara operasional pasar hewan di sekitar ${kec} dan terapkan penyemprotan desinfektan berkala pada jalur lintas ternak.`;
    } else if (level === "Sedang") {
      return `Lakukan surveilans serologis aktif dan percepatan vaksinasi booster (Ring 2). Perketat penerbitan Surat Keterangan Kesehatan Hewan (SKKH) bagi sapi yang keluar/masuk wilayah ${kec}.`;
    } else {
      return `Pertahankan status zona hijau dengan biosekuriti kandang ketat dan pelaporan dini via iSIKHNAS jika ditemukan gejala lepuh/demam pada sapi.`;
    }
  }

  function selectKecamatan(feature, layer) {
    if (selectedLayer) {
      geojsonLayer.resetStyle(selectedLayer);
    }
    selectedLayer = layer;
    layer.setStyle({
      weight: 3.5,
      color: "#0f172a",
      fillOpacity: 0.95
    });

    const p = feature.properties;
    document.getElementById("placeholder-msg").classList.add("hidden");
    const detailBox = document.getElementById("kecamatan-detail");
    detailBox.classList.remove("hidden");

    // Populate data
    document.getElementById("detail-nama").textContent = p.kecamatan || p.nama;
    document.getElementById("detail-kode").textContent = `Kode: ${p.kode_kec || '-'}`;

    const badge = document.getElementById("detail-risk-badge");
    badge.textContent = `Risiko ${p.risk_level}`;
    badge.className = `risk-badge badge-${(p.risk_level || 'rendah').toLowerCase()}`;

    // Score Bar
    const scoreVal = (p.risk_score || 0).toFixed(2);
    document.getElementById("detail-score").textContent = scoreVal;
    const scoreBar = document.getElementById("score-bar");
    scoreBar.style.width = `${Math.min(scoreVal * 100, 100)}%`;
    scoreBar.style.backgroundColor = getColor(p.risk_level);

    // Metrics
    document.getElementById("detail-populasi").textContent = `${(p.populasi_sapi || 0).toLocaleString('id-ID')} ekor`;
    document.getElementById("detail-kasus").textContent = `${p.kasus_pmk || 0} kasus`;
    document.getElementById("detail-vaksin").textContent = `${p.cakupan_vaksin_pct || 0}%`;
    document.getElementById("detail-kepadatan").textContent = `${p.kepadatan_ternak_km2 || 0} ekor/km²`;
    document.getElementById("detail-hujan").textContent = `${p.curah_hujan_mm || 0} mm`;

    // Explainable AI & DSS
    document.getElementById("detail-xai").textContent = p.faktor_penjelas_xai || "Analisis faktor risiko belum tersedia.";

    // Render SHAP Feature Contributions (Top 3 Driver)
    const shapBox = document.getElementById("detail-shap-container");
    shapBox.innerHTML = "";
    if (p.shap_contributions && p.shap_contributions.length > 0) {
      p.shap_contributions.slice(0, 3).forEach(item => {
        const chip = document.createElement("div");
        chip.className = "shap-chip";
        const isPos = item.shap_value >= 0;
        const sign = isPos ? "+" : "";
        const valClass = isPos ? "shap-val-pos" : "shap-val-neg";
        chip.innerHTML = `<span>${item.label} (${item.value})</span><span class="${valClass}">${sign}${item.shap_value.toFixed(3)} SHAP</span>`;
        shapBox.appendChild(chip);
      });
    }

    document.getElementById("detail-dss").textContent = generateDSSRecommendation(p.risk_level, p.kecamatan);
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
        document.getElementById("db-badge").textContent = `DB: ${data.data_source}`;
      }
      if (data.ai_engine) {
        document.querySelector(".badge-title").textContent = `AI: ${data.ai_engine}`;
      }
    })
    .catch(err => console.error("Error fetching summary:", err));

  // 3. Fetch GeoJSON 22 Kecamatan & Render ke Leaflet
  fetch("/api/geojson")
    .then(res => res.json())
    .then(data => {
      geojsonLayer = L.geoJSON(data, {
        style: styleFeature,
        onEachFeature: (feature, layer) => {
          const p = feature.properties;
          layer.bindTooltip(`<strong>${p.kecamatan || p.nama}</strong><br>Risiko: ${p.risk_level}`, {
            direction: "top",
            sticky: true
          });

          layer.on({
            mouseover: highlightFeature,
            mouseout: resetHighlight,
            click: (e) => {
              selectKecamatan(feature, layer);
              map.fitBounds(layer.getBounds(), { maxZoom: 13, padding: [20, 20] });
            }
          });
        }
      }).addTo(map);

      // Fit peta pas ke batas Boyolali
      map.fitBounds(geojsonLayer.getBounds(), { padding: [30, 30] });
    })
    .catch(err => console.error("Error loading GeoJSON:", err));
});
