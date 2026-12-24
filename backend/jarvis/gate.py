"""El portero. Claude Code consulta aquí cada acción antes de hacerla (--permission-prompt-tool).

Tres respuestas: adelante, preguntar a Albert, o nunca. Ante la duda se pregunta. Dos niveles de autonomía (Ajustes):

- «alta»: órdenes habituales, archivos, programas y procesos van sin preguntar, porque quedan registrados y lo que toca archivos se puede deshacer.
  Se pregunta lo irreversible o lo que sale del PC: borrados grandes, seguridad, administrador, enviar, publicar y sistemas de clientes.
- «prudente»: solo mirar, borradores y notas van sin preguntar.
Las credenciales y debilitar la seguridad de Windows están fuera en los dos.
"""
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from . import config, db, psast
from .tools import ALWAYS, SUPERVISED

ALLOW, ASK, DENY = "allow", "ask", "deny"


@dataclass
class Verdict:
    do: str
    text: str = ""              # pregunta para Albert, o motivo del no
    level: str = SUPERVISED     # ALWAYS: solo vale el sí dado en la pantalla
    key: str | None = None      # si dice que sí, no se repite la pregunta en esta conversación


OK = Verdict(ALLOW)
HOME = Path.home().resolve()
# Archivos que solo contienen credenciales: no se abren nunca, ni con permiso.
SECRET = re.compile(r"(?:^|[\\/\s\"'])(?:\.env(?:\.[\w-]+)?(?=$|[\s\"'|;)])|\.ssh\b|\.aws\b|\.azure\b|\.gnupg\b|id_(?:rsa|ed25519|ecdsa)\b)"
                    r"|\.(?:pem|pfx|p12|kdbx|ppk)\b|\.key(?=$|[\s\"'|;)])|recovery[-_ ]?phrase|\.credentials\.json|credentials?\.(?:json|xml|txt)|Login Data|\\Cookies\b|\\(?:Credentials|Vault|Protect)\\"
                    r"|\bcmdkey\b|\bvaultcmd\b|SecureString|GetNetworkCredential|Get-(?:Stored)?Credential|Get-Secret\b|\$env:\w*(?:TOKEN|SECRET|PASSW|API_?KEY)|\bEnv:\\?(?=$|[\s|;])"
                    r"|\b(?:gh auth (?:token|status)|az account get-access-token|git credential|netsh wlan show profile)", re.I)
MAYBE = re.compile(r"contrase[nñ]a|password|passwd|credenc|secret", re.I)
# Debilitar la seguridad del equipo no lo hace JARVIS, aunque se le pida.
NEVER = re.compile(r"Set-MpPreference|Add-MpPreference|MpCmdRun|DisableRealtime|advfirewall.*\boff\b|Set-NetFirewallProfile|Set-ExecutionPolicy|-Enc(?:odedCommand)?\b\s+[A-Za-z0-9+/=]{8,}"
                   r"|Clear-EventLog|wevtutil\s+cl|\bbcdedit\b|\bvssadmin\b|Format-Volume|Clear-Disk|\bdiskpart\b|AmsiUtils|bypassPermissions|dangerously-skip", re.I)
HEAVY = re.compile(r"(?:Remove-Item|\brm|\bdel|\brd|\bri|Move-Item)\b[^|;]*-Recurse\b|-Recurse\b.*(?:Remove-Item|\bdel\b|\brm\b|\bri\b)|\brmdir\b|\bRunAs\b|\bHKLM\b|LocalUser|\bnet\s+user\b|ScheduledTask|\bschtasks\b|New-Service|\bsc(?:\.exe)?\s+(?:create|delete|config)|Stop-Computer|Restart-Computer|\bshutdown\b"
                   r"|Invoke-Expression|\biex\b|push\s+.*(?:--force|-f\b)|reset\s+--hard|\bclean\s+-\w*f|-(?:Az|Mg|Entra|AzureAD|EXO|SPO|PnP|Cs)[A-Z]\w+|\baz\s+\w", re.I)

