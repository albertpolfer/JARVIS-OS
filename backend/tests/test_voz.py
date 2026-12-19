"""La voz: trozos que se pueden decir bien y sin fragmentos diminutos."""
from jarvis import live


def test_primer_trozo_no_es_un_fragmento_corto():
    # «Vale, Albert,» suena peor que una frase entera: no se corta en una coma tan pronto.
    said, rest = live.split("Vale, Albert, ahora mismo lo miro y te cuento qué pasa. Luego sigo", True)
    assert said is None or len(said) > 24


def test_primer_trozo_sale_en_la_coma_si_la_frase_es_larga():
    said, rest = live.split("Tienes tres reuniones hoy, la primera a las nueve y media. Luego sigo", True)
    assert said == "Tienes tres reuniones hoy," and rest.startswith(" la primera")
