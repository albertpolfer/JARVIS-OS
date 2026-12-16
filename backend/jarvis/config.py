"""Rutas y ajustes. Los ajustes viven en la base de datos; aquí están los valores por defecto."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("JARVIS_DATA") or ROOT / "data").resolve()
HOST = "127.0.0.1"  # Nunca se abre a la red: el acceso remoto pasa por Tailscale Serve.
PORT = int(os.environ.get("JARVIS_PORT", "8787"))
WEB = ROOT / "frontend" / "dist"
WORKSPACE = DATA / "workspace"
SCRIPTS = DATA / "scripts"
TRASH = DATA / "trash"
MODELS = DATA / "models"
MEMORY_DIR = DATA / "memory"

DEFAULTS = {
    "roots": [],                    # carpetas autorizadas además de workspace
    "hosts": [],                    # nombres *.ts.net permitidos
    "apps": {"notepad": "notepad.exe", "calculadora": "calc.exe", "explorador": "explorer.exe"},
    "auto_supervised": [],          # herramientas supervisadas que no preguntan
    "cloud_private": True,          # Claude puede leer PC, proyectos, correo, chats y memoria (lo pidió Albert el 16/12/2026)
    "vault": str(_VAULT) if (_VAULT := Path.home() / "Desktop/MegaMind").is_dir() else "",
    "claude_enabled": True,
    "claude_model": "sonnet",
    "retention_days": 90,           # 0 = conservar siempre
    "voice": {"reply": False, "voice": "supertonic-8", "speed": 1.1, "model": "sonnet",
              "input": None, "wake_threshold": 0.5},
    "guardian": {"enabled": True, "disk_free_pct": 10, "ram_pct": 92},
    "reduced_glow": False,
}


def ensure_dirs():
    for d in (DATA, WORKSPACE, SCRIPTS, TRASH, MODELS, MEMORY_DIR):
        d.mkdir(parents=True, exist_ok=True)