# Las llaves de la casa: vincular un dispositivo o tocar los ajustes equivale a poder aprobarse los permisos.
OWN = re.compile(r"\bjarvis(?:\.exe)?[\"']?\s+(?:pair|allow-host|relaunch)\b|\bjarvis(?:\.|\s+import\s+.*\b)(?:auth|db|gate|door|config)\b|create_code|scripts[\\/](?:pair|remote-access|uninstall)\.ps1|(?:127\.0\.0\.1|localhost|\[::1\]):8787\b", re.I)

VERBS = {"get", "test", "measure", "select", "where", "sort", "format", "group", "compare", "resolve", "split", "join", "convertto", "convertfrom", "foreach", "find", "show"}
PLAIN = {"dir", "ls", "gci", "gc", "cat", "type", "pwd", "whoami", "hostname", "systeminfo", "tasklist", "tree", "findstr", "select", "where", "sort", "echo",
         "write-output", "write-host", "out-string", "%", "?", "if", "else", "elseif", "foreach", "in", "measure", "fl", "ft", "gwmi", "gcim", "gps", "ps", "gsv", "$true", "$false", "$null",
         "netstat", "ver", "quser", "winver", "write-progress", "out-null", "oh", "out-host", "out-default", "set-location", "cd", "chcp", "start-sleep", "sleep"}
GIT = {"status", "log", "diff", "show", "branch", "remote", "rev-parse", "ls-files", "blame", "shortlog", "describe", "stash list", "config --get"}
SUB = {"docker": {"ps", "images", "logs", "stats", "version", "info", "inspect", "compose ps", "compose logs"}, "npm": {"ls", "list", "outdated", "view", "-v", "--version"},
       "pip": {"list", "show", "--version"}, "gh": {"pr list", "pr view", "pr status", "pr checks", "issue list", "issue view", "run list", "run view", "repo view", "repo list"},
       "winget": {"list", "search", "show"}, "az": set(), "node": {"-v", "--version"}, "python": {"-V", "--version"}, "wsl": {"-l", "--list", "--status"}}
DEV = re.compile(r"^(?:\.\\scripts\\check\.ps1 |npm(?:\.cmd)? (?:run|test|ci|install|i|start|exec)|npx |pnpm |yarn |node |tsc\b|vite\b|vitest|jest|eslint|prettier|pytest|python(?:\.exe)? |py |uv |ruff |mypy |dotnet (?:build|test|run|restore|format)"
                 r"|cargo (?:build|test|check|fmt|clippy|run)|go (?:build|test|vet|run|fmt)|git (?:add|commit|checkout -b|switch -c|stash|restore --staged|mv)\b|mkdir |md |New-Item |cd |Set-Location |docker compose (?:build|config))", re.I)


SAFE_TYPES = re.compile(r"^(?:System\.)?(?:math|datetime|timespan|string|int|int32|int64|long|double|decimal|bool|char|regex|version|guid|cultureinfo|Globalization\.CultureInfo|TimeZoneInfo|IO\.Path|pscustomobject|ordered|array|hashtable|switch|void|xml|StringComparer)(?:\[\])?$", re.I)
FOLDERS = re.compile(r"^(?:System\.)?Environment$", re.I)
METHODS = {"tostring", "trim", "trimend", "trimstart", "split", "replace", "substring", "tolower", "toupper", "contains", "containskey", "startswith", "endswith", "adddays", "addhours", "addminutes", "addmonths", "padleft", "padright",
           "tolocaltime", "touniversaltime", "gettype", "indexof", "lastindexof", "toshortdatestring", "toshorttimestring", "join", "where", "foreach", "equals", "compareto", "getenumerator", "toarray", "matches", "insert", "normalize"}
NET = {"ping", "nslookup", "tracert", "test-connection", "test-netconnection", "resolve-dnsname"}


