"""Propulsión por motor comercial de combustible sólido."""

from dataclasses import dataclass
from math import isnan, nan

import numpy as np
from scipy.integrate import solve_ivp

from propulsion.thrust_csv import validate_thrust_curve
from simulation.balance import (
    CONICAL_NOSE, get_cp, get_dry_cg, get_missing_cg_data, validate_structure,
)
from simulation.flight import G, acceleration, apogee, coast_to_apogee, get_drag_factor
from simulation.models import FlightResult


@dataclass(frozen=True)
class SolidRocket:
    """Parámetros de un cohete de combustible sólido, con valores de ejemplo.

    Las masas son las totales del vehículo con el motor instalado. Las
    posiciones se miden desde la base. Si falta algún centro de gravedad
    (`None`), el vuelo se simula igual, pero sin CG.

    Attributes:
        initial_mass_kg: Masa total antes del encendido, en kg.
        final_mass_kg: Masa total al agotarse el motor, en kg.
        initial_cg_m: Centro de gravedad antes del encendido, en m.
        final_cg_m: Centro de gravedad al agotarse el motor, en m.
        length_m: Longitud total, en m.
        body_diameter_m: Diámetro exterior del cuerpo, en m.
        cd: Coeficiente de resistencia a baja velocidad, sin unidades.
        air_density_kg_m3: Densidad del aire en el lanzamiento, en kg/m³.
    """

    initial_mass_kg: float = 0.32
    final_mass_kg: float = 0.30
    initial_cg_m: float | None = 0.26
    final_cg_m: float | None = 0.28
    length_m: float = 0.62
    body_diameter_m: float = 0.05
    cd: float = 0.5
    air_density_kg_m3: float = 1.225


@dataclass(frozen=True)
class SolidDesign:
    """Componentes de un cohete de combustible sólido, con valores de ejemplo.

    De ellos se obtienen las masas totales, el CG y el CP. Los datos que valen
    `None` se desconocen: el vuelo se simula igual, pero sin CG o CP. Los datos
    del motor deben ser los del mismo motor comercial que la curva de empuje.

    La ojiva se supone cónica. Las posiciones se miden desde la base, donde
    termina el motor.

    Attributes:
        airframe_mass_kg: Masa sin motor, carga útil ni contrapeso, en kg.
            Incluye la ojiva y los alerones.
        payload_mass_kg: Masa de la carga útil, en kg. Puede ser cero.
        payload_position_m: Posición del CG de la carga útil, en m.
        counterweight_kg: Masa añadida en la punta de la ojiva, en kg.
        loaded_motor_mass_kg: Masa del motor cargado, en kg.
        burned_motor_mass_kg: Masa del motor después de la combustión, en kg.
        motor_length_m: Longitud del motor, en m.
        length_m: Longitud total, en m.
        body_diameter_m: Diámetro exterior del cuerpo, en m.
        cd: Coeficiente de resistencia a baja velocidad, sin unidades.
        air_density_kg_m3: Densidad del aire en el lanzamiento, en kg/m³.
        nose_length_m: Longitud de la ojiva, en m.
        nose_mass_kg: Masa de la ojiva sin contrapeso, en kg.
        fin_count: Número de alerones: 0, 3, 4 o 6.
        fin_root_chord_m: Cuerda del alerón junto al fuselaje, en m.
        fin_tip_chord_m: Cuerda del alerón en su extremo, en m.
        fin_span_m: Distancia del fuselaje al extremo del alerón, en m.
        fin_sweep_m: Retroceso del borde de ataque entre raíz y extremo, en m.
        fin_base_m: Posición del extremo inferior de la raíz, en m.
        fin_mass_kg: Masa de todos los alerones, en kg.
    """

    airframe_mass_kg: float = 0.25
    payload_mass_kg: float = 0.02
    payload_position_m: float | None = 0.42
    counterweight_kg: float = 0.0
    loaded_motor_mass_kg: float = 0.05
    burned_motor_mass_kg: float = 0.03
    motor_length_m: float | None = 0.07
    length_m: float = 0.62
    body_diameter_m: float = 0.05
    cd: float = 0.5
    air_density_kg_m3: float = 1.225
    nose_length_m: float | None = 0.12
    nose_mass_kg: float | None = 0.03
    fin_count: float | None = 3
    fin_root_chord_m: float | None = 0.10
    fin_tip_chord_m: float | None = 0.05
    fin_span_m: float | None = 0.06
    fin_sweep_m: float | None = 0.05
    fin_base_m: float | None = 0.0
    fin_mass_kg: float | None = 0.02

    @property
    def dry_mass_kg(self):
        """Masa de la estructura, con el nombre que usa `simulation.balance`, en kg."""
        return self.airframe_mass_kg

    @property
    def fixed_mass_kg(self):
        """Masa de todo lo que no es el motor, en kg."""
        return self.airframe_mass_kg + self.payload_mass_kg + self.counterweight_kg

    @property
    def initial_mass_kg(self):
        """Masa total antes del encendido, en kg."""
        return self.fixed_mass_kg + self.loaded_motor_mass_kg

    @property
    def final_mass_kg(self):
        """Masa total después de la combustión, en kg."""
        return self.fixed_mass_kg + self.burned_motor_mass_kg

    @property
    def propellant_mass_kg(self):
        """Masa del propelente: la que pierde el motor al quemarse, en kg."""
        return self.loaded_motor_mass_kg - self.burned_motor_mass_kg


