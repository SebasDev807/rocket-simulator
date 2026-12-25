"""Física del vuelo vertical compartida por todos los modos de propulsión."""

from math import pi

import numpy as np
from scipy.integrate import solve_ivp

from simulation.atmosphere import get_air

# Aceleración de la gravedad, en m/s².
G = 9.81

# Cd respecto al de baja velocidad según el número de Mach. Es una curva genérica
# y aproximada: no procede de mediciones ni corresponde a un cohete concreto.
DRAG_RISE_MACHS = (0.8, 0.9, 1.0, 1.1, 1.2, 1.5, 2.0, 3.0, 4.0, 5.0)
DRAG_RISE_RATIOS = (1.0, 1.1, 1.5, 1.7, 1.7, 1.5, 1.25, 1.0, 0.85, 0.8)


def get_drag_factor(rocket):
    """Calcula el factor de la resistencia a baja velocidad y en el lanzamiento.

    Args:
        rocket: Cohete con `body_diameter_m`, `air_density_kg_m3` y `cd`.

    Returns:
        Factor `0.5 * densidad * Cd * área frontal`, en kg/m. Para otra rapidez
        o altura se corrige con `get_drag_ratio`.
    """
    frontal_area = pi * (rocket.body_diameter_m / 2) ** 2
    return 0.5 * rocket.air_density_kg_m3 * rocket.cd * frontal_area


def get_drag_ratio(speed, altitude):
    """Corrige el factor de resistencia según el Mach y la densidad del aire.

    La altura se mide desde el lanzamiento, que se supone al nivel del mar. De la
    atmósfera estándar se toman la velocidad del sonido y la proporción en que
    baja la densidad, no su valor. Admite escalares o arreglos de NumPy.

    Args:
        speed: Rapidez respecto al aire, en m/s.
        altitude: Altura sobre el lanzamiento, en m.

    Returns:
        Cociente, sin unidades, por el que se multiplica `get_drag_factor`.
    """
    density_ratio, speed_of_sound = get_air(altitude)
    return density_ratio * np.interp(speed / speed_of_sound, DRAG_RISE_MACHS, DRAG_RISE_RATIOS)


def acceleration(altitude, velocity, mass, thrust, drag_factor):
    """Calcula la aceleración vertical a partir de empuje, resistencia y peso.

    Admite escalares o arreglos de NumPy de la misma longitud.

    Args:
        altitude: Altura sobre el lanzamiento, en m.
        velocity: Velocidad vertical, en m/s.
        mass: Masa total, en kg.
        thrust: Empuje, en N.
        drag_factor: Factor de resistencia de `get_drag_factor`, en kg/m.

    Returns:
        Aceleración vertical, en m/s², positiva hacia arriba.
    """
    speed = np.abs(velocity)
    drag = drag_factor * get_drag_ratio(speed, altitude) * velocity * speed
    return (thrust - drag) / mass - G


def apogee(_time, state):
    """Evento de `solve_ivp` que detecta el apogeo.

    Es terminal y solo se activa cuando la velocidad cruza cero al descender.

    Args:
        _time: Tiempo, en s. No se usa, pero lo exige la firma de SciPy.
        state: Estado cuyo segundo elemento es la velocidad, en m/s.

    Returns:
        Velocidad vertical, en m/s.
    """
    return state[1]


apogee.terminal = True
apogee.direction = -1


def coast_to_apogee(time, altitude, velocity, mass, drag_factor):
    """Integra el ascenso sin empuje hasta el apogeo, con masa constante.

    Args:
        time: Instante inicial, en s.
        altitude: Altura inicial, en m.
        velocity: Velocidad vertical inicial, en m/s. Debe ser positiva.
        mass: Masa del cohete sin propelente útil, en kg.
        drag_factor: Factor de resistencia de `get_drag_factor`, en kg/m.

    Returns:
        Tupla `(tiempos, alturas, velocidades)` en s, m y m/s. La primera
        muestra corresponde al estado inicial.

    Raises:
        RuntimeError: Si la integración termina sin encontrar el apogeo.
    """
    def equations(_time, state):
        """Devuelve las derivadas de altura (m/s) y velocidad (m/s²)."""
        altitude, velocity = state
        return velocity, acceleration(altitude, velocity, mass, 0, drag_factor)

    # La gravedad sola establece una cota superior para el tiempo hasta v = 0.
    end = time + velocity / G + 1
    flight = solve_ivp(
        equations, (time, end), (altitude, velocity),
        events=apogee, dense_output=True, rtol=1e-8, atol=1e-10,
    )
    if flight.status != 1:
        raise RuntimeError(f"No se encontró el apogeo. {flight.message}")
    times = np.linspace(time, flight.t[-1], 401)
    altitudes, velocities = flight.sol(times)
    return times, altitudes, velocities