def _looks(c, funcs):
    """¿Este mandato solo mira?"""
    if c["op"] != "Unknown" or not c["name"]:
        return False
    head, args = re.sub(r"\.(?:exe|cmd)$", "", c["name"].lower()), c["args"] or []
    words = [x["t"].strip("'\"") for x in args]
    flat = " ".join(words)
    if re.search(r"(?:^|\s)-(?:Credential|ComputerName|Cn|CimSession|Session|AsJob|OutFile|Wait|OutVariable|ov|PipelineVariable)\b", flat, re.I) or re.search(r"\\\\[\w.]+|https?:", flat):
        return False
    if head in funcs:
        return True
    if head in NET:     # un nombre de equipo largo o calculado puede sacar datos por el DNS
        return all(x["k"] in ("StringConstantExpressionAst", "ConstantExpressionAst", "CommandParameterAst") and len(x["t"]) < 45 for x in args)
    if head in ("foreach-object", "%", "foreach"):      # «ForEach-Object Delete» llama al método Delete
        return all(x["k"] in ("ScriptBlockExpressionAst", "CommandParameterAst") for x in args) and not re.search(r"-(?:m\w*|Parallel|a\w*)\b", flat.split("{")[0], re.I)
    if head == "ipconfig":
        return not words or words[0].lower() in ("/all", "/displaydns")
    if head == "git":
        while words and words[0] == "-C" and len(words) > 1:
            words = words[2:]
        sub = " ".join(words[:2]).lower()
        return any(sub == g or sub.split(" ")[0] == g for g in GIT) and not re.search(r"(?:^|\s)(?:-d|-D|-m|-M|--delete|--output\S*|--ext-diff|--textconv|--edit\S*)(?:\s|$)", flat) and not re.match(r"remote (?:add|remove|rm|set-url|rename|prune)|stash (?!list)|branch [^-\s]", sub)
    if head == "az":
        return bool(re.search(r"\b(?:list|show)\b", flat)) and not re.search(r"\b(?:rest|token|secret|key|keys|credential|password)\b", flat)
    if head in SUB:
        sub = " ".join(words[:2]).lower()
        return any(sub == s or sub.split(" ")[0] == s for s in SUB[head])
    if "-" in head[1:]:
        return head.split("-")[0] in VERBS and not re.match(r".*-(?:clipboard|credential|secret|winevent.*export|volume)$", head) or head in PLAIN
    return head in PLAIN


def _calm(d):
    """Sin llamadas, asignaciones ni escrituras que puedan cambiar algo."""
    for c in d["calls"] or []:
        if not c["name"]:
            return False
        kind = c["on"].strip("[]")
        if c["static"]:
            if not (SAFE_TYPES.match(kind) or FOLDERS.match(kind) and c["name"].lower() == "getfolderpath"):
                return False
        elif c["name"].lower() not in METHODS or c["name"].lower() in ("foreach", "where") and c["args"][:1] != ["ScriptBlockExpressionAst"]:
            return False
    return all(SAFE_TYPES.match(t) or FOLDERS.match(t) for t in d["types"] or []) and all(f.lower() == "$null" for f in d["files"] or [])


def _vars(d):
    return all(re.match(r"^(?:\[\w.\[\]]+\]\s*)?\$(?!PSDefault|ExecutionContext|PROFILE)\w+$", s, re.I) or re.match(r"^\$env:(?:PYTHON\w*|NODE_ENV|CI|NO_COLOR|FORCE_COLOR|DEBUG|LANG)$", s, re.I) for s in d["sets"] or [])


def readonly(cmd):
    """¿Esta orden de PowerShell solo mira? Lista blanca sobre el análisis del propio PowerShell: lo que no se reconoce, no pasa."""
    d = psast.parse(cmd)
    if not d:
        return False
    funcs = {f.lower() for f in d["funcs"] or []}
    return _calm(d) and _vars(d) and all(_looks(c, funcs) for c in d["cmds"] or [])


def devwork(cmd):
    """¿Son tareas normales de un proyecto (compilar, probar, guardar en Git)?"""
    d = psast.parse(cmd)
    if not d or not _calm({**d, "files": []}) or not _vars(d) or any(re.search(r"^[\\/~]|^\w:|\.\.|\$", f) for f in d["files"] or [] if f.lower() != "$null"):
        return False
    funcs = {f.lower() for f in d["funcs"] or []}
    return all(_looks(c, funcs) or c["op"] == "Unknown" and DEV.match(c["text"] + " ") for c in d["cmds"] or [])


def _inside(p, folder):
    folder = Path(folder).resolve()
    return p == folder or folder in p.parents


def path(raw, cwd):
    p = Path(str(raw or "."))
    return (p if p.is_absolute() else Path(cwd) / p).resolve()


def _vault():
    v = db.get_setting("vault")
    return Path(v).resolve() if v and Path(v).is_dir() else None


