"""Write a Route into CAF's ITINER track template (Excel).

The user's own ITINER template (.xls or .xlsx) is read, the data rows of the tabs
the tool can fill are replaced, every other tab is kept as it is, and a QA sheet is
added as the last tab. The template itself is never changed and never part of this
repository (it is CAF's file).

Tabs filled (KP in km, one row per change point, the value applies up to the next row):
  Perfil_Vertical    References | Real KP | Initial slope | Final slope (permil) | Distance, Altitude (template formulas)
                     tangents: initial = final; vertical curves: initial = grade in, final = grade out
  Perfil_Horizontal  References | Real KP | Initial / Final radius (m, + right, - left, 0 straight) | Initial / Final cant (mm)
                     TS (0 -> R), SC (R), CS (R -> 0), ST (0); compound curves R1 -> R2 in one row
  Limites_Velocidad  References | Real KP | Maximum speed (km/h)
  Stations           Inicio / stations / Fin: Initial KP, Final KP, stop time, max speed 0, name, type
  Factor_Tunel       1 / 1 outside tunnels; tunnel rows left blank for CAF (factor not in any drawing)
  Info_General       switches that tell ITINER to read the tabs above; notes in its NOTES column
Tabs with no data in drawings / LandXML (acceleration limits, performance, braking speed, auxiliaries,
coasting, catenary per KP, hybrid, fuel cell, battery, wind) are left as in the template, with a note.
"""
from __future__ import annotations

import datetime as dt
import os
import re
from copy import copy

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .merge import Route
from .units import fmt_chainage

FILLED = ["Perfil_Vertical", "Perfil_Horizontal", "Limites_Velocidad", "Stations", "Factor_Tunel"]
NOT_IN_DATA = {   # tab -> what it holds (none of it is in drawings / LandXML)
    "Limites_Aceleracion": "acceleration / deceleration limits per KP",
    "performance": "traction / brake effort curves per KP",
    "Maximum_braking_speed": "maximum braking speed per KP",
    "Auxiliares": "auxiliary power demand per KP",
    "DERIVA": "coasting strategy per KP",
    "CATENARIA": "electrification (type, voltage, receptivity) per KP",
    "HIBRIDACION": "diesel power per KP (hybrid vehicles)",
    "FUEL_CELLS": "fuel cell power per KP",
    "BATERIAS": "battery C-ratio limits per KP",
    "Wind_Speed_Direction": "wind speed and direction per KP",
}
TO_FILL = PatternFill("solid", fgColor="FFF2CC")       # blank cell CAF has to fill
HDR = Font(bold=True, color="FFFFFF")
HDR_FILL = PatternFill("solid", fgColor="7F6000")
STATUS_FILL = {"OK": "C6EFCE", "WARN": "FFEB9C", "FAIL": "FFC7CE", "INFO": "DDEBF7"}
AUTHOR = "Route Importer"


# =================================================================== template
TOOL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES_DIR = os.path.join(TOOL_DIR, "templates")


def find_template(cfg: dict) -> str:
    """The ITINER template to use: the file chosen in the window / settings (a path relative to the
    tool folder is allowed), else the template in the tool's 'templates' folder."""
    p = (cfg.get("itiner_template") or "").strip().strip('"')
    if p:
        full = p if os.path.isabs(p) else os.path.join(TOOL_DIR, p)
        if os.path.isfile(full):
            return full
    if os.path.isdir(TEMPLATES_DIR):
        fs = sorted(f for f in os.listdir(TEMPLATES_DIR)
                    if f.lower().endswith((".xlsx", ".xls")) and not f.startswith("~$"))
        fs.sort(key=lambda f: "itiner" not in f.lower())          # an 'ITINER...' file first
        if fs:
            return os.path.join(TEMPLATES_DIR, fs[0])
    return ""


def portable_path(p: str) -> str:
    """Path saved in settings.json: relative when the file is inside the tool folder."""
    try:
        full = os.path.abspath(p)
        if os.path.commonpath([full, TOOL_DIR]) == TOOL_DIR:
            return os.path.relpath(full, TOOL_DIR).replace("\\", "/")
    except ValueError:            # other drive on Windows
        pass
    return p


def load_template(path: str):
    """openpyxl workbook from the ITINER template (.xlsx / .xlsm / .xls)."""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"ITINER template not found: {path or '(not chosen)'} - put it in the tool's "
                                "'templates' folder, or choose the ITINER template file (.xls / .xlsx) in the window")
    if path.lower().endswith(".xls"):
        return _xls_to_openpyxl(path)
    return load_workbook(path)


