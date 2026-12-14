"""Dinero en céntimos enteros y reparto exacto del bote."""

from __future__ import annotations

BPS = 10_000
PREMIO_BPS = 8_000
ANFITRION_BPS = 1_000


def a_centimos(valor: object) -> int:
    """Convierte bolívares (texto, entero o float) a céntimos enteros."""
    if isinstance(valor, bool):
        raise ValueError("Monto inválido: True")
    if isinstance(valor, int):
        return valor * 100
    texto = str(valor).strip().replace(" ", "")
    if "," in texto and "." in texto:
        texto = texto.replace(".", "").replace(",", ".")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        return int(round(float(texto) * 100))
    except ValueError as exc:
        raise ValueError(f"Monto inválido: {valor!r}") from exc


def formatear(centimos: int) -> str:
    signo = "-" if centimos < 0 else ""
    entero, resto = divmod(abs(int(centimos)), 100)
    miles = f"{entero:,}".replace(",", ".")
    return f"{signo}Bs {miles},{resto:02d}"


def repartir(bote: int, con_anfitrion: bool) -> dict[str, int]:
    """Reparte el bote sin perder ni un céntimo."""
    premio = bote * PREMIO_BPS // BPS
    anfitrion = bote * ANFITRION_BPS // BPS if con_anfitrion else 0
    return {"premio": premio, "anfitrion": anfitrion, "app": bote - premio - anfitrion}
