"""Catálogo de motores comerciales y propios, y datos derivados de una curva de empuje."""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from propulsion.thrust_csv import validate_thrust_curve
from simulation.flight import G

CATALOG_PATH = Path(__file__).with_name("motores.json")


@dataclass(frozen=True, eq=False)
class Motor:
    """Motor del catálogo, con datos publicados o propios.

    Attributes:
        name: Fabricante y modelo, por ejemplo `Estes C6`.
        loaded_mass_g: Masa antes del encendido, en g.
        burned_mass_g: Masa al terminar la combustión, en g. Es la masa cargada
            menos la del propelente: aún incluye el retardo y la expulsión.
        length_mm: Longitud, en mm.
        diameter_mm: Diámetro exterior, en mm.
        certified_impulse_ns: Impulso total certificado, en N·s, o `None` si no
            está certificado.
        source_url: Página de la que proviene la curva, o `None` si el motor es propio.
        curve: Tupla `(tiempos, empujes)` de arreglos, en s y N.
    """

    name: str
    loaded_mass_g: float
    burned_mass_g: float
    length_mm: float
    diameter_mm: float
    certified_impulse_ns: float | None
    source_url: str | None
    curve: tuple[np.ndarray, np.ndarray]


def load_catalog(path=CATALOG_PATH):
    """Lee el catálogo y valida la curva de cada motor.

    Args:
        path: Ruta del archivo JSON.

    Returns:
        Diccionario de nombre a `Motor`, en el orden del archivo.

    Raises:
        OSError: Si no se puede abrir el archivo.
        ValueError: Si el contenido o alguna curva no son válidos.
    """
    entries = json.loads(Path(path).read_text(encoding="utf-8"))
    motors = (
        Motor(
            name=f"{entry['manufacturer']} {entry['model']}",
            loaded_mass_g=entry["loaded_mass_g"],
            burned_mass_g=entry["loaded_mass_g"] - entry["propellant_mass_g"],
            length_mm=entry["length_mm"],
            diameter_mm=entry["diameter_mm"],
            certified_impulse_ns=entry["certified_impulse_ns"],
            source_url=entry["source_url"],
            curve=validate_thrust_curve(*zip(*entry["points"])),
        )
        for entry in entries
    )
    return {motor.name: motor for motor in motors}


def get_total_impulse(curve):
    """Integra una curva de empuje por trapecios.

    Args:
        curve: Tupla `(tiempos, empujes)`, en s y N.

    Returns:
        Impulso total, en N·s.
    """
    times, thrusts = curve
    return float(np.trapezoid(thrusts, times))


def get_motor_class(impulse):
    """Determina la clase comercial de un motor.

    La clase A llega hasta 2.5 N·s y cada letra duplica el límite anterior.

    Args:
        impulse: Impulso total, en N·s.

    Returns:
        Clase, por ejemplo `C`, o una fracción como `1/2A` por debajo de la A.
    """
    for limit, name in ((0.3125, "1/8A"), (0.625, "1/4A"), (1.25, "1/2A")):
        if impulse <= limit:
            return name
    letter, limit = "A", 2.5
    while impulse > limit and letter < "Z":
        letter, limit = chr(ord(letter) + 1), 2 * limit
    return letter


def get_specific_impulse(impulse, propellant_mass_kg):
    """Calcula el impulso específico de un motor.

    Args:
        impulse: Impulso total, en N·s.
        propellant_mass_kg: Masa del propelente, en kg.

    Returns:
        Impulso específico, en s, o `nan` si no hay propelente.
    """
    if propellant_mass_kg <= 0:
        return float("nan")
    return impulse / (propellant_mass_kg * G)