def _xls_to_openpyxl(path: str):
    """Copy an old-format .xls (values, fonts, fills, borders, number formats, widths, merges, notes)
    into an openpyxl workbook. Formulas come over as their values; the tool writes its own formulas."""
    try:
        import xlrd
    except ImportError:
        raise ImportError("Reading an .xls ITINER template needs the 'xlrd' package: run install_packages.py once "
                          "(or save the template as .xlsx in Excel and choose that file).") from None
    book = xlrd.open_workbook(path, formatting_info=True)
    wb = Workbook(); wb.remove(wb.active)
    cmap = book.colour_map
    sides = {1: "thin", 2: "medium", 3: "dashed", 4: "dotted", 5: "thick", 6: "double", 7: "hair",
             8: "mediumDashed", 9: "dashDot", 10: "mediumDashDot", 11: "dashDotDot", 12: "mediumDashDotDot",
             13: "slantDashDot"}
    hal = {1: "left", 2: "center", 3: "right", 4: "fill", 5: "justify", 6: "centerContinuous", 7: "distributed"}
    val = {0: "top", 1: "center", 2: "bottom", 3: "justify", 4: "distributed"}

    def rgb(ix):
        c = cmap.get(ix)
        return None if not c else "FF%02X%02X%02X" % c

    cache = {}

    def style(xi):
        if xi in cache:
            return cache[xi]
        xf = book.xf_list[xi]
        f = book.font_list[xf.font_index]
        font = Font(name=f.name, sz=f.height / 20, b=bool(f.bold), i=bool(f.italic),
                    u="single" if f.underline_type else None, color=rgb(f.colour_index))
        bg = xf.background
        fill = PatternFill("solid", fgColor=rgb(bg.pattern_colour_index)) \
            if bg.fill_pattern == 1 and rgb(bg.pattern_colour_index) else PatternFill()
        b = xf.border

        def sd(st, ci):
            return Side(style=sides.get(st), color=rgb(ci)) if st else Side()
        border = Border(left=sd(b.left_line_style, b.left_colour_index), right=sd(b.right_line_style, b.right_colour_index),
                        top=sd(b.top_line_style, b.top_colour_index), bottom=sd(b.bottom_line_style, b.bottom_colour_index))
        a = xf.alignment
        rot = a.rotation if 0 <= a.rotation <= 180 or a.rotation == 255 else 0
        align = Alignment(horizontal=hal.get(a.hor_align), vertical=val.get(a.vert_align),
                          wrap_text=bool(a.text_wrapped), text_rotation=rot)
        fmt = book.format_map.get(xf.format_key)
        cache[xi] = (font, fill, border, align, fmt.format_str if fmt else "General")
        return cache[xi]

    for sh in book.sheets():
        ws = wb.create_sheet(sh.name[:31])
        for r in range(sh.nrows):
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_EMPTY and cell.xf_index is None:
                    continue
                v = cell.value
                if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    v = None
                elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    v = bool(v)
                elif cell.ctype == xlrd.XL_CELL_ERROR:
                    v = None
                elif cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        v = xlrd.xldate.xldate_as_datetime(v, book.datemode)
                    except Exception:
                        pass
                oc = ws.cell(r + 1, c + 1, v)
                if cell.xf_index is not None:
                    font, fill, border, align, nf = style(cell.xf_index)
                    oc.font, oc.fill, oc.border, oc.alignment, oc.number_format = font, fill, border, align, nf
        for (rlo, rhi, clo, chi) in sh.merged_cells:
            ws.merge_cells(start_row=rlo + 1, start_column=clo + 1, end_row=rhi, end_column=chi)
        for c, ci in sh.colinfo_map.items():
            ws.column_dimensions[get_column_letter(c + 1)].width = ci.width / 256
        for r, ri in sh.rowinfo_map.items():
            if ri.height and ri.height_mismatch:          # custom row height
                ws.row_dimensions[r + 1].height = ri.height / 20
        for (r, c), note in getattr(sh, "cell_note_map", {}).items():
            ws.cell(r + 1, c + 1).comment = Comment(note.text, note.author or "ITINER")
        if getattr(sh, "panes_are_frozen", 0) and (sh.horz_split_pos or sh.vert_split_pos):
            ws.freeze_panes = ws.cell(sh.horz_split_pos + 1, sh.vert_split_pos + 1)
    _itiner_validations(wb)
    st = _sheet(wb, "Stations")
    if st is not None and str(st.cell(1, 8).value or "").lower().startswith("tipe"):
        dv = DataValidation(type="list", formula1='"0,1,2"', allow_blank=True)
        dv.add("H2:H500"); st.add_data_validation(dv)
    return wb


