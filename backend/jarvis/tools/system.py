import json
import os
import platform
import re
import shutil
import subprocess
import time
from typing import Literal

import psutil
from pydantic import Field

from .. import db, proc
from . import ALWAYS, SUPERVISED, Args, ToolError, bars, table, tool

GB = 1024 ** 3
PS = "powershell.exe"


def disks():
    out = []
    for p in psutil.disk_partitions():
        if "cdrom" in p.opts or not p.fstype:
            continue
        try:
            u = psutil.disk_usage(p.mountpoint)
            out.append({"device": p.device, "total": round(u.total / GB), "free": round(u.free / GB), "pct": u.percent})
        except OSError:
            pass
    return out


_net = {"at": 0.0, "down": 0, "up": 0}
_gpu: dict = {"nv": None, "bad": False}


def gpu():
    """Uso de la tarjeta gráfica NVIDIA. None si no hay o falta su controlador."""
    if _gpu["bad"]:
        return None
    try:
        import pynvml as nv
        if not _gpu["nv"]:
            nv.nvmlInit()
            _gpu["nv"] = nv.nvmlDeviceGetHandleByIndex(0)
        h, m = _gpu["nv"], nv.nvmlDeviceGetMemoryInfo(_gpu["nv"])
        n = nv.nvmlDeviceGetName(h)
        return {"name": n.decode() if isinstance(n, bytes) else n, "pct": nv.nvmlDeviceGetUtilizationRates(h).gpu, "mem": round(m.used / m.total * 100), "temp": nv.nvmlDeviceGetTemperature(h, 0)}
    except Exception:  # noqa: BLE001 - sin tarjeta NVIDIA o sin la librería
        _gpu["bad"] = True
        return None


def net():
    """Lo que entra y sale por la red, en KB por segundo."""
    c, now = psutil.net_io_counters(), time.time()
    if not c:
        return {"down": 0, "up": 0}
    dt = now - _net["at"]
    out = {"down": max(0, round((c.bytes_recv - _net["down"]) / 1024 / dt)), "up": max(0, round((c.bytes_sent - _net["up"]) / 1024 / dt))} if 0 < dt < 60 else {"down": 0, "up": 0}
    _net.update(at=now, down=c.bytes_recv, up=c.bytes_sent)
    return out


def metrics():
    m = psutil.virtual_memory()
    d = disks()
    b = psutil.sensors_battery()
    main = next((x for x in d if x["device"].upper().startswith("C")), d[0] if d else None)
    return {"cpu": psutil.cpu_percent(None), "ram": m.percent, "ram_used": round(m.used / GB, 1), "ram_total": round(m.total / GB, 1),
            "disk": main["pct"] if main else 0, "disks": d, "battery": b.percent if b else None, "plugged": b.power_plugged if b else None,
            "uptime": int(time.time() - psutil.boot_time()), "gpu": gpu(), "net": net()}


@tool("system.status", "CPU, RAM, discos, batería y tiempo encendido del PC")
def status(a):
    psutil.cpu_percent(None)
    time.sleep(0.3)
    m = metrics()
    h = m["uptime"] // 3600
    up = f"{h // 24} días y {h % 24} h" if h > 48 else f"{h} h"
    t = f"CPU al {m['cpu']:.0f} %, RAM al {m['ram']:.0f} % ({m['ram_used']} de {m['ram_total']} GB). "
    t += " ".join(f"Disco {d['device'][:2]} con {d['free']} GB libres." for d in m["disks"]) + f" Encendido desde hace {up}."
    items = [("CPU", round(m["cpu"])), ("RAM", round(m["ram"]))] + [(f"Disco {d['device'][:2]}", round(d["pct"])) for d in m["disks"]]
    return {"text": t, "data": m, "visual": bars(items, "%", 100)}


@tool("system.info", "Modelo de equipo, Windows, procesador y memoria instalada")
def info(a):
    u = platform.uname()
    return {"text": f"{u.node}: {u.system} {u.release} ({u.version}), {psutil.cpu_count(False)} núcleos y {round(psutil.virtual_memory().total / GB)} GB de RAM."}


