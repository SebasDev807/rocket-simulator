"""Gráficas del vuelo."""

from dataclasses import dataclass

import matplotlib.pyplot as plt
import numpy as np

from simulation.atmosphere import get_air
from simulation.mach import (
    get_mach, get_mach_crossings, get_trajectory_mach, get_trajectory_mach_crossings,
)


@dataclass(frozen=True)
class Curve:
    """Magnitud del vuelo que se puede representar frente al tiempo.

    Attributes:
        name: Atributo de `FlightResult` que contiene la serie.
        title: Nombre corto, para las pestañas.
        label: Nombre del eje vertical, sin la unidad.
        unit: Unidad visible.
        color: Color de la curva.
        factor: Unidades visibles que equivalen a una unidad de `FlightResult`.
    """

    name: str
    title: str
    label: str
    unit: str
    color: str
    factor: float = 1


CURVES = (
    Curve("altitudes", "Altura", "Altura", "m", "#087F8C"),
    Curve("velocities", "Velocidad", "Velocidad vertical", "m/s", "#3654B8"),
    Curve("accelerations", "Aceleración", "Aceleración vertical", "m/s²", "#B45518"),
    Curve("cg_from_tip", "CG", "CG desde la punta", "cm", "#6F4997", 100),
)


# Nombre, atributo de `FlightResult`, color y estilo de línea de cada fuerza.
FORCES = (
    ("Empuje", "thrust", "#B45518", "-"),
    ("Peso", "weight", "#3654B8", "--"),
)


# Color de los pasos por Mach 1.
MACH_COLOR = "#B45518"


def place_label(axis, label, point, rows):
    """Escribe la etiqueta de un cursor junto a su punto.

    Args:
        axis: Ejes de Matplotlib que contienen la etiqueta.
        label: Anotación que se actualiza.
        point: Punto señalado, en unidades de los ejes.
        rows: Líneas de texto.
    """
    label.xy = point
    label.set_text("\n".join(rows))
    # La etiqueta se coloca hacia el centro para no salirse de la gráfica.
    x, y = axis.transAxes.inverted().transform(axis.transData.transform(point))
    label.set_position((-12 if x > 0.5 else 12, -12 if y > 0.5 else 12))
    label.set_horizontalalignment("right" if x > 0.5 else "left")
    label.set_verticalalignment("top" if y > 0.5 else "bottom")


def add_curve_cursor(axis, times, series, unit, describe=None):
    """Añade un cursor que sigue una o varias curvas al mover el mouse.

    La línea vertical, los puntos y la etiqueta permanecen ocultos hasta que el
    mouse entra en la gráfica, por lo que no aparecen al exportar la figura.

    Args:
        axis: Ejes de Matplotlib que contienen la curva.
        times: Instantes del vuelo en orden creciente, en s. Un instante
            repetido indica un salto de la curva.
        series: Tuplas `(nombre, valores, color)`, una por curva. Los valores
            están en la unidad `unit` y el nombre precede al valor en la
            etiqueta, salvo si está vacío. La etiqueta acompaña a la primera.
        unit: Unidad que se muestra en la etiqueta, por ejemplo `m/s`.
        describe: Función opcional que recibe el instante señalado, en s, y
            devuelve una línea más para la etiqueta.

    Returns:
        Función sin argumentos que desconecta el cursor del lienzo. Debe
        llamarse antes de reutilizar la figura para otra gráfica.
    """
    canvas = axis.figure.canvas
    _, first_values, color = series[0]
    line = axis.axvline(
        times[0], color=color, linewidth=1, linestyle="--", alpha=0.7,
        zorder=3, visible=False,
    )
    markers = [
        axis.plot(
            times[:1], values[:1], "o", color=marker_color, markeredgecolor="white",
            markersize=8, zorder=4, visible=False,
        )[0]
        for _, values, marker_color in series
    ]
    label = axis.annotate(
        "", (times[0], first_values[0]), xytext=(12, 12),
        textcoords="offset points", zorder=5,
        bbox={"boxstyle": "round", "facecolor": "white", "edgecolor": color},
        visible=False,
    )
    # La etiqueta no debe alterar el reparto de espacio entre las gráficas.
    label.set_in_layout(False)
    artists = (line, *markers, label)

    def hide(_event):
        """Oculta el cursor y redibuja solo si estaba visible."""
        if line.get_visible():
            for artist in artists:
                artist.set_visible(False)
            canvas.draw_idle()

    def follow(event):
        """Sitúa el cursor en el tiempo señalado, o lo oculta fuera de la curva."""
        if event.inaxes is not axis or not times[0] <= event.xdata <= times[-1]:
            hide(event)
            return
        time = event.xdata
        # En un instante repetido, np.interp usa el último valor: a cada lado del
        # salto se interpola solo su tramo, sin valores intermedios.
        line.set_xdata([time, time])
        rows = [f"{time:.3f} s"]
        for marker, (name, values, _) in zip(markers, series):
            value = np.interp(time, times, values)
            marker.set_data([time], [value])
            rows.append(f"{name}: {value:.2f} {unit}" if name else f"{value:.2f} {unit}")
        value = markers[0].get_ydata()[0]
        if describe:
            rows.append(describe(time))
        place_label(axis, label, (time, value), rows)
        for artist in artists:
            artist.set_visible(True)
        canvas.draw_idle()

    connections = (
        canvas.mpl_connect("motion_notify_event", follow),
        canvas.mpl_connect("figure_leave_event", hide),
    )

    def disconnect():
        """Deja de atender los eventos del mouse."""
        for connection in connections:
            canvas.mpl_disconnect(connection)

    return disconnect


