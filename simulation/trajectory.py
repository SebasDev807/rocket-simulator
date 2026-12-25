"""Trayectoria en el plano vertical, del despegue a la caída."""

from dataclasses import dataclass
from math import atan2, cos, degrees, hypot, nan, radians, sin

import numpy as np
from scipy.integrate import solve_ivp

from simulation.flight import G, get_drag_ratio

# Por debajo de esta rapidez, en m/s, la dirección del movimiento no es fiable.
MIN_SPEED = 0.05
# Límites de las condiciones de lanzamiento, en grados y m/s.
MAX_LAUNCH_ANGLE = 45
MAX_WIND = 30
# Duración máxima de la fase sin empuje, en s.
MAX_FALL_TIME = 3600
# Muestras de cada fase: en la guía, con empuje y sin él.
PHASE_SAMPLES = 200


@dataclass(frozen=True)
class Launch:
    """Condiciones que desvían el cohete, con valores de ejemplo.

    Attributes:
        angle_deg: Inclinación de la guía respecto a la vertical, en grados. Es
            positiva hacia X positivo.
        rail_length_m: Longitud de la guía de lanzamiento, en m.
        wind_m_s: Viento horizontal constante, en m/s. Es positivo si sopla hacia
            X positivo.
    """

    angle_deg: float = 5.0
    rail_length_m: float = 1.0
    wind_m_s: float = 0.0


@dataclass(frozen=True, eq=False)
class Trajectory:
    """Posiciones y, si se conocen, velocidades a lo largo de un recorrido.

    Attributes:
        times: Instantes en orden creciente, en s.
        lateral: Desplazamientos laterales desde el lanzamiento, en m.
        altitudes: Alturas sobre el lanzamiento, en m.
        lateral_velocities: Velocidades horizontales, en m/s, o `None`.
        vertical_velocities: Velocidades verticales, en m/s, o `None`.
        wind_m_s: Viento horizontal durante el recorrido, en m/s.
    """

    times: np.ndarray
    lateral: np.ndarray
    altitudes: np.ndarray
    lateral_velocities: np.ndarray | None = None
    vertical_velocities: np.ndarray | None = None
    wind_m_s: float = 0.0

    @property
    def has_velocities(self):
        """Si se conocen ambas componentes de la velocidad."""
        return self.lateral_velocities is not None and self.vertical_velocities is not None

    def find_nearest_time(self, lateral, altitude):
        """Busca el punto del recorrido más cercano a una posición.

        Considera también los puntos intermedios entre muestras. Si varios están
        a la misma distancia, elige el primero.

        Args:
            lateral: Desplazamiento lateral, en m.
            altitude: Altura, en m.

        Returns:
            Instante de ese punto, en s.
        """
        points = np.column_stack((self.lateral, self.altitudes))
        target = np.array((lateral, altitude))
        steps = np.diff(points, axis=0)
        lengths = (steps**2).sum(axis=1)
        projections = ((target - points[:-1]) * steps).sum(axis=1)
        # Un tramo sin longitud, como la espera en tierra, se reduce a su inicio.
        fractions = np.divide(projections, lengths, out=np.zeros(lengths.size), where=lengths > 0)
        fractions = fractions.clip(0, 1)
        distances = ((points[:-1] + fractions[:, None] * steps - target) ** 2).sum(axis=1)
        nearest = int(distances.argmin())
        start, end = self.times[nearest:nearest + 2]
        return float(start + fractions[nearest] * (end - start))

    def get_position(self, time):
        """Interpola la posición en un instante.

        Args:
            time: Instante, en s.

        Returns:
            Tupla `(desplazamiento lateral, altura)`, en m.
        """
        return tuple(
            float(np.interp(time, self.times, values))
            for values in (self.lateral, self.altitudes)
        )

    def get_angle(self, time):
        """Calcula el ángulo entre la velocidad y la vertical ascendente.

        Args:
            time: Instante, en s.

        Returns:
            Ángulo entre 0° (sube recto) y 180° (baja recto), o `nan` si la
            velocidad se desconoce o es prácticamente cero.
        """
        if not self.has_velocities:
            return nan
        horizontal, vertical = (
            float(np.interp(time, self.times, values))
            for values in (self.lateral_velocities, self.vertical_velocities)
        )
        if hypot(horizontal, vertical) < MIN_SPEED:
            return nan
        return degrees(atan2(abs(horizontal), vertical))


def validate_launch(launch):
    """Comprueba las condiciones de lanzamiento.

    Args:
        launch: Condiciones, de tipo `Launch`.

    Raises:
        ValueError: Si algún valor no es válido.
    """
    if not abs(launch.angle_deg) <= MAX_LAUNCH_ANGLE:
        raise ValueError(
            f"El ángulo de lanzamiento debe estar entre -{MAX_LAUNCH_ANGLE}° y {MAX_LAUNCH_ANGLE}°."
        )
    if not 0 < launch.rail_length_m < float("inf"):
        raise ValueError("La guía de lanzamiento debe medir más de cero.")
    if not abs(launch.wind_m_s) <= MAX_WIND:
        raise ValueError(f"El viento no puede superar {MAX_WIND} m/s.")


