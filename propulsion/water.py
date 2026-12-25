"""Propulsión por agua y aire comprimido."""

from dataclasses import dataclass
from math import pi, sqrt

import numpy as np
from scipy.integrate import solve_ivp

from simulation.balance import get_dry_cg, validate_structure
from simulation.flight import G, acceleration, apogee, coast_to_apogee, get_drag_factor
from simulation.models import FlightResult

# Densidad del agua, en kg/m³.
WATER_DENSITY = 1000.0
# Índice adiabático del aire, sin unidades.
GAMMA = 1.4
# Aceleración neta mínima para despegar, en m/s². Es positiva para que un empuje
# casi igual al peso no se confunda con un apogeo inmediato.
LIFTOFF_ACCELERATION = 1e-3


@dataclass(frozen=True)
class WaterRocket:
    """Parámetros de un cohete de agua, con valores de demostración.

    Las posiciones se miden desde la salida de agua. Los datos de la ojiva y de los
    alerones pueden ser `None`: el vuelo se simula igual, pero sin CG o CP.

    Attributes:
        bottle_volume_l: Volumen interior de la botella, en L.
        water_volume_l: Volumen inicial de agua, en L.
        gauge_pressure_bar: Presión manométrica inicial del aire, en bar.
        dry_mass_kg: Masa sin agua ni contrapeso, en kg. Incluye la ojiva y los
            alerones.
        counterweight_kg: Masa añadida en la punta de la ojiva, en kg.
        length_m: Longitud total, en m.
        body_diameter_m: Diámetro exterior del cuerpo, en m.
        nozzle_diameter_m: Diámetro de la salida de agua, en m.
        water_column_base_m: Posición de la base de la columna de agua, en m.
        nose_length_m: Longitud de la ojiva, en m.
        nose_mass_kg: Masa de la ojiva sin contrapeso, en kg.
        fin_count: Número de alerones: 0, 3, 4 o 6.
        fin_root_chord_m: Cuerda del alerón junto al fuselaje, en m.
        fin_tip_chord_m: Cuerda del alerón en su extremo, en m.
        fin_span_m: Distancia del fuselaje al extremo del alerón, en m.
        fin_sweep_m: Retroceso del borde de ataque entre raíz y extremo, en m.
        fin_base_m: Posición del extremo inferior de la raíz, en m.
        fin_mass_kg: Masa de todos los alerones, en kg.
        cd: Coeficiente de resistencia a baja velocidad, sin unidades.
        ambient_pressure_pa: Presión atmosférica, en Pa.
        air_density_kg_m3: Densidad del aire en el lanzamiento, en kg/m³.
    """

    bottle_volume_l: float = 3.0
    water_volume_l: float = 0.90
    gauge_pressure_bar: float = 1.0
    dry_mass_kg: float = 0.28
    counterweight_kg: float = 0.0
    length_m: float = 0.62
    body_diameter_m: float = 0.13
    nozzle_diameter_m: float = 0.010
    water_column_base_m: float = 0.04
    nose_length_m: float | None = 0.15
    nose_mass_kg: float | None = 0.04
    fin_count: float | None = 4
    fin_root_chord_m: float | None = 0.12
    fin_tip_chord_m: float | None = 0.07
    fin_span_m: float | None = 0.10
    fin_sweep_m: float | None = 0.05
    fin_base_m: float | None = 0.0
    fin_mass_kg: float | None = 0.045
    cd: float = 0.5
    ambient_pressure_pa: float = 101325.0
    air_density_kg_m3: float = 1.225

    @property
    def empty_mass_kg(self):
        """Masa sin agua, con el contrapeso incluido, en kg."""
        return self.dry_mass_kg + self.counterweight_kg


def get_liftoff_water_limit(rocket):
    """Calcula el volumen de agua con el que el empuje inicial iguala el peso.

    Args:
        rocket: Parámetros del cohete, de tipo `WaterRocket`.

    Returns:
        Volumen límite, en L. El cohete solo despega de inmediato con menos
        agua. Es negativo si no lo hace ni siquiera vacío.
    """
    nozzle_area = pi * (rocket.nozzle_diameter_m / 2) ** 2
    thrust = 2 * nozzle_area * rocket.gauge_pressure_bar * 1e5
    return (thrust / G - rocket.empty_mass_kg) / WATER_DENSITY * 1000


