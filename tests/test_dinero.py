import pytest

from bingo777.dinero import a_centimos, formatear, repartir


@pytest.mark.parametrize(
    "valor, esperado",
    [
        ("10,50", 1050),
        ("1.234,56", 123456),
        ("7", 700),
        ("0,01", 1),
        (5, 500),
        (2.5, 250),
    ],
)
def test_a_centimos(valor, esperado):
    assert a_centimos(valor) == esperado


@pytest.mark.parametrize("valor", ["", "abc", "1,2,3", None, True])
def test_a_centimos_rechaza_valores_invalidos(valor):
    with pytest.raises(ValueError):
        a_centimos(valor)


def test_formatear():
    assert formatear(0) == "Bs 0,00"
    assert formatear(5) == "Bs 0,05"
    assert formatear(123456) == "Bs 1.234,56"
    assert formatear(-250) == "-Bs 2,50"


def test_reparto_sin_anfitrion_cuadra_al_centimo():
    for bote in list(range(0, 2000)) + [12345, 999_999, 1_000_001]:
        partes = repartir(bote, con_anfitrion=False)
        assert sum(partes.values()) == bote
        assert partes["anfitrion"] == 0
        assert partes["premio"] == bote * 80 // 100
        assert partes["app"] >= 0


def test_reparto_con_anfitrion_cuadra_al_centimo():
    for bote in range(0, 2000):
        partes = repartir(bote, con_anfitrion=True)
        assert sum(partes.values()) == bote
        assert partes["premio"] == bote * 80 // 100
        assert partes["anfitrion"] == bote * 10 // 100
        assert partes["app"] >= 0


def test_ejemplo_del_readme():
    assert repartir(2000, con_anfitrion=True) == {
        "premio": 1600,
        "anfitrion": 200,
        "app": 200,
    }