def _itiner_validations(wb):
    """The drop-down lists of the ITINER template (an .xls read by xlrd loses them)."""
    gi = _sheet(wb, "Info_General")
    if gi is not None:
        lists = [("0,1", ("slopes", "curves", "0: constant", "hirbidization")),
                 ("-1,0", ("auxiliary power demand",))]
        for formula, labels in lists:
            cells = [f"B{r}" for r in range(1, gi.max_row + 1)
                     if str(gi.cell(r, 1).value or "").strip().lower().startswith(labels)]
            if cells:
                dv = DataValidation(type="list", formula1=f'"{formula}"', allow_blank=True)
                for c in cells:
                    dv.add(c)
                gi.add_data_validation(dv)
        for r in range(1, gi.max_row + 1):
            if str(gi.cell(r, 1).value or "").strip().lower().startswith("transitions"):
                opts = "Mitad y mitad,Medio,Mas Restrictivo" + (",Menos Restrictivo" if r > 6 else "")
                dv = DataValidation(type="list", formula1=f'"{opts}"', allow_blank=True)
                dv.add(f"B{r}"); gi.add_data_validation(dv)


def _sheet(wb, name):
    for ws in wb.worksheets:
        if ws.title.lower() == name.lower():
            return ws
    return None


def _ncols(ws):
    """Data columns = the header cells of row 1 that are filled from column A on."""
    n = 0
    while ws.cell(1, n + 1).value not in (None, ""):
        n += 1
    return n


def _clear(ws, ncols):
    """Empty the data rows; cells with a one-off fill (manual highlights in a filled template)
    get the usual style of their column back."""
    from collections import Counter
    for col in range(1, ncols + 1):
        cells = [ws.cell(r, col) for r in range(2, ws.max_row + 1)]
        fills = Counter(c.fill.fgColor.rgb for c in cells if c.has_style)
        usual = next((c for c in cells if c.has_style and fills and c.fill.fgColor.rgb == fills.most_common(1)[0][0]), None)
        for c in cells:
            c.value = None
            c.comment = None
            if usual is not None and c.has_style and c.fill.fgColor.rgb != usual.fill.fgColor.rgb:
                c.fill, c.font = copy(usual.fill), copy(usual.font)


def _put(ws, r, c, v, note=None, todo=False):
    """Write a value; rows past the template's formatted rows take the style of row 2."""
    cell = ws.cell(r, c)
    if not cell.has_style and r > 2:
        ref = ws.cell(2, c)
        if ref.has_style:
            cell.font, cell.border, cell.fill = copy(ref.font), copy(ref.border), copy(ref.fill)
            cell.number_format, cell.alignment = ref.number_format, copy(ref.alignment)
    cell.value = v
    if todo:
        cell.fill = TO_FILL
    if note:
        cell.comment = Comment(note, AUTHOR, width=320, height=110)
    return cell


def km(m):
    return None if m is None else round(m / 1000.0, 6)


def reference(route: Route, cfg: dict) -> str:
    ref = (cfg.get("itiner_reference") or "").strip()
    if ref:
        return ref
    m = re.search(r"track\s*0*(\d+)", route.name, re.I)
    return f"Track{int(m.group(1)):02d}" if m else "Track01"


# ================================================================== the rows
def _grade_at(route, x):
    g = None
    for s in route.gradients:
        if s["from"] <= x + 1e-6:
            g = s["permil"]
    return g if g is not None else (route.gradients[0]["permil"] if route.gradients else 0.0)


def vertical_rows(route: Route):
    """[(m, initial_permil, final_permil)] + notes."""
    a0, a1 = route.start, route.end
    vcs = sorted([v for v in route.vcurves if v.get("start") is not None and v.get("end") is not None
                  and v["end"] > a0 and v["start"] < a1], key=lambda v: v["start"])
    rows = [(a0, _grade_at(route, a0), _grade_at(route, a0))]
    for v in vcs:
        gi = v["g_in"] if v.get("g_in") is not None else _grade_at(route, v["start"] - 0.01)
        go = v["g_out"] if v.get("g_out") is not None else _grade_at(route, v["end"] + 0.01)
        if v["start"] > a0 + 1e-3:
            rows.append((v["start"], gi, go))
        else:      # route starts inside a vertical curve
            rows[0] = (a0, gi, go)
        if v["end"] < a1 - 1e-3:
            rows.append((v["end"], go, go))
    for g in route.gradients[1:]:
        f = g["from"]
        if not a0 < f < a1:
            continue
        if any(v["start"] - 0.05 <= f <= v["end"] + 0.05 for v in vcs):
            continue
        rows.append((f, g["permil"], g["permil"]))       # grade change without a vertical curve
    rows.sort(key=lambda r: r[0])
    out = []
    for r in rows:
        if out and abs(r[0] - out[-1][0]) < 1e-3:
            out[-1] = r
        else:
            out.append(r)
    jumps = [(out[i][0], out[i - 1][2], out[i][1]) for i in range(1, len(out))
             if abs(out[i][1] - out[i - 1][2]) > 0.05 and not any(abs(out[i][0] - g["from"]) < 0.05 for g in route.gradients)]
    if out[-1][0] < a1 - 1e-3:
        out.append((a1, out[-1][2], out[-1][2]))
    return out, jumps