def validate_rocket(rocket):
    """Comprueba que los parámetros permiten simular el cohete.

    Args:
        rocket: Parámetros del cohete, de tipo `WaterRocket`.

    Raises:
        ValueError: Si los parámetros no son válidos o no hay agua.
    """
    validate_configuration(rocket)
    if rocket.water_volume_l == 0:
        raise ValueError("El volumen de agua debe ser mayor que cero para simular.")


def validate_configuration(rocket):
    """Comprueba que los parámetros describen un cohete posible, también sin agua.

    Args:
        rocket: Parámetros del cohete, de tipo `WaterRocket`.

    Raises:
        ValueError: Si los parámetros no son válidos.
    """
    r = rocket
    if not 0 <= r.water_volume_l < r.bottle_volume_l:
        raise ValueError(
            "El volumen de agua no puede ser negativo y debe ser menor que el de la botella."
        )
    positive_values = (
        r.gauge_pressure_bar, r.dry_mass_kg, r.length_m,
        r.body_diameter_m, r.nozzle_diameter_m, r.ambient_pressure_pa,
        r.air_density_kg_m3,
    )
    if not all(np.isfinite(x) and x > 0 for x in positive_values):
        raise ValueError("Las presiones, la masa, la densidad y las dimensiones deben ser positivas.")
    if not np.isfinite(r.cd) or r.cd < 0:
        raise ValueError("Usa un Cd no negativo.")

    frontal_area = pi * (r.body_diameter_m / 2) ** 2
    initial_water_volume = r.water_volume_l / 1000
    if not 0 <= r.water_column_base_m <= r.length_m - initial_water_volume / frontal_area:
        raise ValueError("La columna de agua estimada debe caber dentro del cohete.")
    validate_structure(r)


def get_cg_and_mass(rocket, water_volume):
    """Calcula el centro de gravedad y la masa total con el agua restante.

    Args:
        rocket: Parámetros válidos del cohete, de tipo `WaterRocket`.
        water_volume: Volumen de agua restante, en m³. Admite arreglos.

    Returns:
        Tupla `(centro de gravedad, masa total)`, en m y kg. El centro de
        gravedad es `nan` si faltan datos de los componentes.
    """
    frontal_area = pi * (rocket.body_diameter_m / 2) ** 2
    water_mass = WATER_DENSITY * water_volume
    total_mass = rocket.empty_mass_kg + water_mass
    water_cg = rocket.water_column_base_m + water_volume / (2 * frontal_area)
    total_cg = (rocket.empty_mass_kg * get_dry_cg(rocket) + water_mass * water_cg) / total_mass
    return total_cg, total_mass


def get_initial_cg_and_weight(rocket):
    """Calcula el centro de gravedad y el peso antes de expulsar agua.

    Sin agua, son los valores en seco, con el contrapeso incluido.

    Args:
        rocket: Parámetros válidos del cohete, de tipo `WaterRocket`.

    Returns:
        Tupla `(centro de gravedad, peso)`, en m y N.
    """
    cg, mass = get_cg_and_mass(rocket, rocket.water_volume_l / 1000)
    return cg, mass * G


