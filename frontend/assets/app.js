const basemapStyles = {
  satellite: {
    version: 8,
    sources: {
      satellite: {
        type: "raster",
        tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
        tileSize: 256,
        attribution: "Esri World Imagery"
      }
    },
    layers: [{ id: "satellite", type: "raster", source: "satellite" }]
  },
  topo: {
    version: 8,
    sources: {
      topo: {
        type: "raster",
        tiles: ["https://tile.opentopomap.org/{z}/{x}/{y}.png"],
        tileSize: 256,
        attribution: "OpenTopoMap"
      }
    },
    layers: [{ id: "topo", type: "raster", source: "topo" }]
  },
  street: {
    version: 8,
    sources: {
      osm: {
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        tileSize: 256,
        attribution: "OpenStreetMap"
      }
    },
    layers: [{ id: "street", type: "raster", source: "osm" }]
  }
};

const publicLayers = {
  none: null,
  gibs_modis_truecolor: {
    label: "NASA GIBS MODIS True Color",
    tileMatrixSet: "GoogleMapsCompatible_Level9",
    extension: "jpg",
    layerId: "MODIS_Terra_CorrectedReflectance_TrueColor",
    attribution: "NASA GIBS MODIS"
  },
  gibs_viirs_truecolor: {
    label: "NASA GIBS VIIRS NOAA-20 True Color",
    tileMatrixSet: "GoogleMapsCompatible_Level9",
    extension: "jpg",
    layerId: "VIIRS_NOAA20_CorrectedReflectance_TrueColor",
    attribution: "NASA GIBS VIIRS NOAA-20"
  }
};

const state = {
  map: null,
  region: null,
  pointsVisible: true,
  activePrediction: null,
  drawMode: false,
  drawStart: null,
  popupBound: false,
  pointInspection: null,
  modelInfo: null,
  testAssets: []
};

const LAYER_IDS = {
  landslides: "landslides-circle",
  bboxFill: "user-aoi-fill",
  bboxOutline: "user-aoi-outline",
  overlay: "prediction-overlay",
  warningFill: "warning-fill",
  warningOutline: "warning-outline",
  publicRaster: "public-raster",
  inspectPoint: "inspect-point-circle"
};

function metricCard(label, value) {
  return `<div class="metric"><div class="metric-label">${label}</div><div class="metric-value">${value}</div></div>`;
}

async function fetchJson(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`Request failed: ${url} :: ${text}`);
  }
  return res.json();
}

function setHtml(id, html) {
  document.getElementById(id).innerHTML = html;
}

function setStatus(message, kind = "idle") {
  const el = document.getElementById("status-pill");
  el.textContent = message;
  el.className = `status-pill ${kind}`;
}