def validate_solid_masses(design):
    """Comprueba que las masas del cohete, de la carga útil y del motor son posibles.

    Args:
        design: Componentes del cohete, de tipo `SolidDesign`.

    Raises:
        ValueError: Si alguna masa no es válida.
    """
    d = design
    positive_values = (d.airframe_mass_kg, d.loaded_motor_mass_kg, d.burned_motor_mass_kg)
    if not all(np.isfinite(x) and x > 0 for x in positive_values):
        raise ValueError("Las masas del cohete y del motor deben ser positivas.")
    if not np.isfinite(d.payload_mass_kg) or d.payload_mass_kg < 0:
        raise ValueError("La masa de la carga útil no puede ser negativa.")
    if d.burned_motor_mass_kg > d.loaded_motor_mass_kg:
        raise ValueError(
            "La masa del motor después de la combustión no puede superar la del motor cargado."
        )


def validate_solid_design(design):
    """Comprueba que los componentes forman un cohete posible. Omite los ausentes.

    Args:
        design: Componentes del cohete, de tipo `SolidDesign`.

    Raises:
        ValueError: Si algún dato no es válido o no cabe en el cohete.
    """
    d = design
    validate_solid_masses(d)
    validate_structure(d)
    if d.payload_position_m is not None and not 0 <= d.payload_position_m <= d.length_m:
        raise ValueError("La carga útil debe quedar dentro del cohete.")
    if d.motor_length_m is not None and not 0 < d.motor_length_m <= d.length_m:
        raise ValueError("El motor debe caber dentro del cohete.")
    validate_solid_rocket(get_solid_rocket(d))


def get_missing_solid_cg_data(design):
    """Enumera los atributos que faltan para calcular el centro de gravedad."""
    names = ["motor_length_m"]
    if design.payload_mass_kg:
        names.append("payload_position_m")
    return (
        *get_missing_cg_data(design),
        *(name for name in names if getattr(design, name) is None),
    )


def get_solid_cg(design, motor_mass_kg):
    """Calcula el centro de gravedad del cohete completo.

    El motor termina en la base y pesa en su punto medio, cargado o quemado.

    Args:
        design: Componentes válidos del cohete, de tipo `SolidDesign`.
        motor_mass_kg: Masa del motor en ese momento, en kg.

    Returns:
        Posición desde la base, en m, o `nan` si faltan datos.
    """
    d = design
    if get_missing_solid_cg_data(d):
        return nan
    components = (
        (d.airframe_mass_kg + d.counterweight_kg, get_dry_cg(d, CONICAL_NOSE)),
        (d.payload_mass_kg, d.payload_position_m or 0),
        (motor_mass_kg, d.motor_length_m / 2),
    )
    return sum(m * x for m, x in components) / sum(m for m, _ in components)


def get_solid_cp(design):
    """Estima el centro de presión, en m desde la base, o `nan` si faltan datos."""
    return get_cp(design, CONICAL_NOSE)


def get_solid_rocket(design):
    """Reduce los componentes a los parámetros que necesita la simulación.

    Args:
        design: Componentes del cohete, de tipo `SolidDesign`.

    Returns:
        `SolidRocket` con las masas totales y el CG, o `None` en su lugar si
        faltan datos.
    """
    d = design
    cgs = (get_solid_cg(d, mass) for mass in (d.loaded_motor_mass_kg, d.burned_motor_mass_kg))
    initial_cg, final_cg = (None if isnan(cg) else cg for cg in cgs)
    return SolidRocket(
        initial_mass_kg=d.initial_mass_kg, final_mass_kg=d.final_mass_kg,
        initial_cg_m=initial_cg, final_cg_m=final_cg,
        length_m=d.length_m, body_diameter_m=d.body_diameter_m, cd=d.cd,
        air_density_kg_m3=d.air_density_kg_m3,
    )


