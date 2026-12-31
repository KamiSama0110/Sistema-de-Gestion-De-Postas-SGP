"""Pruebas de avisos de arranque."""

from types import SimpleNamespace

from app.main import avisos_de_arranque


def test_aviso_seed_fuera_de_desarrollo(caplog):
    config = SimpleNamespace(SEED_DB=True, DEBUG=False)

    with caplog.at_level("WARNING"):
        avisos_de_arranque(config)

    assert any("SEED_DB" in mensaje and "demostración" in mensaje for mensaje in caplog.messages)


def test_sin_aviso_seed_en_debug(caplog):
    config = SimpleNamespace(SEED_DB=True, DEBUG=True)

    with caplog.at_level("WARNING"):
        avisos_de_arranque(config)

    assert not [m for m in caplog.messages if "SEED_DB" in m]


def test_sin_aviso_seed_desactivado(caplog):
    config = SimpleNamespace(SEED_DB=False, DEBUG=False)

    with caplog.at_level("WARNING"):
        avisos_de_arranque(config)

    assert not [m for m in caplog.messages if "SEED_DB" in m]
