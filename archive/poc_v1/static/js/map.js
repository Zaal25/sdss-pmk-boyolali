const WARNA = {
    tinggi: "#c0392b",
    sedang: "#e67e22",
    rendah: "#27ae60",
};

const map = L.map("map").setView([-7.52, 110.60], 11);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap",
}).addTo(map);

function labelLevel(level) {
    if (level === "tinggi") return "Tinggi";
    if (level === "sedang") return "Sedang";
    return "Rendah";
}

function popupHtml(row) {
    return `
        <div class="popup">
            <h3>Kecamatan ${row.nama}</h3>
            <p><b>Zona:</b> <span style="color:${WARNA[row.risk_level]}">${labelLevel(row.risk_level)}</span>
               &nbsp;·&nbsp; skor ${row.risk_score.toFixed(2)}</p>
            <p>Populasi sapi: ${row.populasi_sapi.toLocaleString("id-ID")}<br>
               Kasus (dummy): ${row.kasus}<br>
               Cakupan vaksin: ${row.cakupan_vaksin}%</p>
            <p class="alasan"><b>Mengapa zona ini:</b> ${row.penjelasan}</p>
        </div>
    `;
}

Promise.all([
    fetch("/api/kecamatan").then((r) => r.json()),
    fetch("/geojson/id3309_boyolali.geojson").then((r) => r.json()),
]).then(([api, geojson]) => {
    const byName = {};
    api.data.forEach((row) => {
        byName[row.nama] = row;
    });

    const groupsByName = {};
    L.geoJSON(geojson, {
        style(feature) {
            const row = byName[feature.properties.district];
            const level = row ? row.risk_level : "rendah";
            return {
                color: "#16324f",
                weight: 0.6,
                fillColor: WARNA[level],
                fillOpacity: 0.55,
            };
        },
        onEachFeature(feature, layer) {
            const nama = feature.properties.district;
            const row = byName[nama];
            if (!row) return;
            if (!groupsByName[nama]) {
                groupsByName[nama] = L.featureGroup();
            }
            groupsByName[nama].addLayer(layer);
            layer.bindPopup(popupHtml(row));
        },
    }).addTo(map);

    const ranking = document.getElementById("ranking");
    api.data.forEach((row, i) => {
        const li = document.createElement("li");
        li.innerHTML = `
            <span class="rank-no">${i + 1}</span>
            <span>${row.nama}<span class="badge ${row.risk_level}">${labelLevel(row.risk_level)}</span></span>
            <span class="rank-score">${row.risk_score.toFixed(2)}</span>
        `;
        li.addEventListener("click", () => {
            const group = groupsByName[row.nama];
            if (group) {
                map.fitBounds(group.getBounds(), { maxZoom: 12, padding: [20, 20] });
                const first = group.getLayers()[0];
                if (first) first.openPopup();
            }
        });
        ranking.appendChild(li);
    });
}).catch((err) => {
    console.error(err);
    document.getElementById("ranking").innerHTML =
        "<li>Gagal memuat data. Jalankan app.py lalu buka lewat Flask, bukan file HTML langsung.</li>";
});
