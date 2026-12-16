"""Capacidades de JARVIS, agrupadas para enseñarlas. Quien decide y ejecuta es una sola cabeza (mind.py)."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    role: str
    instructions: str
    tools: tuple[str, ...]


_ALL = [
    Agent("core", "Memoria y chats", "Recuerda lo hablado, lo apuntado y tus preferencias", "Busca en tus notas, en tus chats de Claude Code y en lo que le has ido contando.",
          ("recall.search", "recall.chats", "recall.read", "memory.learn", "memory.search", "memory.save", "skill.find")),
    Agent("developer", "Proyectos", "Trabaja en tus proyectos con Claude Code", "Trabaja en segundo plano, con copia previa. Varios a la vez. Todo se puede deshacer.",
          ("work.start", "work.list", "work.stop", "work.undo", "git.status", "git.log", "git.diff")),
    Agent("systems", "Tu PC", "Programas, ventanas, sonido, pantalla y diagnóstico", "Abre y maneja programas. Para escribir o pulsar pide permiso una vez por conversación.",
          ("pc.open", "pc.windows", "pc.window", "pc.volume", "pc.media", "pc.brightness", "screen.see", "screen.act", "system.status", "system.processes", "system.services", "system.service_control", "powershell.query")),
    Agent("personal", "Tu día", "Tareas, recordatorios y encargos programados", "Apunta, recuerda y programa trabajos que se hacen solos.", ("todo.create", "todo.list", "todo.done", "reminder.create", "schedule.create", "project.list")),
    Agent("guardian", "Nube y servidores", "Azure, Entra, Intune y Docker", "En sistemas de clientes, solo lectura.", ("azure.query", "docker.list", "docker.logs", "docker.control")),
    Agent("analyst", "Mejorarse", "Cambia su propio código cuando se lo pides", "Trabaja sobre una copia, pasa las pruebas y solo se instala si dices que sí. Si algo va mal, vuelve atrás.", ("self.improve",)),
]
AGENTS = {a.id: a for a in _ALL}
