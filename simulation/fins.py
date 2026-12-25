"""Tipos de alerones con medidas de ejemplo, proporcionales al diámetro del cuerpo."""

from dataclasses import dataclass

TRAPEZOIDAL = "Trapezoidales"
RECTANGULAR = "Rectangulares"
DELTA = "Delta"
CLIPPED_DELTA = "Delta recortada"
SWEPT = "En flecha"
NO_FINS = "Sin alerones"

# Diferencia que se atribuye al redondeo al comparar medidas, en m.
TOLERANCE = 1e-6


@dataclass(frozen=True)
class FinPreset:
    """Medidas de ejemplo de un alerón, en diámetros del cuerpo.

    Attributes:
        root: Cuerda junto al fuselaje.
        tip: Cuerda en el extremo.
        span: Distancia del fuselaje al extremo.
        sweep: Retroceso del borde de ataque, o `None` si el borde de salida es
            recto y perpendicular al fuselaje.
    """

    root: float
    tip: float
    span: float
    sweep: float | None = None


# El cuerpo de un cohete de agua es más ancho respecto a su longitud, así que sus
# alerones miden menos diámetros.
WATER_FINS = {
    TRAPEZOIDAL: FinPreset(0.923, 0.5, 0.77, 0.21),
    RECTANGULAR: FinPreset(0.75, 0.75, 0.77, 0),
    DELTA: FinPreset(1.1, 0, 0.85),
    CLIPPED_DELTA: FinPreset(0.923, 0.5385, 0.77),
    SWEPT: FinPreset(0.8, 0.6, 0.8, 0.45),
}
SOLID_FINS = {
    TRAPEZOIDAL: FinPreset(2, 1, 1.2, 0.5),
    RECTANGULAR: FinPreset(1.5, 1.5, 1.2, 0),
    DELTA: FinPreset(2.2, 0, 1.3),
    CLIPPED_DELTA: FinPreset(2, 1, 1.2),
    SWEPT: FinPreset(1.6, 1.1, 1.2, 0.9),
}


def get_fin_geometry(preset, diameter):
    """Convierte un ejemplo en medidas para un cuerpo, redondeadas a milímetros.

    Args:
        preset: Elemento de `WATER_FINS` o de `SOLID_FINS`.
        diameter: Diámetro exterior del cuerpo, en m.

    Returns:
        Diccionario de atributo del cohete a medida, en m.
    """
    # Al menos 1 mm, para que un cuerpo diminuto no dé medidas nulas.
    root, tip, span = (
        max(1, round(1000 * ratio * diameter)) if ratio else 0
        for ratio in (preset.root, preset.tip, preset.span)
    )
    sweep = root - tip if preset.sweep is None else round(1000 * preset.sweep * diameter)
    return {
        "fin_root_chord_m": root / 1000, "fin_tip_chord_m": tip / 1000,
        "fin_span_m": span / 1000, "fin_sweep_m": sweep / 1000,
    }


def get_fin_type(rocket):
    """Reconoce el tipo de alerones por su forma, sea cual sea su tamaño.

    Args:
        rocket: Cohete con los datos de los alerones.

    Returns:
        Nombre del tipo, o `None` si falta algún dato.
    """
    if rocket.fin_count == 0:
        return NO_FINS
    root, tip, sweep = rocket.fin_root_chord_m, rocket.fin_tip_chord_m, rocket.fin_sweep_m
    if None in (rocket.fin_count, root, tip, sweep, rocket.fin_span_m):
        return None
    # Cuánto baja el extremo respecto a la raíz por detrás; negativo si sube.
    trailing_offset = sweep + tip - root
    if tip <= TOLERANCE:
        return DELTA
    if abs(tip - root) <= TOLERANCE and sweep <= TOLERANCE:
        return RECTANGULAR
    if abs(trailing_offset) <= TOLERANCE:
        return CLIPPED_DELTA
    return SWEPT if trailing_offset > 0 else TRAPEZOIDAL


def get_fin_area(rocket):
    """Calcula el área de una cara de todos los alerones.

    Args:
        rocket: Cohete con los datos de los alerones, sin ninguno ausente.

    Returns:
        Área, en m².
    """
    chords = rocket.fin_root_chord_m + rocket.fin_tip_chord_m
    return rocket.fin_count * chords / 2 * rocket.fin_span_m