def simulate_water(rocket):
    """Simula el ascenso vertical de un cohete de agua hasta el apogeo.

    Integra la expulsión del agua con expansión adiabática del aire. Esta fase
    termina al agotarse el agua, igualarse las presiones o llegar al apogeo. Si
    el cohete sigue subiendo, continúa sin empuje y con masa constante.

    Si el empuje inicial no supera el peso, el cohete espera en la plataforma
    mientras expulsa agua. Despega si al aligerarse el empuje supera el peso; si
    no, el resultado termina al cesar el chorro, con altura cero.

    Args:
        rocket: Parámetros del cohete, de tipo `WaterRocket`.

    Returns:
        `FlightResult` con las series del vuelo. El instante en que cesa el
        chorro aparece repetido si hay una fase sin empuje.

    Raises:
        ValueError: Si los parámetros no son válidos.
        RuntimeError: Si la integración no encuentra un evento de término.
    """
    r = rocket
    validate_rocket(r)
    nozzle_area = pi * (r.nozzle_diameter_m / 2) ** 2
    bottle_volume = r.bottle_volume_l / 1000
    initial_air_volume = bottle_volume - r.water_volume_l / 1000
    initial_pressure = r.ambient_pressure_pa + r.gauge_pressure_bar * 1e5
    initial_sqrt_dp = sqrt(initial_pressure - r.ambient_pressure_pa)
    flow_factor = nozzle_area * sqrt(2 / WATER_DENSITY)
    drag_factor = get_drag_factor(r)

    def water_state(sqrt_dp):
        """Calcula el estado del aire y del agua dentro de la botella.

        Args:
            sqrt_dp: Raíz de la sobrepresión respecto al ambiente, en Pa^0.5.

        Returns:
            Tupla `(presión absoluta, volumen de aire, volumen de agua)`,
            en Pa, m³ y m³.
        """
        pressure = r.ambient_pressure_pa + np.maximum(sqrt_dp, 0) ** 2
        air_volume = initial_air_volume * (initial_pressure / pressure) ** (1 / GAMMA)
        return pressure, air_volume, bottle_volume - air_volume

    def powered_phase(_time, state):
        """Calcula las derivadas del estado mientras se expulsa agua.

        Args:
            _time: Tiempo, en s. No se usa, pero lo exige la firma de SciPy.
            state: Altura (m), velocidad (m/s) y raíz de la sobrepresión (Pa^0.5).

        Returns:
            Derivadas respecto al tiempo: m/s, m/s² y Pa^0.5/s.
        """
        altitude, velocity, sqrt_dp = state
        pressure, air_volume, water_volume = water_state(sqrt_dp)
        mass = r.empty_mass_kg + WATER_DENSITY * max(0, water_volume)
        thrust = 2 * nozzle_area * max(0, sqrt_dp) ** 2
        # Integramos sqrt(P - P_amb) para detectar el equilibrio sin singularidad.
        sqrt_dp_rate = -GAMMA * pressure * flow_factor / (2 * air_volume)
        vertical_acceleration = acceleration(altitude, velocity, mass, thrust, drag_factor)
        return velocity, vertical_acceleration, sqrt_dp_rate

    def water_depleted(_time, state):
        """Evento terminal: devuelve el agua restante, en m³."""
        return water_state(state[2])[2]

    def pressure_equalized(_time, state):
        """Evento terminal: devuelve la raíz de la sobrepresión, en Pa^0.5."""
        return state[2]

    def thrust_at(sqrt_dps):
        """Calcula el empuje, en N, a partir de la raíz de la sobrepresión (Pa^0.5)."""
        return 2 * nozzle_area * np.maximum(sqrt_dps, 0) ** 2

    def pad_phase(time, state):
        """Calcula las derivadas con el cohete apoyado en la plataforma.

        Solo cambia la presión: la plataforma compensa el peso sobrante.

        Args:
            time: Tiempo, en s.
            state: Igual que en `powered_phase`, con velocidad cero.

        Returns:
            Derivadas respecto al tiempo: m/s, m/s² y Pa^0.5/s.
        """
        return 0, 0, powered_phase(time, state)[2]

    def liftoff(time, state):
        """Evento terminal: cruza cero cuando el empuje supera el peso, en m/s²."""
        return powered_phase(time, state)[1] - LIFTOFF_ACCELERATION

    for event in (water_depleted, pressure_equalized):
        event.terminal = True
        event.direction = -1
    liftoff.terminal = True
    liftoff.direction = 1

    liftoff_time = 0.0
    state = (0, 0, initial_sqrt_dp)
    pad_times = np.empty(0)
    pad_sqrt_dps = np.empty(0)
    if powered_phase(0, state)[1] <= LIFTOFF_ACCELERATION:
        # Cota superior del vaciado: la menor presión y el mayor volumen de aire
        # dan el descenso más lento posible de la raíz de la sobrepresión.
        slowest_rate = GAMMA * r.ambient_pressure_pa * flow_factor / (2 * bottle_volume)
        pad = solve_ivp(
            pad_phase, (0, 1.01 * initial_sqrt_dp / slowest_rate), state,
            events=(water_depleted, pressure_equalized, liftoff),
            dense_output=True, rtol=1e-8, atol=1e-10,
        )
        if pad.status != 1:
            raise RuntimeError(f"No se encontró un evento en la plataforma. {pad.message}")
        pad_times = np.linspace(0, pad.t[-1], 401)
        pad_sqrt_dps = pad.sol(pad_times)[2]
        liftoff_time = pad.t[-1] if pad.t_events[2].size else None
        state = pad.y[:, -1]

    if liftoff_time is None:
        water = np.maximum(water_state(pad_sqrt_dps)[2], 0)
        at_rest = np.zeros(pad_times.size)
        total_cg, total_mass = get_cg_and_mass(r, water)
        return FlightResult(
            times=pad_times,
            altitudes=at_rest,
            velocities=at_rest,
            accelerations=at_rest,
            cg=total_cg,
            thrust=thrust_at(pad_sqrt_dps),
            weight=total_mass * G,
            length_m=r.length_m,
            powered_ascent_end=pad_times[-1],
            liftoff_time=None,
        )

    # Con un empuje apenas mayor que el peso, el primer paso puede saltarse un
    # brinco muy corto y dar el apogeo en el despegue: se repite con uno menor.
    for first_step in (None, 1e-3, 1e-4, 1e-5, 1e-6, 1e-7, 1e-8):
        ascent = solve_ivp(
            powered_phase, (liftoff_time, liftoff_time + 120), state,
            events=(water_depleted, pressure_equalized, apogee),
            dense_output=True, rtol=1e-8, atol=1e-10, first_step=first_step,
        )
        if ascent.t[-1] > liftoff_time:
            break
    if ascent.status != 1:
        raise RuntimeError(f"No se encontró un evento en la fase de empuje. {ascent.message}")

    burnout_time = ascent.t[-1]
    times = np.linspace(liftoff_time, burnout_time, 401)
    altitudes, velocities, sqrt_dps = ascent.sol(times)
    water = np.maximum(water_state(sqrt_dps)[2], 0)
    thrust = thrust_at(sqrt_dps)

    if not ascent.t_events[2].size and velocities[-1] > 0:
        final_mass = r.empty_mass_kg + WATER_DENSITY * water[-1]

        coast_times, coast_altitudes, coast_velocities = coast_to_apogee(
            burnout_time, altitudes[-1], velocities[-1], final_mass, drag_factor,
        )
        # El instante repetido conserva el salto de aceleración al cesar el chorro.
        times = np.r_[times, coast_times]
        altitudes = np.r_[altitudes, coast_altitudes]
        velocities = np.r_[velocities, coast_velocities]
        water = np.r_[water, np.full(coast_times.size, water[-1])]
        thrust = np.r_[thrust, np.zeros(coast_times.size)]

    accelerations = acceleration(
        altitudes, velocities, get_cg_and_mass(r, water)[1], thrust, drag_factor,
    )
    if pad_times.size:
        # Se omite la última muestra de la espera, que coincide con el despegue.
        at_rest = np.zeros(pad_times.size - 1)
        times = np.r_[pad_times[:-1], times]
        altitudes = np.r_[at_rest, altitudes]
        velocities = np.r_[at_rest, velocities]
        accelerations = np.r_[at_rest, accelerations]
        water = np.r_[np.maximum(water_state(pad_sqrt_dps[:-1])[2], 0), water]
        thrust = np.r_[thrust_at(pad_sqrt_dps[:-1]), thrust]
    total_cg, total_mass = get_cg_and_mass(r, water)
    return FlightResult(
        times=times,
        altitudes=altitudes,
        velocities=velocities,
        accelerations=accelerations,
        cg=total_cg,
        thrust=thrust,
        weight=total_mass * G,
        length_m=r.length_m,
        powered_ascent_end=burnout_time,
        liftoff_time=liftoff_time,
    )