def altitude(rows, z0):
    """Altitude at each row the way the template's formula does it (mean of initial and final slope)."""
    z = [z0]
    for i in range(1, len(rows)):
        z.append(z[-1] + (rows[i][0] - rows[i - 1][0]) * (rows[i - 1][1] + rows[i - 1][2]) / 2 / 1000)
    return z


def level_at(rows, z0, x):
    """Level at x (m) from the slope rows: slope varies linearly from initial to final within each row."""
    z = z0
    for i, (m, g0, g1) in enumerate(rows):
        nxt = rows[i + 1][0] if i + 1 < len(rows) else m
        if x <= m:
            break
        L = nxt - m
        d = min(x, nxt) - m
        z += (g0 * d + (g1 - g0) * d * d / (2 * L if L else 1)) / 1000
        if x <= nxt:
            break
    return z


def horizontal_rows(route: Route):
    """[(m, R_initial, R_final, cant_initial, cant_final)] + notes dict."""
    a0, a1 = route.start, route.end
    notes = {"no_dir": [], "overlap": [], "compound": 0}
    per = []
    for c in sorted(route.curves, key=lambda c: c["ts"] if c.get("ts") is not None else c["sec_from"]):
        ts = c.get("ts") if c.get("ts") is not None else c["sec_from"]
        st = c.get("st") if c.get("st") is not None else c["sec_to"]
        sc = c.get("sc") if c.get("sc") is not None else ts
        cs = c.get("cs") if c.get("cs") is not None else st
        d = (c.get("dir") or "").lower()
        sg = 1 if d.startswith("r") else -1 if d.startswith("l") else 1
        if not d:
            notes["no_dir"].append(ts)
        R, ca = sg * float(c["R"]), float(c.get("cant_mm") or 0)
        segs = []
        if sc > ts + 1e-3:
            segs.append([ts, sc, 0.0, R, 0.0, ca])
        if cs > sc + 1e-3:
            segs.append([sc, cs, R, R, ca, ca])
        if st > cs + 1e-3:
            segs.append([cs, st, R, 0.0, ca, 0.0])
        if segs:
            per.append(segs)
    # compound curves: transition out of one curve straight into the next (same hand) -> one row R1 -> R2
    for i in range(len(per) - 1):
        a, b = per[i], per[i + 1]
        if not a or not b:
            continue
        lo, li = a[-1], b[0]
        if (lo[3] == 0.0 and li[2] == 0.0 and abs(lo[1] - li[0]) < 0.05 and lo[2] * li[3] > 0):
            a[-1] = [lo[0], li[1], lo[2], li[3], lo[4], li[5]]
            b.pop(0)
            notes["compound"] += 1
    segs = sorted([s for p in per for s in p], key=lambda s: s[0])
    rows, cur = [], a0

    def lerp(s, x):
        t = 0.0 if s[1] == s[0] else (x - s[0]) / (s[1] - s[0])
        return s[2] + t * (s[3] - s[2]), s[4] + t * (s[5] - s[4])

    for s in segs:
        if s[1] <= a0 + 1e-3 or s[0] >= a1 - 1e-3:
            continue
        if s[0] < cur - 0.05:
            notes["overlap"].append(s[0])
            s = [cur] + s[1:]
        if s[0] > cur + 1e-3:
            rows.append((cur, 0.0, 0.0, 0.0, 0.0))
        x0 = max(s[0], a0)
        r0, c0 = lerp(s, x0) if x0 > s[0] else (s[2], s[4])
        x1 = min(s[1], a1)
        r1, c1 = lerp(s, x1) if x1 < s[1] else (s[3], s[5])
        rows.append((x0, r0, r1, c0, c1))
        cur = x1
    if cur < a1 - 1e-3:
        rows.append((cur, 0.0, 0.0, 0.0, 0.0))
    if not rows:
        rows.append((a0, 0.0, 0.0, 0.0, 0.0))
    last = rows[-1]                      # closing row at the route end: the state there
    if last[0] < a1 - 1e-3:
        rows.append((a1, last[2], last[2], last[4], last[4]))
    return rows, notes


