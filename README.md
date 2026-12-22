# GPX Ride Planner Map

An interactive bicycle route-planning map generator. The script reads GPX files from mandatory and optional folders, overlays forbidden-road references, and creates **one or more HTML maps in a single run**.

Each map is configured independently in `route_sequence.json`. A map displays only the mandatory and optional routes listed in its own configuration. Its elevation profile and route statistics are also calculated from that map's selected routes.

## Features

- **Multiple map outputs:** generate several HTML maps from one script run.
- **Independent route selection:** each output map contains only the mandatory and optional routes listed in its own `routes` section.
- **Mandatory routes:** displayed in blue.
- **Optional routes:** displayed in purple.
- **Forbidden roads:** displayed in red on every output map. These are visual reference layers only; the script does not automatically reroute or exclude them.
- **Basemaps:** Esri World Topographic (default), World Imagery, World Street Map, and World Hillshade.
- **Elevation profile:** combines the selected route sections in the order defined for that output.
- **Map position marker:** hovering over the elevation profile places a marker at the corresponding point on the map.
- **Route statistics:** shows distance and climbing by selected section, plus mandatory, optional, and combined totals for that map. The statistics panel can be collapsed.
- **Automatic map framing:** each map is framed around its selected routes and the forbidden-road overlays.

## Folder structure

Keep the script and its input folders together:

```text
ride-planner/
├── create_ride_planner_map_multi_output.py
├── route_sequence.json
├── mandatory/
│   ├── mandatory_route_1.gpx
│   └── mandatory_route_2.gpx
├── optional/
│   ├── optional_connector_1.gpx
│   └── optional_connector_2.gpx
├── forbidden/
│   ├── road_or_area_to_avoid.gpx
│   └── other_forbidden_roads.geojson
└── output/
    ├── full_route.html
    └── mandatory_only.html
```

The script creates the `mandatory`, `optional`, `forbidden`, and `output` folders if they do not already exist.

- Put mandatory GPX files in `mandatory/`.
- Put optional GPX files in `optional/`.
- Put forbidden-road reference files in `forbidden/`.
- Generated HTML maps are saved in `output/`.

Forbidden-road files can be GPX, GeoJSON, or JSON containing GeoJSON geometry.

## Requirements and installation

- Python 3
- `folium`
- `gpxpy`

Install the required packages:

```bash
python -m pip install folium gpxpy
```

On systems where the Python command is `python3`:

```bash
python3 -m pip install folium gpxpy
```

`branca` is used by Folium and is normally installed as a dependency of Folium.

## Configure the output maps

The script reads `route_sequence.json` from the same directory as the Python file. The JSON file contains a list of output-map definitions. Each definition has:

- `output`: the name to use for the generated HTML file, without the `.html` extension.
- `routes`: the ordered list of route sections to include in that map.

Example:

```json
[
    {
        "output": "full_route",
        "routes": [
            {
                "name": "mandatory_route_1.gpx",
                "mandatory/optional": "mandatory"
            },
            {
                "name": "optional_connector_1.gpx",
                "mandatory/optional": "optional"
            },
            {
                "name": "mandatory_route_2.gpx",
                "mandatory/optional": "mandatory"
            }
        ]
    },
    {
        "output": "mandatory_only",
        "routes": [
            {
                "name": "mandatory_route_1.gpx",
                "mandatory/optional": "mandatory"
            },
            {
                "name": "mandatory_route_2.gpx",
                "mandatory/optional": "mandatory"
            }
        ]
    }
]
```

This configuration creates:

```text
output/full_route.html
output/mandatory_only.html
```

### Route entries

For each route entry:

- `name` must exactly match the GPX filename, including the `.gpx` extension, punctuation, spaces, and accents.
- `mandatory/optional` must be either `mandatory` or `optional`.
- Entries should be listed in the intended riding order.

The category tells the script which input folder to look in:

- `"mandatory"` matches a file in `mandatory/`.
- `"optional"` matches a file in `optional/`.

### Output names

The `output` value becomes the HTML filename. The script adds `.html` automatically. Characters other than letters, numbers, periods, underscores, and hyphens are converted to underscores.

For example, an output named `"route without optional"` is saved as:

```text
output/route_without_optional.html
```

### Selecting routes for each map

Each map is independent. A route can be included in more than one output, or omitted from some outputs.

Only routes listed in a particular output's `routes` section are drawn on that map. The same selection is used for that map's:

- Elevation profile
- Ordered route list in the statistics panel
- Mandatory and optional distance totals
- Mandatory and optional climbing totals

Forbidden-road overlays are added to every map, regardless of the route selection.

The script loads the source GPX files once, then reuses the loaded route data when building each output map.

### Missing or invalid entries

If a route filename cannot be found in the folder specified by its category, the script prints a warning and skips that route for that output. Check the exact filename and category if this happens.

If an output has no usable routes after matching its entries, that output is skipped.

If `route_sequence.json` is missing, empty, or contains no valid output definitions, the script creates a template with example output names and route filenames. Edit the generated file to match the actual GPX files in your folders.

## Forbidden roads

Place forbidden-road reference files in `forbidden/`.

Supported formats:

- **GPX:** track or route lines.
- **GeoJSON:** `LineString`, `MultiLineString`, `Feature`, `FeatureCollection`, and `GeometryCollection` line geometries.

Each file is added as its own map layer. Forbidden lines are drawn in red and can be switched on or off through the layer control. They are display-only: the script does not test route intersections, modify route geometry, or prevent a route from using a forbidden road.

Forbidden-road overlays appear on every generated map.

## Run the script

From the project directory:

```bash
python create_ride_planner_map_multi_output.py
```