def simulate_trajectory(result, drag_factor, launch):
    """Calcula el recorrido en el plano vertical, del despegue a la caída.

    Usa el empuje y la masa de un vuelo ya simulado, y conserva su tiempo cero.
    El cohete es una masa puntual: recorre recto la guía y, al dejarla, se orienta
    al instante contra el aire que recibe, como uno muy estable. Por eso gira
    hacia el viento mientras tiene empuje. Cae sin paracaídas y con la
    misma resistencia que al subir.

    Args:
        result: `FlightResult` de cualquiera de los modos de propulsión.
        drag_factor: Factor de resistencia de `get_drag_factor`, en kg/m.
        launch: Condiciones válidas, de tipo `Launch`.

    Returns:
        `Trajectory` hasta que el cohete toca el suelo. Si no despega, se queda
        en el punto de lanzamiento.

    Raises:
        RuntimeError: Si falla la integración.
    """
    if result.liftoff_time is None:
        still = np.zeros(result.times.size)
        return Trajectory(result.times, still, still, still, still)

    # Solo la fase con empuje: su último instante puede repetirse con empuje cero.
    burnout = result.powered_ascent_end
    powered_samples = slice(0, np.searchsorted(result.times, burnout) + 1)
    sample_times = result.times[powered_samples]
    sample_thrusts = result.thrust[powered_samples]
    sample_masses = result.weight[powered_samples] / G
    final_mass = result.weight[-1] / G
    angle = radians(launch.angle_deg)
    rail = np.array((sin(angle), cos(angle)))
    wind = np.array((launch.wind_m_s, 0.0))
    gravity = np.array((0.0, -G))

    def get_derivatives(time, state, is_powered, on_rail):
        """Calcula las derivadas de la posición (m) y de la velocidad (m/s)."""
        velocity = state[2:]
        thrust, mass = 0.0, final_mass
        if is_powered:
            thrust = np.interp(time, sample_times, sample_thrusts)
            mass = np.interp(time, sample_times, sample_masses)
        if on_rail:
            # La guía anula las fuerzas laterales, también la del viento.
            speed = velocity @ rail
            drag = drag_factor * get_drag_ratio(abs(speed), state[1]) * speed * abs(speed)
            along = (thrust - drag) / mass - G * rail[1]
            if state[:2] @ rail <= 0:
                along = max(along, 0)
            return *velocity, *(along * rail)
        airflow = velocity - wind
        airspeed = hypot(*airflow)
        heading = airflow / airspeed if airspeed > MIN_SPEED else rail
        drag = drag_factor * get_drag_ratio(airspeed, state[1]) * airspeed * airflow
        force = thrust * heading - drag
        return *velocity, *(force / mass + gravity)

    def touchdown(_time, state, *_phase):
        """Evento terminal: devuelve la altura, en m."""
        return state[1]

    def rail_exit(_time, state, _is_powered, on_rail):
        """Evento terminal: devuelve la distancia recorrida tras la guía, en m."""
        return state[:2] @ rail - launch.rail_length_m if on_rail else 1.0

    touchdown.terminal = rail_exit.terminal = True
    touchdown.direction = -1
    rail_exit.direction = 1

    time, state = result.liftoff_time, np.zeros(4)
    is_powered, on_rail = burnout > time, True
    pieces = [np.zeros((5, 1))]
    pieces[0][0] = time
    while True:
        # El paso máximo evita saltarse los picos de la curva de empuje.
        end = burnout if is_powered else time + MAX_FALL_TIME
        phase = solve_ivp(
            get_derivatives, (time, end), state, args=(is_powered, on_rail),
            events=(touchdown, rail_exit), dense_output=True, rtol=1e-8, atol=1e-9,
            max_step=(burnout - result.liftoff_time) / 200 if is_powered else np.inf,
        )
        if not phase.success:
            raise RuntimeError(f"No se pudo calcular la trayectoria. {phase.message}")
        times = np.linspace(time, phase.t[-1], PHASE_SAMPLES + 1)[1:]
        pieces.append(np.vstack((times, phase.sol(times))))
        time, state = phase.t[-1], phase.y[:, -1]
        if phase.t_events[0].size:
            break
        if phase.t_events[1].size:
            on_rail = False
            is_powered = is_powered and time < burnout
        elif is_powered:
            is_powered = False
        else:
            raise RuntimeError("La trayectoria no llega al suelo.")
    times, lateral, altitudes, lateral_velocities, vertical_velocities = np.hstack(pieces)
    # El evento encuentra el suelo salvo por un error de redondeo.
    altitudes[-1] = 0
    return Trajectory(
        times, lateral, altitudes, lateral_velocities, vertical_velocities, launch.wind_m_s,
    )
