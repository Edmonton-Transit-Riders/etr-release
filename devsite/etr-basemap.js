// ETR basemap: OpenFreeMap `positron` recoloured per layer id into the ETR
// palette, with a Day | Night control. COPIED from the fleet dashboard
// (~/docker/web/ttdash/app/index.html, "Basemap skins"), which is the
// reference; the configurator has the same table in src/lib/etr-basemap.ts.
// Change all three together.
//
// build.py inlines this file into the overview page. Usage:
//   ETRBasemap.attach(map, { storageKey: "ttdev-skin", initial: "day" })
// The map should start on ETRBasemap.placeholder(skin) so the first paint is
// the right land colour; DOM markers survive the style swap untouched.
(function () {
  var BASE_STYLE = "https://tiles.openfreemap.org/styles/positron";
  var GLYPHS = "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf";
  var SKINS = {
    night: {
      land: "#161c3d", hidden: ["highway-shield-non-us", "highway-shield-us-interstate", "road_shield_us"],
      paint: {
        "background": { "background-color": "#161c3d" },
        "park": { "fill-color": "#14293a" },
        "landcover_wood": { "fill-color": "#152a3a" },
        "landuse_residential": { "fill-color": "#1a2145" },
        "landcover_ice_shelf|landcover_glacier": { "fill-color": "#1c2349" },
        "water": { "fill-color": "#0b1029" },
        "waterway": { "line-color": "#0b1029" },
        "building": { "fill-color": "#1e2650", "fill-outline-color": "#262f5e" },
        "road_area_pier": { "fill-color": "#161c3d" }, "road_pier": { "line-color": "#161c3d" },
        "aeroway-area": { "fill-color": "#1b2147" },
        "aeroway-taxiway|aeroway-runway-casing": { "line-color": "#283060" },
        "aeroway-runway": { "line-color": "#2d3668" },
        "highway_path": { "line-color": "#232a55" },
        "highway_minor": { "line-color": "#262e5c" },
        "highway_major_casing|highway_major_subtle|highway_motorway_subtle": { "line-color": "#2c356a" },
        "highway_major_inner": { "line-color": "#353f7a" },
        "highway_motorway_casing|highway_motorway_bridge_casing|tunnel_motorway_casing": { "line-color": "#3b4586" },
        "highway_motorway_inner|highway_motorway_bridge_inner|tunnel_motorway_inner": { "line-color": "#47519a" },
        "railway_transit": { "line-color": "#4a6bd6" }, "railway_transit_dashline": { "line-color": "#161c3d" },
        "railway|railway_service": { "line-color": "#323a6c" }, "railway_dashline|railway_service_dashline": { "line-color": "#161c3d" },
        "boundary_3|boundary_2|boundary_disputed": { "line-color": "#3d4680" },
        "waterway_line_label|water_name_point_label|water_name_line_label": { "text-color": "#6f8fe6", "text-halo-color": "rgba(11,16,41,.85)" },
        "highway-name-path|highway-name-minor|highway-name-major": { "text-color": "#7d84a8", "text-halo-color": "#161c3d" },
        "airport|label_other|label_state": { "text-color": "#8b91ad", "text-halo-color": "#0e1020" },
        "label_village|label_town|label_country_3|label_country_2|label_country_1": { "text-color": "#c5cbef", "text-halo-color": "#0e1020" },
        "label_city|label_city_capital": { "text-color": "#eef0f8", "text-halo-color": "#0e1020" }
      }
    },
    day: {
      land: "#f2f3f7", hidden: [],
      paint: {
        "background|road_area_pier": { "background-color": "#f2f3f7", "fill-color": "#f2f3f7" },
        "road_pier": { "line-color": "#f2f3f7" },
        "landuse_residential": { "fill-color": "#eaebf2" },
        "park|landcover_wood": { "fill-color": "#e1eae3" },
        "water": { "fill-color": "#c6d2ee" },
        "waterway": { "line-color": "#b9c7ea" },
        "railway_transit": { "line-color": "#2346c8" }, "railway_transit_dashline": { "line-color": "#f2f3f7" },
        "waterway_line_label|water_name_point_label|water_name_line_label": { "text-color": "#27368f" },
        "label_other|label_state": { "text-color": "#4a5280" },
        "label_village|label_town": { "text-color": "#27368f" },
        "label_city|label_city_capital": { "text-color": "#1b2668" }
      }
    }
  };

  function skinned(style, name) {
    var s = JSON.parse(JSON.stringify(style)), sk = SKINS[name], byId = {};
    Object.keys(sk.paint).forEach(function (ids) {
      ids.split("|").forEach(function (id) { byId[id] = sk.paint[ids]; });
    });
    s.layers.forEach(function (l) {
      var p = byId[l.id];
      // Symbol layers are typed "symbol" but their paint is text-*/icon-*.
      var prefixes = l.type === "symbol" ? ["text-", "icon-"] : [l.type + "-"];
      if (p) Object.keys(p).forEach(function (k) {
        if (prefixes.some(function (x) { return k.indexOf(x) === 0; })) (l.paint = l.paint || {})[k] = p[k];
      });
      if (sk.hidden.indexOf(l.id) >= 0) (l.layout = l.layout || {}).visibility = "none";
    });
    return s;
  }

  function placeholder(name) {
    return { version: 8, glyphs: GLYPHS, sources: {},
      layers: [{ id: "background", type: "background", paint: { "background-color": SKINS[name].land } }] };
  }

  function initialSkin(storageKey, fallback) {
    try { var v = localStorage.getItem(storageKey); if (SKINS[v]) return v; } catch (e) {}
    return SKINS[fallback] ? fallback : "day";
  }

  function attach(map, opts) {
    var key = opts.storageKey, skin = initialSkin(key, opts.initial), base = null;
    var el = document.createElement("div");
    el.className = "maplibregl-ctrl maplibregl-ctrl-group etr-skin-ctrl";
    el.innerHTML = Object.keys(SKINS).map(function (k) {
      return '<button type="button" class="etr-skin-btn" data-skin="' + k + '" aria-pressed="' + (k === skin) + '">' +
        k.charAt(0).toUpperCase() + k.slice(1) + "</button>";
    }).join("");
    function set(name) {
      skin = name;
      try { localStorage.setItem(key, name); } catch (e) {}
      el.querySelectorAll(".etr-skin-btn").forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.skin === name); });
      var go = function () { if (skin === name) map.setStyle(skinned(base, name), { diff: false }); };
      if (base) return go();
      fetch(BASE_STYLE).then(function (r) { return r.json(); })
        .then(function (j) { base = j; go(); })
        .catch(function (e) { console.warn("basemap style failed; keeping the plain background", e); });
    }
    el.addEventListener("click", function (e) {
      var b = e.target.closest(".etr-skin-btn");
      if (b && b.dataset.skin !== skin) set(b.dataset.skin);
    });
    map.addControl({ onAdd: function () { return el; }, onRemove: function () { el.remove(); } }, opts.position || "top-left");
    set(skin);
    return { get skin() { return skin; } };
  }

  window.ETRBasemap = { SKINS: SKINS, skinned: skinned, placeholder: placeholder, initialSkin: initialSkin, attach: attach };
})();
