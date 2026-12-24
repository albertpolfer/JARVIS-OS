"""Rutas y ajustes. Los ajustes viven en la base de datos; aquí están los valores por defecto."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("JARVIS_DATA") or ROOT / "data").resolve()
if (_GIT := ROOT / ".tools/git/cmd").is_dir():       # Git propio (scripts/install-git.ps1): va antes que el del sistema, que puede estar dañado
    os.environ["PATH"] = f"{_GIT}{os.pathsep}{os.environ.get('PATH', '')}"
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
    "brain": "auto",                # auto = Claude y, si no puede, el modelo de este PC; claude; local
    "local": {"url": "", "model": ""},      # vacío = busca LM Studio y Ollama en sus puertos
    "persona": {"humor": 2, "title": "señor"},
    "autonomy": "alta",             # prudente = pregunta casi todo; alta = solo lo delicado (lo pidió Albert el 24/12/2026)
    "installs": "proyectos",        # preguntar | proyectos = dependencias sí, programas se preguntan | todo
    "parallel": 3,                  # trabajos en segundo plano a la vez
    "learn": True,                  # resume cada conversación al acabar y guarda lo que conviene recordar
    "vault_memory": True,           # copia la memoria de JARVIS al vault, que se sincroniza con GitHub
    "claude_model": "sonnet",
    "retention_days": 90,           # 0 = conservar siempre
    "voice": {"reply": False, "voice": "supertonic-8", "speed": 1.0, "volume": 1.0, "model": "sonnet",
              "input": None, "wake_threshold": 0.5,
              "standby": True,      # espera a oír «Jarvis»; «deja de escuchar» lo apaga y se queda apagado
              "only_me": False,     # solo atiende a la voz de Albert, si la ha enseñado (quien.py)
              "follow": 12,         # segundos que atiende después de «Jarvis»
              "talk": 180},         # segundos de silencio que aguanta una conversación antes de volver a esperar
    "proactive": {"level": "normal",      # silencio | discreto | normal | iniciativa (initiative.py)
                  "from": 23, "to": 8,    # horas en las que solo suena lo que Albert ha pedido
                  "aloud": True},         # con el micrófono encendido, los recordatorios se dicen además de verse
    "guardian": {"enabled": True, "disk_free_pct": 10, "ram_pct": 92},
    "reduced_glow": False,
}


def ensure_dirs():
    for d in (DATA, WORKSPACE, SCRIPTS, TRASH, MODELS, MEMORY_DIR):
        d.mkdir(parents=True, exist_ok=True)