def draw_background(axis, result):
    """Prepara el eje de tiempo, la rejilla y las zonas de cada fase.

    La zona azul marca el ascenso con empuje y la ámbar, la espera de un cohete
    sobrecargado en la plataforma.

    Args:
        axis: Ejes de Matplotlib vacíos.
        result: `FlightResult` de cualquiera de los modos de propulsión.
    """
    times = result.times
    has_liftoff = result.liftoff_time is not None
    pad_end = result.liftoff_time if has_liftoff else times[-1]
    if pad_end > 0:
        axis.axvspan(0, pad_end, color="#F6D58A", alpha=0.35, zorder=0)
    if has_liftoff:
        axis.axvspan(
            pad_end, result.powered_ascent_end, color="#BBDCE1", alpha=0.35, zorder=0,
        )
    axis.grid(alpha=0.23)
    axis.set_xlim(0, times[-1] * 1.05)


def draw_forces(axis, result):
    """Compara el empuje con el peso, con un cursor que muestra ambos.

    Args:
        axis: Ejes de Matplotlib vacíos.
        result: `FlightResult` de cualquiera de los modos de propulsión.

    Returns:
        Función que desconecta el cursor, como en `add_curve_cursor`.
    """
    draw_background(axis, result)
    series = []
    for name, attribute, color, style in FORCES:
        values = getattr(result, attribute)
        axis.plot(result.times, values, style, color=color, linewidth=2, label=name)
        series.append((name, values, color))
    axis.set_ylabel("Fuerza (N)")
    axis.set_ylim(bottom=0)
    # Sobre los ejes, para no tapar las curvas.
    axis.legend(loc="lower right", bbox_to_anchor=(1, 1), ncols=len(FORCES), frameon=False)
    return add_curve_cursor(axis, result.times, series, "N")


def draw_curve(axis, result, curve):
    """Dibuja una curva del vuelo con su cursor interactivo.

    En la altura se señalan además el apogeo, o que no hubo despegue, y dónde
    alcanza Mach 1. En la velocidad, todos los pasos por Mach 1, y el cursor muestra también el Mach. Si faltan
    datos para calcular la curva, se indica en su lugar y no hay cursor.

    Args:
        axis: Ejes de Matplotlib vacíos.
        result: `FlightResult` de cualquiera de los modos de propulsión.
        curve: Elemento de `CURVES` que se dibuja.

    Returns:
        Función que desconecta el cursor, como en `add_curve_cursor`.
    """
    times = result.times
    values = getattr(result, curve.name) * curve.factor
    has_liftoff = result.liftoff_time is not None
    draw_background(axis, result)
    axis.plot(times, values, color=curve.color, linewidth=2)
    axis.set_ylabel(f"{curve.label} ({curve.unit})")
    if np.isnan(values).all():
        axis.set_yticks([])
        axis.text(
            0.5, 0.5, "No disponible", transform=axis.transAxes, ha="center", fontsize=14,
        )
        return lambda: None
    if curve.name == "cg_from_tip":
        # La punta queda hacia arriba, como en el boceto.
        axis.invert_yaxis()
    if not has_liftoff and curve.name != "cg_from_tip":
        # Las series son cero: se fija la escala para que la línea quede abajo.
        axis.set_ylim(-0.05, 1)
    if curve.name == "altitudes" and not has_liftoff:
        axis.text(0.5, 0.5, "No despega", transform=axis.transAxes, ha="center", fontsize=14)
    elif curve.name == "altitudes":
        axis.scatter(times[-1], values[-1], color=curve.color, zorder=3)
        axis.annotate(
            f"Apogeo: {values[-1]:.2f} m", (times[-1], values[-1]),
            xytext=(4, 7), textcoords="offset points", ha="right", va="bottom",
        )
        # Sobre el apogeo nunca hay curva: se deja sitio para el texto.
        axis.set_ylim(top=1.15 * values[-1])
        for crossing in get_mach_crossings(result):
            if crossing.is_rising:
                point = crossing.time, crossing.altitude
                axis.scatter(*point, color=MACH_COLOR, zorder=3)
                # A la derecha del punto la curva ya va por encima.
                axis.annotate(
                    f"Alcanza Mach 1: {crossing.time:.2f} s, a {crossing.altitude:.0f} m",
                    point, xytext=(10, 0), textcoords="offset points", va="center",
                    color=MACH_COLOR,
                )
    describe = None
    if curve.name == "velocities":
        draw_mach_one(axis, result)
        machs = get_mach(result)

        def describe(time):
            """Redacta el Mach en un instante, en s."""
            return f"Mach {np.interp(time, times, machs):.3f}"

    return add_curve_cursor(axis, times, [("", values, curve.color)], curve.unit, describe)


