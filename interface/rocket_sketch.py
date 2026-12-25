"""Bocetos verticales de cada cohete con sus centros de gravedad y de presión."""

import tkinter as tk
from math import isnan, nan

from simulation.balance import (
    get_cp, get_missing_cg_data, get_missing_cp_data, get_stability_margin,
)
from simulation.fins import NO_FINS, get_fin_type

# Medidas del dibujo, en píxeles. Son fijas, salvo las de los alerones.
WIDTH = 240
HEIGHT = 580
CENTER_X = 104
TIP_Y = 44
BASE_Y = 324
BODY_RADIUS = 22
NOSE_HEIGHT = 68
CAP_HEIGHT = 24
FIN_SPAN = 24
MARGIN_Y = BASE_Y + 74
NOTES_Y = 415
# Envergadura dibujada por cada diámetro del cuerpo, y su máximo.
FIN_SCALE = 31
MAX_FIN_SPAN = 27
# Lo que puede bajar un alerón en flecha sin tapar los textos.
MAX_FIN_DROP = 20

# Margen de estabilidad mínimo que se suele recomendar, en calibres.
RECOMMENDED_MARGIN = 1

# Medidas propias de la silueta de combustible sólido, en píxeles.
SOLID_BODY_RADIUS = 15
SOLID_NOSE_HEIGHT = 60
SOLID_CAP_HEIGHT = 20
SOLID_FIN_SCALE = 23.3
SOLID_MAX_FIN_SPAN = 31

BACKGROUND = "#FFFFFF"
TEXT = "#1F2D33"
MUTED = "#5F7079"
OUTLINE = "#5F7079"
BODY = "#EEF3F5"
CP_COLOR = "#D62828"
CG_COLOR = "#1D5FD1"
COUNTERWEIGHT_COLOR = "#F08000"


def get_marker_y(position, length):
    """Convierte una posición del cohete en una altura del dibujo.

    Args:
        position: Distancia desde la base, en m.
        length: Longitud total del cohete, en m.

    Returns:
        Coordenada vertical del lienzo, en px.
    """
    return BASE_Y - position / length * (BASE_Y - TIP_Y)