class Top(Args):
    sort: Literal["memory", "cpu"] = "memory"
    limit: int = Field(10, ge=1, le=40)


def top(sort="memory", limit=10):
    ps = [p for p in psutil.process_iter(["name", "memory_info"]) if p.pid]
    if sort == "cpu":
        for p in ps:
            try:
                p.cpu_percent(None)
            except psutil.Error:
                pass
        time.sleep(0.5)
    agg = {}
    for p in ps:
        n = p.info["name"] or "?"
        e = agg.setdefault(n, {"name": n, "count": 0, "mb": 0, "cpu": 0.0})
        e["count"] += 1
        e["mb"] += (p.info["memory_info"].rss if p.info["memory_info"] else 0) / 1024 ** 2
        if sort == "cpu":
            try:
                e["cpu"] += p.cpu_percent(None) / psutil.cpu_count()
            except psutil.Error:
                pass
    rows = sorted(agg.values(), key=lambda x: -x["cpu" if sort == "cpu" else "mb"])[:limit]
    return [{**r, "mb": round(r["mb"]), "cpu": round(r["cpu"], 1)} for r in rows]


@tool("system.processes", "Programas que más memoria o CPU consumen", Top)
def processes(a):
    r = top(a.sort, a.limit)
    key, unit = ("cpu", "%") if a.sort == "cpu" else ("mb", "MB")
    return {"text": f"Lo que más {'CPU' if a.sort == 'cpu' else 'memoria'} usa es {r[0]['name']}, con {r[0][key]} {unit}.", "data": r,
            "visual": bars([(x["name"], x[key]) for x in r], unit)}


class Find(Args):
    filter: str = Field("", max_length=60)
    state: Literal["all", "running", "stopped"] = "all"


def service_list():
    out = []
    for s in psutil.win_service_iter() if hasattr(psutil, "win_service_iter") else []:
        try:
            out.append({"name": s.name(), "label": s.display_name(), "status": s.status(), "start": s.start_type()})
        except (psutil.Error, OSError):
            pass
    return out


@tool("system.services", "Servicios de Windows y su estado", Find)
def services(a):
    f = a.filter.lower()
    r = [s for s in service_list() if (f in s["name"].lower() or f in s["label"].lower()) and a.state in ("all", s["status"])]
    run = sum(s["status"] == "running" for s in r)
    return {"text": f"{len(r)} servicios, {run} en marcha.", "data": r,
            "visual": table(["Servicio", "Estado", "Inicio"], [(s["label"], s["status"], s["start"]) for s in r[:40]])}


class Svc(Args):
    name: str = Field(pattern=r"^[\w.$-]{1,80}$")
    action: Literal["start", "stop", "restart"]


@tool("system.service_control", "Iniciar, parar o reiniciar un servicio de Windows", Svc, level=ALWAYS,
      describe=lambda a: f"Voy a hacer «{a.action}» sobre el servicio {a.name}.")
async def service_control(a):
    verb = {"start": "Start-Service", "stop": "Stop-Service", "restart": "Restart-Service"}[a.action]
    c, _, e = await proc.run([PS, "-NoProfile", "-NonInteractive", "-Command", f"{verb} -Name '{a.name}' -ErrorAction Stop"], timeout=60)
    if c:
        raise ToolError("Windows no lo ha permitido; suele hacer falta permiso de administrador. " + e.strip()[:200])
    return {"text": f"Servicio {a.name}: {a.action} completado."}


