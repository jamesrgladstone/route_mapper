#!/usr/bin/env python3
"""Interactive GPX route map with mandatory, optional, forbidden and elevation layers.

Folders beside this script: mandatory/, optional/, forbidden/, output/.
Install: pip install folium gpxpy
Run: python create_ride_planner_map_with_elevation.py

Edit ROUTE_SEQUENCE below to set the actual riding order for the profile.
"""
from pathlib import Path
from copy import deepcopy
import json
import math
import re
import webbrowser

import folium
import gpxpy
from branca.element import Element

BASE_DIR = Path(__file__).resolve().parent
MANDATORY_DIR = BASE_DIR / "mandatory"
OPTIONAL_DIR = BASE_DIR / "optional"
FORBIDDEN_DIR = BASE_DIR / "forbidden"
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_FILE = OUTPUT_DIR / "ride_planner_map.html"
SEQUENCE_FILE = BASE_DIR / "route_sequence.json"

MANDATORY_COLOR = "#2563eb"
OPTIONAL_COLOR = "#8b5cf6"
FORBIDDEN_COLOR = "#dc2626"


def load_route_sequence():
    """Load multiple named map outputs and their ordered route selections."""
    default_data = [
        {
            "output": "full_route",
            "routes": [
                {"name": "RTSK27_mandatory_1.gpx", "mandatory/optional": "mandatory"},
                {"name": "RTSK2027_Optional_1.gpx", "mandatory/optional": "optional"},
                {"name": "RTSK27_mandatory_2.gpx", "mandatory/optional": "mandatory"}
            ]
        },
        {
            "output": "route_without_optional",
            "routes": [
                {"name": "RTSK27_mandatory_1.gpx", "mandatory/optional": "mandatory"},
                {"name": "RTSK27_mandatory_2.gpx", "mandatory/optional": "mandatory"}
            ]
        }
    ]

    if SEQUENCE_FILE.exists():
        try:
            with SEQUENCE_FILE.open("r", encoding="utf-8-sig") as f:
                data = json.load(f)

            outputs = []
            for output_item in data:
                output_name = str(output_item.get("output", "")).strip()
                routes = []
                for route in output_item.get("routes", []):
                    name = str(route.get("name", "")).strip()
                    category = str(route.get("mandatory/optional", "")).strip().lower()
                    if name and category in {"mandatory", "optional"}:
                        routes.append((category, name))
                if output_name and routes:
                    outputs.append((output_name, routes))

            if outputs:
                return outputs
            print(f"Warning: {SEQUENCE_FILE.name} contains no valid map outputs.")
        except Exception as exc:
            print(f"Warning: Could not parse {SEQUENCE_FILE.name}: {exc}")

    print(f"Creating template sequence file: {SEQUENCE_FILE.name}")
    try:
        with SEQUENCE_FILE.open("w", encoding="utf-8", newline="") as f:
            json.dump(default_data, f, indent=4, ensure_ascii=False)
        print(f"Created template sequence JSON: {SEQUENCE_FILE.name}")
    except Exception as exc:
        print(f"Could not write template JSON file: {exc}")

    return [
        (item["output"], [
            (route["mandatory/optional"], route["name"])
            for route in item["routes"]
        ])
        for item in default_data
    ]


ROUTE_OUTPUTS = load_route_sequence()

# If consecutive GPX sections are farther apart than this, break the profile
# line instead of drawing a misleading straight connection.
PROFILE_JOIN_TOLERANCE_METRES = 100
MAP_HEIGHT = "68vh"


def natural_sort_key(value):
    return [int(p) if p.isdigit() else p.casefold()
            for p in re.split(r"(\d+)", str(value))]