class RocketSketch:
    """Boceto del cohete de agua, de tamaño fijo, con marcadores y textos variables.

    La silueta es esquemática, pero los alerones siguen la forma y la posición
    del cohete: su altura usa la escala de los marcadores y su envergadura, una
    propia, con un máximo para no tapar las etiquetas. Las etiquetas del CP y del CG ocupan lados
    opuestos, así que no se tapan aunque los marcadores coincidan.

    Attributes:
        canvas: Lienzo de Tkinter, para colocarlo en la ventana.
        cap: Contorno naranja de la punta, que indica el contrapeso.
        fins: Contornos del alerón izquierdo y del derecho.
    """

    margin_y = MARGIN_Y
    notes_y = NOTES_Y
    body_radius = BODY_RADIUS
    nose_height = NOSE_HEIGHT
    fin_scale = FIN_SCALE
    max_fin_span = MAX_FIN_SPAN

    def __init__(self, parent, labels):
        """Dibuja la silueta y crea los marcadores.

        Args:
            parent: Contenedor de Tkinter.
            labels: Nombre visible de cada atributo del cohete, para indicar
                cuáles faltan.
        """
        self.labels = labels
        self.canvas = tk.Canvas(
            parent, width=WIDTH, height=HEIGHT, background=BACKGROUND, highlightthickness=0,
        )
        # Van primero para quedar detrás del fuselaje.
        self.fins = [
            self.canvas.create_polygon(
                (0, 0) * 4, fill=BODY, outline=OUTLINE, width=2, state="hidden",
            )
            for _ in range(2)
        ]
        self.cap = self.draw_outline()
        self.caption = self.add_text(WIDTH / 2, 10, "n", MUTED)
        self.add_text(WIDTH / 2, 25, "n", MUTED, size=8, text="CG y CP medidos desde la punta")
        self.counterweight = self.add_text(CENTER_X + 14, TIP_Y, "w", COUNTERWEIGHT_COLOR)
        # El CG es menor que el CP para que ambos se vean cuando coinciden.
        self.cp_items = self.add_marker("cp", CP_COLOR, 9, -1)
        self.cg_items = self.add_marker("cg", CG_COLOR, 6, 1)
        self.weight = self.add_text(WIDTH / 2, BASE_Y + 26, "n", TEXT)
        self.diameter = self.add_text(WIDTH / 2, BASE_Y + 42, "n", TEXT)
        self.fin_type = self.add_text(WIDTH / 2, BASE_Y + 58, "n", TEXT)
        self.margin = self.add_text(WIDTH / 2, self.margin_y, "n", TEXT)
        self.notes = self.add_text(6, self.notes_y, "nw", MUTED, size=8, width=WIDTH - 12)

    def add_text(self, x, y, anchor, color, size=9, **options):
        """Crea un texto vacío.

        Args:
            x: Coordenada horizontal, en px.
            y: Coordenada vertical, en px.
            anchor: Punto del texto que se sitúa en la coordenada.
            color: Color del texto.
            size: Tamaño de la fuente, en puntos.
            **options: Otras opciones de `Canvas.create_text`.

        Returns:
            Identificador del texto en el lienzo.
        """
        return self.canvas.create_text(
            x, y, anchor=anchor, fill=color, font=("TkDefaultFont", size), **options,
        )

    def draw_outline(self):
        """Dibuja el fuselaje, la ojiva y la punta del contrapeso.

        Returns:
            Identificador del contorno de la punta en el lienzo.
        """
        nose_y = TIP_Y + NOSE_HEIGHT

        def nose_profile(height):
            """Da los vértices de la ojiva hasta `height` px por debajo de la punta."""
            depths = [height * step / 12 for step in range(13)]
            right = [
                (BODY_RADIUS * (1 - (1 - depth / NOSE_HEIGHT) ** 2), TIP_Y + depth)
                for depth in depths
            ]
            return [
                *((CENTER_X - radius, y) for radius, y in reversed(right)),
                *((CENTER_X + radius, y) for radius, y in right),
            ]

        self.canvas.create_rectangle(
            CENTER_X - BODY_RADIUS, nose_y, CENTER_X + BODY_RADIUS, BASE_Y,
            fill=BODY, outline=OUTLINE, width=2,
        )
        self.canvas.create_polygon(
            nose_profile(NOSE_HEIGHT), fill=BODY, outline=OUTLINE, width=2,
        )
        return self.canvas.create_polygon(
            nose_profile(CAP_HEIGHT), fill="", outline=COUNTERWEIGHT_COLOR, width=3,
        )

    def show_fins(self, rocket):
        """Dibuja los alerones con su forma e indica cuántos son y de qué tipo.

        Args:
            rocket: Cohete con su geometría validada, o `None` si no la hay.
        """
        kind = None if rocket is None else get_fin_type(rocket)
        if kind is None:
            text = "Alerones: No disponible"
        elif kind == NO_FINS:
            text = NO_FINS
        else:
            text = f"Alerones: {rocket.fin_count:.0f}, {kind.lower()}"
        self.canvas.itemconfigure(self.fin_type, text=text)
        is_visible = kind not in (None, NO_FINS)
        for fin in self.fins:
            self.canvas.itemconfigure(fin, state="normal" if is_visible else "hidden")
        if not is_visible:
            return
        base = rocket.fin_base_m or 0
        top = base + rocket.fin_root_chord_m
        tip_top = top - rocket.fin_sweep_m
        tip_bottom = tip_top - rocket.fin_tip_chord_m
        # La escala de los marcadores solo se reduce si el alerón no cabe.
        scale = min(
            (BASE_Y - TIP_Y) / rocket.length_m,
            (BASE_Y - TIP_Y - self.nose_height) / top,
            MAX_FIN_DROP / max(-tip_bottom, 1e-9),
        )
        span = min(self.fin_scale * rocket.fin_span_m / rocket.body_diameter_m, self.max_fin_span)
        for side, fin in zip((-1, 1), self.fins):
            root_x = CENTER_X + side * self.body_radius
            tip_x = root_x + side * span
            self.canvas.coords(
                fin, root_x, BASE_Y - scale * top, tip_x, BASE_Y - scale * tip_top,
                tip_x, BASE_Y - scale * tip_bottom, root_x, BASE_Y - scale * base,
            )

    def add_marker(self, tag, color, radius, side):
        """Crea una bola con su etiqueta y la línea que las une.

        Args:
            tag: Nombre común de los tres elementos en el lienzo.
            color: Color de la bola y de la etiqueta.
            radius: Radio de la bola, en px.
            side: Lado de la etiqueta: -1 a la izquierda y 1 a la derecha.

        Returns:
            Tupla `(línea, bola, etiqueta, radio)`.
        """
        label_x = CENTER_X + side * (BODY_RADIUS + FIN_SPAN + 8)
        line = self.canvas.create_line(CENTER_X, 0, label_x, 0, fill=color, tags=tag)
        ball = self.canvas.create_oval(
            CENTER_X - radius, -radius, CENTER_X + radius, radius,
            fill=color, outline="white", tags=tag,
        )
        label = self.add_text(
            label_x + side * 3, 0, "e" if side < 0 else "w", color, tags=tag,
            justify="right" if side < 0 else "left",
        )
        return line, ball, label, radius

    def move_marker(self, items, name, position, length):
        """Sitúa un marcador a su altura real, o lo oculta si faltan datos.

        La etiqueta muestra la distancia desde la punta de la ojiva.

        Args:
            items: Elementos que devuelve `add_marker`.
            name: Nombre visible: `CP` o `CG`.
            position: Distancia desde la base, en m, o `nan`.
            length: Longitud total del cohete, en m.
        """
        line, ball, label, radius = items
        state = "hidden" if isnan(position) else "normal"
        for item in (line, ball, label):
            self.canvas.itemconfigure(item, state=state)
        if isnan(position):
            return
        y = get_marker_y(position, length)
        line_x, _, label_x, _ = self.canvas.coords(line)
        self.canvas.coords(line, line_x, y, label_x, y)
        self.canvas.coords(ball, CENTER_X - radius, y - radius, CENTER_X + radius, y + radius)
        self.canvas.coords(label, self.canvas.coords(label)[0], y)
        self.canvas.itemconfigure(label, text=f"{name}\n{100 * (length - position):.1f} cm")

    def describe_margin(self, margin):
        """Redacta el margen de estabilidad con una valoración orientativa.

        Args:
            margin: Margen, en calibres, o `nan`.

        Returns:
            Tupla `(texto, color)`.
        """
        if isnan(margin):
            return "Margen: No disponible", TEXT
        if margin < 0:
            rating, color = "inestable", CP_COLOR
        elif margin < RECOMMENDED_MARGIN:
            rating, color = "bajo", CP_COLOR
        else:
            rating, color = "estable", TEXT
        return f"Margen: {margin:.2f} calibres ({rating})", color

    def show_margin(self, rocket, cg, cp):
        """Escribe el margen de estabilidad, en rojo si es insuficiente.

        Args:
            rocket: Cohete válido, o `None` si aún no hay ninguno.
            cg: Centro de gravedad desde la base, en m, o `nan`.
            cp: Centro de presión desde la base, en m, o `nan`.
        """
        margin = get_stability_margin(cg, cp, rocket.body_diameter_m) if rocket else nan
        text, color = self.describe_margin(margin)
        self.canvas.itemconfigure(self.margin, text=text, fill=color)

    def show(self, rocket, cg, weight, caption):
        """Actualiza los marcadores y los textos.

        Args:
            rocket: `WaterRocket` válido que se representa.
            cg: Centro de gravedad desde la base, en m, o `nan`.
            weight: Peso total, en N.
            caption: Texto que indica el instante representado.
        """
        cp = get_cp(rocket)
        self.move_marker(self.cp_items, "CP", cp, rocket.length_m)
        self.move_marker(self.cg_items, "CG", cg, rocket.length_m)
        self.show_fins(rocket)
        self.show_margin(rocket, cg, cp)
        missing = {"CP": get_missing_cp_data(rocket), "CG": get_missing_cg_data(rocket)}
        notes = [f"{name}: Datos insuficientes." for name, keys in missing.items() if keys]
        # Un dato que falta para ambas posiciones se nombra una sola vez.
        absent = dict.fromkeys(key for keys in missing.values() for key in keys)
        if absent:
            notes.append(f"Falta: {', '.join(self.labels[key] for key in absent)}.")
        self.set_texts(
            (self.caption, caption),
            (self.counterweight, f"Contrapeso: {1000 * rocket.counterweight_kg:.6g} g"),
            (self.weight, f"Peso total: {weight:.2f} N"),
            (self.diameter, f"Diámetro exterior: {100 * rocket.body_diameter_m:.4g} cm"),
            (self.notes, "\n".join(notes)),
        )

    def set_texts(self, *texts):
        """Cambia varios textos del lienzo.

        Args:
            *texts: Tuplas `(identificador, texto)`.
        """
        for item, text in texts:
            self.canvas.itemconfigure(item, text=text)