def draw_mach_crossings(axis, crossings, points, max_mach, is_outside=False):
    """Señala los pasos por Mach 1 y los resume arriba a la derecha.

    Un punto lleno marca el paso a supersónico y uno vacío, la vuelta a subsónico.

    Args:
        axis: Ejes de Matplotlib con la curva ya dibujada.
        crossings: Lista de `MachCrossing`, con al menos uno.
        points: Posición de cada paso, en unidades de los ejes.
        max_mach: Mayor número de Mach del vuelo.
        is_outside: Si el resumen va encima del marco y no dentro de la gráfica.
    """
    rows = []
    for crossing, point in zip(crossings, points):
        axis.scatter(
            *point, zorder=3, edgecolors=MACH_COLOR,
            facecolors=MACH_COLOR if crossing.is_rising else "white",
        )
        name = "● Alcanza Mach 1" if crossing.is_rising else "○ Baja de Mach 1"
        rows.append(f"{name}: {crossing.time:.2f} s, a {crossing.altitude:.0f} m")
    rows.append(f"Máximo: Mach {max_mach:.2f}")
    axis.text(
        1 if is_outside else 0.98, 1.01 if is_outside else 0.97, "\n".join(rows),
        transform=axis.transAxes, ha="right", va="bottom" if is_outside else "top",
        color=MACH_COLOR,
    )


def draw_mach_one(axis, result):
    """Señala en la gráfica de velocidad los pasos por Mach 1, si los hay.

    La línea punteada es la velocidad del sonido, que cambia con la altura.

    Args:
        axis: Ejes de Matplotlib con la curva de velocidad.
        result: `FlightResult` de cualquiera de los modos de propulsión.
    """
    crossings = get_mach_crossings(result)
    if not crossings:
        return
    axis.plot(
        result.times, get_air(result.altitudes)[1], color=MACH_COLOR, linewidth=1.2,
        linestyle=":",
    )
    # Arriba a la derecha la curva ya ha bajado, así que no queda tapada.
    points = [(crossing.time, crossing.velocity) for crossing in crossings]
    draw_mach_crossings(axis, crossings, points, get_mach(result).max())


def add_trajectory_cursor(axis, trajectory, color):
    """Añade un cursor que señala el punto de la trayectoria más cercano al mouse.

    Args:
        axis: Ejes de Matplotlib con la misma escala en X y en Y.
        trajectory: `Trajectory` dibujada.
        color: Color del punto y del borde de la etiqueta.

    Returns:
        Función que desconecta el cursor, como en `add_curve_cursor`.
    """
    canvas = axis.figure.canvas
    marker = axis.plot(
        [0], [0], "o", color=color, markeredgecolor="white", markersize=8, zorder=4,
        visible=False,
    )[0]
    label = axis.annotate(
        "", (0, 0), xytext=(12, 12), textcoords="offset points", zorder=5,
        bbox={"boxstyle": "round", "facecolor": "white", "edgecolor": color},
        visible=False,
    )
    label.set_in_layout(False)

    def set_visible(visible):
        """Muestra u oculta el cursor."""
        marker.set_visible(visible)
        label.set_visible(visible)
        canvas.draw_idle()

    def follow(event):
        """Sitúa el cursor en el punto más cercano, o lo oculta fuera de los ejes."""
        if event.inaxes is not axis:
            if marker.get_visible():
                set_visible(False)
            return
        time = trajectory.find_nearest_time(event.xdata, event.ydata)
        lateral, altitude = trajectory.get_position(time)
        marker.set_data([lateral], [altitude])
        # Sumar cero evita mostrar «-0.00».
        rows = [
            f"{time:.3f} s", f"Altura: {altitude:.2f} m",
            f"Lateral: {round(lateral, 2) + 0:.2f} m",
        ]
        if trajectory.has_velocities:
            angle = trajectory.get_angle(time)
            rows.append("Ángulo no disponible" if np.isnan(angle) else f"Ángulo: {angle:.1f}°")
        place_label(axis, label, (lateral, altitude), rows)
        set_visible(True)

    connections = (
        canvas.mpl_connect("motion_notify_event", follow),
        canvas.mpl_connect("figure_leave_event", lambda _event: set_visible(False)),
    )

    def disconnect():
        """Deja de atender los eventos del mouse."""
        for connection in connections:
            canvas.mpl_disconnect(connection)

    return disconnect