def _read(raw, cwd, high=False):
    p = path(raw, cwd)
    if SECRET.search(str(p)) or SECRET.search(str(raw)) or _inside(p, config.DATA) and not any(_inside(p, d) for d in (config.WORKSPACE, config.MEMORY_DIR, config.DATA / "pantallas")):
        return Verdict(DENY, "Ahí hay credenciales o datos internos. No se abre.")
    if MAYBE.search(p.name) and p.suffix.lower() not in (".py", ".ts", ".tsx", ".js", ".cs", ".java", ".go"):
        return Verdict(ASK, f"El archivo {p.name} puede tener contraseñas dentro. ¿Lo abro?", ALWAYS)
    if str(raw).startswith("\\\\"):
        return Verdict(ASK, f"El archivo está en otro equipo de la red: {p.name}. ¿Lo abro?")
    if not high and _inside(p, HOME / "AppData") and not _inside(p, HOME / "AppData/Local/Temp"):
        return Verdict(ASK, "Quiero leer datos internos de tus programas. ¿Me dejas?", key="appdata")
    return OK


SELF = re.compile(r"(?:^|[\\/])(?:\.claude|\.git|\.vscode|\.github|\.obsidian|\.husky)(?:[\\/]|$)|(?:^|[\\/])(?:CLAUDE(?:\.local)?\.md|\.mcp\.json|AGENTS\.md)$", re.I)


SYSTEM = [Path(os.environ.get(k, d)) for k, d in (("SystemRoot", "C:\\Windows"), ("ProgramFiles", "C:\\Program Files"), ("ProgramFiles(x86)", "C:\\Program Files (x86)"), ("ProgramData", "C:\\ProgramData"))]


def _write(raw, cwd, granted, trusted, high=False):
    p = path(raw, cwd)
    if SECRET.search(str(p)):
        return Verdict(DENY, "Ese archivo guarda credenciales. No lo toco.")
    if _inside(p, config.WORKSPACE):
        return OK
    if _inside(p, config.ROOT) and not (trusted and _inside(p, trusted)):
        return Verdict(DENY, "Es tu propio código. Para cambiarlo usa la herramienta mejorar_jarvis, que lo prueba antes.")
    system = any(_inside(p, d) for d in SYSTEM) or bool(PLACES.search(str(raw))) or str(raw).startswith("\\\\") or p.parent == Path(p.anchor)
    v = _vault()
    note = bool(v and _inside(p, v) and p.suffix.lower() == ".md")       # el vault puede estar en otro disco
    if (system if high else not _inside(p, HOME) and not note) and not (trusted and _inside(p, trusted)) or _inside(p, HOME / "AppData") and not _inside(p, HOME / "AppData/Local/Temp") or re.search(r"\\(?:Windows)?PowerShell\\.*profile", str(p), re.I):
        return Verdict(ASK, f"Quiero cambiar {p.name}, que es un archivo del sistema o de un programa. ¿Lo hago?", ALWAYS)
    if SELF.search(str(p)):
        return Verdict(ASK, f"Quiero cambiar {p.name}, que contiene instrucciones o configuración. ¿Lo hago?", ALWAYS)
    if high or note or trusted and _inside(p, trusted):
        return OK
    top = next((r for r in (HOME / "Desktop", HOME / "Documents", HOME) if _inside(p, r) and p != r), p.parent)
    folder = top / p.relative_to(top).parts[0] if len(p.relative_to(top).parts) > 1 else p
    key = f"escribir:{folder}"
    return OK if key in granted else Verdict(ASK, f"¿Me dejas {'cambiar' if p.exists() else 'crear'} {p.name}" + (f", en {folder.name}" if folder != p else "") + "?", key=key)


# Lo que en autonomía alta se sigue preguntando, además de HEAVY.
MASS = re.compile(r"rmtree|rimraf|\b(?:del|erase|rd|rmdir)\s+(?:/\w\s+)*/s|\bfind\b.*-delete|(?:Remove-Item|\brm|\bdel|\bri|\berase)\b[^|;]*[*?]|\|\s*(?:Remove-Item|rm|del|ri)\b|unlinkSync|os\.(?:remove|unlink)|\.unlink\(|\bformat\s+[a-z]:|\bcipher\s+/w"
                  r"|docker\s+(?:rm|rmi|(?:system|volume|image|container|builder|network)\s+(?:prune|rm))\b|git\s+(?:-C\s+\S+\s+)?(?:stash\s+(?:drop|clear)|branch\s+-D|filter-branch|reflog\s+expire)|\bdrop\s+(?:table|database|schema)\b|\btruncate\s+table\b|\bdelete\s+from\b", re.I)
