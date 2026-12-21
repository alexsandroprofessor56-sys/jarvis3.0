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
for m in ["mss","cv2","pytesseract","fastapi","uvicorn","websockets","pydantic","aiosqlite","playwright"]:
    print(f"{m:16} {'ok' if importlib.util.find_spec(m) else 'MISSING'}")

print("\n== Google Workspace ==")
script = Path(os.path.expanduser(os.getenv('JARVIS_GOOGLE_API_SCRIPT','~/.hermes/skills/.archive/google-workspace/scripts/google_api.py')))
print('script:', script, 'ok' if script.exists() else 'MISSING')
print('token:', Path.home()/'.hermes/google_token.json', 'ok' if (Path.home()/'.hermes/google_token.json').exists() else 'MISSING')
