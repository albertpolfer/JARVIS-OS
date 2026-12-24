"""Las notas de MegaMind en la pantalla de memoria: salen, se enlazan, se buscan y se leen; lo demás del PC, no."""
import pytest

from jarvis import recall


@pytest.fixture
def vault(tmp_path, monkeypatch):
    v = tmp_path / "vault"
    for p, t in {"🏠 MegaMind.md": "# Inicio\n[[Notaría Pérez]] y [[02 - Clientes/Notaría Pérez|ella]] y [[No existe]]", "02 - Clientes/Notaría Pérez.md": "---\ntipo: cliente\nactualizado: 2026-12-01\n---\n\n# Notaría\nMigración del [[Correo#Paso 2]] pendiente de zarzamora. password: Zx9!kLmn22",
                 "05 - Conocimiento/Azure/Correo.md": "Sin enlaces", ".claude-code/chat.md": "copia", "12 - Memoria JARVIS/Personal.md": "copia", "02 - Clientes/hoja.txt": "x"}.items():
        (v / p).parent.mkdir(parents=True, exist_ok=True)
        (v / p).write_text(t, encoding="utf-8")
    (tmp_path / "fuera.md").write_text("secreto")
    monkeypatch.setattr(recall.db, "get_setting", lambda k: str(v) if k == "vault" else None)
    return v


def test_salen_todas_con_sus_enlaces(vault):
    r = recall.notes()
    assert {n["title"]: (n["folder"]) for n in r["notes"]} == {"🏠 MegaMind": "MegaMind", "Notaría Pérez": "Clientes", "Correo": "Conocimiento"}
    assert next(n for n in r["notes"] if n["title"] == "Notaría Pérez")["updated"] == "2026-12-01"
    assert len(r["links"]) == 2
    (vault / "05 - Conocimiento/Azure/Correo.md").unlink()
    assert len(recall.notes()["notes"]) == 2 and len(recall.notes()["links"]) == 1


def test_se_lee_sin_cabecera_ni_claves_y_nada_de_fuera(vault):
    n = recall.note("02 - Clientes/Notaría Pérez.md")
    assert n["text"].startswith("# Notaría") and "Zx9!" not in n["text"]
    for x in ("../fuera.md", str(vault.parent / "fuera.md"), "02 - Clientes/hoja.txt", ".claude-code/chat.md", "12 - Memoria JARVIS/Personal.md", "no.md", "a\0.md", ""):
        assert recall.note(x) is None, x


def test_se_buscan_por_lo_que_dicen(vault):
    recall.refresh(force=True)
    assert [h["id"] for h in recall.find_notes("zarzamora")] == ["02 - Clientes/Notaría Pérez.md"]


def test_sin_vault_no_falla(monkeypatch):
    monkeypatch.setattr(recall.db, "get_setting", lambda k: "")
    assert recall.notes() == {"notes": [], "links": []} and recall.note("a.md") is None and recall.find_notes("algo") == []
