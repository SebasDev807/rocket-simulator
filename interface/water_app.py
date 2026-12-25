"""Ventana de Tkinter para simular cohetes de agua o de combustible sólido."""

import tkinter as tk
from dataclasses import dataclass, replace
from math import floor, isfinite, nan, pi
from tkinter import filedialog, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from numpy import array_equal, interp

from interface.curve_table import CurveTable
from interface.rocket_sketch import RECOMMENDED_MARGIN, RocketSketch, SolidRocketSketch
from propulsion.examples import SOLID_EXAMPLES, WATER_EXAMPLES, get_example_design
from propulsion.motor_catalog import (
    get_motor_class, get_specific_impulse, get_total_impulse, load_catalog,
)
from propulsion.solid import (
    SolidDesign, get_missing_solid_cg_data, get_solid_cg, get_solid_cp, get_solid_rocket,
    simulate_solid, validate_solid_design, validate_solid_masses,
)
from propulsion.thrust_csv import read_thrust_curve, validate_thrust_curve
from propulsion.water import (
    WaterRocket, get_initial_cg_and_weight, get_liftoff_water_limit, simulate_water,
    validate_configuration,
)
from simulation.balance import (
    get_cp, get_missing_cp_data, get_stability_margin, validate_structure,
)
from simulation.fins import (
    SOLID_FINS, WATER_FINS, get_fin_area, get_fin_geometry, get_fin_type,
)
from simulation.flight import G, get_drag_factor
from simulation.models import FlightResult
from simulation.trajectory import Launch, Trajectory, simulate_trajectory, validate_launch
from visualization.plots import CURVES, draw_curve, draw_forces, draw_trajectory

BACKGROUND = "#EEF3F5"
CARD = "#FFFFFF"
TEXT = "#1F2D33"
MUTED = "#5F7079"
BORDER = "#CBD6DB"
ACCENT = "#087F8C"
ACCENT_DARK = "#06636D"

# Modos de propulsión, con su nombre visible en el selector.
WATER = "water"
SOLID = "solid"
MODES = ((WATER, "Cohete de agua"), (SOLID, "Combustible sólido"))

# Opciones de los selectores: cuántas unidades equivalen a la que usa el cohete,
# que es la que vale 1.
PRESSURE_UNITS = {"bar": 1, "psi": 1 / 0.06894757293168361, "kPa": 100}
LENGTH_UNITS = {"mm": 1000, "cm": 100, "m": 1}
MASS_UNITS = {"g": 1000, "kg": 1}
VOLUME_UNITS = {"mL": 1000, "L": 1}
ATMOSPHERE_UNITS = {
    "Pa": 1, "kPa": 1e-3, "bar": 1e-5, "psi": 1 / 6894.757293168361, "atm": 1 / 101325,
}
DENSITY_UNITS = {"kg/m³": 1, "g/cm³": 1e-3}
ANGLE_UNITS = {"°": 1, "rad": pi / 180}
SPEED_UNITS = {"m/s": 1, "km/h": 3.6}
# Unidades del resumen que se pueden elegir: factor desde el SI y decimales.
METRIC_UNITS = {
    "altitude": {"m": (1, 2), "km": (1e-3, 3)},
    "velocity": {"m/s": (1, 2), "km/h": (3.6, 2), "km/s": (1e-3, 4)},
}

# Colores (fondo, texto) del mensaje según su tipo.
MESSAGE_COLORS = {
    "info": ("#E3F1F3", ACCENT_DARK),
    "warning": ("#FFF0CC", "#7A4B00"),
    "error": ("#FBE3E1", "#93231B"),
}



@dataclass(frozen=True)
class Field:
    """Campo editable del formulario.

    Attributes:
        name: Atributo de `WaterRocket` o `SolidDesign` que modifica.
        label: Nombre visible.
        unit: Unidad visible al abrir el formulario.
        units: Opciones del selector, con el factor de cada unidad. Si se
            omite, el campo no tiene dimensiones.
        positive: Si el valor debe ser mayor que cero.
        optional: Si el campo puede quedar vacío, con valor `None`.
        attribute: Atributo que modifica, si no es `name` porque otro modo ya usa
            ese nombre.
    """

    name: str
    label: str
    unit: str
    units: dict[str, float] | None = None
    positive: bool = False
    optional: bool = False
    attribute: str | None = None

    @property
    def target(self):
        """Nombre del atributo que modifica el campo."""
        return self.attribute or self.name

    @property
    def factors(self):
        """Factor de cada unidad admitida, también si no tiene dimensiones."""
        return self.units or {self.unit: 1}


# Páginas del formulario, con sus grupos de campos.
FIELD_PAGES = (
    ("Vuelo", (
        ("Agua y presión", (
            Field("bottle_volume_l", "Volumen de la botella", "L", units=VOLUME_UNITS),
            Field("water_volume_l", "Agua (combustible)", "L", units=VOLUME_UNITS),
            Field("water_column_base_m", "Agua desde la base", "cm", units=LENGTH_UNITS),
            Field("gauge_pressure_bar", "Presión manométrica", "bar", units=PRESSURE_UNITS, positive=True),
            Field("nozzle_diameter_m", "Diámetro de la boquilla", "mm", units=LENGTH_UNITS, positive=True),
        )),
        ("Ambiente", (
            Field("ambient_pressure_pa", "Presión atmosférica", "Pa", units=ATMOSPHERE_UNITS),
            Field("air_density_kg_m3", "Densidad del aire", "kg/m³", units=DENSITY_UNITS),
        )),
    )),
    ("Cohete", (
        ("Fuselaje", (
            Field("length_m", "Longitud total", "cm", units=LENGTH_UNITS, positive=True),
            Field("body_diameter_m", "Diámetro exterior", "cm", units=LENGTH_UNITS, positive=True),
            Field("dry_mass_kg", "Masa sin agua ni contrapeso", "g", units=MASS_UNITS, positive=True),
            Field("cd", "Coeficiente de resistencia", "Cd"),
        )),
        ("Ojiva", (
            Field("nose_length_m", "Longitud de la ojiva", "cm", units=LENGTH_UNITS, positive=True, optional=True),
            Field("nose_mass_kg", "Masa de la ojiva", "g", units=MASS_UNITS, optional=True),
            Field("counterweight_kg", "Contrapeso en la ojiva", "g", units=MASS_UNITS),
        )),
    )),
    ("Alerones", (
        ("Tipo de alerones", (
            Field("fin_count", "Número de alerones", "", optional=True),
            Field("fin_root_chord_m", "Cuerda en la raíz", "cm", units=LENGTH_UNITS, positive=True, optional=True),
            Field("fin_tip_chord_m", "Cuerda en la punta", "cm", units=LENGTH_UNITS, optional=True),
            Field("fin_span_m", "Envergadura de cada uno", "cm", units=LENGTH_UNITS, positive=True, optional=True),
            Field("fin_sweep_m", "Flecha (retroceso)", "cm", units=LENGTH_UNITS, optional=True),
            Field("fin_base_m", "Alerones desde la base", "cm", units=LENGTH_UNITS, optional=True),
            Field("fin_mass_kg", "Masa de todos los alerones", "g", units=MASS_UNITS, optional=True),
        )),
    )),
)
FIELDS = tuple(field for _, groups in FIELD_PAGES for _, fields in groups for field in fields)
# Posición de las pestañas de la gráfica que van después de las de `CURVES`.
FORCES_TAB = len(CURVES)
TRAJECTORY_TAB = FORCES_TAB + 1


def get_solid_fields(*names):
    """Copia campos del cohete de agua para el de combustible sólido.

    Args:
        *names: Nombres de los campos en `FIELDS`.

    Returns:
        Tupla de campos iguales, pero con un valor independiente.
    """
    fields = {field.name: field for field in FIELDS}
    return tuple(replace(fields[name], name=f"solid_{name}", attribute=name) for name in names)


