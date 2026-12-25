"""Atmósfera estándar (ISA): densidad y velocidad del sonido según la altura."""

import numpy as np

# Constante del aire seco, en J/(kg·K), y su índice adiabático, sin unidades.
AIR_GAS_CONSTANT = 287.05287
AIR_GAMMA = 1.4
# Gravedad con la que se define la atmósfera estándar, en m/s².
STANDARD_GRAVITY = 9.80665

# Capas: altura de la base (m), temperatura en ella (K) y gradiente (K/m).
BASE_ALTITUDES = np.array((0.0, 11000.0, 20000.0, 32000.0, 47000.0))
BASE_TEMPERATURES = np.array((288.15, 216.65, 216.65, 228.65, 270.65))
LAPSE_RATES = np.array((-0.0065, 0.0, 0.001, 0.0028, 0.0))


def get_layer_pressure_ratio(altitude, temperature, layer):
    """Calcula la presión respecto a la de la base de una capa.

    Args:
        altitude: Altura, en m.
        temperature: Temperatura a esa altura, en K.
        layer: Índice de la capa que contiene esa altura.

    Returns:
        Cociente de presiones, sin unidades.
    """
    base_temperature, lapse = BASE_TEMPERATURES[layer], LAPSE_RATES[layer]
    is_isothermal = lapse == 0
    factor = STANDARD_GRAVITY / AIR_GAS_CONSTANT
    # El gradiente ficticio evita dividir entre cero en las capas isotermas.
    safe_lapse = np.where(is_isothermal, 1, lapse)
    return np.where(
        is_isothermal,
        np.exp(-factor * (altitude - BASE_ALTITUDES[layer]) / base_temperature),
        (temperature / base_temperature) ** (-factor / safe_lapse),
    )


def get_base_pressure_ratios():
    """Calcula la presión en la base de cada capa respecto a la del nivel del mar.

    Returns:
        Arreglo de cocientes, sin unidades.
    """
    layers = np.arange(BASE_ALTITUDES.size - 1)
    steps = get_layer_pressure_ratio(BASE_ALTITUDES[1:], BASE_TEMPERATURES[1:], layers)
    return np.r_[1, np.cumprod(steps)]


BASE_PRESSURE_RATIOS = get_base_pressure_ratios()


def get_air(altitude):
    """Calcula las propiedades del aire estándar a una altura.

    Admite un escalar o un arreglo. Las alturas negativas se tratan como cero y,
    por encima de 47 km, la temperatura se mantiene constante.

    Args:
        altitude: Altura sobre el nivel del mar, en m.

    Returns:
        Tupla `(densidad relativa, velocidad del sonido)`: la primera respecto a
        la del nivel del mar, sin unidades, y la segunda en m/s.
    """
    altitude = np.maximum(altitude, 0)
    temperature = np.interp(altitude, BASE_ALTITUDES, BASE_TEMPERATURES)
    layer = np.searchsorted(BASE_ALTITUDES, altitude, side="right") - 1
    pressure_ratio = BASE_PRESSURE_RATIOS[layer] * get_layer_pressure_ratio(
        altitude, temperature, layer,
    )
    density_ratio = pressure_ratio * BASE_TEMPERATURES[0] / temperature
    return density_ratio, np.sqrt(AIR_GAMMA * AIR_GAS_CONSTANT * temperature)
