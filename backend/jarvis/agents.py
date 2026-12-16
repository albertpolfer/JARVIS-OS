"""Agentes: instrucciones, responsabilidades y herramientas. No son procesos: se activan al recibir trabajo."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    role: str
    instructions: str
    tools: tuple[str, ...]


_ALL = [
    Agent("core", "JARVIS", "Coordina, conversa y decide quién trabaja",
          "Entiende qué quiere Albert, responde tú si basta y, si no, pasa el trabajo al agente adecuado.",
          ("memory.search", "memory.propose", "todo.create", "todo.list", "reminder.create", "calc")),
    Agent("developer", "Developer", "Código, Git, pruebas y depuración",
          "Lee el estado del repositorio antes de proponer cambios. Los trabajos de código van por code.job, en una carpeta autorizada.",
          ("git.status", "git.log", "git.diff", "git.commit", "git.push", "fs.list", "fs.read", "fs.search", "fs.write", "code.job", "script.list", "script.run")),
    Agent("systems", "Systems", "Windows, red, Docker, Azure y Microsoft 365",
          "Diagnostica primero con consultas de lectura. En sistemas de clientes, solo lectura.",
          ("system.status", "system.info", "system.processes", "system.services", "system.service_control", "powershell.query", "app.launch",
           "docker.list", "docker.logs", "docker.control", "azure.query", "script.list", "script.run")),
    Agent("research", "Research", "Investigación web con fuentes",
          "Formula una pregunta completa y concreta. No incluyas datos personales ni de clientes en la búsqueda.", ("web.research",)),
    Agent("personal", "Personal", "Tareas, recordatorios y organización",
          "Convierte lo que pide Albert en tareas o recordatorios con fecha clara.",
          ("todo.create", "todo.list", "reminder.create", "schedule.create", "memory.search", "memory.propose")),
    Agent("project", "Project", "Seguimiento, hitos y decisiones",
          "Da el estado, el siguiente paso y la fecha. Señala lo que esté parado.",
          ("project.list", "todo.create", "todo.list", "git.status", "git.log", "fs.list", "fs.read", "fs.search", "fs.write", "memory.search", "memory.propose")),
    Agent("guardian", "Guardian", "Salud del equipo, espacio y copias",
          "Vigila recursos y avisa solo cuando haya algo que hacer.",
          ("system.status", "system.processes", "system.services", "powershell.query", "docker.list", "reminder.create")),
    Agent("analyst", "Analyst", "Datos, cálculos y comparaciones",
          "Calcula con herramientas, no de memoria. Elige tabla para comparar y barras para cifras.",
          ("calc", "data.profile", "fs.list", "fs.read", "fs.search", "fs.write")),
]
AGENTS = {a.id: a for a in _ALL}
