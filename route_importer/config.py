"""Default settings. A settings.json next to the tool overrides any of these."""
import json
import os

DEFAULTS = {
    # stations
    "dwell_s": 30,
    "terminal_dwell_s": 180,
    # speeds
    "line_speed_kmh": 80,          # used where the drawing gives no restriction
    "speed_round_down_kmh": 5,     # calculated curve speeds rounded down to this step
    # cant / curve speed  (V = sqrt(127 R (Ca + Cd) / G))
    "cant_gauge_mm": 1500,         # centre-to-centre of rail heads (1435 mm track -> ~1500)
    "cant_deficiency_mm": 100,
    "max_cant_mm": 125,
    "cant_ramp_1_in": 720,         # default run-out ramp when the drawing gives only transition length
    # curves for SEC: 'arc' | 'arc_plus_half_transitions' | 'full' (TS..ST)
    "curve_extent_for_sec": "full",
    # gradient change point at each vertical curve: 'vpi' | 'pvt' | 'pvc'
    "gradient_change_at": "pvt",
    # CAD drawings with several profiles: 'single' = one SEC route (direction below,
    # branches joined in chainage order) | 'separate' = one file per profile
    "cad_output": "single",
    "cad_direction": "DN",
    # route through several drawings: stations in order, '>' or one per line;
    # 'NAME = 12345.6' gives a chainage the drawings do not show. Empty = whole drawing(s).
    "route_stations": "",
    # other names the drawings use for a station
    "station_aliases": {"MUKUNDPUR": ["MAJLIS PARK"], "MUNKUNDPUR": ["MAJLIS PARK"],
                        "N.S.PLACE": ["NETAJI SUBHASH PLACE", "NETAJI SUBASH", "NETAJI SUBHASH"]},
    # reading
    "ocr": "auto",                 # auto | always | never
    "ocr_dpi": 300,
    # output
    "output_template": "sec",      # 'sec' = SEC simulator route input | 'itiner' = CAF ITINER track file
    "itiner_template": "",         # ITINER template (.xls / .xlsx); blank = the one in the tool's 'templates' folder
    "itiner_reference": "",        # 'References' column; blank = TrackNN from the track name, else Track01
    "sec_comment_column": True,    # extra 'comment' column on Gradients / Curves / SpeedLimits
    "row_keywords": {},            # extra band-label words, e.g. {"rail": ["PROPOSED RL"]}
}


def load(path: str | None = None) -> dict:
    cfg = dict(DEFAULTS)
    if path and os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            cfg.update(json.load(f))
    return cfg


def save(cfg: dict, path: str):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
