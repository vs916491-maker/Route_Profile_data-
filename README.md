# Route Importer  (v0.6.2)

Offline tool: customer GAD / L-section drawings (DWG, DXF, PDF) or LandXML alignments → route-input Excel
in one of two **output templates** (dropdown in the window):
1. **SEC Simulator** – same layout as `RS17_Line7_Route_Input_v1.3.xlsx`, plus extra tabs (default)
2. **ITINER** – CAF's ITINER track file, written into *your own* ITINER template, with a QA sheet as the last tab

## Install (once)
1. Python 3.9+ on the laptop (python.org installer, with "tcl/tk and IDLE" ticked).
2. Double-click `install_packages.py` (installs for your user only, no admin rights).
   - No internet / pip blocked? On any PC with internet run `make_offline_bundle.py`,
     copy the whole folder (with `wheels`) to the laptop, then run `install_packages.py`.
3. For `.dwg` files (one time): double-click `get_dwg_reader.py`. It puts the portable LibreDWG
   reader (`dwgread.exe`, free, nothing to install) into `tools/libredwg`.
   If the download is blocked, get `libredwg-0.13.3-win64.zip` in your browser from
   github.com/LibreDWG/libredwg/releases and unzip it into `tools/libredwg` yourself.
   (If the ODA File Converter is installed, the tool uses that instead. A DXF never needs either.)
   If Windows Application Control blocks `dwgread.exe` (company laptops), save the DWG as DXF in any CAD
   program (AutoCAD / LT, BricsCAD, DraftSight, LibreCAD) and load the DXF, or ask IT to allow the file.

Everything then runs offline — no internet, no cloud. No `.bat` files are used
(they are often blocked on company laptops).

## Use
Double-click `Route_Importer.pyw` → add all drawings of one section (many files and pages are fine) →
check settings → **Create route Excel**.
If double-click does not start Python: right-click → *Open with* → Python, or open the file in
IDLE / VS Code and press F5.
Command line: `python -m route_importer.cli a.pdf b.dxf -o out -n BMRCL_ORR`
(several CAD files on one route: `... -r Line7_ring.txt -d DN`)

Output:
- `<name>_Route_Input.xlsx` – main line (banded drawings)
- labelled CAD drawing with several profiles (UP/DN, branches, sidings):
  - **CAD output = single** (default): one SEC file `<name>_UP_Route_Input.xlsx` – the chosen direction,
    branches joined in chainage order (e.g. UP LINE-1 to 53+000, then UP LINE-2 to Shiv Vihar); sidings left out
  - **CAD output = separate**: one file per profile (`<name>_UP_LINE_1_…`, `<name>_DN_LINE_1_…`, sidings …)
- **Route to build** (box in the window, or `route_stations` in settings.json): the stations of the
  line you need, in running order – one per line or `A > B > C`, `# comments` allowed, *Load list…* /
  *Save list…* for .txt files. The tool then reads **all** the drawings you added (several files,
  several sections, UP and DN) and writes **one** file `<name>_DN_Route_Input.xlsx` that runs through
  those stations on the chosen line (Direction, default DN):
  - each stretch is taken from the profile of that line; where the drawings have no profile of that
    line the other line is used and the QA sheet says so; branches to stations not in your list are
    never followed (e.g. Maujpur → Shiv Vihar when the route goes on to Yamuna Vihar)
  - stretches no drawing shows (sheet breaks) get grades calculated from the levels either side,
    comment *Calculated*, and a QA WARN
  - `NAME = 66045` gives a chainage for a station the drawings do not show – e.g. a ring line that
    closes back at its start (Line-7: `MUKUNDPUR = 66045`, the same platform as Majlis Park at -363.8)
  - other names a drawing uses for a station: `station_aliases` in settings.json
    (e.g. `"MUKUNDPUR": ["MAJLIS PARK"]`)