def draw_trajectory(axis, trajectory):
    """Dibuja la altura frente al desplazamiento lateral, con la misma escala.

    Args:
        axis: Ejes de Matplotlib vacíos.
        trajectory: `Trajectory` que se representa.

    Returns:
        Función que desconecta el cursor, como en `add_curve_cursor`.
    """
    color = CURVES[0].color
    axis.grid(alpha=0.23)
    axis.axvline(0, color="#5F7079", linewidth=1, linestyle="--", zorder=1)
    axis.plot(trajectory.lateral, trajectory.altitudes, color=color, linewidth=2)
    axis.set_xlabel("Desplazamiento lateral (m)")
    axis.set_ylabel("Altura (m)")
    # X = 0 siempre queda a la vista y el ancho es, como mínimo, igual al alto. La
    # caja de la gráfica se adapta a los límites para igualar las escalas.
    height = trajectory.altitudes.max() or 1
    bottom, top = -0.05 * height, 1.08 * height
    left, right = min(0, trajectory.lateral.min()), max(0, trajectory.lateral.max())
    reach = max(top - bottom, 1.1 * (right - left)) / 2
    center = (left + right) / 2
    axis.set_xlim(center - reach, center + reach)
    axis.set_ylim(bottom, top)
    axis.set_aspect("equal", adjustable="box")
    if not trajectory.altitudes.any():
        axis.text(0.5, 0.5, "No despega", transform=axis.transAxes, ha="center", fontsize=14)
        return add_trajectory_cursor(axis, trajectory, color)
    top_sample = trajectory.altitudes.argmax()
    for sample, marker in ((top_sample, "o"), (-1, "X")):
        axis.scatter(
            trajectory.lateral[sample], trajectory.altitudes[sample], color=color,
            marker=marker, zorder=3,
        )
    crossings = get_trajectory_mach_crossings(trajectory) if trajectory.has_velocities else []
    if crossings:
        points = [trajectory.get_position(crossing.time) for crossing in crossings]
        # Fuera del marco, porque la curva puede pasar por cualquier esquina.
        draw_mach_crossings(
            axis, crossings, points, get_trajectory_mach(trajectory).max(), is_outside=True,
        )
    # Bajo el eje, para no tapar la curva.
    axis.set_xlabel(
        "Desplazamiento lateral (m)\n"
        f"● Apogeo: {trajectory.altitudes[top_sample]:.2f} m     "
        f"✖ Caída sin paracaídas: {round(trajectory.lateral[-1], 2) + 0:.2f} m "
        f"a los {trajectory.times[-1]:.2f} s"
    )
    return add_trajectory_cursor(axis, trajectory, color)


def plot_results(result, title="Simulación de un cohete de agua"):
    """Dibuja altura, velocidad, aceleración y centro de gravedad del vuelo.

    En una ventana interactiva, cada gráfica muestra un cursor al mover el mouse.

    Args:
        result: `FlightResult` de cualquiera de los modos de propulsión.
        title: Título de la figura.

    Returns:
        Figura de Matplotlib, sin mostrar ni guardar.
    """
    figure = plt.figure(figsize=(10, 6), layout="constrained")
    axes = figure.subplots(2, 2, sharex=True)
    figure.suptitle(title, fontsize=17, fontweight="bold")
    for axis, curve in zip(axes.flat, CURVES):
        draw_curve(axis, result, curve)
    for axis in axes[-1]:
        axis.set_xlabel("Tiempo (s)")
    return figure
