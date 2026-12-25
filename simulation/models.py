"""Modelos de datos compartidos por los modos de propulsión."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, eq=False)
class FlightResult:
    """Resultado de un vuelo hasta el apogeo.

    Todas las series tienen la misma longitud y comparten el eje de tiempo.
    El tiempo cero es el despegue, salvo en un cohete de agua sobrecargado:
    entonces es la apertura de la boquilla y el vuelo incluye la espera en la
    plataforma.

    Attributes:
        times: Instantes desde el tiempo cero, en s.
        altitudes: Alturas sobre el punto de despegue, en m.
        velocities: Velocidades verticales, en m/s.
        accelerations: Aceleraciones verticales, en m/s².
        cg: Posiciones del centro de gravedad medidas desde la base, en m.
            Son `nan` si faltan datos para calcularlas.
        thrust: Empujes del motor, en N.
        weight: Pesos del cohete, en N.
        length_m: Longitud total del cohete, en m.
        powered_ascent_end: Instante en que termina el ascenso con empuje, en s.
            Si no despega, instante en que cesa el chorro.
        liftoff_time: Instante del despegue, en s, o `None` si no despega.
    """

    times: np.ndarray
    altitudes: np.ndarray
    velocities: np.ndarray
    accelerations: np.ndarray
    cg: np.ndarray
    thrust: np.ndarray
    weight: np.ndarray
    length_m: float
    powered_ascent_end: float
    liftoff_time: float | None = 0.0

    @property
    def cg_from_tip(self):
        """Posiciones del centro de gravedad medidas desde la punta de la ojiva, en m."""
        return self.length_m - self.cg
