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


BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
MODELS = {       # carpeta: (dirección, huella publicada, archivo que confirma que está)
    "asr": (BASE + "asr-models/sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8.tar.bz2", "d6d29ffd560c366da1b177b71e79d8733a9a9910dd1ace282d9bfae94e056210", "encoder.int8.onnx"),
    "supertonic": (BASE + "tts-models/sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2", "82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427", "vocoder.int8.onnx"),
}


def voice_models():
    import hashlib
    import shutil
    import tarfile
    import tempfile
    import urllib.request

    from openwakeword.utils import download_models
    for name, (url, sha, probe) in MODELS.items():
        dest = config.MODELS / name
        if (dest / probe).exists():
            continue
        print(f"Descargando {name} (unos 125 MB)…", flush=True)
        with tempfile.TemporaryDirectory(dir=config.MODELS) as tmp:
            f = Path(tmp) / "m.tar.bz2"
            urllib.request.urlretrieve(url, f)      # noqa: S310 - dirección fija https
            if hashlib.sha256(f.read_bytes()).hexdigest() != sha:
                raise SystemExit(f"La huella de {name} no coincide. No lo instalo.")
            with tarfile.open(f) as t:
                t.extractall(Path(tmp) / "x", filter="data")
            shutil.rmtree(dest, ignore_errors=True)
            shutil.move(next((Path(tmp) / "x").iterdir()), dest)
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
    sub.add_parser("voice-models")
    sub.add_parser("relaunch").add_argument("--undo", action="store_true")
    h = sub.add_parser("allow-host")
    h.add_argument("host")
    a = p.parse_args()
    if a.cmd == "serve":
        return serve()
    if a.cmd == "relaunch":
        from .improve import relaunch_main
        return relaunch_main(a.undo)
    db.init()
    if a.cmd == "pair":
        from .auth import create_code
        c = create_code()
        print(json.dumps({"code": c}) if a.json else f"Código para vincular un dispositivo (10 minutos, un solo uso): {c[:5]}-{c[5:]}")
    elif a.cmd == "backup":
        backup(a.dest)
    elif a.cmd == "voice-models":
        voice_models()
    elif a.cmd == "allow-host":
        host = a.host.lower().rstrip(".")
        if not host.endswith(".ts.net"):
            raise SystemExit("Solo se admiten nombres de Tailscale (*.ts.net).")
        db.set_setting("hosts", [host])
        print(f"Dirección autorizada: {host}")


if __name__ == "__main__":
    main()
