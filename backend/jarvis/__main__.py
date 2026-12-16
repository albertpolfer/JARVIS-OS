"""Línea de órdenes: serve | pair | backup | restore-check | voice-models."""
import argparse
import json
import os
import sqlite3
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from . import config, db


def serve():
    import socket

    import uvicorn
    with socket.socket() as probe:      # una segunda copia no debe pisar los datos de la que ya funciona
        if probe.connect_ex((config.HOST, config.PORT)) == 0:
            sys.exit(f"El puerto {config.PORT} ya está en uso. JARVIS puede estar ya en marcha.")
    db.init()
    pid = config.DATA / "jarvis.pid"
    pid.write_text(str(os.getpid()))
    try:
        uvicorn.run("jarvis.main:app", host=config.HOST, port=config.PORT, log_level="warning", access_log=False, server_header=False, timeout_graceful_shutdown=8)
    finally:
        if pid.is_file() and pid.read_text() == str(os.getpid()):
            pid.unlink()


def backup(dest, keep=14):
    """Copia coherente aunque JARVIS esté en marcha. No incluye modelos, sesiones de Azure ni claves de avisos."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    out, tmp = dest / f"jarvis-{datetime.now():%Y%m%d-%H%M%S}.zip", config.DATA / "backup.tmp.db"
    src, dst = sqlite3.connect(config.DATA / "jarvis.db"), sqlite3.connect(tmp)
    with dst:
        src.backup(dst)
    src.close()
    ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
    dst.close()
    if ok != "ok":
        tmp.unlink()
        raise SystemExit("La base de datos no ha pasado la comprobación. No hago la copia.")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(tmp, "jarvis.db")
        for d in (config.MEMORY_DIR, config.WORKSPACE, config.SCRIPTS):
            for f in d.rglob("*"):
                if f.is_file():
                    z.write(f, f.relative_to(config.DATA))
    tmp.unlink()
    for old in sorted(dest.glob("jarvis-*.zip"))[:-keep]:
        old.unlink()
    print(out)


def voice_models(stt, voice):
    from faster_whisper import WhisperModel
    from openwakeword.utils import download_models
    from piper.download_voices import download_voice
    print("Descargando reconocimiento de voz…", flush=True)
    WhisperModel(stt, device="cpu", compute_type="int8", download_root=str(config.MODELS / "whisper"))
    print("Descargando voz…", flush=True)
    (config.MODELS / "piper").mkdir(parents=True, exist_ok=True)
    download_voice(voice, config.MODELS / "piper")
    print("Descargando palabra de activación…", flush=True)
    download_models(model_names=["hey_jarvis_v0.1"])
    print("Voz lista.")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="jarvis")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve")
    sub.add_parser("pair").add_argument("--json", action="store_true")
    sub.add_parser("backup").add_argument("--dest", default=str(config.DATA / "backups"))
    v = sub.add_parser("voice-models")
    v.add_argument("--stt", default="small")
    v.add_argument("--voice", default="es_ES-davefx-medium")
    h = sub.add_parser("allow-host")
    h.add_argument("host")
    a = p.parse_args()
    if a.cmd == "serve":
        return serve()
    db.init()
    if a.cmd == "pair":
        from .auth import create_code
        c = create_code()
        print(json.dumps({"code": c}) if a.json else f"Código para vincular un dispositivo (10 minutos, un solo uso): {c[:5]}-{c[5:]}")
    elif a.cmd == "backup":
        backup(a.dest)
    elif a.cmd == "voice-models":
        voice_models(a.stt, a.voice)
    elif a.cmd == "allow-host":
        host = a.host.lower().rstrip(".")
        if not host.endswith(".ts.net"):
            raise SystemExit("Solo se admiten nombres de Tailscale (*.ts.net).")
        db.set_setting("hosts", [host])
        print(f"Dirección autorizada: {host}")


if __name__ == "__main__":
    main()
