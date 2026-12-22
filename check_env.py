#!/usr/bin/env python3
import importlib.util, shutil, os
from pathlib import Path

mods = ["openai","dotenv","faster_whisper","sounddevice","numpy","edge_tts","piper","psutil","PyQt6"]
print("== Python modules ==")
for m in mods:
    print(f"{m:16} {'ok' if importlib.util.find_spec(m) else 'MISSING'}")

print("\n== Voice (wake word + biometria) ==")
for m in ["openwakeword","onnxruntime","speechbrain","torch","torchaudio"]:
    print(f"{m:16} {'ok' if importlib.util.find_spec(m) else 'MISSING'}")
vp = Path.home() / ".local/share/jarvis/voiceprints"
try:
    import config
    vp = Path(config.VOICEPRINT_DIR).expanduser()
except Exception:
    pass
print("voiceprints:", vp, "ok" if vp.exists() else "MISSING (rode voice_enroll.py)")

print("\n== Binaries ==")
for b in ["pactl","mpv","ffplay","tesseract","xdotool","wmctrl","playwright","chromium"]:
    print(f"{b:16} {shutil.which(b) or 'MISSING'}")

print("\n== Vision optional modules ==")
for m in ["mss","cv2","pytesseract","fastapi","uvicorn","websockets","pydantic","playwright"]:
    print(f"{m:16} {'ok' if importlib.util.find_spec(m) else 'MISSING'}")

print("\n== Google Workspace (local) ==")
script = Path(os.getenv('JARVIS_GOOGLE_API_SCRIPT', Path(__file__).resolve().parent / 'google_api.py')).expanduser()
print('script:', script, 'ok' if script.exists() else 'MISSING')
for name in ('credentials.json', 'token.json'):
    p = Path(__file__).resolve().parent / name
    print(f'{name:16}', 'ok' if p.exists() else 'MISSING (configure no PC novo)')