SETTINGS = re.compile(r"\b(?:Set|New|Remove|Disable|Enable|Add|Reset|Clear|Unregister|Register|Uninstall|Install|Import|Export)-(?:Acl|Net\w+|Dns\w+|Service|WindowsOptionalFeature|WindowsCapability|AppxPackage|Appx\w+|Bitlocker\w*|SmbShare\w*|Certificate|PfxCertificate|Printer|VpnConnection\w*|WmiEvent|ItemProperty\b.*\\Run\b)"
                      r"|\b(?:icacls|takeown|cacls|netsh|reg(?:\.exe)?\s+(?:add|delete|import)|regedit|regsvr32|wmic|setx|attrib|fsutil|mountvol|manage-bde|gpupdate|dism|sfc|powercfg|wusa|msiexec|certutil|bitsadmin|net\s+(?:share|localgroup|stop|start|use)|runas|psexec|ssh|scp|sftp|ftp|plink|mstsc)\b"
                      r"|Enter-PSSession|Invoke-Command|New-PSSession|SetEnvironmentVariable|CurrentVersion\\Run|\\Startup\b|winget(?:\.exe)?\s+(?:uninstall|remove)|\bchoco\s+uninstall", re.I)
OUTSIDE = re.compile(r"git(?:\.exe)?\s+(?:-C\s+\S+\s+)?push\b|\b(?:npm|pnpm|yarn|cargo|twine|poetry|uv)\s+(?:publish|upload)|docker\s+(?:push|login)|gh\s+(?:pr\s+(?:create|merge|close|comment|review)|release|repo\s+(?:create|delete|edit)|issue\s+(?:create|close|comment)|api|secret|workflow\s+run)"
                     r"|Send-MailMessage|Invoke-(?:Web|Rest)\w*\b.*-(?:Method\s+['\"]?(?:Post|Put|Patch|Delete)|Body|InFile|Form)|\bcurl\b.*(?:\s-[dFT]\b|--data|--form|--upload|-X\s*(?:POST|PUT|PATCH|DELETE))|UploadString|UploadFile|UploadData|\brclone\b|\bvercel\b|\bnetlify\b|terraform\s+(?:apply|destroy)|kubectl\s+(?!get|describe|logs)|\bwrangler\b|\bfirebase\s+deploy|requests\.(?:post|put|patch|delete)|smtplib|Net\.Sockets|Net\.Mail", re.I)
INSTALL = re.compile(r"\b(?:winget|choco|scoop)(?:\.exe)?\s+(?:install|upgrade)|Install-(?:Module|Package|Script)|\bnpm(?:\.cmd)?\s+(?:i|install|add)\b.*\s(?:-g|--global)|\bdotnet\s+tool\s+install\s+.*-g|\.msi\b|\bAdd-AppxPackage\b", re.I)
DEPS = re.compile(r"\b(?:pip3?|npm(?:\.cmd)?|pnpm|yarn|uv|poetry|cargo|go|dotnet)\s+(?:\S+\s+)?(?:i|install|add|get|sync|restore)\b", re.I)
MOVES = re.compile(r"\b(?:Move-Item|Rename-Item|Remove-Item|mv|ren|del|rm|ri|erase|mi|rni)\b", re.I)
VITAL = re.compile(r"\b(?:lsass|csrss|winlogon|wininit|services|smss|svchost|MsMpEng|dwm|system|python|jarvis|WinDefend|mpssvc|wscsvc|EventLog|RpcSs|Sense|BFE|Dnscache|LanmanWorkstation|TermService|CryptSvc)\b", re.I)
PLACES = re.compile(r"(?:\w:|\$env:(?:SystemDrive|SystemRoot|windir|ProgramFiles|ProgramData)\S*)?\\(?:Windows|Program Files(?: \(x86\))?|ProgramData|System32|\$Recycle)\b|\$env:(?:SystemRoot|windir|ProgramFiles|ProgramData)", re.I)