# Páginas del cohete de combustible sólido, con sus grupos de campos.
SOLID_PAGES = (
    ("Cohete", (
        ("Masas", (
            Field("airframe_mass_kg", "Sin motor ni carga útil", "g", units=MASS_UNITS, positive=True),
            Field("payload_mass_kg", "Carga útil", "g", units=MASS_UNITS),
            Field(
                "payload_position_m", "Carga útil desde la base", "cm",
                units=LENGTH_UNITS, optional=True,
            ),
        )),
        ("Fuselaje y aire", get_solid_fields(
            "length_m", "body_diameter_m", "cd", "air_density_kg_m3",
        )),
    )),
    ("Ojiva y alerones", (
        ("Ojiva cónica", get_solid_fields("nose_length_m", "nose_mass_kg", "counterweight_kg")),
        ("Tipo de alerones", get_solid_fields(
            "fin_count", "fin_root_chord_m", "fin_tip_chord_m", "fin_span_m", "fin_sweep_m",
            "fin_base_m", "fin_mass_kg",
        )),
    )),
)
DESIGN_FIELDS = tuple(
    field for _, groups in SOLID_PAGES for _, fields in groups for field in fields
)
MOTOR_FIELDS = (
    Field("loaded_motor_mass_kg", "Motor cargado", "g", units=MASS_UNITS, positive=True),
    Field("burned_motor_mass_kg", "Motor tras la combustión", "g", units=MASS_UNITS, positive=True),
    Field(
        "motor_length_m", "Longitud del motor", "mm", units=LENGTH_UNITS, positive=True,
        optional=True,
    ),
)
SOLID_FIELDS = DESIGN_FIELDS + MOTOR_FIELDS
# Alerones de ejemplo y cohete de cada modo que suple los datos ausentes.
FIN_PRESETS = {WATER: WATER_FINS, SOLID: SOLID_FINS}
DEFAULT_ROCKETS = {WATER: WaterRocket(), SOLID: SolidDesign()}
# Campos de cada modo que definen los alerones y la silueta, por atributo.
SHAPE_FIELDS = {
    mode: {
        field.target: field for field in fields
        if field.target.startswith("fin_")
        or field.target in ("length_m", "body_diameter_m", "nose_length_m")
    }
    for mode, fields in ((WATER, FIELDS), (SOLID, DESIGN_FIELDS))
}


def get_launch_fields(mode):
    """Crea los campos de lanzamiento de un modo, independientes de los del otro.

    Args:
        mode: `WATER` o `SOLID`.

    Returns:
        Tupla de campos que modifican `Launch`.
    """
    return (
        Field(
            f"{mode}_launch_angle", "Ángulo con la vertical", "°", units=ANGLE_UNITS,
            attribute="angle_deg",
        ),
        Field(
            f"{mode}_rail_length", "Longitud de la guía", "m", units=LENGTH_UNITS,
            positive=True, attribute="rail_length_m",
        ),
        Field(
            f"{mode}_wind", "Viento lateral", "m/s", units=SPEED_UNITS, attribute="wind_m_s",
        ),
    )


LAUNCH_FIELDS = {mode: get_launch_fields(mode) for mode, _ in MODES}

# Texto del menú de ejemplos cuando el formulario no muestra ninguno.
NO_EXAMPLE = "Ejemplos"
# Cohete de agua de `WATER_EXAMPLES` con el que se abre la ventana.
INITIAL_EXAMPLE = "Gota Veloz"
# Opción del selector para un motor que no está en el catálogo.
OTHER_MOTOR = "Otro motor (ingresar datos)"
# Datos del motor que se calculan a partir de su curva y de sus masas.
MOTOR_DATA = (
    ("impulse", "Impulso total y clase"),
    ("thrust", "Empuje máximo y duración"),
    ("specific", "Impulso específico"),
)
# Impulsos específicos creíbles, en s: la pólvora negra ronda 80 y los motores
# compuestos, 200. Fuera de este intervalo, las masas no parecen del motor.
SPECIFIC_IMPULSE_RANGE = (40, 300)

# Masas que calcula el formulario: atributo de `SolidDesign` y nombre visible.
CALCULATED_MASSES = (
    ("initial_mass_kg", "Masa total inicial"),
    ("final_mass_kg", "Masa total final"),
    ("propellant_mass_kg", "Masa del propelente"),
)


def read_number(text, label):
    """Convierte el texto de un campo en un número.

    Args:
        text: Texto escrito, con coma o punto decimal.
        label: Nombre visible del campo, para el mensaje de error.

    Returns:
        Número finito, en la unidad visible del campo.

    Raises:
        ValueError: Si el texto no representa un número finito.
    """
    try:
        value = float(text.strip().replace(",", "."))
    except ValueError:
        value = float("nan")
    if not isfinite(value):
        raise ValueError(f"Escribe un número válido en «{label}».")
    return value


class UnitInput:
    """Valor de un campo, escrito en la unidad elegida.

    Recuerda el valor exacto del último texto convertido, para que el redondeo
    visible no lo altere al simular ni al cambiar de unidad.

    Attributes:
        field: `Field` que se interpreta.
        unit: Unidad actual, una clave de `field.factors`.
    """

    def __init__(self, field):
        """Empieza en la unidad inicial del campo, sin ningún texto convertido.

        Args:
            field: `Field` que se interpreta.
        """
        self.field = field
        self.unit = field.unit
        self._shown_text = None
        self._exact_value = None

    def read(self, text):
        """Obtiene el valor que representa el texto del campo.

        Args:
            text: Texto del campo, en la unidad actual.

        Returns:
            Valor en la unidad que usa el cohete, o `None` si un campo
            opcional está vacío.

        Raises:
            ValueError: Si el texto no es un número finito, o si no es positivo
                y el campo lo exige.
        """
        if text == self._shown_text:
            return self._exact_value
        if self.field.optional and not text.strip():
            return None
        value = read_number(text, self.field.label) / self.field.factors[self.unit]
        if self.field.positive and value <= 0:
            raise ValueError(f"«{self.field.label}» debe ser mayor que cero.")
        return value

    def change_unit(self, text, unit):
        """Cambia de unidad y conserva el valor.

        Args:
            text: Texto del campo, en la unidad anterior.
            unit: Unidad nueva, una clave de `field.factors`.

        Returns:
            Texto en la unidad nueva, con seis cifras significativas. Si el
            texto no es válido o está vacío, se devuelve sin cambios.
        """
        try:
            value = self.read(text)
        except ValueError:
            value = None
        self.unit = unit
        if value is None:
            # Evita que el texto anterior se lea con el valor de otra unidad.
            self._shown_text = None
            return text
        self._exact_value = value
        self._shown_text = f"{value * self.field.factors[unit]:.6g}"
        return self._shown_text


def build_rocket(texts, inputs):
    """Crea un cohete a partir de los textos del formulario.

    Args:
        texts: Diccionario de nombre de campo a texto, en unidades visibles.
            Admite coma o punto decimal.
        inputs: Diccionario de nombre de campo al `UnitInput` que lo interpreta.

    Returns:
        `WaterRocket` con los valores convertidos a sus unidades.

    Raises:
        ValueError: Si algún campo no contiene un número finito, o no es
            positivo y debe serlo.
    """
    return WaterRocket(**{
        field.name: inputs[field.name].read(texts[field.name]) for field in FIELDS
    })


def build_launch(texts, inputs, fields):
    """Lee las condiciones de lanzamiento del formulario.

    Args:
        texts: Igual que en `build_rocket`.
        inputs: Igual que en `build_rocket`.
        fields: Campos del modo visible, de `LAUNCH_FIELDS`.

    Returns:
        `Launch` válido.

    Raises:
        ValueError: Si algún valor no es un número finito o no es válido.
    """
    launch = Launch(**{
        field.target: inputs[field.name].read(texts[field.name]) for field in fields
    })
    validate_launch(launch)
    return launch


def build_solid_design(texts, inputs):
    """Lee los componentes del formulario de combustible sólido.

    Args:
        texts: Igual que en `build_rocket`.
        inputs: Igual que en `build_rocket`.

    Returns:
        `SolidDesign` con masas válidas. Falta validar su geometría.

    Raises:
        ValueError: Si algún valor no es un número finito o una masa no es posible.
    """
    design = SolidDesign(**{
        field.target: inputs[field.name].read(texts[field.name]) for field in SOLID_FIELDS
    })
    validate_solid_masses(design)
    return design


def build_curve(rows):
    """Convierte los textos de la tabla en una curva de empuje.

    Args:
        rows: Textos `(tiempo, empuje)` de cada fila, en s y N. Las filas vacías
            se ignoran.

    Returns:
        Tupla `(tiempos, empujes)` de arreglos, en s y N.

    Raises:
        ValueError: Si algún texto no es un número o la curva no es válida.
    """
    samples = [
        (read_number(time, f"Tiempo, fila {row}"), read_number(thrust, f"Empuje, fila {row}"))
        for row, (time, thrust) in enumerate(rows, start=1)
        if time.strip() or thrust.strip()
    ]
    return validate_thrust_curve([time for time, _ in samples], [thrust for _, thrust in samples])