function todayOffset(days = -1) {
  const d = new Date();
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

function colorChip(cls) {
  return `<span class="chip ${cls}"></span>`;
}

function formatBytes(size) {
  if (size < 1024) {
    return `${size} B`;
  }
  if (size < 1024 * 1024) {
    return `${(size / 1024).toFixed(1)} KB`;
  }
  return `${(size / (1024 * 1024)).toFixed(2)} MB`;
}

function prettyRiskClass(name) {
  const labels = {
    very_low: "Very Low",
    low: "Low",
    moderate: "Moderate",
    high: "High",
    very_high: "Very High",
    nodata: "NoData"
  };
  return labels[name] || name;
}

function renderModelInfo(modelInfo) {
  state.modelInfo = modelInfo;
  document.getElementById("model-inline").textContent = `Model: ${modelInfo.model_name || "GeoRisk Demo Bundle"}`;
  document.getElementById("data-mode-inline").textContent =
    `Dự báo hiện tại dùng factor pack mẫu cục bộ; ảnh public trên bản đồ chỉ là lớp tham chiếu trực quan.`;
}

function renderTestAssets(payload) {
  state.testAssets = payload.items || [];
  setHtml(
    "test-asset-note",
    [
      `<div class="meta-item"><strong>Dữ liệu dự báo hiện tại:</strong> factor pack mẫu công khai, không phải ảnh nền đang xem.</div>`,
      `<div class="meta-item"><strong>Lưu ý:</strong> ${payload.notes?.plain_image || ""}</div>`,
      `<div class="meta-item"><strong>GeoTIFF riêng lẻ:</strong> ${payload.notes?.single_raster || ""}</div>`
    ].join("")
  );

  setHtml(
    "test-asset-list",
    state.testAssets
      .map(
        (item) => `
          <div class="asset-card">
            <div class="asset-name">${item.name}</div>
            <div class="asset-meta">Nhóm: ${item.source_group} | Loại: ${item.suffix} | Cỡ: ${formatBytes(item.size_bytes)}</div>
            <div class="asset-meta">Ý nghĩa: ${item.predict_message}</div>
            <div class="asset-links">
              <a href="${item.url}" target="_blank" rel="noreferrer">Mở file</a>
            </div>
          </div>
        `
      )
      .join("")
  );
}

async function loadTestAssets() {
  const payload = await fetchJson("/api/test-assets");
  renderTestAssets(payload);
}

async function uploadTestAsset() {
  const input = document.getElementById("test-asset-file");
  const file = input.files?.[0];
  if (!file) {
    setStatus("Chưa chọn file để upload", "error");
    return;
  }

  setStatus("Đang upload file test", "busy");
  const form = new FormData();
  form.append("file", file);
  const result = await fetchJson("/api/test-assets/upload", {
    method: "POST",
    body: form
  });
  input.value = "";
  await loadTestAssets();
  setStatus(`Đã upload ${result.item.name}`, "idle");
}

function renderPredictionCard(stats, threshold) {
  setHtml(
    "prediction-card",
    [
      metricCard("Threshold", threshold.toFixed(3)),
      metricCard("Valid Pixels", String(stats.valid_pixels)),
      metricCard("Warning Area", `${stats.warning_area_km2} km²`),
      metricCard("Mean Probability", String(stats.mean_probability ?? "-")),
      metricCard("Max Probability", String(stats.max_probability ?? "-")),
      metricCard("Warning Pixels", String(stats.warning_pixels))
    ].join("")
  );
}

function renderPredictionMeta(result, sourceLabel) {
  const [width, height] = result.raster_size;
  setHtml(
    "prediction-meta",
    [
      `<div class="meta-item"><strong>Nguồn chạy:</strong> ${sourceLabel}</div>`,
      `<div class="meta-item"><strong>Kích thước AOI raster hóa:</strong> ${width} × ${height}</div>`,
      `<div class="meta-item"><strong>Ngưỡng cảnh báo mô hình:</strong> ${result.threshold.toFixed(3)}</div>`
    ].join("")
  );
}

function renderClassAreas(stats) {
  const order = [
    ["very_high", "Very High", "very-high"],
    ["high", "High", "high"],
    ["moderate", "Moderate", "moderate"],
    ["low", "Low", "low"],
    ["very_low", "Very Low", "very-low"]
  ];

  setHtml(
    "class-area-list",
    order
      .map(
        ([key, label, cls]) => `
          <div class="class-area-row">
            <div class="class-area-name">${colorChip(cls)}<span>${label}</span></div>
            <strong>${stats.class_areas_km2?.[key] ?? 0} km²</strong>
          </div>
        `
      )
      .join("")
  );
}

function renderOutputLinks(result) {
  setHtml(
    "output-links",
    `
      <div class="panel-title">Tệp kết quả</div>
      <a href="${result.overlay_url}" target="_blank" rel="noreferrer">Mở overlay xác suất</a>
      <a href="${result.warning_geojson_url}" target="_blank" rel="noreferrer">Mở GeoJSON cảnh báo</a>
      <a href="${result.summary_url}" target="_blank" rel="noreferrer">Mở summary JSON</a>
    `
  );
}

function renderPointSummary(payload) {
  setHtml(
    "point-summary",
    [
      metricCard("Xác suất", payload.probability.toFixed(4)),
      metricCard("Mức cảnh báo", prettyRiskClass(payload.risk_class)),
      metricCard("Nhị phân", payload.predicted_label === 1 ? "Cảnh báo" : "Bình thường"),
      metricCard("Threshold", payload.threshold.toFixed(3))
    ].join("")
  );

  setHtml(
    "point-location",
    [
      `<div class="meta-item"><strong>Kinh độ / vĩ độ:</strong> ${payload.lng.toFixed(6)}, ${payload.lat.toFixed(6)}</div>`,
      `<div class="meta-item"><strong>Tọa độ chiếu:</strong> ${payload.x_projected.toFixed(2)}, ${payload.y_projected.toFixed(2)}</div>`,
      `<div class="meta-item"><strong>Model:</strong> ${state.modelInfo?.model_name || "GeoRisk Demo Bundle"}</div>`
    ].join("")
  );

  const factors = payload.factor_values || {};
  const order = [
    ["dem", "DEM"],
    ["slope", "Slope"],
    ["curvature", "Curvature"],
    ["twi", "TWI"],
    ["dist_river", "Dist. River"],
    ["dist_fault", "Dist. Fault"],
    ["dist_road", "Dist. Road"],
    ["rain_total", "Rain Total"],
    ["rain_duration", "Rain Duration"],
    ["rain_intensity", "Rain Intensity"],
    ["geology", "Geology"],
    ["soil_type", "Soil Type"],
    ["landuse", "Landuse"],
    ["subsidence", "Subsidence"]
  ];
  setHtml(
    "point-factors",
    order
      .map(([key, label]) => {
        const value = factors[key];
        const text = typeof value === "number" ? value.toFixed(4) : String(value ?? "-");
        return `<div class="factor-card"><div class="factor-name">${label}</div><div class="factor-value">${text}</div></div>`;
      })
      .join("")
  );
}

function clearPredictionPanels() {
  setHtml("prediction-card", "");
  setHtml("prediction-meta", "");
  setHtml("class-area-list", "");
  setHtml("output-links", "");
}

function clearPointPanels() {
  setHtml("point-summary", "");
  setHtml("point-location", "");
  setHtml("point-factors", "");
}

async function loadBootstrap() {
  document.getElementById("public-date").value = todayOffset(-1);
  const [region, modelInfo] = await Promise.all([fetchJson("/api/map/region"), fetchJson("/api/model/info")]);
  state.region = region;
  renderModelInfo(modelInfo);
  await loadTestAssets();
  initMap(region);
}

function initMap(region) {
  const map = new maplibregl.Map({
    container: "map",
    style: basemapStyles.satellite,
    center: region.center_wgs84,
    zoom: 8.1,
    pitch: 45,
    bearing: -12,
    attributionControl: true
  });

  map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");
  map.addControl(new maplibregl.ScaleControl({ maxWidth: 120, unit: "metric" }));

  map.on("load", async () => {
    map.fitBounds(
      [
        [region.bounds_wgs84[0], region.bounds_wgs84[1]],
        [region.bounds_wgs84[2], region.bounds_wgs84[3]]
      ],
      { padding: 48, duration: 1000 }
    );
    await restoreOperationalLayers();
    wireUi();
    bindMapInteractions();
    setStatus("Sẵn sàng", "idle");
  });

  state.map = map;
}

async function restoreOperationalLayers() {
  await loadHistoricalPoints();
  applyPublicLayer();

  if (state.activePrediction) {
    await renderPredictionResult(state.activePrediction, false);
  }
  if (state.pointInspection) {
    renderInspectPoint(state.pointInspection, false);
  }
}

function replaceBasemap(styleKey) {
  const map = state.map;
  map.setStyle(basemapStyles[styleKey]);
  map.once("style.load", async () => {
    bindMapInteractions();
    await restoreOperationalLayers();
  });
}

function buildPublicTileUrl(config, dateStr) {
  return `https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/${config.layerId}/default/${dateStr}/${config.tileMatrixSet}/{z}/{y}/{x}.${config.extension}`;
}

function applyPublicLayer() {
  const map = state.map;
  const layerKey = document.getElementById("public-layer-select").value;
  const dateStr = document.getElementById("public-date").value || todayOffset(-1);
  const opacity = Number(document.getElementById("public-opacity").value || 65) / 100;

  if (map.getLayer(LAYER_IDS.publicRaster)) {
    map.removeLayer(LAYER_IDS.publicRaster);
  }
  if (map.getSource("public-raster-source")) {
    map.removeSource("public-raster-source");
  }

  const config = publicLayers[layerKey];
  if (!config) {
    return;
  }

  map.addSource("public-raster-source", {
    type: "raster",
    tiles: [buildPublicTileUrl(config, dateStr)],
    tileSize: 256,
    attribution: config.attribution
  });

  map.addLayer({
    id: LAYER_IDS.publicRaster,
    type: "raster",
    source: "public-raster-source",
    paint: { "raster-opacity": opacity }
  });
}

async function loadHistoricalPoints() {
  const map = state.map;
  const geojson = await fetchJson("/api/layers/historical-landslides");

  if (map.getLayer(LAYER_IDS.landslides)) {
    map.removeLayer(LAYER_IDS.landslides);
  }
  if (map.getSource("landslides")) {
    map.removeSource("landslides");
  }

  map.addSource("landslides", { type: "geojson", data: geojson });
  map.addLayer({
    id: LAYER_IDS.landslides,
    type: "circle",
    source: "landslides",
    paint: {
      "circle-radius": 4.5,
      "circle-color": "#ffcc00",
      "circle-stroke-color": "#651b00",
      "circle-stroke-width": 1.2,
      "circle-opacity": state.pointsVisible ? 0.9 : 0
    }
  });
}

function bindMapInteractions() {
  const map = state.map;
  if (state.popupBound) {
    return;
  }

  map.on("mousemove", (e) => {
    document.getElementById("cursor-readout").textContent = `Con trỏ: ${e.lngLat.lng.toFixed(6)}, ${e.lngLat.lat.toFixed(6)}`;

    if (state.drawMode && state.drawStart) {
      updateUserAoiSource(state.drawStart, [e.lngLat.lng, e.lngLat.lat]);
    }
  });

  map.on("click", LAYER_IDS.landslides, (e) => {
    const c = e.features[0].geometry.coordinates.slice();
    new maplibregl.Popup()
      .setLngLat(c)
      .setHTML("<strong>Điểm đối chiếu</strong><br/>Lớp dữ liệu gốc không được công bố trong bản demo.")
      .addTo(map);
  });

  map.on("click", LAYER_IDS.warningFill, (e) => {
    const p = e.features[0].properties;
    new maplibregl.Popup()
      .setLngLat(e.lngLat)
      .setHTML(`<strong>Cảnh báo ${p.severity}</strong><br/>Diện tích: ${p.area_km2} km²`)
      .addTo(map);
  });

  map.on("click", async (e) => {
    if (state.drawMode) {
      if (!state.drawStart) {
        state.drawStart = [e.lngLat.lng, e.lngLat.lat];
        updateUserAoiSource(state.drawStart, state.drawStart);
        setStatus("Chọn góc thứ hai để chạy dự báo", "drawing");
        return;
      }

      const bounds = normalizeBounds(state.drawStart, [e.lngLat.lng, e.lngLat.lat]);
      state.drawStart = null;
      state.drawMode = false;
      map.getCanvasContainer().classList.remove("drawing");
      setStatus("Đang chạy dự báo AOI", "busy");
      try {
        await predictBBox(bounds, "AOI người dùng");
      } catch (err) {
        handleUiError(err);
      }
      return;
    }

    const hitInteractive = map.queryRenderedFeatures(e.point, {
      layers: [LAYER_IDS.warningFill, LAYER_IDS.landslides, LAYER_IDS.inspectPoint].filter((id) => map.getLayer(id))
    });
    if (hitInteractive.length > 0) {
      return;
    }

    setStatus("Đang nhận diện điểm trên bản đồ", "busy");
    try {
      await inspectMapPoint(e.lngLat.lng, e.lngLat.lat, true);
      setStatus("Đã cập nhật điểm đang xem", "idle");
    } catch (err) {
      handleUiError(err);
    }
  });

  state.popupBound = true;
}

function normalizeBounds(a, b) {
  return {
    min_lng: Math.min(a[0], b[0]),
    min_lat: Math.min(a[1], b[1]),
    max_lng: Math.max(a[0], b[0]),
    max_lat: Math.max(a[1], b[1])
  };
}

function boundsToGeoJson(bounds) {
  return {
    type: "FeatureCollection",
    features: [
      {
        type: "Feature",
        properties: {},
        geometry: {
          type: "Polygon",
          coordinates: [[
            [bounds.min_lng, bounds.min_lat],
            [bounds.max_lng, bounds.min_lat],
            [bounds.max_lng, bounds.max_lat],
            [bounds.min_lng, bounds.max_lat],
            [bounds.min_lng, bounds.min_lat]
          ]]
        }
      }
    ]
  };
}

function updateUserAoiSource(start, end) {
  const map = state.map;
  const bounds = normalizeBounds(start, end);
  const data = boundsToGeoJson(bounds);

  if (!map.getSource("user-aoi")) {
    map.addSource("user-aoi", { type: "geojson", data });
    map.addLayer({
      id: LAYER_IDS.bboxFill,
      type: "fill",
      source: "user-aoi",
      paint: { "fill-color": "#00b4d8", "fill-opacity": 0.08 }
    });
    map.addLayer({
      id: LAYER_IDS.bboxOutline,
      type: "line",
      source: "user-aoi",
      paint: { "line-color": "#0077b6", "line-width": 2.1, "line-dasharray": [2, 2] }
    });
  } else {
    map.getSource("user-aoi").setData(data);
  }
}

function clearPredictionLayers() {
  const map = state.map;
  [
    [LAYER_IDS.warningFill, "warning-polygons"],
    [LAYER_IDS.warningOutline, "warning-polygons"],
    [LAYER_IDS.overlay, "prediction-overlay"],
    [LAYER_IDS.bboxFill, "user-aoi"],
    [LAYER_IDS.bboxOutline, "user-aoi"]
  ].forEach(([layerId]) => {
    if (map.getLayer(layerId)) {
      map.removeLayer(layerId);
    }
  });

  ["warning-polygons", "prediction-overlay", "user-aoi"].forEach((sourceId) => {
    if (map.getSource(sourceId)) {
      map.removeSource(sourceId);
    }
  });
}

function ensureInspectPointSource(payload) {
  const map = state.map;
  const data = {
    type: "FeatureCollection",
    features: [
      {
        type: "Feature",
        properties: {},
        geometry: {
          type: "Point",
          coordinates: [payload.lng, payload.lat]
        }
      }
    ]
  };

  if (!map.getSource("inspect-point")) {
    map.addSource("inspect-point", { type: "geojson", data });
    map.addLayer({
      id: LAYER_IDS.inspectPoint,
      type: "circle",
      source: "inspect-point",
      paint: {
        "circle-radius": 7,
        "circle-color": "#005f73",
        "circle-stroke-color": "#ffffff",
        "circle-stroke-width": 2
      }
    });
  } else {
    map.getSource("inspect-point").setData(data);
  }
}

function renderInspectPoint(payload, popup = true) {
  state.pointInspection = payload;
  ensureInspectPointSource(payload);
  renderPointSummary(payload);

  if (popup) {
    new maplibregl.Popup()
      .setLngLat([payload.lng, payload.lat])
      .setHTML(
        `<strong>${prettyRiskClass(payload.risk_class)}</strong><br/>` +
          `Lng/Lat: ${payload.lng.toFixed(6)}, ${payload.lat.toFixed(6)}<br/>` +
          `Xác suất: ${payload.probability.toFixed(4)}`
      )
      .addTo(state.map);
  }
}

async function inspectMapPoint(lng, lat, popup = true) {
  const result = await fetchJson(`/api/inspect/point?lng=${lng}&lat=${lat}`);
  renderInspectPoint(result, popup);
}

async function renderPredictionResult(result, fitBoundsToResult = true) {
  const map = state.map;
  clearPredictionLayers();

  const coords = [
    [result.bounds_wgs84[0], result.bounds_wgs84[3]],
    [result.bounds_wgs84[2], result.bounds_wgs84[3]],
    [result.bounds_wgs84[2], result.bounds_wgs84[1]],
    [result.bounds_wgs84[0], result.bounds_wgs84[1]]
  ];

  const aoiGeojson = boundsToGeoJson({
    min_lng: result.bounds_wgs84[0],
    min_lat: result.bounds_wgs84[1],
    max_lng: result.bounds_wgs84[2],
    max_lat: result.bounds_wgs84[3]
  });

  map.addSource("user-aoi", { type: "geojson", data: aoiGeojson });
  map.addLayer({
    id: LAYER_IDS.bboxFill,
    type: "fill",
    source: "user-aoi",
    paint: { "fill-color": "#00b4d8", "fill-opacity": 0.05 }
  });
  map.addLayer({
    id: LAYER_IDS.bboxOutline,
    type: "line",
    source: "user-aoi",
    paint: { "line-color": "#0077b6", "line-width": 2.1, "line-dasharray": [2, 2] }
  });

  map.addSource("prediction-overlay", {
    type: "image",
    url: result.overlay_url,
    coordinates: coords
  });
  map.addLayer({
    id: LAYER_IDS.overlay,
    type: "raster",
    source: "prediction-overlay",
    paint: { "raster-opacity": 0.72 }
  });

  const warnings = await fetchJson(result.warning_geojson_url);
  map.addSource("warning-polygons", { type: "geojson", data: warnings });
  map.addLayer({
    id: LAYER_IDS.warningFill,
    type: "fill",
    source: "warning-polygons",
    paint: {
      "fill-color": ["match", ["get", "severity"], "very_high", "#7f0000", "#d7301f"],
      "fill-opacity": 0.24
    }
  });
  map.addLayer({
    id: LAYER_IDS.warningOutline,
    type: "line",
    source: "warning-polygons",
    paint: {
      "line-color": ["match", ["get", "severity"], "very_high", "#7f0000", "#d7301f"],
      "line-width": 1.4
    }
  });

  renderPredictionCard(result.stats, result.threshold);
  renderPredictionMeta(result, result.label);
  renderClassAreas(result.stats);
  renderOutputLinks(result);

  if (fitBoundsToResult) {
    map.fitBounds(
      [
        [result.bounds_wgs84[0], result.bounds_wgs84[1]],
        [result.bounds_wgs84[2], result.bounds_wgs84[3]]
      ],
      { padding: 90, duration: 700 }
    );
  }
}

async function loadDemoPrediction() {
  setStatus("Đang chạy dự báo AOI mẫu", "busy");
  const result = await fetchJson("/api/demo/prediction");
  state.activePrediction = result;
  await renderPredictionResult(result, true);
  setStatus("Đã cập nhật kết quả AOI mẫu", "idle");
}

async function predictBBox(bounds, label) {
  const payload = { ...bounds, max_pixels: 512, label: slugifyLabel(label) };
  const result = await fetchJson("/api/predict/bbox", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  result.label = label;
  state.activePrediction = result;
  await renderPredictionResult(result, false);
  setStatus("Đã cập nhật dự báo AOI", "idle");
}

function slugifyLabel(label) {
  return (
    label
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "") || "user_aoi"
  );
}

function toggleHistoricalPoints() {
  const map = state.map;
  if (!map.getLayer(LAYER_IDS.landslides)) {
    return;
  }
  state.pointsVisible = !state.pointsVisible;
  map.setPaintProperty(LAYER_IDS.landslides, "circle-opacity", state.pointsVisible ? 0.9 : 0);
}

function resetView() {
  const region = state.region;
  state.map.fitBounds(
    [
      [region.bounds_wgs84[0], region.bounds_wgs84[1]],
      [region.bounds_wgs84[2], region.bounds_wgs84[3]]
    ],
    { padding: 48, duration: 900 }
  );
}

function startDrawMode() {
  state.drawMode = !state.drawMode;
  state.drawStart = null;
  const canvas = state.map.getCanvasContainer();

  if (state.drawMode) {
    canvas.classList.add("drawing");
    setStatus("Chế độ vẽ AOI đang bật", "drawing");
  } else {
    canvas.classList.remove("drawing");
    setStatus("Đã tắt chế độ vẽ AOI", "idle");
  }
}

async function predictCurrentViewport() {
  const b = state.map.getBounds();
  setStatus("Đang chạy dự báo theo khung nhìn", "busy");
  await predictBBox(
    {
      min_lng: b.getWest(),
      min_lat: b.getSouth(),
      max_lng: b.getEast(),
      max_lat: b.getNorth()
    },
    "Khung nhìn hiện tại"
  );
}

function clearCurrentPrediction() {
  state.activePrediction = null;
  state.drawStart = null;
  clearPredictionLayers();
  clearPredictionPanels();
  setStatus("Đã xóa kết quả hiện tại", "idle");
}

function wireUi() {
  if (wireUi.done) {
    return;
  }
  wireUi.done = true;

  document.getElementById("btn-demo").addEventListener("click", () => loadDemoPrediction().catch(handleUiError));
  document.getElementById("btn-draw").addEventListener("click", startDrawMode);
  document.getElementById("btn-viewport").addEventListener("click", () => predictCurrentViewport().catch(handleUiError));
  document.getElementById("btn-clear").addEventListener("click", clearCurrentPrediction);
  document.getElementById("btn-points").addEventListener("click", toggleHistoricalPoints);
  document.getElementById("btn-reset").addEventListener("click", resetView);
  document.getElementById("basemap-select").addEventListener("change", (e) => replaceBasemap(e.target.value));
  document.getElementById("btn-apply-public").addEventListener("click", applyPublicLayer);
  document.getElementById("btn-upload-asset").addEventListener("click", () => uploadTestAsset().catch(handleUiError));
}

function handleUiError(err) {
  console.error(err);
  setStatus("Có lỗi khi xử lý yêu cầu", "error");
}

loadBootstrap().catch((err) => {
  console.error(err);
  setStatus("Không tải được dữ liệu khởi tạo", "error");
  setHtml("prediction-card", metricCard("Lỗi", "Không tải được dữ liệu khởi tạo"));
});
