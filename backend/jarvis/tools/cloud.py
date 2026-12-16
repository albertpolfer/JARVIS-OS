"""Lo que sale del equipo: Azure/M365 en solo lectura y trabajos de Claude Code."""
import json
import shutil
from typing import Literal


from .. import config, db, proc
from . import Args, ToolError, table, tool

G = "https://graph.microsoft.com/v1.0/"
QUERIES = {
    "grupos_recursos": (["group", "list"], ["name", "location"]),
    "maquinas": (["vm", "list", "-d"], ["name", "resourceGroup", "powerState"]),
    "recursos": (["resource", "list"], ["name", "type", "location"]),
    "recomendaciones": (["advisor", "recommendation", "list"], ["category", "impact", "impactedValue"]),
    "licencias_m365": (["rest", "--method", "get", "--url", G + "subscribedSkus"], ["skuPartNumber", "consumedUnits"]),
    "usuarios_entra": (["rest", "--method", "get", "--url", G + "users?$top=100"], ["displayName", "userPrincipalName", "jobTitle"]),
    "dispositivos_intune": (["rest", "--method", "get", "--url", G + "deviceManagement/managedDevices?$top=100"], ["deviceName", "operatingSystem", "complianceState"]),
}


class Q(Args):
    query: Literal[tuple(QUERIES)]


@tool("azure.query", "Consulta de solo lectura en Azure, Entra ID, Intune o Microsoft 365: " + ", ".join(QUERIES), Q, private=True)
async def azure(a):
    cfg = db.get_setting("azure") or {}
    az = shutil.which("az")
    if not az:
        raise ToolError("Falta instalar Azure CLI en este equipo.")
    if not cfg.get("tenant"):
        raise ToolError("Azure no está configurado. Indica el tenant en Ajustes e inicia sesión con una cuenta de solo lectura.")
    env = {"AZURE_CONFIG_DIR": str(config.DATA / "azure"), "AZURE_CORE_NO_COLOR": "1"}   # nunca la sesión de az del usuario
    # az es un .cmd: los argumentos son constantes de QUERIES, nunca texto del modelo.
    c, o, _ = await proc.run([az, "account", "show", "-o", "json"], env=env, timeout=40)
    if c:
        raise ToolError("Falta iniciar sesión en Azure para JARVIS. Los pasos están en docs/GUIA.md.")
    if json.loads(o).get("tenantId") != cfg["tenant"]:
        raise ToolError("La sesión de Azure es de otro tenant. No ejecuto la consulta.")
    args, cols = QUERIES[a.query]
    c, o, e = await proc.run([az, *args, "-o", "json"], env=env, timeout=120)
    if c:
        raise ToolError(e.strip()[:300])
    rows = json.loads(o or "[]")
    rows = rows.get("value", []) if isinstance(rows, dict) else rows
    return {"text": f"{len(rows)} resultados de {a.query}.", "visual": table(cols, [[r.get(k, "") for k in cols] for r in rows[:100]])}