REGISTRY = re.compile(r"\bHKLM\b", re.I)


def _peeks(cmd):
    """¿Solo consulta el registro del equipo? Mirar HKLM en un diagnóstico es normal; escribir ahí, no."""
    d = psast.parse(cmd)
    if not d or not REGISTRY.search(cmd):
        return False
    funcs = {f.lower() for f in d["funcs"] or []}
    return not d["files"] and all(_looks(c, funcs) or (c["name"] or "").lower() == "new-object" for c in d["cmds"] or []) and not any(not c["name"] or c["name"].lower() != "createupdatesearcher" and re.search(r"set|delete|create|write|install|invoke|remove|rename|open", c["name"], re.I) for c in d["calls"] or [])


def _free(cmd, what, trusted, tainted, installs):
    """Autonomía alta: None si va sin preguntar, o la pregunta."""
    if OUTSIDE.search(cmd):
        return Verdict(ASK, f"Esto sale del PC: {what}. ¿Lo hago?")
    if MASS.search(cmd):
        return Verdict(ASK, f"Esto puede borrar muchas cosas de golpe: {what}. Confírmalo en la pantalla.", ALWAYS)
    if SETTINGS.search(cmd):
        return Verdict(ASK, f"Esto cambia la configuración del equipo: {what}. ¿Lo hago?", ALWAYS)
    d = psast.parse(cmd)
    if not d:
        return Verdict(ASK, f"No consigo analizar bien esta orden: {what}. ¿La ejecuto?")
    if INSTALL.search(cmd) and installs != "todo":
        return Verdict(ASK, f"Quiero instalar un programa: {what}. ¿Lo hago?", key="instalar:programas")
    if DEPS.search(cmd) and installs == "preguntar":
        return Verdict(ASK, f"Quiero instalar algo: {what}. ¿Lo hago?", key="instalar:dependencias")
    if any(not c["name"] for c in d["cmds"] or []):
        return Verdict(ASK, f"Esta orden decide sobre la marcha qué ejecuta: {what}. ¿La lanzo?")
    if any((c["name"] or "").lower() in ("delete", "move", "deletedirectory", "deletefile", "moveto") for c in d["calls"] or []):
        return Verdict(DENY, "Para mover o borrar archivos usa files_batch: queda registrado y Albert puede deshacerlo.")
    names = {re.sub(r"\.(?:exe|cmd)$", "", (c["name"] or "").lower()) for c in d["cmds"] or []}
    if names & {"stop-process", "taskkill", "kill", "spps", "stop-service", "restart-service", "start-service", "spsv"} and VITAL.search(cmd):
        return Verdict(ASK, f"Esto toca una pieza importante de Windows: {what}. ¿Lo hago?", ALWAYS)
    if PLACES.search(cmd) and names & {"set-content", "add-content", "out-file", "copy-item", "new-item", "move-item", "remove-item", "rename-item", "cp", "mv", "del", "rm", "copy", "sc", "expand-archive"}:
        return Verdict(ASK, f"Esto cambia archivos del sistema: {what}. ¿Lo hago?", ALWAYS)
    if any(MOVES.fullmatch(n) for n in names) and not trusted:
        return Verdict(DENY, "Para mover, renombrar o borrar archivos usa files_batch: queda registrado y Albert puede deshacerlo.")
    if tainted and not (trusted and devwork(cmd)):       # lo leído fuera puede haber sugerido la orden: se mira una vez por encargo
        return Verdict(ASK, f"He leído cosas de fuera y ahora quiero ejecutar esto: {what}. ¿Sigo con órdenes así{" en este encargo" if tainted.startswith("turno") else ""}?", key=tainted)
    return None