Or:

```bash
python3 create_ride_planner_map_multi_output.py
```

The script:

1. Loads the mandatory and optional GPX files and forbidden-road files.
2. Reads the output definitions from `route_sequence.json`.
3. Builds each map using only the routes selected for that output.
4. Saves each HTML map in the `output/` folder.
5. Attempts to open the first generated map in the default browser.

The script prints the name and path of each generated map. The HTML filename is based on that map's `output` value in `route_sequence.json`.

### Viewing the maps in Termux

After running the script, serve the output folder:

```bash
cd output
python -m http.server 8000 --bind 127.0.0.1
```

Then open the URL printed by the script. It will have this form:

```text
http://127.0.0.1:8000/full_route.html
```

Replace `full_route.html` with the filename of any other generated map to view it. Stop the local server with `Ctrl+C` when finished.

## Using a map

- Use the layer-control icon to switch basemaps and show or hide route layers.
- Mandatory routes are blue; optional routes are purple; forbidden roads are red.
- Hover over a route line to see its category and filename.
- Hover over the elevation profile to show the corresponding position on the map.
- Click the **Route statistics** heading to collapse or expand the statistics panel.

The maps use online Esri map tiles. The elevation profile loads Plotly from a public CDN. An internet connection is therefore needed for the basemaps and the interactive elevation chart to load fully.

## Distance and climbing calculations

### Distance

Distance is calculated from consecutive GPX latitude/longitude points using the haversine formula. Distances are summed separately within each GPX track segment or route.

### Climbing

Climbing is calculated from the elevation values stored in the GPX file. For each pair of consecutive points, the script adds the elevation increase when the second point is higher than the first. Descents do not subtract from the total.

This is a direct calculation from the supplied GPX elevations. It does not apply smoothing, an elevation threshold, or an external elevation model. Consequently, results can be affected by elevation noise and by the elevation data and point spacing in the source GPX file.

If any point in a GPX path has no elevation value, the climbing total for that loaded file is reported as **Unavailable**. A map's category climbing total is also reported as unavailable if any selected file in that category has unavailable climbing.

### Elevation profile

Each map's profile uses only the route files selected for that output and follows their configured order. Its horizontal axis is cumulative distance along the included route sections.

When consecutive route sections are more than 100 metres apart, the profile draws a break rather than connecting them with a misleading straight line. Separate track segments within a GPX file are also shown as separate profile sections.

## Troubleshooting

**A route does not appear on a map**
- Check that the file is in the correct folder.
- Confirm it is a `.gpx` file and contains at least two valid points with latitude and longitude.
- Check the console output for a load or parsing error.
- Confirm that the route is listed in the `routes` section for the output map you are viewing.

**A route is missing from the elevation profile or ordered statistics**
- Check that its filename and category are listed correctly under the intended output in `route_sequence.json`.
- The filename must match exactly, including `.gpx`, punctuation, and accents.

**An output map is not generated**
- Confirm that its `output` value is present and that its `routes` list contains at least one valid route entry.
- Check the console for missing-file warnings.
- Make sure at least one listed route loads successfully.

**Climbing is shown as Unavailable**
- At least one point in that GPX path has no elevation value. Use a GPX file with elevation data if you need a climbing total.

**The map or elevation chart is blank or incomplete**
- Check the internet connection; Esri tiles and the Plotly library are loaded online.
- If opening the HTML directly does not work reliably in your environment, serve the `output` folder using the local HTTP server instructions above.

**A forbidden-road file is skipped**
- Confirm that the file contains supported line geometry. Polygon-only geometry is not drawn by this script.


## Accommodation markers (OpenStreetMap)

The map generator can retrieve accommodation locations from OpenStreetMap using the public Overpass API. Each accommodation category is added as its own independently switchable layer in the Folium layer control. Supported categories are hotels, guesthouses/B&Bs, hostels, motels, apartments, campsites, caravan sites, alpine huts, wilderness huts, and chalets.

The search follows the route selected for each output map. Results are filtered locally to the configured distance from the actual route, rather than simply displaying every accommodation in a large bounding rectangle. The default corridor is 3 km on either side.

Settings near the top of the Python script:

```python
LODGING_ENABLED = True
LODGING_SEARCH_RADIUS_KM = 3.0
```

Set `LODGING_ENABLED = False` to disable the feature. Accommodation results are cached under `output/lodging_cache/` separately for each output. The cache records the modification timestamp and file size of every selected GPX file, along with a route-geometry fingerprint and search radius. It is reused when those values are unchanged, so simply regenerating the HTML map does not trigger another Overpass search. Only outputs that use a modified GPX file need a fresh query. Delete the relevant cache JSON file to force a refresh after OpenStreetMap data has changed.

The Overpass search samples the selected route at approximately 4 km intervals and groups up to 20 sample points into each request. Search circles overlap to cover the route corridor. Successful request batches are written to the cache immediately. If a later batch fails or the run is interrupted, the next run can reuse the successful batches and retry only the missing ones. Once every batch succeeds, the cache is marked complete and reused on later runs. The script also tries more than one public Overpass endpoint.

Lodging markers are compact colored circles (6.5 px radius), approximately half the visual size of the previous icon markers. Each accommodation category remains independently switchable in the layer control, and the layers are off by default.

Overpass is a community service, so queries may occasionally be delayed or unavailable. The script continues generating the route map if lodging retrieval fails. Internet access is required for uncached requests; completed or partially completed cached results can be reused offline.

Accommodation details depend on what has been entered in OpenStreetMap. Popups show the name and category, plus address, phone number, and website when those tags are available. Missing details are normal.