class SolidRocketSketch(RocketSketch):
    """Boceto de un cohete de aeromodelismo, con el nombre de su motor."""

    # La línea del motor baja el margen y los avisos.
    margin_y = MARGIN_Y + 16
    notes_y = NOTES_Y + 18
    body_radius = SOLID_BODY_RADIUS
    nose_height = SOLID_NOSE_HEIGHT
    fin_scale = SOLID_FIN_SCALE
    max_fin_span = SOLID_MAX_FIN_SPAN

    def __init__(self, parent):
        """Dibuja la silueta, sin datos del cohete.

        Args:
            parent: Contenedor de Tkinter.
        """
        super().__init__(parent, {})
        self.motor = self.add_text(WIDTH / 2, BASE_Y + 74, "n", TEXT)
        self.show(None, None, None, "")

    def draw_outline(self):
        """Dibuja el fuselaje recto, la ojiva cónica y la punta del contrapeso.

        Returns:
            Identificador del contorno de la punta en el lienzo.
        """
        nose_y = TIP_Y + SOLID_NOSE_HEIGHT
        self.canvas.create_rectangle(
            CENTER_X - SOLID_BODY_RADIUS, nose_y, CENTER_X + SOLID_BODY_RADIUS, BASE_Y,
            fill=BODY, outline=OUTLINE, width=2,
        )
        self.canvas.create_polygon(
            CENTER_X, TIP_Y, CENTER_X + SOLID_BODY_RADIUS, nose_y,
            CENTER_X - SOLID_BODY_RADIUS, nose_y, fill=BODY, outline=OUTLINE, width=2,
        )
        cap_radius = SOLID_BODY_RADIUS * SOLID_CAP_HEIGHT / SOLID_NOSE_HEIGHT
        cap_y = TIP_Y + SOLID_CAP_HEIGHT
        return self.canvas.create_polygon(
            CENTER_X, TIP_Y, CENTER_X + cap_radius, cap_y, CENTER_X - cap_radius, cap_y,
            fill="", outline=COUNTERWEIGHT_COLOR, width=3,
        )

    def show(self, rocket, motor, weight, caption, cg=nan, cp=nan, missing=None):
        """Actualiza los marcadores y los textos.

        Args:
            rocket: `SolidDesign` válido, o `None` si aún no hay ninguno. Sin
                él se ocultan el contorno y el texto del contrapeso.
            motor: Nombre del motor, o `None`.
            weight: Peso total, en N, o `None`.
            caption: Texto que indica el instante representado.
            cg: Centro de gravedad desde la base, en m, o `nan`.
            cp: Centro de presión desde la base, en m, o `nan`.
            missing: Diccionario de `CP` y `CG` a los nombres visibles de los
                datos que faltan para calcularlos.
        """
        length = rocket.length_m if rocket else nan
        self.move_marker(self.cp_items, "CP", cp, length)
        self.move_marker(self.cg_items, "CG", cg, length)
        self.show_fins(rocket)
        state = "hidden" if rocket is None else "normal"
        for item in (self.cap, self.counterweight):
            self.canvas.itemconfigure(item, state=state)
        unavailable = "No disponible"
        self.show_margin(rocket, cg, cp)
        absent = [name for name, position in (("CP", cp), ("CG", cg)) if isnan(position)]
        notes = [f"{name}: {unavailable}" for name in absent]
        # Un dato que falta para ambas posiciones se nombra una sola vez.
        labels = dict.fromkeys(label for name in absent for label in (missing or {}).get(name, ()))
        if labels:
            notes.append(f"Falta: {', '.join(labels)}.")
        counterweight = rocket.counterweight_kg if rocket else 0
        self.set_texts(
            (self.caption, caption),
            (self.counterweight, f"Contrapeso: {1000 * counterweight:.6g} g"),
            (self.weight, f"Peso total: {unavailable if weight is None else f'{weight:.2f} N'}"),
            (self.diameter, "Diámetro exterior: "
             + (f"{100 * rocket.body_diameter_m:.4g} cm" if rocket else unavailable)),
            (self.motor, f"Motor: {motor or unavailable}"),
            (self.notes, "\n".join(notes)),
        )