def haversine_m(a, b):
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = (math.sin(dlat / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2)
    return 2 * 6371000 * math.asin(math.sqrt(h))


def read_gpx(path):
    with path.open("r", encoding="utf-8-sig") as f:
        gpx = gpxpy.parse(f)
    paths = []
    for track in gpx.tracks:
        for segment in track.segments:
            pts = [(p.latitude, p.longitude, p.elevation)
                   for p in segment.points
                   if p.latitude is not None and p.longitude is not None]
            if len(pts) >= 2:
                paths.append(pts)
    for route in gpx.routes:
        pts = [(p.latitude, p.longitude, p.elevation)
               for p in route.points
               if p.latitude is not None and p.longitude is not None]
        if len(pts) >= 2:
            paths.append(pts)
    return paths


def path_stats(paths):
    distance, ascent, complete, coords = 0.0, 0.0, True, []
    for pts in paths:
        coords.extend((p[0], p[1]) for p in pts)
        for a, b in zip(pts, pts[1:]):
            distance += haversine_m(a, b)
        if any(p[2] is None for p in pts):
            complete = False
        else:
            ascent += sum(max(0, b[2] - a[2]) for a, b in zip(pts, pts[1:]))
    return distance, ascent if complete else None, coords


def load_gpx_folder(folder):
    loaded = []
    for path in sorted(folder.glob("*.gpx"), key=lambda p: natural_sort_key(p.name)):
        try:
            paths = read_gpx(path)
            if not paths:
                print(f"Skipped (no usable track points): {path.name}")
                continue
            distance, ascent, coords = path_stats(paths)
            loaded.append({
                "name": path.stem, "file": path.name, "paths": paths,
                "distance_m": distance, "ascent_m": ascent,
                "coordinates": coords,
            })
            print(f"Loaded {folder.name}: {path.name}")
        except Exception as exc:
            print(f"Could not read {path.name}: {exc}")
    return loaded


def add_geojson_lines(geometry, target):
    """Append each GeoJSON LineString as its own [(lat, lon), ...] path."""
    if not geometry:
        return
    kind, coords = geometry.get("type"), geometry.get("coordinates", [])

    def add_line(line):
        pts = [(float(c[1]), float(c[0])) for c in line if len(c) >= 2]
        if len(pts) >= 2:
            target.append(pts)

    if kind == "LineString":
        add_line(coords)
    elif kind == "MultiLineString":
        for line in coords:
            add_line(line)
    elif kind == "GeometryCollection":
        for child in geometry.get("geometries", []):
            add_geojson_lines(child, target)


def load_forbidden(folder):
    loaded = []
    for path in sorted(folder.iterdir(), key=lambda p: natural_sort_key(p.name)):
        if not path.is_file() or path.suffix.lower() not in {".gpx", ".geojson", ".json"}:
            continue
        try:
            layer = folium.FeatureGroup(name=f"Forbidden: {path.stem}", show=True)
            coords_all = []
            if path.suffix.lower() == ".gpx":
                for line in read_gpx(path):
                    coords = [(p[0], p[1]) for p in line]
                    coords_all.extend(coords)
                    folium.PolyLine(coords, color=FORBIDDEN_COLOR, weight=4,
                                    opacity=0.9, tooltip=f"Forbidden: {path.stem}").add_to(layer)
            else:
                with path.open("r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                if data.get("type") == "FeatureCollection":
                    features = data.get("features", [])
                elif data.get("type") == "Feature":
                    features = [data]
                else:
                    features = [{"geometry": data}]
                for feature in features:
                    lines = []
                    add_geojson_lines(feature.get("geometry"), lines)
                    for coords in lines:
                        coords_all.extend(coords)
                        folium.PolyLine(coords, color=FORBIDDEN_COLOR, weight=4,
                                        opacity=0.9, tooltip=f"Forbidden: {path.stem}").add_to(layer)
            if coords_all:
                loaded.append({"name": path.stem, "layer": layer, "coordinates": coords_all})
                print(f"Loaded forbidden roads: {path.name}")
            else:
                print(f"Skipped (no line geometry): {path.name}")
        except Exception as exc:
            print(f"Could not read forbidden file {path.name}: {exc}")
    return loaded


def make_sequence(route_definitions, mandatory, optional):
    """Resolve one output's route definitions to loaded GPX data."""
    lookup = {("mandatory", x["file"]): x for x in mandatory}
    lookup.update({("optional", x["file"]): x for x in optional})

    sequence, missing = [], []
    for category, filename in route_definitions:
        key = (category.lower(), filename)
        if key in lookup:
            sequence.append((category.lower(), lookup[key]))
        else:
            missing.append(f"{category}: {filename}")

    if missing:
        print("\\nWARNING - ROUTE_SEQUENCE files not found:")
        for name in missing:
            print("  ", name)
        print("Check exact filenames, including punctuation and accents.\\n")
    return sequence



def build_profile(sequence):
    xs, ys, hovers, coords = [], [], [], []
    cumulative = 0.0
    previous_end = None
    gaps, missing = [], []

    for category, item in sequence:
        paths = item["paths"]
        first = paths[0][0]

        if previous_end is not None:
            gap = haversine_m(previous_end, first)
            if gap > PROFILE_JOIN_TOLERANCE_METRES:
                xs.append(None)
                ys.append(None)
                hovers.append(None)
                coords.append(None)
                gaps.append((item["file"], gap))

        if any(p[2] is None for line in paths for p in line):
            missing.append(item["file"])

        for path_index, pts in enumerate(paths):
            if path_index:
                xs.append(None)
                ys.append(None)
                hovers.append(None)
                coords.append(None)

            for i, point in enumerate(pts):
                if i:
                    cumulative += haversine_m(pts[i - 1], point) / 1000

                xs.append(round(cumulative, 3))
                ys.append(point[2])
                hovers.append(
                    f"{category.title()}: {item['file']}"
                    f"<br>Distance: {cumulative:.2f} km"
                    f"<br>Elevation: "
                    f"{point[2]:.0f} m" if point[2] is not None else
                    f"{category.title()}: {item['file']}"
                    f"<br>Distance: {cumulative:.2f} km"
                    f"<br>Elevation: Unavailable"
                )
                coords.append([point[0], point[1]])

        previous_end = paths[-1][-1]

    return xs, ys, hovers, cumulative, missing, gaps, coords




def add_elevation_profile(root, sequence, map_name):
    if not sequence:
        root.html.add_child(Element("""
        <div style="padding:16px;font:14px Arial">
          <b>Elevation profile</b><br>
          No route files are included in the profile sequence. Check
          ROUTE_SEQUENCE near the top of the script.
        </div>"""))
        return

    xs, ys, hovers, total_km, missing, gaps, coords = build_profile(sequence)

    notes = []
    if missing:
        notes.append("Missing elevation: " + ", ".join(missing))
    if gaps:
        notes.append("Profile breaks at route gaps: " + ", ".join(
            f"{name} ({gap:.0f} m)" for name, gap in gaps))
    if not notes:
        notes.append("Elevation is available for all selected route segments.")

    note = " ".join(notes).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    # Build separate fill and line traces for each individual route section.
    fill_traces = []
    line_traces = []

    current_x = []
    current_y = []
    current_coords = []
    current_key = None

    def save_section():
        if not current_x:
            return

        category = current_key.split(":", 1)[0]
        color = MANDATORY_COLOR if category == "Mandatory" else OPTIONAL_COLOR
        fill_color = (
            "rgba(37,99,235,0.10)"
            if category == "Mandatory"
            else "rgba(139,92,246,0.10)"
        )

        fill_traces.append({
            "x": current_x.copy(),
            "y": current_y.copy(),
            "type": "scatter",
            "mode": "lines",
            "connectgaps": False,
            "line": {"color": color, "width": 0},
            "fill": "tozeroy",
            "fillcolor": fill_color,
            "hoverinfo": "skip",
            "showlegend": False
        })

        line_traces.append({
            "x": current_x.copy(),
            "y": current_y.copy(),
            "customdata": current_coords.copy(),
            "type": "scatter",
            "mode": "lines",
            "connectgaps": False,
            "line": {"color": color, "width": 2.5},
            "showlegend": False
        })

    for x, y, hover, coord in zip(xs, ys, hovers, coords):
        key = hover.split("<br>", 1)[0] if hover else None

        if key != current_key:
            save_section()
            current_x = []
            current_y = []
            current_coords = []
            current_key = key

        if key is not None:
            current_x.append(x)
            current_y.append(y)
            current_coords.append(coord)

    save_section()

    # Draw all fills first, then all elevation lines on top.
    traces = fill_traces + line_traces

    html = f"""
    <section style="box-sizing:border-box;width:100%;padding:12px 18px 20px;
                    background:#fff;font-family:Arial,sans-serif;">
      <div style="font-size:17px;font-weight:bold;margin-bottom:3px;">
        Combined route elevation profile
      </div>
      <div style="font-size:12px;color:#555;margin-bottom:4px;">
        Profile distance: {total_km:.1f} km
        &nbsp; | &nbsp;
        <span style="color:{MANDATORY_COLOR};font-weight:bold;">Mandatory</span>
        &nbsp; | &nbsp;
        <span style="color:{OPTIONAL_COLOR};font-weight:bold;">Optional</span>
      </div>
      <div id="elevation-profile" style="width:100%;height:125px;"></div>
      <div style="font-size:11px;color:#666;margin-top:3px;">{note}</div>
    </section>

    <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
    <script>
    (function() {{
      const traces = {json.dumps(traces, ensure_ascii=False)};
      const mapName = {json.dumps(map_name)};

      const layout = {{
        margin: {{l: 58, r: 22, t: 8, b: 48}},
        paper_bgcolor: "#fff",
        plot_bgcolor: "#fff",
        showlegend: false,
        hovermode: "closest",
        xaxis: {{
          title: "Cumulative distance (km)",
          gridcolor: "#e5e7eb"
        }},
        yaxis: {{
          title: "Elevation (m)",
          gridcolor: "#e5e7eb",
          dtick: 200
        }}
      }};

      Plotly.newPlot(
        "elevation-profile",
        traces,
        layout,
        {{responsive:true, displaylogo:false}}
      ).then(function(gd) {{

        let positionMarker = null;
        let markerAdded = false;

        gd.on("plotly_hover", function(eventData) {{
          const point = eventData.points[0];

          // Only respond to elevation line traces.
          if (point.curveNumber >= traces.length) return;

          // Look up the Folium map when the mouse moves.
          const map = window[mapName];

          if (!map) {{
            console.error("Folium map not available:", mapName);
            return;
          }}

          const coord = point.customdata;

          if (!coord || coord.length !== 2) {{
            console.error("GPS coordinates missing:", point);
            return;
          }}

          if (!positionMarker) {{
            positionMarker = L.circleMarker(coord, {{
              radius: 6,
              color: "#111",
              weight: 2,
              fillColor: "#fff",
              fillOpacity: 1
            }});
          }} else {{
            positionMarker.setLatLng(coord);
          }}

          if (!markerAdded) {{
            positionMarker.addTo(map);
            markerAdded = true;
          }}
        }});

        gd.on("plotly_unhover", function() {{
          const map = window[mapName];

          if (markerAdded && map && positionMarker) {{
            map.removeLayer(positionMarker);
            markerAdded = false;
          }}
        }});

      }});


    }})();
    </script>
    """

    root.html.add_child(Element(html))



def km(m):
    return f"{m / 1000:,.1f} km"


def climbing(m):
    return "Unavailable" if m is None else f"{m:,.0f} m"



def add_stats_panel(root, mandatory, optional, sequence):
    md = sum(x["distance_m"] for x in mandatory)
    od = sum(x["distance_m"] for x in optional)
    ma = sum(x["ascent_m"] for x in mandatory) if mandatory and all(x["ascent_m"] is not None for x in mandatory) else None
    oa = sum(x["ascent_m"] for x in optional) if optional and all(x["ascent_m"] is not None for x in optional) else None
    ta = ma + oa if ma is not None and oa is not None else None

    rows = []
    for category, item in sequence:
        label = category.title()
        rows.append(
            f"<tr><td>{label}: {item['name']}</td>"
            f"<td style='text-align:right;padding-left:7px'>{km(item['distance_m'])}</td>"
            f"<td style='text-align:right;padding-left:7px'>{climbing(item['ascent_m'])}</td></tr>"
        )

    panel = f"""
    <div id="stats-panel" style="position:fixed;bottom:16px;left:16px;z-index:9999;
      background:white;padding:10px 12px;border:1px solid #888;border-radius:6px;
      max-width:500px;max-height:32vh;overflow:auto;
      box-shadow:0 1px 5px rgba(0,0,0,.3);font:11px/1.35 Arial,sans-serif;">

      <div onclick="toggleStatsPanel()"
        style="font-size:14px;font-weight:bold;cursor:pointer;
        display:flex;justify-content:space-between;align-items:center;">
        <span>Route statistics</span>
        <span id="stats-toggle" style="margin-left:20px;font-size:16px;">−</span>
      </div>

      <div id="stats-content">
        <table style="border-collapse:collapse;width:100%;margin-top:5px">
          <thead><tr><th style="text-align:left">Segment</th>
          <th style="text-align:right">Distance</th><th style="text-align:right">Climbing</th></tr></thead>
          <tbody>{''.join(rows)}</tbody>
        </table>
        <hr style="margin:6px 0">
        <div><b>Mandatory distance:</b> {km(md)}</div>
        <div><b>Optional distance:</b> {km(od)}</div>
        <div><b>Combined distance:</b> {km(md + od)}</div>
        <div><b>Mandatory climbing:</b> {climbing(ma)}</div>
        <div><b>Optional climbing:</b> {climbing(oa)}</div>
        <div><b>Combined climbing:</b> {climbing(ta)}</div>
        <div style="color:#555;margin-top:5px">Climbing is calculated from GPX elevations and may be affected by GPS noise. Forbidden roads are display-only.</div>
      </div>
    </div>

    <script>
    function toggleStatsPanel() {{
        var content = document.getElementById("stats-content");
        var toggle = document.getElementById("stats-toggle");

        if (content.style.display === "none") {{
            content.style.display = "block";
            toggle.textContent = "−";
        }} else {{
            content.style.display = "none";
            toggle.textContent = "+";
        }}
    }}
    </script>
    """
    root.html.add_child(Element(panel))




def main():
    for folder in (MANDATORY_DIR, OPTIONAL_DIR, FORBIDDEN_DIR, OUTPUT_DIR):
        folder.mkdir(parents=True, exist_ok=True)

    mandatory = load_gpx_folder(MANDATORY_DIR)
    optional = load_gpx_folder(OPTIONAL_DIR)
    forbidden = load_forbidden(FORBIDDEN_DIR)

    if not mandatory and not optional and not forbidden:
        raise SystemExit("No usable route geometry found in the input folders.")

    def safe_output_name(name):
        cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip())
        return cleaned.strip("._") or "route_map"

    generated_files = []

    for output_name, route_definitions in ROUTE_OUTPUTS:
        sequence = make_sequence(route_definitions, mandatory, optional)
        if not sequence:
            print(f"Skipping output '{output_name}': no usable routes were found.")
            continue

        selected_mandatory = [item for category, item in sequence if category == "mandatory"]
        selected_optional = [item for category, item in sequence if category == "optional"]

        all_coords = [p for _, item in sequence for p in item["coordinates"]]
        all_coords += [p for item in forbidden for p in item["coordinates"]]
        if not all_coords:
            print(f"Skipping output '{output_name}': no map coordinates found.")
            continue

        center = (
            sum(p[0] for p in all_coords) / len(all_coords),
            sum(p[1] for p in all_coords) / len(all_coords)
        )
        m = folium.Map(
            location=center, zoom_start=10, tiles=None,
            control_scale=True, width="100%", height=MAP_HEIGHT
        )

        folium.TileLayer(
            tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
            attr="Tiles &copy; Esri", name="Esri World Topographic",
            overlay=False, control=True, show=True
        ).add_to(m)

        for label, service in [
            ("Esri World Imagery", "World_Imagery"),
            ("Esri World Street Map", "World_Street_Map"),
        ]:
            folium.TileLayer(
                tiles=f"https://server.arcgisonline.com/ArcGIS/rest/services/{service}/MapServer/tile/{{z}}/{{y}}/{{x}}",
                attr="Tiles &copy; Esri", name=label,
                overlay=False, control=True, show=False
            ).add_to(m)

        folium.TileLayer(
            tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Elevation/World_Hillshade/MapServer/tile/{z}/{y}/{x}",
            attr="Tiles &copy; Esri", name="Esri World Hillshade",
            overlay=False, control=True, show=False
        ).add_to(m)

        mandatory_layer = folium.FeatureGroup(name="Mandatory routes (blue)", show=True)
        optional_layer = folium.FeatureGroup(name="Optional routes (purple)", show=True)

        for item in selected_mandatory:
            for line in item["paths"]:
                folium.PolyLine(
                    [(p[0], p[1]) for p in line],
                    color=MANDATORY_COLOR, weight=5, opacity=0.9,
                    tooltip=f"Mandatory: {item['name']}"
                ).add_to(mandatory_layer)

        for item in selected_optional:
            for line in item["paths"]:
                folium.PolyLine(
                    [(p[0], p[1]) for p in line],
                    color=OPTIONAL_COLOR, weight=5, opacity=0.9,
                    tooltip=f"Optional: {item['name']}"
                ).add_to(optional_layer)

        if selected_mandatory:
            mandatory_layer.add_to(m)
        if selected_optional:
            optional_layer.add_to(m)
        for item in forbidden:
            # A fresh layer instance is needed because each Folium map owns its layers.
            deepcopy(item["layer"]).add_to(m)

        folium.LayerControl(collapsed=True).add_to(m)
        lats = [p[0] for p in all_coords]
        lons = [p[1] for p in all_coords]
        m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]])

        print(f"\\nMap: {output_name}")
        for i, (category, item) in enumerate(sequence, 1):
            print(f"  {i}. {category}: {item['file']}")

        root = m.get_root()
        add_stats_panel(root, selected_mandatory, selected_optional, sequence)
        add_elevation_profile(root, sequence, m.get_name())

        output_file = OUTPUT_DIR / f"{safe_output_name(output_name)}.html"
        m.save(str(output_file))
        generated_files.append(output_file)
        print("Map saved to:", output_file)

    if not generated_files:
        raise SystemExit("No maps were generated. Check route_sequence.json.")

    print("\\nTo view in Termux, serve the output folder:")
    print(f"  cd {OUTPUT_DIR}")
    print("  python -m http.server 8000 --bind 127.0.0.1")
    print(f"Then open http://127.0.0.1:8000/{generated_files[0].name}")
    try:
        webbrowser.open(generated_files[0].resolve().as_uri())
    except Exception:
        pass


if __name__ == "__main__":
    main()
