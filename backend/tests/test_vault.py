"""El vault se mantiene al día con GitHub sin perder nada."""
import subprocess

import pytest

from jarvis import vault_sync


def git(cwd, *a):
    return subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True, check=True).stdout


@pytest.fixture
def repos(tmp_path, monkeypatch):
    monkeypatch.setattr(vault_sync.db, "get_setting", lambda k: None)
    monkeypatch.setattr(vault_sync, "notify", type("N", (), {"send": staticmethod(lambda *a, **k: None)}))
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(tmp_path / "remote.git")], check=True)
    subprocess.run(["git", "clone", "-q", str(tmp_path / "remote.git"), str(tmp_path / "vault")], check=True, capture_output=True)
    (tmp_path / "vault/a.md").write_text("uno")
    git(tmp_path / "vault", "add", "-A"); git(tmp_path / "vault", "commit", "-qm", "inicio"); git(tmp_path / "vault", "push", "-q", "-u", "origin", "HEAD:main")
    subprocess.run(["git", "clone", "-q", str(tmp_path / "remote.git"), str(tmp_path / "otro")], check=True, capture_output=True)
    return tmp_path / "vault", tmp_path / "otro"


def test_sube_lo_nuevo_y_no_sube_credenciales(repos):
    vault, otro = repos
    (vault / "nota.md").write_text("hola")
    (vault / ".env").write_text("TOKEN=x")
    assert "subido 1" in vault_sync.sync(vault)
    git(otro, "pull", "-q")
    assert (otro / "nota.md").exists() and not (otro / ".env").exists()
    assert (vault / ".env").exists()        # no se borra, solo no se sube


def test_trae_lo_que_cambia_en_github(repos):
    vault, otro = repos
    (otro / "b.md").write_text("dos"); git(otro, "add", "-A"); git(otro, "commit", "-qm", "b"); git(otro, "push", "-q")
    vault_sync.sync(vault)
    assert (vault / "b.md").read_text() == "dos"
    assert vault_sync.sync(vault) == "al día"


def test_conflicto_no_pierde_nada(repos):
    vault, otro = repos
    (otro / "a.md").write_text("de GitHub"); git(otro, "add", "-A"); git(otro, "commit", "-qm", "x"); git(otro, "push", "-q")
    (vault / "a.md").write_text("de aquí")
    r = vault_sync.sync(vault)
    assert "conflicto" in r
    assert (vault / "a.md").read_text() == "de aquí"
    assert "rebase" not in git(vault, "status")


def test_sin_git_no_hace_nada(tmp_path, monkeypatch):
    monkeypatch.setattr(vault_sync.db, "get_setting", lambda k: None)
    assert "no es un repositorio" in vault_sync.sync(tmp_path)


def test_la_memoria_se_copia_al_vault_sin_secretos_ni_lo_reservado(api, tmp_path):
    from jarvis import db, memory
    memory.save(kind="preferencia", title="Café", body="Solo, sin azúcar.", share=True)
    memory.save(kind="personal", title="Reservado", body="Esto no sale del PC.", share=False)
    memory.save(kind="working", title="De paso", body="Temporal", share=True)
    memory.save(kind="personal", title="Propuesto", body="Sin confirmar", share=True, status="proposed")
    db.set_setting("cloud_private", False)
    vault_sync.export(tmp_path)
    d = tmp_path / vault_sync.FOLDER
    todo = "".join(f.read_text(encoding="utf-8") for f in d.glob("*.md"))      # otras pruebas dejan recuerdos suyos en la misma base
    assert not any(x in todo for x in ("Esto no sale del PC.", "Reservado", "Temporal", "De paso", "Sin confirmar", "Propuesto"))
    assert "Solo, sin azúcar." in (d / "Preferencias.md").read_text(encoding="utf-8")
    before = (d / "Preferencias.md").stat().st_mtime_ns
    vault_sync.export(tmp_path)
    assert (d / "Preferencias.md").stat().st_mtime_ns == before       # sin cambios no se reescribe, y Git no ve nada nuevo