def speed_rows(route: Route):
    a0, a1 = route.start, route.end
    sp = sorted([s for s in route.speeds if s["from"] < a1 - 1e-3], key=lambda s: s["from"])
    rows = []
    for s in sp:
        x = max(s["from"], a0)
        if rows and abs(x - rows[-1][0]) < 1e-3:
            rows[-1] = (x, s["kmh"])
        elif not rows or rows[-1][1] != s["kmh"]:
            rows.append((x, s["kmh"]))
    if rows and rows[0][0] > a0 + 1e-3:
        rows.insert(0, (a0, rows[0][1]))
    if rows and rows[-1][0] < a1 - 1e-3:
        rows.append((a1, rows[-1][1]))
    return rows


def tunnel_rows(route: Route):
    """[(m, in_tunnel)] - factor 1 outside, blank (to be set by CAF) inside."""
    a0, a1 = route.start, route.end
    tun = sorted([(max(a, a0), min(b if b is not None else a1, a1)) for a, b in route.tunnels
                  if a is not None and (b is None or b > a0) and a < a1])
    rows = [(a0, bool(tun and tun[0][0] <= a0 + 1e-3))]
    for a, b in tun:
        if a > a0 + 1e-3:
            rows.append((a, True))
        if b < a1 - 1e-3:
            rows.append((b, False))
    rows.append((a1, rows[-1][1]))
    out = []
    for r in rows:
        if out and abs(r[0] - out[-1][0]) < 1e-3:
            out[-1] = r
        else:
            out.append(r)
    return out