- `<name>_Depot_Route_Input.xlsx` – sheets whose title says DEPOT
- **LandXML alignment file (.xml)** (Bentley OpenRail, Civil 3D …, e.g. Copenhagen M5
  `…-ALG-MDM-220000 … Base Scheme.xml`): exact design data, nothing read from a drawing –
  one file per track, `<name>_Mainline_Track_1_Route_Input.xlsx`, `…_Track_2_…`, other tracks
  (CMC / depot connections) as separate files; crossovers and shafts listed in QA only.
  - geometry: Line / Spiral / Curve elements → Horizontal Curves (TS, SC, CS, ST, R, transitions)
  - profile: PVI + vertical-curve lengths → Gradients, VerticalCurves, track level every 10 m
  - SpeedStation → SpeedLimits, CantStation (applied cant) → Cant
  - stations: the `<CODE> STATION` alignments, stop point = their middle projected on each track
  - tunnels are not in LandXML – give them in the route box (below) or the Tunnels sheet
- **Tunnels in the route box**: `TUNNEL 23385 - END` (from – to in m, `END` = end of the route);
  `TUNNEL [Track 2] 23328 - END` applies to the output whose name contains *Track 2* only.
  These replace the tunnels read from the drawings (QA INFO says so).
- **Dwell per station**: write `NAME dwell=17` in the route box (one station per line, e.g.
  `PRB dwell=16`, `KH dwell=20`); a terminal's value is its turnaround time. Leave *Dwell* /
  *Terminal dwell* in the settings **blank** to use only the per-station values – stations without
  a value get an empty dwell_s cell and a QA WARN (the simulator would take it as 0 s).
