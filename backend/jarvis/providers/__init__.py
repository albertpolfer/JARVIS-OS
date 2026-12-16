"""Contrato de los proveedores de razonamiento. Un modelo local futuro solo tiene que cumplirlo."""
from typing import Protocol


class ProviderError(Exception):
    """El proveedor no puede responder; `kind` distingue límite, sesión, tiempo y otros."""
    def __init__(self, message, kind="error"):
        super().__init__(message)
        self.kind = kind


class Provider(Protocol):
    name: str
    execution: str      # "local" o "cloud"

    async def status(self) -> dict: ...

    async def ask(self, prompt: str, *, system: str, schema: dict | None = None, tools: list[str] | None = None,
                  cwd=None, edit: bool = False, timeout: int = 180) -> dict: ...