# ===================================================================== write
def write(route: Route, path: str, cfg: dict, files: list[str]):
    chosen = (cfg.get("itiner_template") or "").strip()
    tpath = find_template(cfg)
    wb = load_template(tpath)
    cfg = dict(cfg, itiner_template=tpath)
    missing = [n for n in FILLED + ["Info_General"] if _sheet(wb, n) is None]
    if missing:
        raise ValueError("this is not an ITINER template - tab(s) missing: " + ", ".join(missing))
    ref = reference(route, cfg)
    qa = []

    def add(status, tab, note, m=None):
        qa.append((status, tab, m, note))

    chosen_missing = bool(chosen) and not os.path.isfile(chosen if os.path.isabs(chosen) else os.path.join(TOOL_DIR, chosen))
    add("WARN" if chosen_missing else "INFO", "Template", f"ITINER template used: {portable_path(tpath)}"
        + (f" - the chosen file '{chosen}' was not found, the 'templates' folder one was used" if chosen_missing else ""))

    gi = _sheet(wb, "Info_General")
    notes_col = next((c for c in range(1, gi.max_column + 1)
                      if str(gi.cell(1, c).value or "").upper().startswith("NOTES")), None)

    def gi_row(*starts):
        for r in range(1, gi.max_row + 1):
            if str(gi.cell(r, 1).value or "").strip().lower().startswith(starts):
                return r
        return None

    def gi_set(starts, value, note):
        r = gi_row(*starts)
        if r is None:
            add("WARN", "Info_General", f"row '{starts[0]}' not found in the template - set it by hand")
            return
        old = gi.cell(r, 2).value
        if value is not None:
            gi.cell(r, 2).value = value
        if notes_col:
            gi.cell(r, notes_col).value = note
        add("INFO", "Info_General", f"{gi.cell(r, 1).value.strip()} = {gi.cell(r, 2).value}"
            + (f" (template had {old})" if value is not None and old != value else "") + f" - {note}")

    cat_r = gi_row("type (dc", "type")
    cat_type = gi.cell(cat_r, 2).value if cat_r else 1
    try:
        cat_type = int(cat_type)
    except (TypeError, ValueError):
        cat_type = 1

    # ----------------------------------------------------------- Perfil_Vertical
    ws = _sheet(wb, "Perfil_Vertical")
    _clear(ws, max(6, _ncols(ws)))
    vr, jumps = vertical_rows(route)
    lv = sorted(route.rail)
    z0 = route.rail[lv[0]] if lv and abs(lv[0] - route.start) < 1.0 else None
    for i, (m, g0, g1) in enumerate(vr):
        r = i + 2
        _put(ws, r, 1, ref); _put(ws, r, 2, km(m)); _put(ws, r, 3, round(g0, 3)); _put(ws, r, 4, round(g1, 3))
        if i == 0:
            _put(ws, r, 5, 0)
            _put(ws, r, 6, round(z0, 3) if z0 is not None else None, todo=z0 is None,
                 note=None if z0 is not None else "Start level not in the data: enter the track level at the "
                 "start (only for the Altitude column; ITINER does not read it).")
        else:
            p = r - 1
            _put(ws, r, 5, f'=E{p}+ABS(IF(A{r}="Cambio REF",LEFT(B{r},SEARCH("/",B{r},1)-1)-B{p},IF(A{p}="Cambio REF",'
                           f'B{r}-RIGHT(B{p},LEN(B{p})-SEARCH("/",B{p},1)),B{r}-B{p})))')
            _put(ws, r, 6, f'=IF(A{r}="Cambio REF",F{p}+(ABS(B{p}-LEFT(B{r},SEARCH("/",B{r},1)-1)))*(C{p}/2+D{p}/2),'
                           f'IF(A{p}="Cambio REF",F{p}+(ABS(B{r}-RIGHT(B{p},LEN(B{p})-SEARCH("/",B{p},1))))*(C{p}/2+D{p}/2),'
                           f'F{p}+ABS(B{r}-B{p})*(C{p}/2+D{p}/2)))')
    add("OK", "Perfil_Vertical", f"{len(vr)} rows, KP {km(vr[0][0])} to {km(vr[-1][0])} km "
        f"({len(route.vcurves)} vertical curves = rows with initial <> final slope)")
    if z0 is not None and len(lv) > 1:
        # rebuild the levels from the rows (as the Altitude formula does) and check them at every level point
        worst = max(((abs(level_at(vr, z0, x) - route.rail[x]), x) for x in lv), key=lambda t: t[0])
        st = "OK" if worst[0] <= 0.05 else "WARN"
        add(st, "Perfil_Vertical", f"level check: levels rebuilt from the slope rows agree with the design levels at "
            f"{len(lv)} points within {worst[0]:.3f} m (worst at {fmt_chainage(worst[1])})", worst[1])
    for m, a, b in jumps:
        add("WARN", "Perfil_Vertical", f"slope jumps from {a:g} to {b:g} permil with no vertical curve - check", m)

    # ---------------------------------------------------------- Perfil_Horizontal
    ws = _sheet(wb, "Perfil_Horizontal")
    _clear(ws, max(6, _ncols(ws)))
    hr, hn = horizontal_rows(route)
    for i, (m, r0, r1, c0, c1) in enumerate(hr):
        r = i + 2
        _put(ws, r, 1, ref); _put(ws, r, 2, km(m))
        for c, v in zip((3, 4, 5, 6), (r0, r1, c0, c1)):
            _put(ws, r, c, round(v, 3) if abs(v - round(v)) > 1e-6 else int(round(v)))
    add("OK", "Perfil_Horizontal", f"{len(hr)} rows from {len(route.curves)} curves (TS, SC, CS, ST); "
        f"radius + = right, - = left, 0 = straight" + (f"; {hn['compound']} compound transitions R1 -> R2 in one row"
                                                     if hn["compound"] else ""))
    if hn["no_dir"]:
        add("WARN", "Perfil_Horizontal", f"{len(hn['no_dir'])} curve(s) without left / right in the drawing - "
            "radius written positive; set the sign by hand if ITINER needs the hand", hn["no_dir"][0])
    for m in hn["overlap"]:
        add("WARN", "Perfil_Horizontal", "curves overlap - the later one is cut at the end of the earlier one", m)
    nc = [c for c in route.cant if str(c.get("comment", "")).startswith(("Calculated", "No cant"))]
    if nc:
        add("WARN", "Perfil_Horizontal", f"{len(nc)} curve(s) without a cant value in the data: "
            + "; ".join(f"{fmt_chainage(c['ts'])} R{c['R']:g} -> {c['cant_mm']:g} mm ({c['comment']})" for c in nc)[:700])

    # ----------------------------------------------------------- Limites_Velocidad
    ws = _sheet(wb, "Limites_Velocidad")
    _clear(ws, max(3, _ncols(ws)))
    sr = speed_rows(route)
    for i, (m, v) in enumerate(sr):
        _put(ws, i + 2, 1, ref); _put(ws, i + 2, 2, km(m))
        _put(ws, i + 2, 3, int(v) if float(v) == int(v) else v)
    calc = sum(1 for s in route.speeds if "Calculated" in str(s.get("comment", "")) or "Line speed" in str(s.get("comment", "")))
    add("OK" if not calc else "WARN", "Limites_Velocidad",
        f"{len(sr)} rows, {min(v for _, v in sr):g} to {max(v for _, v in sr):g} km/h"
        + (f"; {calc} speed limit(s) calculated / line speed, not from the data - see the SEC QA rows below" if calc else
           " - all from the data"))

    # ------------------------------------------------------------------ Stations
    ws = _sheet(wb, "Stations")
    _clear(ws, max(15, _ncols(ws)))
    rows = [("Inicio", route.start, route.start, 0, False)]
    no_dwell, no_ext = [], []
    for s in route.stations:
        f, t = s.get("from"), s.get("to")
        if f is None or t is None:
            f = t = s["ch"]; no_ext.append(s["name"])
        d = s.get("dwell")
        if d in (None, ""):
            no_dwell.append(s["name"])
        rows.append((s.get("label") or s["name"], f, t, d, True))     # LandXML: 'PRB STATION' as in CAF's files
    rows.append(("Fin", route.end, route.end, 0, False))
    for i, (name, f, t, d, real) in enumerate(rows):
        r = i + 2
        _put(ws, r, 1, ref); _put(ws, r, 2, km(f)); _put(ws, r, 3, km(t))
        _put(ws, r, 4, (int(d) if float(d) == int(d) else d) if d not in (None, "") else None,
             todo=d in (None, ""), note="Stop time not given: write 'NAME dwell=17' in the route box, or fill it "
             "here (0 s with Max. Speed 0 = stop for zero seconds)." if d in (None, "") else None)
        _put(ws, r, 5, 0); _put(ws, r, 6, name); _put(ws, r, 8, cat_type)
    add("OK" if not no_dwell else "WARN", "Stations",
        f"{len(route.stations)} stations + Inicio / Fin rows; Initial / Final KP = "
        + ("platform extent (ends of the '<CODE> STATION' alignment on this track)" if not no_ext else
           "stop point (the drawings give no platform extent: Initial KP = Final KP)")
        + f"; Type = {cat_type} (from Info_General electrification)"
        + (f"; no stop time for {', '.join(no_dwell)} (yellow)" if no_dwell else ""))
    if route.stations:
        s0 = route.stations[0]
        add("INFO", "Stations", f"first station {s0['name']} stop time {s0.get('dwell')} s - the run starts here; "
            "CAF's M5 ITINER file uses 0 s for the origin ('PRB dwell=0' in the route box)", s0["ch"])
    add("INFO", "Stations", "Arrival Time, Train Weight, Maximum Current, Catenary Voltage, passengers: not in the "
        "data - left blank (ITINER: blank = no fixed time / vehicle file values / no limit)")

    # -------------------------------------------------------------- Factor_Tunel
    ws = _sheet(wb, "Factor_Tunel")
    _clear(ws, max(4, _ncols(ws)))
    if route.tunnels:
        tr = tunnel_rows(route)
        for i, (m, inside) in enumerate(tr):
            r = i + 2
            _put(ws, r, 1, ref); _put(ws, r, 2, km(m))
            if inside:
                nt = "Tunnel: the factor (> 1) is not in any drawing / LandXML - to be set by CAF."
                _put(ws, r, 3, None, note=nt, todo=True); _put(ws, r, 4, None, todo=True)
            else:
                _put(ws, r, 3, 1); _put(ws, r, 4, 1)
        tl = sum(min(b or route.end, route.end) - max(a, route.start) for a, b in route.tunnels)
        add("WARN", "Factor_Tunel", f"{len(route.tunnels)} tunnel(s), {tl:.0f} m: rows outside tunnels = 1 (no tunnel); "
            "tunnel rows left blank (yellow) - B and C tunnel factors to be set by CAF")
        gi_set(("factor associated to b",), 0, "Tunnels located by Route Importer; factor to be set by CAF")
        gi_set(("factor associated to c",), 0, "Tunnels located by Route Importer; factor to be set by CAF")
    else:
        ws.cell(1, 1).comment = Comment("Not filled: no tunnel data in the drawings / LandXML. Give tunnels in "
                                        "the route box ('TUNNEL 23385 - END') or fill this tab.", AUTHOR)
        add("WARN", "Factor_Tunel", "no tunnel data - tab left blank; Info_General tunnel factor set to -1 "
            "(not applied). If the line has tunnels: 'TUNNEL from - to' in the route box and run again")
        gi_set(("factor associated to b",), -1, "No tunnel data in the drawings / LandXML - no factor applied")
        gi_set(("factor associated to c",), -1, "No tunnel data in the drawings / LandXML - no factor applied")

    # -------------------------------------------------------------- Info_General
    gi_set(("slopes",), 1 if any(a or b for _, a, b in vr) else 0, "Perfil_Vertical filled by Route Importer")
    gi_set(("curves",), 1 if route.curves else 0, "Perfil_Horizontal filled by Route Importer")
    gi_set(("speed limit",), 0, "Limites_Velocidad filled by Route Importer (variable with KP)")
    elec = [(gi.cell(r, 1).value.strip(), gi.cell(r, 2).value) for r in range(1, gi.max_row + 1)
            if str(gi.cell(r, 1).value or "").strip().lower().startswith(
                ("type (dc", "catenary voltage", "receptivity", "maximum current"))]
    if elec:
        add("WARN", "Info_General", "electrification is not in the drawings / LandXML - template values kept: "
            + "; ".join(f"{k} = {v}" for k, v in elec) + " - check for this line")
        for r in range(1, gi.max_row + 1):
            if notes_col and str(gi.cell(r, 1).value or "").strip().lower().startswith("type (dc"):
                gi.cell(r, notes_col).value = "Not in the drawings / LandXML - template values kept, check"
    add("INFO", "Info_General", "other switches (acceleration, performance, braking speed, coasting, auxiliaries, "
        "hybrid, fuel cell, battery, wind) kept as in the template")

    # ------------------------------------------------------ tabs with no data
    for name, what in NOT_IN_DATA.items():
        t = _sheet(wb, name)
        if t is None:
            continue
        n = _ncols(t) or 2
        used = sum(1 for row in t.iter_rows(min_row=2, max_col=min(n, 3), values_only=True)
                   if row[0] not in (None, "") or (len(row) > 1 and isinstance(row[1], (int, float))))
        if used:
            add("WARN", name, f"{used} row(s) kept from the template - KP based, check they belong to this route "
                f"({what} is not in the drawings / LandXML)")
        else:
            t.cell(1, 1).comment = Comment(f"Not filled by Route Importer: {what} is not in the drawings / "
                                           "LandXML. Left blank - Info_General keeps the constant value, so ITINER "
                                           "does not read this tab.", AUTHOR, width=300, height=90)
            add("INFO", name, f"left blank - {what} is not in the drawings / LandXML")

    # --------------------------------------------------------------------- QA
    for q in route.qa:
        if q["check"] == "Cant" and nc:       # said above for this file (Perfil_Horizontal)
            continue
        add(q["status"], "Route data", q["note"], q["ch"])
    _qa_sheet(wb, route, cfg, files, ref, qa)
    wb.save(path)
    route.itiner_qa = qa                 # for the run log
    return path