- MicroStation **.dgn** drawings are listed but cannot be read (Bentley's compressed format):
  save them as DWG/DXF in MicroStation or AutoCAD (DGNIMPORT), or use the LandXML export.

## ITINER output (Output template = 2 - ITINER)
The blank CAF ITINER template is **built in**: `templates/ITINER_Template.xlsx` is used automatically – nothing to choose.
To use another template (e.g. a newer CAF version), put it in the `templates` folder (a file with *ITINER* in its name
is taken first) or pick it with the *...* button next to *Output template*; the choice is remembered in settings.json
(relative to the tool folder, so the setup can be copied to another laptop). The template is only read – never changed.
Command line: `... -t itiner` (built-in template) or `... -t itiner --itiner-template "C:\...\other_template.xls"`.
Output: `<name>_ITINER.xlsx` per route / track; the template's tabs, formats, formulas and drop-downs are kept.

| Tab | Filled with |
|---|---|
| Perfil_Vertical | one row per change point: tangents (initial = final slope) and vertical curves (initial = grade in, final = grade out), ‰; Distance / Altitude columns keep the template formulas, Altitude starts at the design level |
| Perfil_Horizontal | TS (0 → R), SC (R), CS (R → 0), ST (0) with cant; radius + right, − left; compound curves R1 → R2 in one row |
| Limites_Velocidad | speed limits (+ a closing row at the route end) |
| Stations | Inicio / stations / Fin; Initial–Final KP = platform extent (LandXML `<CODE> STATION` alignment ends; drawings: stop point), stop time from `NAME dwell=17`, Type = Info_General electrification type |
| Factor_Tunel | 1 / 1 outside tunnels; tunnel rows **blank (yellow) – factor set by CAF** |
| Info_General | Slopes = 1, Curves = 1, Speed limit = 0 (variable), tunnel factor 0 (tunnels given) or −1 (none); notes in its NOTES column; electrification kept from the template (QA WARN) |
| other tabs | acceleration limits, performance, braking speed, auxiliaries, coasting, catenary per KP, hybrid, fuel cell, battery, wind – **not in drawings / LandXML: left blank with a note** (rows already in the template are kept, QA WARN) |
| QA (last tab) | every tab: rows written, what was left blank and why, level check (levels rebuilt from the slope rows vs design levels), plus the route checks |

KP in km (mm precision); `References` = `TrackNN` from the track name (setting `itiner_reference` to force one).
For the origin station use `PRB dwell=0` (as CAF's M5 file). Yellow cells = not in the data, see the cell note.
Checked on Copenhagen M5 Track 1 against CAF's `Rec_M5_Mainline_Track01.xls`: Perfil_Vertical 56/56, Perfil_Horizontal 84/84,
Limites_Velocidad 34/34, Factor_Tunel 3/3 rows identical (KP within 1 m – CAF rounded KP to the metre);
Stations within 0.1–3.1 m (platform ends from the LandXML).

## How it reads drawings
| Input | How |
|---|---|
| DXF / DWG (main route) | TEXT/MTEXT/block attributes read directly – exact values |
| PDF with real text | PDF text layer (pypdfium2) |
| PDF where band text is CAD strokes (like the BMRCL GAD) | offline OCR (RapidOCR) on the band rows, vertical labels read rotated |
| DXF / DWG *labelled* profiles (no ruled band table, e.g. DMRC Line-7 L-section) | reads the labels: `PVI … RL …`, `PVC/PVT`, `TS/SC/CS/ST`, `R= L=`, `LS=`, station `CH:`, strip titles (UP LINE-1, DN LINE-1 …) and the curve table (cant, maximum speed) |

Band rows are found from the long horizontal lines and named from their labels
(VERTICAL, HORIZONTAL, RAIL LEVEL, GROUND LEVEL, CHAINAGE, CANT, SPEED; OCR typos tolerated).
Extra label words can be added in `settings.json` → `row_keywords`.

## Output sheets
| Sheet | Content |
|---|---|
| Stations, Gradients, Horizontal Curves, Tunnels, SpeedLimits | SEC simulator input – same columns as the template (+ optional `comment`). The simulator reads *Horizontal Curves* as its Curves table (rs-sec-simulator with that update). |
| VerticalCurves | from, to, radius, comment (crest / sag) – same layout as Horizontal Curves |
| VC_Details | VPI, start, end, radius, length, grade in/out, crest/sag |
| Horizontal_Curve_Details | TS, SC, CS, ST, radius, transitions, cant, calculated speed |
| Cant | from (TS), to (ST), cant mm, comment – same rows as Horizontal Curves |
| Cant_Details | run-out start/end, full-cant zone, cant mm, ramp 1 in N and ‰ |
| Rail_Levels | rail and ground level per chainage |
| QA | every check with OK / INFO / WARN / FAIL |
| Sources | every value read: sheet, text, confidence, method |

Yellow rows = calculated / assumed (not written in the drawing).

## Unit handling
Gradient: `%`, `‰`, `1 in N` (R/F or +/-), `R 60`/`F 34`, rise over length, or from rail levels → ‰.
Chainage: `km+m` (`2+816.250`), `CH:`, km or m → m. Cant: mm / m / `Ca=` / `SE=`, ramp `1 in N`.

## Rules for missing data (settings)
- Cant: transition length ÷ ramp (default 1 in 720), max 125 mm; no transition → equilibrium cant at line speed.
- Curve speed: V = √(127·R·(Ca+Cd)/G), Cd 100 mm, G 1500 mm, rounded down to 5 km/h, TS→ST.
- Curves sheet extent: full TS→ST (default, as in the RS17 Line-7 route input), or arc + half transitions / arc only.
- Gradient change point at each vertical curve: PVT (default, as in the RS17 Line-7 route input), VPI or PVC.
- Speed and cant: from the drawing's curve table when there is one (marked "From drawing"), otherwise calculated.
- Tunnels: read from the structure marks of CAD drawings (START/END OF U/G RAMP, C&C, TBM, ELEVATED RAMP, VIADUCT + chainage); U/G ramps count as tunnel. A tunnel whose end no drawing shows is cut at the end of that drawing (QA WARN). PDF band drawings: fill manually.

## Versions
See `CHANGELOG.md`. Releases are tagged (`v0.1.0`, ...). Download a tagged version from GitHub → Releases/Tags → *Download ZIP*.

**Do not commit customer drawings or generated Excel files** — this repository is public; `.gitignore` blocks them.

## Check against an existing route file
`python -m route_importer.compare generated.xlsx reference.xlsx --from_m 28400 --to_m 53500 -o comparison.xlsx`
Compares stations, gradient along the route, curves (radius, extent, curve-resistance work) and speed limits,
and writes a report workbook.