def format_curve(curve):
    """Convierte una curva en textos para la tabla, sin perder precisión.

    Args:
        curve: Tupla `(tiempos, empujes)` de arreglos, en s y N.

    Returns:
        Lista de textos `(tiempo, empuje)`.
    """
    return [
        tuple(repr(value).removesuffix(".0") for value in sample)
        for sample in zip(*(series.tolist() for series in curve))
    ]


def describe_motor(curve, masses):
    """Redacta los datos del motor que se muestran en el formulario.

    Args:
        curve: Curva de empuje válida, o `None`.
        masses: `SolidDesign` con masas válidas, o `None`.

    Returns:
        Diccionario con un texto por cada clave de `MOTOR_DATA`.
    """
    texts = {name: "–" for name, _ in MOTOR_DATA}
    if curve is None:
        return texts
    times, thrusts = curve
    impulse = get_total_impulse(curve)
    texts["impulse"] = f"{impulse:.2f} N·s ({get_motor_class(impulse)})"
    texts["thrust"] = f"{thrusts.max():.2f} N, {times[-1]:.2f} s"
    if masses is not None and masses.propellant_mass_kg > 0:
        specific = get_specific_impulse(impulse, masses.propellant_mass_kg)
        low, high = SPECIFIC_IMPULSE_RANGE
        warning = "" if low <= specific <= high else "⚠ revisa las masas: "
        texts["specific"] = f"{warning}{specific:.0f} s"
    return texts


def get_weight_warning(rocket):
    """Redacta la advertencia de un cohete sobrecargado, que se puede simular.

    Args:
        rocket: Parámetros del cohete, de tipo `WaterRocket`.

    Returns:
        Texto de la advertencia, o `None` si el empuje inicial supera el peso.
    """
    limit = get_liftoff_water_limit(rocket)
    if rocket.water_volume_l < limit:
        return None
    # Se redondea hacia abajo para que el máximo sugerido permita despegar.
    suggested = floor(limit * 100) / 100
    if suggested <= 0:
        advice = "reduce la masa, sube la presión o ensancha la boquilla."
    else:
        advice = f"usa menos de {suggested:.2f} L de agua."
    return (
        "Cohete sobrecargado: el empuje inicial no supera el peso. Pulsa «Simular» "
        f"para ver qué pasa. Para despegar de inmediato, {advice}"
    )


def get_fit_warning(design, motor):
    """Redacta la advertencia de un motor que no cabe en el cuerpo del cohete.

    El diámetro del cuerpo es exterior y se desconoce el grosor de su pared, así
    que un motor algo más estrecho tampoco cabría, aunque no se avise.

    Args:
        design: Componentes válidos del cohete, de tipo `SolidDesign`.
        motor: `Motor` del catálogo, o `None` si no se conoce su diámetro.

    Returns:
        Texto de la advertencia, o `None` si el motor es más estrecho o no se sabe.
    """
    # El margen descarta el error de redondeo al convertir unidades.
    if motor is None or motor.diameter_mm < 1000 * design.body_diameter_m - 1e-6:
        return None
    return (
        f"El motor no cabe: mide {motor.diameter_mm:g} mm de diámetro y el cuerpo, "
        f"{1000 * design.body_diameter_m:.4g} mm por fuera. El vuelo no sería real. "
        "Agranda el cuerpo o elige otro motor."
    )


def get_loaded_margin(design):
    """Calcula el margen de un cohete sólido con el motor cargado.

    Es el momento en que el CG está más bajo.

    Args:
        design: Componentes válidos del cohete, de tipo `SolidDesign`.

    Returns:
        Margen de estabilidad, en calibres, o `nan` si faltan datos.
    """
    return get_stability_margin(
        get_solid_cg(design, design.loaded_motor_mass_kg), get_solid_cp(design),
        design.body_diameter_m,
    )


def get_lowest_margin(rocket, result):
    """Calcula el menor margen de un cohete de agua desde que despega.

    El agua pesa cerca de la base, así que el margen cambia mientras se expulsa.

    Args:
        rocket: Cohete simulado, de tipo `WaterRocket`.
        result: `FlightResult` de su vuelo.

    Returns:
        Margen de estabilidad, en calibres, o `nan` si faltan datos o el cohete
        no despega.
    """
    if result.liftoff_time is None:
        return nan
    cg = result.cg[result.times >= result.liftoff_time].min()
    return get_stability_margin(cg, get_cp(rocket), rocket.body_diameter_m)


def get_stability_warning(margin, moment):
    """Redacta la advertencia de un cohete con poca estabilidad.

    Args:
        margin: Margen de estabilidad, en calibres, o `nan`.
        moment: Texto que indica a qué momento corresponde el margen.

    Returns:
        Texto de la advertencia, o `None` si el margen basta o faltan datos.
    """
    if margin < 0:
        return (
            "Cohete inestable: el CG queda por debajo del CP. La simulación supone un "
            "ascenso vertical que no ocurriría. Añade contrapeso o agranda los alerones."
        )
    if margin < RECOMMENDED_MARGIN:
        return (
            f"Estabilidad baja: {margin:.2f} calibres {moment}. Se suele recomendar "
            f"al menos {RECOMMENDED_MARGIN}. Añade contrapeso o agranda los alerones."
        )
    return None


def get_flight_message(result):
    """Redacta el mensaje que resume el despegue de un vuelo simulado.

    Args:
        result: `FlightResult` del vuelo.

    Returns:
        Tupla `(tipo, texto)` para `WaterApp.show_message`.
    """
    if result.liftoff_time is None:
        return "warning", (
            f"Sobrecargado: no despega. El chorro cesa a los {result.times[-1]:.2f} s "
            "sin que el empuje supere el peso."
        )
    if result.liftoff_time > 0:
        return "warning", (
            f"Sobrecargado: espera {result.liftoff_time:.2f} s en la plataforma (zona "
            "ámbar) y despega al perder suficiente agua."
        )
    return "info", "Simulación actualizada. El peso permite el despegue."


@dataclass
class ModeSession:
    """Estado de un modo de propulsión, que se conserva al cambiar al otro.

    Los textos del formulario no se guardan aquí: cada modo tiene sus campos.

    Attributes:
        rocket: Última configuración válida del formulario, simulada o no.
        motor: Nombre del motor de esa configuración, solo en el modo sólido.
        result: Último vuelo simulado, o `None`.
        simulated_rocket: Cohete de ese vuelo.
        simulated_curve: Curva de empuje de ese vuelo, solo en el modo sólido.
        simulated_motor: Nombre del motor de ese vuelo, solo en el modo sólido.
        simulated_launch: Condiciones de lanzamiento de ese vuelo.
        trajectory: Recorrido de ese vuelo hasta la caída.
    """

    rocket: WaterRocket | SolidDesign | None = None
    motor: str | None = None
    result: FlightResult | None = None
    simulated_rocket: WaterRocket | SolidDesign | None = None
    simulated_curve: tuple | None = None
    simulated_motor: str | None = None
    simulated_launch: Launch | None = None
    trajectory: Trajectory | None = None