def _qa_sheet(wb, route, cfg, files, ref, qa):
    old = _sheet(wb, "QA")
    if old is not None:
        wb.remove(old)
    ws = wb.create_sheet("QA")           # always the last tab
    order = {"FAIL": 0, "WARN": 1, "INFO": 2, "OK": 3}
    n = {k: sum(q[0] == k for q in qa) for k in order}
    head = [
        f"{route.name} - ITINER track file generated by Route Importer, {dt.datetime.now():%Y-%m-%d %H:%M}",
        f"Template: {os.path.basename(cfg.get('itiner_template', ''))}   |   Source: "
        + ", ".join(os.path.basename(f) for f in files)[:200],
        f"References = {ref}; route {fmt_chainage(route.start)} to {fmt_chainage(route.end)} ({route.end - route.start:.0f} m); "
        "KP in km. Yellow cells = not in the data, to be filled by CAF (see the cell notes).",
        f"Summary: {n['FAIL']} FAIL, {n['WARN']} WARN, {n['INFO']} INFO, {n['OK']} OK - read every WARN before running ITINER.",
    ]
    for h in head:
        ws.append([h])
    ws["A4"].font = Font(bold=True)
    ws.append([])
    hdr = ["status", "tab", "KP_km", "chainage", "note"]
    ws.append(hdr)
    hr = ws.max_row
    for c in ws[hr]:
        c.font, c.fill = HDR, HDR_FILL
        c.alignment = Alignment(horizontal="center")
    tab_order = {t: i for i, t in enumerate(["Template", "Info_General"] + FILLED + list(NOT_IN_DATA) + ["Route data"])}
    for st, tab, m, note in sorted(qa, key=lambda q: (order.get(q[0], 9), tab_order.get(q[1], 99),
                                                      q[2] if q[2] is not None else -1e9)):
        ws.append([st, tab, km(m), fmt_chainage(m) if m is not None else "", note])
        f = STATUS_FILL.get(st)
        if f:
            ws.cell(ws.max_row, 1).fill = PatternFill("solid", fgColor=f)
        ws.cell(ws.max_row, 5).alignment = Alignment(wrap_text=True, vertical="top")
    for col, w in zip("ABCDE", (8, 22, 11, 13, 120)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = ws.cell(hr + 1, 1)
