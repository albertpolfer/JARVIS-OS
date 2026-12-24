"""Lo que sabe hacer JARVIS, agrupado para enseñarlo. Él conversa y coordina (mind.py); los especialistas trabajan aparte (crew.py)."""
from dataclasses import dataclass

from .crew import ROLES


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    role: str
    instructions: str
    tools: tuple[str, ...]


_USES = {
    "system": ("system.status", "system.processes", "system.services", "system.service_control", "powershell.query", "pc.open", "pc.windows", "pc.window", "pc.volume", "pc.media", "pc.brightness", "screen.see", "screen.act"),
    "developer": ("git.status", "git.log", "git.diff", "docker.list", "docker.logs", "docker.control", "work.undo"),
    "research": ("browser.go", "browser.read", "browser.click", "browser.type"),
    "automation": ("files.batch", "schedule.create", "reminder.create", "todo.create", "todo.list", "todo.done"),
    "memory": ("recall.search", "recall.chats", "recall.read", "memory.learn", "memory.search", "memory.versions", "memory.restore", "skill.find"),
    "security": ("powershell.query", "azure.query", "system.services"),
}
_ALL = [Agent("core", "JARVIS", "Conversa contigo, decide y reparte el trabajo", "Contesta al momento y pone a los especialistas a trabajar en segundo plano mientras seguís hablando.", ("mic.off", "work.start", "work.plan", "work.list", "work.control", "project.list", "self.improve", "self.rollback")),
        *(Agent(k, r.name, r.role[:1].upper() + r.role[1:], r.brief, _USES[k]) for k, r in ROLES.items())]
AGENTS = {a.id: a for a in _ALL}