class WaterApp:
    """Formularios, mensajes y resultados de ambos modos de propulsión."""

    def __init__(self, root):
        """Construye la ventana y simula el cohete de agua de ejemplo.

        Args:
            root: Ventana principal de Tkinter.
        """
        self.root = root
        self.sessions = {mode: ModeSession() for mode, _ in MODES}
        # Configuración del formulario visible, o `None` si no es válida.
        self.form_rocket = None
        self.mode = tk.StringVar(root, WATER)
        # Modo que muestra la ventana: el selector cambia antes que ella.
        self.shown_mode = WATER
        # Curva de empuje válida del formulario, o `None`.
        self.form_curve = None
        # Condiciones de lanzamiento del formulario, o `None` si no son válidas.
        self.form_launch = None
        # Evita revisar el formulario mientras se escribe un motor campo a campo.
        self.is_loading_fields = False
        self.catalog = load_catalog()
        self.motor_name = tk.StringVar(root, OTHER_MOTOR)
        # Motor que muestra el formulario: el selector cambia antes que él.
        self.shown_motor = OTHER_MOTOR
        # Filas y campos escritos a mano, con sus unidades, mientras se muestra un motor del catálogo.
        self.custom_motor = None
        self.motor_source = tk.StringVar(root)
        self.motor_data = {name: tk.StringVar(root) for name, _ in MOTOR_DATA}
        self.calculated_masses = {name: tk.StringVar(root) for name, _ in CALCULATED_MASSES}
        # Nombre del cohete de ejemplo que muestra el formulario, o `NO_EXAMPLE`.
        self.example_name = tk.StringVar(root, NO_EXAMPLE)
        # Nombre, cohete y motor del último ejemplo que se cargó en cada modo.
        self.loaded_examples = {}
        # Instante señalado en la gráfica, en s, o `None` sin cursor.
        self.cursor_time = None
        self.inputs = {}
        self.entries = {}
        fields = FIELDS + SOLID_FIELDS + LAUNCH_FIELDS[WATER] + LAUNCH_FIELDS[SOLID]
        self.units = {field.name: tk.StringVar(root) for field in fields if field.units}
        self.disconnect_cursor = None
        self.variables = {field.name: tk.StringVar(root) for field in fields}
        # Tipo de alerones que se muestra en el formulario de cada modo.
        self.fin_types = {mode: tk.StringVar(root) for mode, _ in MODES}
        self.metrics = {}
        # Unidad elegida en el resumen, común a ambos modos.
        self.metric_units = {
            name: tk.StringVar(root, next(iter(units))) for name, units in METRIC_UNITS.items()
        }
        root.title("Simulador de cohetes")
        root.configure(background=BACKGROUND)
        root.geometry("1400x760")
        root.minsize(1330, 720)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)
        self.configure_styles()
        self.build_form()
        self.build_results()
        self.restore_solid_form()
        # Cargar un ejemplo actualiza el título de la gráfica, que ya debe existir.
        self.figure.subplots()
        self.reset()
        for variable in self.variables.values():
            variable.trace_add("write", self.on_change)
        root.bind("<Return>", self.run_simulation)
        root.bind("<KP_Enter>", self.run_simulation)

    @property
    def session(self):
        """Estado del modo visible, de tipo `ModeSession`."""
        return self.sessions[self.shown_mode]

    @property
    def rocket(self):
        """Última configuración válida del modo visible."""
        return self.session.rocket

    @property
    def result(self):
        """Último vuelo simulado en el modo visible, o `None`."""
        return self.session.result

    @property
    def sketch(self):
        """Boceto del modo visible."""
        return self.sketches[self.shown_mode]

    def configure_styles(self):
        """Define los colores y las fuentes de los controles."""
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", background=CARD, foreground=TEXT, font=("TkDefaultFont", 10))
        style.configure("Card.TFrame", background=CARD)
        style.configure("Page.TFrame", background=BACKGROUND)
        style.configure(
            "Mode.Toolbutton", padding=(8, 7), anchor="center", background=BACKGROUND,
            foreground=MUTED, bordercolor=BORDER, font=("TkDefaultFont", 10, "bold"),
        )
        style.map(
            "Mode.Toolbutton",
            background=[("selected", ACCENT), ("active", BORDER)],
            foreground=[("selected", "white")],
        )
        style.configure("Group.TLabel", foreground=ACCENT, font=("TkDefaultFont", 10, "bold"))
        style.configure("Muted.TLabel", foreground=MUTED)
        style.configure("Metric.TLabel", font=("TkDefaultFont", 16, "bold"))
        style.configure(
            "TEntry", fieldbackground=CARD, bordercolor=BORDER, lightcolor=CARD,
            darkcolor=CARD, padding=3,
        )
        style.map("TEntry", fieldbackground=[("readonly", BACKGROUND)], bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)])
        style.configure(
            "TCombobox", bordercolor=BORDER, lightcolor=CARD, darkcolor=CARD,
            arrowcolor=MUTED, padding=3,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", CARD)],
            background=[("active", BACKGROUND)],
            foreground=[("readonly", TEXT)],
            selectbackground=[("readonly", CARD)],
            selectforeground=[("readonly", TEXT)],
            bordercolor=[("focus", ACCENT)],
        )
        style.configure(
            "TButton", padding=(12, 7), background=CARD, bordercolor=BORDER,
            lightcolor=CARD, darkcolor=CARD,
        )
        style.configure("Small.TButton", padding=(8, 3))
        style.configure(
            "TMenubutton", padding=(10, 7), background=CARD, bordercolor=BORDER,
            lightcolor=CARD, darkcolor=CARD, arrowcolor=MUTED,
        )
        style.map("TMenubutton", background=[("active", BACKGROUND)])
        style.map("TButton", background=[("active", BACKGROUND)])
        style.configure(
            "Accent.TButton", background=ACCENT, foreground="white", bordercolor=ACCENT,
            lightcolor=ACCENT, darkcolor=ACCENT, font=("TkDefaultFont", 10, "bold"),
        )
        style.map(
            "Accent.TButton",
            background=[("disabled", BORDER), ("active", ACCENT_DARK)],
            foreground=[("disabled", MUTED)],
            **{
                option: [("disabled", BORDER)]
                for option in ("bordercolor", "lightcolor", "darkcolor")
            },
        )

        style.configure(
            "Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT,
            bordercolor=BORDER, lightcolor=CARD, darkcolor=CARD, rowheight=22,
        )
        style.configure("Treeview.Heading", background=BACKGROUND, foreground=MUTED)
        style.map(
            "Treeview", background=[("selected", "#E3F1F3")], foreground=[("selected", TEXT)],
        )
        style.configure(
            "TNotebook", background=CARD, bordercolor=BORDER, lightcolor=CARD,
            darkcolor=CARD, tabmargins=0,
        )
        style.configure(
            "TNotebook.Tab", padding=(12, 6), background=BACKGROUND, foreground=MUTED,
            bordercolor=BORDER, lightcolor=BACKGROUND,
        )
        style.map(
            "TNotebook.Tab",
            # El tema «clam» encoge la pestaña activa si no se fija su relleno.
            padding=[("selected", (12, 6))],
            background=[("selected", CARD)],
            lightcolor=[("selected", CARD)],
            foreground=[("selected", ACCENT_DARK), ("active", TEXT)],
        )

    def build_form(self):
        """Crea el panel izquierdo con el selector, los campos, el mensaje y los botones."""
        form = ttk.Frame(self.root, style="Card.TFrame", padding=(20, 14))
        form.grid(row=0, column=0, sticky="ns", padx=(14, 7), pady=14)
        form.columnconfigure(0, weight=1)
        selector = ttk.Frame(form, style="Card.TFrame")
        selector.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        for column, (mode, title) in enumerate(MODES):
            selector.columnconfigure(column, weight=1, uniform="mode")
            ttk.Radiobutton(
                selector, text=title, value=mode, variable=self.mode,
                style="Mode.Toolbutton", command=self.change_mode,
            ).grid(row=0, column=column, sticky="ew")
        pages = ttk.Notebook(form)
        pages.grid(row=1, column=0, sticky="new")
        for title, groups in FIELD_PAGES:
            page = ttk.Frame(pages, style="Card.TFrame", padding=(10, 2, 10, 8))
            page.columnconfigure(0, weight=1, minsize=212)
            self.build_fields(page, groups)
            pages.add(page, text=title)
        self.add_launch_page(pages, WATER)
        solid_pages = self.build_solid_pages(form)
        self.forms = {WATER: pages, SOLID: solid_pages}
        solid_pages.grid(row=1, column=0, sticky="new")
        solid_pages.grid_remove()

        # Tamaño fijo para que el panel no se mueva al cambiar el mensaje.
        self.message = tk.Label(
            form, anchor="w", justify="left", wraplength=300, width=1, height=5,
            padx=12, pady=4,
        )
        self.message.grid(row=2, column=0, sticky="ew", pady=(12, 10))
        buttons = ttk.Frame(form, style="Card.TFrame")
        buttons.grid(row=3, column=0, sticky="ew")
        buttons.columnconfigure(0, weight=1)
        self.simulate_button = ttk.Button(
            buttons, text="Simular", style="Accent.TButton", command=self.run_simulation,
        )
        self.simulate_button.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        examples = ttk.Menubutton(
            buttons, textvariable=self.example_name, width=12, direction="above",
        )
        self.example_menu = tk.Menu(
            examples, tearoff=False, postcommand=self.fill_example_menu, background=CARD,
            foreground=TEXT, activebackground=ACCENT, activeforeground="white",
        )
        examples.configure(menu=self.example_menu)
        examples.grid(row=0, column=1, sticky="ns", padx=(0, 8))
        ttk.Button(buttons, text="Restablecer", command=self.reset).grid(row=0, column=2)

    def build_solid_pages(self, form):
        """Crea el formulario de combustible sólido, sin colocarlo.

        Args:
            form: Contenedor del panel izquierdo.

        Returns:
            Pestañas del motor, con su curva, y de los componentes del cohete.
        """
        pages = ttk.Notebook(form)
        motor = ttk.Frame(pages, style="Card.TFrame", padding=(10, 8, 10, 6))
        motor.columnconfigure(0, weight=1)
        pages.add(motor, text="Motor")
        heading = ttk.Frame(motor, style="Card.TFrame")
        heading.grid(sticky="ew")
        heading.columnconfigure(0, weight=1)
        ttk.Label(heading, text="Motor comercial", style="Group.TLabel").grid(sticky="w")
        ttk.Label(
            heading, textvariable=self.motor_source, style="Muted.TLabel",
            font=("TkDefaultFont", 8),
        ).grid(row=0, column=1, sticky="e")
        selector = ttk.Combobox(
            motor, textvariable=self.motor_name, values=(*self.catalog, OTHER_MOTOR),
            state="readonly",
        )
        selector.grid(sticky="ew", pady=(2, 4))
        selector.bind("<<ComboboxSelected>>", lambda _event: self.choose_motor())
        fields = ttk.Frame(motor, style="Card.TFrame")
        fields.grid(sticky="ew")
        fields.columnconfigure(0, weight=1)
        self.add_fields(fields, MOTOR_FIELDS, 0)
        self.curve_table = CurveTable(motor, self.on_change)
        self.curve_table.frame.grid(sticky="ew", pady=(4, 4))
        buttons = ttk.Frame(motor, style="Card.TFrame")
        buttons.grid(sticky="ew")
        buttons.columnconfigure((0, 1), weight=1, uniform="curve")
        self.delete_button = ttk.Button(
            buttons, text="Eliminar fila", style="Small.TButton",
            command=self.curve_table.delete_row,
        )
        self.delete_button.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ttk.Button(
            buttons, text="Importar CSV…", style="Small.TButton", command=self.choose_curve,
        ).grid(row=0, column=1, sticky="ew")
        data = ttk.Frame(motor, style="Card.TFrame")
        data.grid(sticky="ew", pady=(4, 0))
        self.add_values(data, MOTOR_DATA, self.motor_data, 0)

        for title, groups in SOLID_PAGES:
            page = ttk.Frame(pages, style="Card.TFrame", padding=(10, 2, 10, 8))
            page.columnconfigure(0, weight=1)
            fields = ttk.Frame(page, style="Card.TFrame")
            fields.grid(sticky="ew")
            fields.columnconfigure(0, weight=1)
            self.build_fields(fields, groups)
            pages.add(page, text=title)
            if title == "Cohete":
                totals = ttk.Frame(page, style="Card.TFrame")
                totals.grid(sticky="ew")
                ttk.Label(totals, text="Masas calculadas", style="Group.TLabel").grid(
                    row=0, column=0, columnspan=2, sticky="w", pady=(10, 2),
                )
                self.add_values(totals, CALCULATED_MASSES, self.calculated_masses, 1)
        self.add_launch_page(pages, SOLID)
        return pages

    def add_launch_page(self, pages, mode):
        """Añade la pestaña con las condiciones que desvían la trayectoria.

        Args:
            pages: Pestañas del formulario.
            mode: Modo al que pertenecen: `WATER` o `SOLID`.
        """
        page = ttk.Frame(pages, style="Card.TFrame", padding=(10, 2, 10, 8))
        page.columnconfigure(0, weight=1)
        fields = ttk.Frame(page, style="Card.TFrame")
        fields.grid(sticky="ew")
        fields.columnconfigure(0, weight=1)
        self.build_fields(fields, (("Guía y viento", LAUNCH_FIELDS[mode]),))
        ttk.Label(
            page, style="Muted.TLabel", wraplength=320, justify="left",
            text=(
                "Solo afectan a la pestaña «Trayectoria». Las demás gráficas y el "
                "resumen suponen un ascenso vertical sin viento.\n\n"
                "Los valores positivos apuntan hacia la derecha de la gráfica."
            ),
        ).grid(sticky="w", pady=(12, 0))
        pages.add(page, text="Lanzamiento")

    def add_values(self, parent, labels, variables, row):
        """Añade filas de solo lectura con un nombre y su valor.

        Args:
            parent: Contenedor en cuadrícula.
            labels: Tuplas `(clave, nombre visible)`.
            variables: Diccionario de clave a la variable que contiene el valor.
            row: Primera fila libre de la cuadrícula.
        """
        parent.columnconfigure(0, weight=1)
        for offset, (name, label) in enumerate(labels):
            ttk.Label(parent, text=label).grid(row=row + offset, column=0, sticky="w", pady=1)
            ttk.Label(parent, textvariable=variables[name]).grid(
                row=row + offset, column=1, sticky="e", pady=1,
            )

    def build_fields(self, form, groups):
        """Crea los campos de una página del formulario.

        Args:
            form: Contenedor de la página.
            groups: Tuplas `(título, campos)`.
        """
        row = 0
        for title, fields in groups:
            ttk.Label(form, text=title, style="Group.TLabel").grid(
                row=row, column=0, sticky="w", pady=(10, 2),
            )
            for mode, shape_fields in SHAPE_FIELDS.items():
                if shape_fields["fin_count"] in fields:
                    self.add_fin_selector(form, mode, row)
            row = self.add_fields(form, fields, row + 1)

    def add_fin_selector(self, form, mode, row):
        """Añade el selector del tipo de alerones, que carga medidas de ejemplo.

        Args:
            form: Contenedor en cuadrícula.
            mode: Modo al que pertenece: `WATER` o `SOLID`.
            row: Fila del título del grupo.
        """
        selector = ttk.Combobox(
            form, textvariable=self.fin_types[mode], values=tuple(FIN_PRESETS[mode]),
            state="readonly", width=5,
        )
        selector.grid(row=row, column=1, columnspan=2, sticky="ew", padx=(6, 0), pady=(8, 2))
        selector.bind("<<ComboboxSelected>>", lambda _event: self.choose_fins())

    def add_fields(self, form, fields, row):
        """Añade una fila por campo, con su nombre, su valor y su unidad.

        Args:
            form: Contenedor en cuadrícula.
            fields: Campos que se añaden.
            row: Primera fila libre de la cuadrícula.

        Returns:
            Siguiente fila libre.
        """
        for field in fields:
            ttk.Label(form, text=field.label).grid(row=row, column=0, sticky="w", pady=2)
            self.entries[field.name] = ttk.Entry(
                form, textvariable=self.variables[field.name], width=9, justify="right",
            )
            self.entries[field.name].grid(row=row, column=1, padx=(6, 8), pady=2)
            if field.units:
                unit = ttk.Combobox(
                    form, textvariable=self.units[field.name],
                    values=tuple(field.units), state="readonly", width=5,
                )
                unit.bind(
                    "<<ComboboxSelected>>",
                    lambda _event, name=field.name: self.change_unit(name),
                )
            else:
                unit = ttk.Label(form, text=field.unit, style="Muted.TLabel")
            unit.grid(row=row, column=2, sticky="w")
            row += 1
        return row

    def build_results(self):
        """Crea el panel derecho con el resumen, la gráfica y el boceto."""
        results = ttk.Frame(self.root, style="Page.TFrame")
        results.grid(row=0, column=1, sticky="nsew", padx=(7, 14), pady=14)
        results.rowconfigure(1, weight=1)
        titles = (
            ("altitude", "Altura máxima"), ("velocity", "Velocidad máxima"),
            ("acceleration", "Aceleración máxima"), ("powered", "Ascenso con empuje"),
        )
        for column, (key, title) in enumerate(titles):
            results.columnconfigure(column, weight=1, uniform="metric")
            card = ttk.Frame(results, style="Card.TFrame", padding=(14, 10))
            card.grid(
                row=0, column=column, sticky="nsew", pady=(0, 12),
                padx=(0, 0 if column == len(titles) - 1 else 12),
            )
            card.columnconfigure(0, weight=1)
            ttk.Label(card, text=title, style="Muted.TLabel").grid(columnspan=2, sticky="w")
            self.metrics[key] = ttk.Label(card, text="–", style="Metric.TLabel")
            self.metrics[key].grid(row=1, column=0, sticky="w")
            if key in METRIC_UNITS:
                unit = ttk.Combobox(
                    card, textvariable=self.metric_units[key],
                    values=tuple(METRIC_UNITS[key]), state="readonly", width=5,
                )
                unit.bind("<<ComboboxSelected>>", lambda _event: self.show_metrics())
                unit.grid(row=1, column=1, sticky="e")
        content = ttk.Frame(results, style="Page.TFrame")
        content.grid(row=1, column=0, columnspan=len(titles), sticky="nsew")
        content.rowconfigure(0, weight=1)
        content.columnconfigure(0, weight=1)
        sketch_frame = ttk.Frame(content, style="Card.TFrame", padding=8)
        sketch_frame.grid(row=0, column=1, sticky="ns", padx=(12, 0))
        # Ambos bocetos miden lo mismo y ocupan el mismo lugar.
        self.sketches = {
            WATER: RocketSketch(sketch_frame, {field.name: field.label for field in FIELDS}),
            SOLID: SolidRocketSketch(sketch_frame),
        }
        self.sketch.canvas.pack()
        plot_frame = ttk.Frame(content, style="Card.TFrame", padding=8)
        plot_frame.grid(row=0, column=0, sticky="nsew")
        # La gráfica se adapta al panel, sin imponerle su tamaño.
        plot_frame.pack_propagate(False)
        # Las pestañas solo eligen la gráfica: todas comparten el mismo lienzo.
        self.tabs = ttk.Notebook(plot_frame, height=0)
        for curve in CURVES:
            self.tabs.add(ttk.Frame(self.tabs, style="Card.TFrame"), text=curve.title)
        self.tabs.add(ttk.Frame(self.tabs, style="Card.TFrame"), text="Empuje y peso")
        self.tabs.add(ttk.Frame(self.tabs, style="Card.TFrame"), text="Trayectoria")
        self.tabs.pack(fill="x")
        self.figure = Figure(figsize=(8, 6), layout="constrained")
        self.canvas = FigureCanvasTkAgg(self.figure, master=plot_frame)
        # Estas conexiones no dependen de la pestaña: el lienzo es siempre el mismo.
        for name in ("motion_notify_event", "figure_leave_event"):
            self.canvas.mpl_connect(name, self.follow_cursor)
        widget = self.canvas.get_tk_widget()
        widget.bind("<Map>", self.fit_plot, add="+")
        widget.pack(fill="both", expand=True)
        self.tabs.bind("<<NotebookTabChanged>>", self.show_plot)

    def show_message(self, kind, text):
        """Muestra un mensaje bajo el formulario.

        Args:
            kind: Tipo de mensaje: `info`, `warning` o `error`.
            text: Texto del mensaje.
        """
        background, foreground = MESSAGE_COLORS[kind]
        prefix = "⚠ " if kind == "warning" else ""
        self.message.configure(text=prefix + text, background=background, foreground=foreground)

    def check_inputs(self):
        """Valida el modo visible y explica en un mensaje si algo impide simular.

        Guarda en `form_rocket` la configuración, si es válida, aunque no tenga
        agua o falte la curva, y en `form_curve` la curva del modo sólido.

        Returns:
            `WaterRocket` o `SolidDesign` listo para simular, o `None` si no se
            puede.
        """
        texts = {name: var.get() for name, var in self.variables.items()}
        shape = self.read_shape()
        self.fin_types[self.shown_mode].set(shape and get_fin_type(shape) or "")
        if self.shown_mode == SOLID:
            return self.check_solid_inputs(texts)
        try:
            rocket = build_rocket(texts, self.inputs)
            validate_configuration(rocket)
        except ValueError as error:
            rocket = None
            self.show_message("error", str(error))
        self.form_rocket = rocket
        self.form_curve = None
        launch_error = self.read_launch(texts)
        if rocket is not None:
            self.session.rocket = rocket
            if launch_error:
                rocket = None
                self.show_message("error", launch_error)
            elif rocket.water_volume_l == 0:
                rocket = None
                self.show_message("info", "Vista previa en seco. Añade agua para simular.")
        self.simulate_button.state(["disabled" if rocket is None else "!disabled"])
        return rocket

    def read_launch(self, texts):
        """Guarda en `form_launch` las condiciones de lanzamiento del modo visible.

        Args:
            texts: Diccionario de nombre de campo a texto.

        Returns:
            Motivo por el que no son válidas, o `None` si lo son.
        """
        self.form_launch = None
        try:
            self.form_launch = build_launch(texts, self.inputs, LAUNCH_FIELDS[self.shown_mode])
        except ValueError as error:
            return str(error)
        return None

    def check_solid_inputs(self, texts):
        """Valida el modo sólido y actualiza los datos calculados.

        Args:
            texts: Diccionario de nombre de campo a texto.

        Returns:
            `SolidDesign` listo para simular, o `None` si no se puede.
        """
        rows = self.curve_table.get_rows()
        curve = masses = rocket = None
        errors = []
        try:
            curve = build_curve(rows)
        except ValueError as error:
            errors.append(str(error))
        try:
            # Las masas se muestran aunque la geometría no sea válida.
            masses = build_solid_design(texts, self.inputs)
            validate_solid_design(masses)
            rocket = masses
        except ValueError as error:
            errors.append(str(error))
        if launch_error := self.read_launch(texts):
            errors.append(launch_error)
        if not any(text.strip() for row in rows for text in row):
            self.show_message(
                "info", "Elige un motor comercial o ingresa los datos publicados de otro.",
            )
        elif errors:
            self.show_message("error", errors[0])
        self.form_rocket = rocket
        self.form_curve = curve
        if rocket is not None:
            # La vista previa no depende de la curva de empuje.
            self.session.rocket = rocket
            self.session.motor = (
                "fuera del catálogo" if self.shown_motor == OTHER_MOTOR else self.shown_motor
            )
        if errors:
            rocket = None
        for name, variable in self.calculated_masses.items():
            variable.set("–" if masses is None else f"{1000 * getattr(masses, name):.10g} g")
        for name, text in describe_motor(curve, masses).items():
            self.motor_data[name].set(text)
        self.simulate_button.state(["disabled" if rocket is None else "!disabled"])
        return rocket

    def is_form_simulated(self):
        """Indica si el último vuelo corresponde a los valores del formulario."""
        return (
            self.form_rocket is not None and self.form_rocket == self.session.simulated_rocket
            and array_equal(self.form_curve, self.session.simulated_curve)
            and self.form_launch == self.session.simulated_launch
        )

    def on_change(self, *_args):
        """Revisa los valores cada vez que se edita un campo.

        Args:
            *_args: Datos del evento de Tkinter. No se usan.
        """
        if self.is_loading_fields:
            return
        rocket = self.check_inputs()
        self.update_example_name()
        self.update_sketch()
        self.update_plot_title()
        if rocket is None:
            return
        if self.shown_mode == WATER:
            warning = get_weight_warning(rocket)
        else:
            warning = get_fit_warning(rocket, self.catalog.get(self.shown_motor))
        if self.is_form_simulated():
            self.show_flight_message()
        elif warning:
            self.show_message("warning", warning)
        elif self.result is None:
            self.show_message("info", "Pulsa «Simular» para ver el vuelo.")
        else:
            self.show_message("info", "Valores modificados. Pulsa «Simular» para actualizar.")

    def change_unit(self, name):
        """Convierte un campo a la unidad elegida en su selector.

        Args:
            name: Nombre del campo, una clave de `units`.
        """
        variable = self.variables[name]
        # Al escribir la variable se llama a `on_change`, que revisa los campos.
        variable.set(self.inputs[name].change_unit(variable.get(), self.units[name].get()))

    def change_mode(self):
        """Muestra el modo elegido, con su formulario, su último vuelo y su boceto."""
        if self.mode.get() == self.shown_mode:
            return
        form = self.forms[self.shown_mode]
        if self.shown_mode == WATER:
            # El hueco conserva el tamaño del formulario más grande, para que el
            # panel no salte al cambiar de modo.
            form.master.columnconfigure(0, minsize=form.winfo_width())
            form.master.rowconfigure(1, minsize=form.winfo_height())
        form.grid_remove()
        self.sketch.canvas.pack_forget()
        self.shown_mode = self.mode.get()
        self.forms[self.shown_mode].grid()
        self.sketch.canvas.pack()
        self.show_plot()
        self.on_change()

    def read_shape(self):
        """Lee la silueta del formulario visible, aunque otros campos no sean válidos.

        Returns:
            Cohete del modo visible con las medidas y los alerones escritos, o
            `None` si alguno no es válido. Sus demás datos son los de ejemplo, y
            la masa de los alerones no se comprueba.
        """
        try:
            values = {
                target: self.inputs[field.name].read(self.variables[field.name].get())
                for target, field in SHAPE_FIELDS[self.shown_mode].items()
                if target != "fin_mass_kg"
            }
            shape = replace(DEFAULT_ROCKETS[self.shown_mode], **values)
            validate_structure(shape)
        except ValueError:
            return None
        return shape

    def choose_fins(self):
        """Carga las medidas de ejemplo del tipo de alerones elegido.

        Son proporcionales al diámetro del cuerpo. Se conservan el número de
        alerones, su base y la masa por área, es decir, el material y el grosor.
        Si falta alguno de esos datos, se usa el del cohete de ejemplo.
        """
        mode, default = self.shown_mode, DEFAULT_ROCKETS[self.shown_mode]
        fields = SHAPE_FIELDS[mode]
        preset = FIN_PRESETS[mode][self.fin_types[mode].get()]
        values = {}
        for target, field in fields.items():
            try:
                value = self.inputs[field.name].read(self.variables[field.name].get())
            except ValueError:
                value = None
            values[target] = value
        if not values["body_diameter_m"]:
            self.on_change()
            self.show_message("error", "Escribe primero el diámetro exterior del cohete.")
            return
        previous = replace(default, **values)
        source = default
        if previous.fin_mass_kg and get_fin_type(previous) and previous.fin_count:
            if get_fin_area(previous) > 0:
                source = previous
        mass_per_area = source.fin_mass_kg / get_fin_area(source)
        geometry = get_fin_geometry(preset, previous.body_diameter_m)
        geometry["fin_count"] = previous.fin_count or default.fin_count
        geometry["fin_base_m"] = previous.fin_base_m or 0
        area = get_fin_area(replace(default, **geometry))
        geometry["fin_mass_kg"] = float(f"{mass_per_area * area:.4g}")
        # Se escriben todos antes de revisar: a medias mezclarían dos alerones.
        self.is_loading_fields = True
        for target, value in geometry.items():
            field = fields[target]
            unit_input = UnitInput(field)
            text = unit_input.change_unit(
                f"{value * field.factors[field.unit]:.10g}", self.inputs[field.name].unit,
            )
            self.inputs[field.name] = unit_input
            self.variables[field.name].set(text)
        self.is_loading_fields = False
        self.on_change()

    def fill_example_menu(self):
        """Llena el menú con los ejemplos del modo visible, justo antes de abrirlo."""
        self.example_menu.delete(0, "end")
        if self.shown_mode == WATER:
            labels = {
                name: f"{name} · {rocket.bottle_volume_l:g} L"
                for name, rocket in WATER_EXAMPLES.items()
            }
        else:
            labels = {name: f"{name} · {example.motor}" for name, example in SOLID_EXAMPLES.items()}
        for name, label in labels.items():
            self.example_menu.add_command(
                label=label, command=lambda name=name: self.load_example(name),
            )

    def load_example(self, name):
        """Carga un cohete de ejemplo del modo visible, con su motor, y lo simula.

        Las condiciones de lanzamiento no cambian.

        Args:
            name: Clave de `WATER_EXAMPLES` o de `SOLID_EXAMPLES`.
        """
        # A medias, el formulario mezclaría dos cohetes.
        self.is_loading_fields = True
        if self.shown_mode == WATER:
            self.restore_fields(FIELDS, WATER_EXAMPLES[name])
        else:
            example = SOLID_EXAMPLES[name]
            design = get_example_design(example, self.catalog[example.motor])
            self.restore_fields(DESIGN_FIELDS, design)
            self.motor_name.set(example.motor)
            self.choose_motor()
        self.is_loading_fields = False
        self.check_inputs()
        self.loaded_examples[self.shown_mode] = (name, self.form_rocket, self.session.motor)
        self.on_change()
        self.run_simulation()

    def update_example_name(self):
        """Nombra el ejemplo cargado mientras el formulario no se modifique."""
        name, rocket, motor = self.loaded_examples.get(self.shown_mode, (NO_EXAMPLE, None, None))
        is_shown = self.form_rocket == rocket and self.session.motor == motor
        self.example_name.set(name if is_shown else NO_EXAMPLE)

    def choose_motor(self):
        """Muestra el motor elegido en el selector, con su curva y sus masas."""
        name = self.motor_name.get()
        if name == self.shown_motor:
            return
        if self.shown_motor == OTHER_MOTOR:
            self.custom_motor = (
                self.curve_table.get_rows(),
                [
                    (self.inputs[field.name], self.variables[field.name].get())
                    for field in MOTOR_FIELDS
                ],
            )
        if name == OTHER_MOTOR:
            self.show_motor(name, *self.custom_motor)
        else:
            motor = self.catalog[name]
            values = (motor.loaded_mass_g, motor.burned_mass_g, motor.length_mm)
            entries = []
            for field, value in zip(MOTOR_FIELDS, values):
                # Se conserva la unidad elegida, sin perder el valor publicado.
                unit_input = UnitInput(field)
                text = unit_input.change_unit(f"{value:.10g}", self.inputs[field.name].unit)
                entries.append((unit_input, text))
            self.show_motor(name, format_curve(motor.curve), entries)
        self.on_change()

    def show_motor(self, name, rows, values):
        """Escribe los datos de un motor en el formulario.

        Los datos del catálogo son de solo lectura: para otros valores se usa
        `OTHER_MOTOR`.

        Args:
            name: Nombre del catálogo, u `OTHER_MOTOR`.
            rows: Textos `(tiempo, empuje)` de la curva, en s y N.
            values: Tuplas `(UnitInput, texto)` de `MOTOR_FIELDS`, en la unidad de
                cada `UnitInput`.
        """
        is_custom = name == OTHER_MOTOR
        # Entre una masa y la otra, el formulario mezclaría dos motores.
        self.is_loading_fields = True
        self.motor_name.set(name)
        self.shown_motor = name
        self.curve_table.set_rows(rows, is_custom)
        for field, (unit_input, text) in zip(MOTOR_FIELDS, values):
            self.inputs[field.name] = unit_input
            if field.units:
                self.units[field.name].set(unit_input.unit)
            self.variables[field.name].set(text)
            self.entries[field.name].configure(state="normal" if is_custom else "readonly")
        self.delete_button.state(["!disabled" if is_custom else "disabled"])
        self.motor_source.set(
            "Copia los datos publicados" if is_custom
            else "Datos de ThrustCurve.org" if self.catalog[name].source_url
            else "Datos propios, sin certificar"
        )
        self.is_loading_fields = False

    def choose_curve(self):
        """Pide un CSV con la curva de empuje y lo importa, salvo si se cancela."""
        path = filedialog.askopenfilename(
            parent=self.root, title="Curva de empuje del motor",
            filetypes=(("Curva de empuje CSV", "*.csv *.CSV"), ("Todos los archivos", "*")),
        )
        if path:
            self.import_curve(path)

    def import_curve(self, path):
        """Copia a la tabla la curva de un CSV, como datos de otro motor.

        Las masas del catálogo no se conservan, porque son de otro motor.

        Args:
            path: Ruta del CSV. Si no es válido, se explica el motivo y el
                formulario no cambia.
        """
        try:
            rows = format_curve(read_thrust_curve(path))
        except OSError:
            self.show_message("error", "No se pudo abrir el CSV. La curva anterior no cambia.")
            return
        except ValueError as error:
            self.show_message("error", f"CSV no importado. {error}")
            return
        self.motor_name.set(OTHER_MOTOR)
        self.choose_motor()
        self.curve_table.set_rows(rows)
        self.on_change()

    def restore_solid_form(self):
        """Restaura el cohete sólido de ejemplo y deja el motor sin datos."""
        self.restore_fields(DESIGN_FIELDS, SolidDesign())
        self.restore_fields(LAUNCH_FIELDS[SOLID], Launch())
        self.custom_motor = None
        self.show_motor(OTHER_MOTOR, (), [(UnitInput(field), "") for field in MOTOR_FIELDS])

    def restore_fields(self, fields, rocket):
        """Restaura los valores de unos campos, con sus unidades iniciales.

        Args:
            fields: Campos que se restauran.
            rocket: Cohete del que se toman los valores.
        """
        for field in fields:
            self.inputs[field.name] = UnitInput(field)
            if field.units:
                self.units[field.name].set(field.unit)
        for field in fields:
            value = getattr(rocket, field.target) * field.factors[field.unit]
            self.variables[field.name].set(f"{value:.10g}")

    def reset(self):
        """Devuelve el modo visible a su estado inicial.

        El de agua carga y simula `INITIAL_EXAMPLE`. El de combustible
        sólido queda sin motor ni resultados.
        """
        if self.shown_mode == WATER:
            self.restore_fields(LAUNCH_FIELDS[WATER], Launch())
            self.load_example(INITIAL_EXAMPLE)
            return
        self.restore_solid_form()
        self.sessions[SOLID] = ModeSession()
        self.show_plot()
        self.on_change()

    def run_simulation(self, _event=None):
        """Simula los valores del formulario y actualiza los resultados.

        Args:
            _event: Evento de teclado, si se pulsó Enter. No se usa.
        """
        rocket = self.check_inputs()
        if rocket is None:
            return
        try:
            if self.shown_mode == SOLID:
                result = simulate_solid(get_solid_rocket(rocket), self.form_curve)
            else:
                result = simulate_water(rocket)
            trajectory = simulate_trajectory(result, get_drag_factor(rocket), self.form_launch)
        except (ValueError, RuntimeError) as error:
            self.show_message("error", str(error))
            return
        session = self.session
        session.result = result
        session.simulated_rocket = rocket
        session.simulated_curve = self.form_curve
        session.simulated_motor = session.motor
        session.simulated_launch = self.form_launch
        session.trajectory = trajectory
        self.show_plot()
        self.show_flight_message()

    def show_flight_message(self):
        """Resume el último vuelo, o advierte si el motor no cabe o el cohete es poco estable."""
        rocket, result = self.session.simulated_rocket, self.result
        if self.shown_mode == SOLID:
            motor = self.catalog.get(self.session.simulated_motor)
            warning = get_fit_warning(rocket, motor) or get_stability_warning(
                get_loaded_margin(rocket), "al despegar",
            )
        else:
            margin = get_lowest_margin(rocket, result)
            warning = get_stability_warning(margin, "como mínimo")
            if warning and result.liftoff_time > 0:
                # Ambos avisos completos no caben en el recuadro.
                _, late = get_flight_message(result)
                rating = "es inestable" if margin < 0 else "su estabilidad es baja"
                warning = f"{late} Además, {rating} (margen mínimo: {margin:.2f} calibres)."
        if warning:
            self.show_message("warning", warning)
        else:
            self.show_message(*get_flight_message(result))

    def show_metrics(self):
        """Muestra el resumen del último vuelo del modo visible.

        Si no hay ninguno, aparecen guiones. La altura y la velocidad se muestran
        en la unidad elegida junto a ellas, sin volver a simular.
        """
        result = self.result
        texts = dict.fromkeys(self.metrics, "–")
        if result is not None:
            for name, value in (
                ("altitude", result.altitudes[-1]), ("velocity", result.velocities.max()),
            ):
                factor, decimals = METRIC_UNITS[name][self.metric_units[name].get()]
                texts[name] = f"{value * factor:.{decimals}f}"
            texts["acceleration"] = f"{result.accelerations.max():.2f} m/s²"
            texts["powered"] = "No despega"
            if result.liftoff_time is not None:
                texts["powered"] = f"{result.powered_ascent_end - result.liftoff_time:.3f} s"
        for name, text in texts.items():
            self.metrics[name].configure(text=text)

    def show_plot(self, _event=None):
        """Dibuja la pestaña activa con el último vuelo del modo visible, sin simular.

        Si ese modo aún no tiene ningún vuelo, la gráfica queda vacía.

        Args:
            _event: Evento de cambio de pestaña, si lo hubo. No se usa.
        """
        if self.disconnect_cursor:
            self.disconnect_cursor()
            self.disconnect_cursor = None
        # Al redibujar, el cursor queda oculto hasta que se mueva el mouse.
        self.cursor_time = None
        self.update_sketch()
        self.show_metrics()
        tab = self.tabs.index("current")
        self.figure.clear()
        axis = self.figure.subplots()
        if self.result is None:
            axis.set(xticks=[], yticks=[])
            axis.text(
                0.5, 0.5, "Sin simulación", transform=axis.transAxes, ha="center",
                fontsize=14, color=MUTED,
            )
            self.update_plot_title()
            return
        axis.set_xlabel("Tiempo (s)")
        if tab < len(CURVES):
            self.disconnect_cursor = draw_curve(axis, self.result, CURVES[tab])
        elif tab == FORCES_TAB:
            self.disconnect_cursor = draw_forces(axis, self.result)
        else:
            self.disconnect_cursor = draw_trajectory(axis, self.session.trajectory)
        self.update_plot_title()

    def update_sketch(self):
        """Muestra el vuelo en el instante señalado o, sin cursor, el formulario."""
        session = self.session
        is_solid = self.shown_mode == SOLID
        time = self.cursor_time
        if time is not None:
            rocket, motor = session.simulated_rocket, session.simulated_motor
            cg, weight = (
                interp(time, session.result.times, values)
                for values in (session.result.cg, session.result.weight)
            )
            caption = f"Vuelo graficado: t = {time:.3f} s"
        elif session.rocket is None:
            # Solo ocurre en el modo sólido, antes de completar sus datos.
            self.sketch.show(None, None, None, "Configuración incompleta")
            self.sketch.show_fins(self.read_shape())
            return
        else:
            rocket, motor = session.rocket, session.motor
            if is_solid:
                cg = get_solid_cg(rocket, rocket.loaded_motor_mass_kg)
                weight = rocket.initial_mass_kg * G
            else:
                cg, weight = get_initial_cg_and_weight(rocket)
            caption = "Configuración actual" if self.form_rocket else "Última configuración válida"
        if is_solid:
            labels = {field.target: field.label for field in SOLID_FIELDS}
            missing = {
                name: [labels[key] for key in keys]
                for name, keys in (
                    ("CP", get_missing_cp_data(rocket)), ("CG", get_missing_solid_cg_data(rocket)),
                )
            }
            self.sketch.show(rocket, motor, weight, caption, cg, get_solid_cp(rocket), missing)
        else:
            self.sketch.show(rocket, cg, weight, caption)

    def update_plot_title(self):
        """Avisa si la gráfica ya no corresponde al formulario."""
        title = " "
        if self.result is not None and not self.is_form_simulated():
            title = "Última simulación válida"
        # El espacio reserva el sitio del aviso, para que la gráfica no se mueva.
        self.figure.axes[0].set_title(
            title, loc="left", fontsize=10, color=MESSAGE_COLORS["warning"][1],
        )
        self.canvas.draw_idle()

    def follow_cursor(self, event):
        """Lleva el boceto al instante señalado en la gráfica.

        Fuera de la curva vuelve a la configuración del formulario.

        Args:
            event: Evento de Matplotlib al mover el mouse o salir de la figura.
        """
        if self.result is None:
            return
        times = self.result.times
        time = None
        if event.name != "figure_leave_event" and event.inaxes is not None:
            if self.tabs.index("current") == TRAJECTORY_TAB:
                # Aquí el eje horizontal no es el tiempo.
                time = self.session.trajectory.find_nearest_time(event.xdata, event.ydata)
            elif times[0] <= event.xdata <= times[-1]:
                time = event.xdata
        self.cursor_time = time
        self.update_sketch()

    def fit_plot(self, event):
        """Ajusta la figura al panel cuando el lienzo se hace visible.

        Matplotlib adapta entonces los DPI a la pantalla, después de recibir el
        tamaño del lienzo. Repetir `<Configure>` recalcula la figura con ellos.

        Args:
            event: Evento `<Map>` del lienzo.
        """
        widget = event.widget
        widget.event_generate(
            "<Configure>", width=widget.winfo_width(), height=widget.winfo_height(),
        )


def run_water_app():
    """Abre la ventana y espera hasta que se cierre.

    Raises:
        tkinter.TclError: Si no hay una pantalla disponible.
    """
    root = tk.Tk()
    WaterApp(root)
    root.mainloop()
