"""Número de Mach de un vuelo y momentos en que cruza Mach 1."""

from dataclasses import dataclass

import numpy as np

from simulation.atmosphere import get_air


@dataclass(frozen=True)
class MachCrossing:
    """Paso de un vuelo por Mach 1.

    Attributes:
        time: Instante, en s, con el mismo tiempo cero que el vuelo.
        altitude: Altura sobre el lanzamiento, en m.
        velocity: Velocidad vertical, en m/s. Si el ascenso es vertical, coincide con
            la del sonido.
        is_rising: Si pasa de subsónico a supersónico, y no al revés.
    """

    time: float
    altitude: float
    velocity: float
    is_rising: bool


def get_mach(result):
    """Calcula el número de Mach con la velocidad del sonido a cada altura.

    Args:
        result: `FlightResult` de cualquiera de los modos de propulsión.

    Returns:
        Arreglo sin unidades, con un valor por cada instante del vuelo.
    """
    return np.abs(result.velocities) / get_air(result.altitudes)[1]


def find_mach_one(times, machs):
    """Busca los pasos por Mach 1 de una serie, en orden.

    Args:
        times: Instantes en orden creciente, en s.
        machs: Número de Mach en cada instante.

    Returns:
        Lista de tuplas `(instante, si pasa a supersónico)`. Cada instante, en s,
        se interpola linealmente entre las dos muestras que lo rodean.
    """
    is_supersonic = machs >= 1
    crossings = []
    for index in np.flatnonzero(is_supersonic[1:] != is_supersonic[:-1]):
        before, after = machs[index:index + 2]
        fraction = (1 - before) / (after - before)
        time = times[index] + fraction * (times[index + 1] - times[index])
        crossings.append((float(time), bool(after > before)))
    return crossings


def get_trajectory_mach(trajectory):
    """Calcula el número de Mach de un recorrido en dos dimensiones.

    Usa la rapidez respecto al aire, que con viento difiere de la del suelo.

    Args:
        trajectory: `Trajectory` con velocidades.

    Returns:
        Arreglo sin unidades, con un valor por cada instante del recorrido.
    """
    airspeeds = np.hypot(
        trajectory.lateral_velocities - trajectory.wind_m_s, trajectory.vertical_velocities,
    )
    return airspeeds / get_air(trajectory.altitudes)[1]


def get_trajectory_mach_crossings(trajectory):
    """Busca los pasos por Mach 1 de un recorrido en dos dimensiones, en orden.

    Args:
        trajectory: `Trajectory` con velocidades.

    Returns:
        Lista de `MachCrossing`. Puede incluir otros pasos durante la caída.
    """
    return [
        MachCrossing(
            time, float(np.interp(time, trajectory.times, trajectory.altitudes)),
            float(np.interp(time, trajectory.times, trajectory.vertical_velocities)), is_rising,
        )
        for time, is_rising in find_mach_one(trajectory.times, get_trajectory_mach(trajectory))
    ]


def get_mach_crossings(result):
    """Busca los pasos por Mach 1, en orden.

    Args:
        result: `FlightResult` de cualquiera de los modos de propulsión.

    Returns:
        Lista de `MachCrossing`, vacía si el vuelo no llega a Mach 1.
    """
    return [
        MachCrossing(
            time, float(np.interp(time, result.times, result.altitudes)),
            float(np.interp(time, result.times, result.velocities)), is_rising,
        )
        for time, is_rising in find_mach_one(result.times, get_mach(result))
    ]
