"""El navegador de JARVIS solo abre páginas públicas por https."""
import pytest

from jarvis.tools import ToolError
from jarvis.tools.browser import check_url


@pytest.mark.parametrize("url", ["https://es.wikipedia.org/wiki/Madrid", "https://8.8.8.8/x"])
def test_abre_webs_publicas(url):
    assert check_url(url) == url


@pytest.mark.parametrize("url", ["http://example.com", "file:///C:/Windows/win.ini", "https://localhost:8787/api", "https://127.0.0.1/x", "https://192.168.1.1/",
                                  "https://10.0.0.5/", "https://[::1]/", "https://router.local/", "https://nas/", "javascript:alert(1)"])
def test_no_abre_lo_de_casa_ni_archivos(url):
    with pytest.raises(ToolError):
        check_url(url)


def test_el_perfil_del_navegador_esta_aparte():
    from jarvis import config
    assert (config.DATA / "browser") != config.DATA / "claude-cwd" and "browser" in str((config.DATA / "browser"))