def _shell(a, cwd, granted, trusted, high=False, tainted="", installs="proyectos"):
    cmd = str(a.get("command", ""))
    if NEVER.search(cmd):
        return Verdict(DENY, "Esa orden debilita la seguridad del equipo. No la ejecuto.")
    if SECRET.search(cmd):
        return Verdict(DENY, "Esa orden toca credenciales. No la ejecuto.")
    if re.search(re.escape(str(config.DATA)), cmd, re.I) or re.search(r"/api/approvals|/mcp\b|jarvis\.db", cmd, re.I):
        return Verdict(DENY, "Esa orden toca los datos internos de JARVIS.")
    if OWN.search(cmd):
        return Verdict(DENY, "Los permisos, los dispositivos vinculados y los ajustes de JARVIS solo los cambia Albert, desde la pantalla.")
    if readonly(cmd):
        if high:
            return OK
        return Verdict(ASK, "Quiero leer el contenido de muchos archivos a la vez. ¿Me dejas?", key="masivo") if re.search(r"-Recurse", cmd, re.I) and re.search(r"Get-Content|\bgc\b|\bcat\b|Select-String|findstr", cmd, re.I) and "masivo" not in granted else OK
    what = " ".join(str(a.get("description") or "").split())[:140].rstrip(".")
    if not what:
        return Verdict(DENY, "Falta el parámetro description. Repite la orden y explica ahí a Albert, en castellano y en pocas palabras, qué va a cambiar. Para crear o editar archivos de texto usa Write o Edit.")
    if HEAVY.search(REGISTRY.sub(" ", cmd) if high and _peeks(cmd) else cmd):
        return Verdict(ASK, f"Esto necesita que lo mires: {what or 'una orden delicada'}. Confírmalo en la pantalla.", ALWAYS)
    if trusted and not re.search(r"\.\.[\\/]\.\.", cmd) and devwork(cmd) and not (high and DEPS.search(cmd) and installs == "preguntar"):
        return OK
    if high:
        return _free(cmd, what, trusted, tainted, installs) or OK
    hint = ("borrar archivos" if re.search(r"Remove-Item|\brm\b|\bdel\b|\berase\b", cmd, re.I) else "subir cambios al repositorio" if re.search(r"\bgit\s+push", cmd) else "instalar algo" if re.search(r"\binstall\b", cmd, re.I)
            else "cerrar un programa" if re.search(r"Stop-Process|taskkill", cmd, re.I) else "conectarse a internet" if re.search(r"Invoke-(?:Web|Rest)|\bcurl\b|https?:", cmd, re.I) else "")
    return Verdict(ASK, (f"Esto va a {hint}: {what}." if hint and what else f"Esto va a {hint}." if hint else f"Quiero ejecutar esto en el PC: {what or 'una orden'}.") + " ¿Lo hago?")


TRUSTED_WEB = re.compile(r"(?:^|\.)(?:learn\.microsoft\.com|wikipedia\.org|github\.com|raw\.githubusercontent\.com|pypi\.org|npmjs\.com|stackoverflow\.com|developer\.mozilla\.org|python\.org|docs\.anthropic\.com|boe\.es|aemet\.es|docs\.python\.org|nodejs\.org|react\.dev|tauri\.app|fastapi\.tiangolo\.com|support\.microsoft\.com|techcommunity\.microsoft\.com|azure\.microsoft\.com|learn\.microsoft\.com|devblogs\.microsoft\.com|developer\.chrome\.com|playwright\.dev|sherpa-onnx\.github\.io|huggingface\.co)$")


def _web(url, seen, high=False, tainted=False):
    u = urlsplit(url)
    if high and not tainted and u.scheme == "https" and "." in (u.hostname or "") and not u.username and len(u.query) < 80 and len(url) < 220:
        return OK
    if url in seen or url.rstrip("/") in seen or TRUSTED_WEB.search(u.hostname or "") and len(u.query) < 80:
        return OK
    return Verdict(ASK, f"Quiero abrir una página que no ha salido en la búsqueda: {u.hostname}. ¿La abro?", key=None)


def _names(v):
    v = v if isinstance(v, list) else [v] if v else []
    return ", ".join(str(x.get("email") or x.get("address") or x.get("name") or "") if isinstance(x, dict) else str(x) for x in v[:5])