def validate_solid_rocket(rocket):
    """Comprueba que los parámetros describen un cohete posible.

    Args:
        rocket: Parámetros del cohete, de tipo `SolidRocket`.

    Raises:
        ValueError: Si los parámetros no son válidos.
    """
    r = rocket
    positive_values = (r.initial_mass_kg, r.final_mass_kg, r.length_m,
                       r.body_diameter_m, r.air_density_kg_m3)
    if not all(np.isfinite(x) and x > 0 for x in positive_values):
        raise ValueError("Las masas, la densidad y las dimensiones deben ser positivas.")
    if r.final_mass_kg > r.initial_mass_kg:
        raise ValueError("La masa final no puede superar la masa inicial.")
    if not np.isfinite(r.cd) or r.cd < 0:
        raise ValueError("El Cd debe ser no negativo.")
    if not all(cg is None or 0 <= cg <= r.length_m for cg in (r.initial_cg_m, r.final_cg_m)):
        raise ValueError("Los centros de gravedad deben quedar dentro del cohete.")


def simulate_solid(rocket, curve):
    """Simula el ascenso vertical con la curva de empuje de un motor comercial.

    El cohete permanece en tierra hasta que el empuje supera el peso. La masa y
    el centro de gravedad varían linealmente mientras dura la curva. Después, el
    cohete sigue sin empuje hasta el apogeo.

    Args:
        rocket: Parámetros del cohete, de tipo `SolidRocket`.
        curve: Tupla `(tiempos, empujes)` desde el encendido, en s y N.

    Returns:
        `FlightResult` con las series del vuelo. El tiempo cero es el despegue,
        no el encendido.

    Raises:
        ValueError: Si los parámetros o la curva no son válidos, o si el empuje
            nunca supera el peso.
        RuntimeError: Si falla la integración.
    """
    r = rocket
    validate_solid_rocket(r)
    time_samples, thrust_samples = validate_thrust_curve(*curve)
    curve_end = time_samples[-1]
    drag_factor = get_drag_factor(r)

    def mass_at(time):
        """Interpola la masa total, en kg, para un tiempo desde el encendido, en s."""
        return np.interp(time, (0, curve_end), (r.initial_mass_kg, r.final_mass_kg))

    def equations(time, state):
        """Calcula las derivadas del estado con el motor encendido.

        Args:
            time: Tiempo desde el encendido, en s.
            state: Altura (m) y velocidad vertical (m/s).

        Returns:
            Derivadas respecto al tiempo: m/s y m/s².
        """
        altitude, velocity = state
        thrust = np.interp(time, time_samples, thrust_samples)
        return velocity, acceleration(altitude, velocity, mass_at(time), thrust, drag_factor)

    vertical_force = thrust_samples - mass_at(time_samples) * G
    positive_samples = np.flatnonzero(vertical_force > 0)
    if not positive_samples.size:
        raise ValueError("El empuje de la curva nunca supera el peso.")
    first = positive_samples[0]
    liftoff_time = 0.0
    if first > 0:
        liftoff_time = np.interp(
            0, vertical_force[first - 1:first + 1],
            time_samples[first - 1:first + 1],
        )

    # Integrar cada tramo asegura que se tomen en cuenta todos los picos tabulados.
    boundaries = np.r_[liftoff_time, time_samples[time_samples > liftoff_time]]
    state = (0.0, 0.0)
    series = [np.array([[liftoff_time], [0.0], [0.0]])]
    for start, end in zip(boundaries[:-1], boundaries[1:]):
        flight = solve_ivp(
            equations, (start, end), state, events=apogee,
            dense_output=True, rtol=1e-8, atol=1e-10,
        )
        if not flight.success:
            raise RuntimeError(f"No se pudo integrar la curva. {flight.message}")
        segment_times = np.linspace(start, flight.t[-1], 15)[1:]
        series.append(np.vstack((segment_times, flight.sol(segment_times))))
        state = flight.y[:, -1]
        if flight.status == 1:
            break

    times, altitudes, velocities = np.concatenate(series, axis=1)
    if times[-1] == curve_end and velocities[-1] > 0:
        coast = coast_to_apogee(
            curve_end, altitudes[-1], velocities[-1], r.final_mass_kg, drag_factor,
        )
        times, altitudes, velocities = (
            np.r_[series_values, coast_values[1:]]
            for series_values, coast_values in zip((times, altitudes, velocities), coast)
        )
    thrust = np.interp(times, time_samples, thrust_samples, right=0)
    accelerations = acceleration(altitudes, velocities, mass_at(times), thrust, drag_factor)
    if r.initial_cg_m is None or r.final_cg_m is None:
        cg = np.full(times.size, np.nan)
    else:
        cg = np.interp(times, (0, curve_end), (r.initial_cg_m, r.final_cg_m))
    powered_ascent_end = min(curve_end, times[-1]) - liftoff_time
    return FlightResult(
        times=times - liftoff_time,
        altitudes=altitudes,
        velocities=velocities,
        accelerations=accelerations,
        cg=cg,
        thrust=thrust,
        weight=mass_at(times) * G,
        length_m=r.length_m,
        powered_ascent_end=powered_ascent_end,
    )