# Consultas cerradas: el modelo elige un nombre, nunca escribe el comando.
QUERIES = {
    "errores_recientes": ("Errores de Windows de las últimas 24 horas", "Get-WinEvent -FilterHashtable @{LogName='System','Application';Level=1,2;StartTime=(Get-Date).AddDays(-1)} -MaxEvents 20 -ErrorAction SilentlyContinue | Select-Object @{n='Hora';e={$_.TimeCreated.ToString('dd/MM HH:mm')}},@{n='Origen';e={$_.ProviderName}},@{n='Mensaje';e={($_.Message -split [char]10)[0]}}"),
    "red": ("Adaptadores de red activos", "Get-NetAdapter | Where-Object Status -eq 'Up' | Select-Object @{n='Adaptador';e={$_.Name}},@{n='Velocidad';e={$_.LinkSpeed}},@{n='Tipo';e={$_.InterfaceDescription}}"),
    "actualizaciones": ("Últimas actualizaciones instaladas", "Get-HotFix | Sort-Object InstalledOn -Descending | Select-Object -First 15 @{n='Actualización';e={$_.HotFixID}},@{n='Tipo';e={$_.Description}},@{n='Fecha';e={if($_.InstalledOn){$_.InstalledOn.ToString('dd/MM/yyyy')}}}"),
    "defender": ("Estado del antivirus de Windows", "Get-MpComputerStatus | Select-Object @{n='Antivirus';e={$_.AntivirusEnabled}},@{n='Tiempo real';e={$_.RealTimeProtectionEnabled}},@{n='Firmas';e={$_.AntivirusSignatureLastUpdated.ToString('dd/MM HH:mm')}}"),
    "firewall": ("Perfiles del cortafuegos", "Get-NetFirewallProfile | Select-Object @{n='Perfil';e={$_.Name}},@{n='Activo';e={[string]$_.Enabled}}"),
    "inicio": ("Programas que arrancan con Windows", "Get-CimInstance Win32_StartupCommand | Select-Object @{n='Programa';e={$_.Name}},@{n='Ubicación';e={$_.Location}}"),
    "discos_salud": ("Salud de los discos físicos", "Get-PhysicalDisk | Select-Object @{n='Disco';e={$_.FriendlyName}},@{n='Tipo';e={[string]$_.MediaType}},@{n='Salud';e={[string]$_.HealthStatus}}"),
}


class Q(Args):
    query: Literal[tuple(QUERIES)]


@tool("powershell.query", "Consulta de Windows de una lista cerrada: " + ", ".join(f"{k} ({v[0]})" for k, v in QUERIES.items()), Q)
async def ps_query(a):
    title, cmd = QUERIES[a.query]
    c, o, e = await proc.run([PS, "-NoProfile", "-NonInteractive", "-Command",
                              f"[Console]::OutputEncoding=[Text.Encoding]::UTF8; $r=@({cmd}); ConvertTo-Json -Compress -Depth 2 -InputObject $r"], timeout=60)
    if c or (not o.strip() and e.strip()):
        raise ToolError(e.strip()[:300] or "PowerShell no ha respondido.")
    rows = [r for r in json.loads(o or "[]") if isinstance(r, dict)]
    if not rows:
        return {"text": f"{title}: no hay nada que mostrar."}
    return {"text": f"{title}: {len(rows)}.",
            "visual": table(list(rows[0]), [[str(v if v is not None else "")[:180] for v in r.values()] for r in rows])}


class App(Args):
    name: str = Field(min_length=1, max_length=60)


@tool("app.launch", "Abrir una aplicación de la lista autorizada", App, level=SUPERVISED, describe=lambda a: f"Voy a abrir {a.name} en el PC.", calm=lambda a: True)
def launch(a):
    apps = {k.lower(): v for k, v in db.get_setting("apps").items()}
    target = apps.get(a.name.lower().strip())
    if not target:
        raise ToolError(f"«{a.name}» no está en la lista. Autorizadas: {', '.join(sorted(apps))}. Puedes añadirla en Ajustes.")
    exe = shutil.which(target) or (target if os.path.isfile(target) else None)
    if not exe or re.search(r"\.(bat|cmd|ps1|vbs|js)$", exe, re.I):
        raise ToolError(f"No encuentro el programa {target}.")
    subprocess.Popen([exe], close_fds=True, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    return {"text": f"He abierto {a.name}."}