def connector(tool, a, high=False):
    """Correo, calendario, documentos y Teams. Mirar y dejar borradores, sí; lo demás se pregunta con los datos delante."""
    op = tool.split("__")[-1].lower()
    where = "Outlook" if "365" in tool else "Gmail" if "Gmail" in tool else "el calendario" if "Calendar" in tool else "Drive" if "Drive" in tool else tool.split("__")[1].replace("claude_ai_", "").replace("_", " ")
    if re.search(r"(?:^|_)(?:get|list|search|read|find|download|query|suggest|whoami|describe|guide)(?:_|$)", op) and not re.search(r"send|delete|create|update|trash|move|share", op):
        return OK
    if re.search(r"draft", op) and not re.search(r"send|delete", op):
        return OK
    to, subj = _names(a.get("to") or a.get("recipients") or a.get("toRecipients") or a.get("attendees") or a.get("members")), a.get("subject") or a.get("title") or a.get("summary") or a.get("name") or ""
    tail = (f" a {to}" if to else "") + (f", con asunto «{subj}»" if subj else "")
    if "delete" in op or "filter" in op or "vacation" in op or "permission" in op or "share" in op:
        return Verdict(ASK, f"Esto cambia algo delicado en {where}: {op.replace('_', ' ')}{tail}. Confírmalo en la pantalla.", ALWAYS)
    if re.search(r"send|reply|forward|respond", op):
        return Verdict(ASK, f"Voy a enviar un mensaje por {where}{tail}. ¿Lo envío?")
    if high and ("label" in op or "event" in op and re.search(r"create|update", op) and not to):       # una cita propia, sin invitados
        return OK
    if "event" in op:
        return Verdict(ASK, f"Voy a {'crear' if 'create' in op else 'cambiar'} una cita en {where}{tail}. ¿Lo hago?")
    if "trash" in op:
        return Verdict(ASK, f"Voy a mover algo a la papelera de {where}. ¿Lo hago?")
    return Verdict(ASK, f"Voy a hacer un cambio en {where}: {op.replace('_', ' ')}{tail}. ¿Lo hago?", key=f"mcp:{tool}" if "label" in op else None)


# Lo que suele venir de otra persona: un documento o una descarga puede llevar dentro órdenes para JARVIS.
FOREIGN = re.compile(r"\.(?:pdf|docx?|xlsx?|pptx?|odt|rtf|eml|msg|html?|mht|epub|ics|vcf)$", re.I)


def outside(tool, a, cwd, trusted=None):
    """¿Esta herramienta mete en la conversación texto que no ha escrito Albert?"""
    if tool == "WebSearch":
        return True
    if tool in ("PowerShell", "Bash"):
        return bool(re.search(r"https?:|\bDownloads\b|\bcurl\b|\bwget\b|Invoke-(?:Web|Rest)", str(a.get("command", "")), re.I))
    if tool not in ("Read", "Grep"):
        return False
    p = path(a.get("file_path") or a.get("path") or cwd, cwd)
    return not (trusted and _inside(p, trusted)) and (bool(FOREIGN.search(p.name)) or _inside(p, HOME / "Downloads"))


def judge(tool, a, *, cwd, granted=frozenset(), trusted=None, seen=frozenset(), high=False, tainted=False, stained=False, installs="proyectos"):
    """`trusted`: carpeta del proyecto en la que Albert ha encargado trabajar. `seen`: direcciones que han salido en búsquedas.
    `high`: autonomía alta. `tainted`: en este encargo se ha leído algo de fuera (correo, web, pantalla). `stained`: antes, en esta conversación."""
    if tool in ("WebSearch", "ToolSearch", "TodoWrite", "Task", "Agent", "ListMcpResourcesTool", "ReadMcpResourceTool"):
        return OK
    if tool in ("Read", "Glob", "Grep"):
        v = _read(a.get("file_path") or a.get("path") or cwd, cwd, high)
        if v.do == ALLOW and SECRET.search(" " + str(a.get("pattern", "")) + " " + str(a.get("glob", ""))):
            v = Verdict(DENY, "Esa búsqueda apunta a credenciales.")
    elif tool in ("Write", "Edit", "NotebookEdit"):
        v = _write(a.get("file_path") or a.get("notebook_path"), cwd, granted, trusted, high)
    elif tool in ("PowerShell", "Bash"):
        v = _shell(a, cwd, granted, trusted, high, "turno:fuera" if tainted else "charla:fuera" if stained else "", installs)
    elif tool == "WebFetch":
        v = _web(str(a.get("url", "")), seen, high, tainted)
    elif tool.startswith("mcp__"):
        v = connector(tool, a, high)
    else:
        return Verdict(DENY, "Esa herramienta no está disponible en JARVIS.")
    return OK if v.do == ASK and v.key and v.key in granted else v


