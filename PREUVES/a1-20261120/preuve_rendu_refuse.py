"""Preuve, avec les VRAIS réglages de la copie isolée, que tout rendu réel est refusé par défaut (A1).
Lecture seule : aucun moteur ouvert, aucun processus lancé. Usage : python -IBS -X utf8 preuve_rendu_refuse.py <copie>"""
import json, sys
from pathlib import Path
root = Path(sys.argv[1]); sys.path.insert(0, str(root))
import eco_mode, h264_native, owner_pin
conf = json.loads((root / "eco_config.json").read_text(encoding="utf-8"))
print("eco_config.json real_render_enabled =", conf["real_render_enabled"])
print("eco_config.json diagnostic_h264_enabled =", conf["diagnostic_h264_enabled"])
print("eco_mode.load_flags() =", eco_mode.load_flags())
try:
    h264_native.require_render_authorization()
    print("require_render_authorization() : AUTORISÉ — ANOMALIE")
except PermissionError as e:
    print("require_render_authorization() -> PermissionError :", e)
print("PIN personnel configuré (config/owner_pin.json) :", owner_pin.DEFAULT_STORE.exists())
