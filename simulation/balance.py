"""Centro de gravedad y centro de presión a partir de los componentes.

Las posiciones se miden desde la base del cohete, en m. Los datos opcionales de
la ojiva y de los alerones valen `None` si se desconocen.
"""

from math import hypot, nan, sqrt

# Datos opcionales que necesita cada cálculo. Los de los alerones solo hacen
# falta si el cohete los tiene.
NOSE_CG_DATA = ("nose_length_m", "nose_mass_kg")
NOSE_CP_DATA = ("nose_length_m",)
FIN_SHAPE_DATA = ("fin_root_chord_m", "fin_tip_chord_m", "fin_sweep_m", "fin_base_m")
FIN_CG_DATA = (*FIN_SHAPE_DATA, "fin_mass_kg")
FIN_CP_DATA = (*FIN_SHAPE_DATA, "fin_span_m")

# Ojivas admitidas: distancia del CP a la punta y del CG a la base de la ojiva,
# como fracciones de su longitud, para una cáscara de espesor uniforme.
TANGENT_NOSE = (0.466, 3 / 8)
CONICAL_NOSE = (2 / 3, 1 / 3)

# Cantidades de alerones para las que son válidas las ecuaciones de Barrowman.
FIN_COUNTS = (0, 3, 4, 6)


def get_missing_data(rocket, nose_data, fin_data):
    """Enumera los datos sin valor que necesita un cálculo.

    Args:
        rocket: Cohete con los datos de la ojiva y de los alerones.
        nose_data: Atributos necesarios de la ojiva.
        fin_data: Atributos necesarios de los alerones, si los hay.

    Returns:
        Tupla con los nombres de los atributos que valen `None`.
    """
    names = (*nose_data, "fin_count", *(() if rocket.fin_count == 0 else fin_data))
    return tuple(name for name in names if getattr(rocket, name) is None)


def get_missing_cg_data(rocket):
    """Enumera los atributos que faltan para calcular el centro de gravedad."""
    return get_missing_data(rocket, NOSE_CG_DATA, FIN_CG_DATA)


def get_missing_cp_data(rocket):
    """Enumera los atributos que faltan para estimar el centro de presión."""
    return get_missing_data(rocket, NOSE_CP_DATA, FIN_CP_DATA)


def validate_structure(rocket):
    """Comprueba la ojiva, los alerones y el contrapeso. Omite los datos ausentes.

    Args:
        rocket: Cohete con los datos de los componentes.

    Raises:
        ValueError: Si algún dato es imposible o no cabe en el cohete.
    """
    r = rocket
    if not 0 <= r.counterweight_kg < float("inf"):
        raise ValueError("El contrapeso no puede ser negativo.")
    if r.nose_length_m is not None and not 0 < r.nose_length_m < r.length_m:
        raise ValueError("La ojiva debe medir más de cero y menos que el cohete.")
    if r.fin_count is not None and r.fin_count not in FIN_COUNTS:
        raise ValueError("El número de alerones debe ser 0, 3, 4 o 6.")

    has_fins = r.fin_count != 0
    masses = [r.nose_mass_kg or 0, (r.fin_mass_kg or 0) if has_fins else 0]
    if not all(mass >= 0 for mass in masses):
        raise ValueError("Las masas de la ojiva y de los alerones no pueden ser negativas.")
    if sum(masses) > r.dry_mass_kg:
        raise ValueError("La ojiva y los alerones no pueden superar la masa del cohete vacío.")
    if not has_fins:
        return
    for size in (r.fin_root_chord_m, r.fin_span_m):
        if size is not None and not 0 < size < float("inf"):
            raise ValueError("La cuerda en la raíz y la envergadura deben ser positivas.")
    for size in (r.fin_tip_chord_m, r.fin_sweep_m, r.fin_base_m):
        if size is not None and not 0 <= size < float("inf"):
            raise ValueError("La cuerda en la punta, la flecha y la base no pueden ser negativas.")
    # La tolerancia evita rechazar por redondeo un alerón que llega a la ojiva.
    fin_top = (r.fin_base_m or 0) + (r.fin_root_chord_m or 0)
    if fin_top > r.length_m - (r.nose_length_m or 0) + 1e-9:
        raise ValueError("Los alerones deben caber en el fuselaje, por debajo de la ojiva.")


def get_dry_cg(rocket, nose=TANGENT_NOSE):
    """Calcula el centro de gravedad sin agua ni motor, con el contrapeso incluido.

    Supone materiales de espesor uniforme: el fuselaje pesa en su punto medio;
    la ojiva, donde indica su forma; y los alerones, en el centroide
    del trapecio. La masa del fuselaje es la que no corresponde a la ojiva ni a
    los alerones. El contrapeso se sitúa en la punta.

    Args:
        rocket: Cohete validado, con los datos de los componentes.
        nose: Forma de la ojiva: `TANGENT_NOSE` o `CONICAL_NOSE`.

    Returns:
        Posición desde la base, en m, o `nan` si faltan datos.
    """
    r = rocket
    if get_missing_cg_data(r):
        return nan
    body_length = r.length_m - r.nose_length_m
    fin_mass = 0
    fin_cg = 0
    if r.fin_count:
        root, tip = r.fin_root_chord_m, r.fin_tip_chord_m
        from_leading_edge = (
            r.fin_sweep_m * (root + 2 * tip) + root**2 + root * tip + tip**2
        ) / (3 * (root + tip))
        fin_mass = r.fin_mass_kg
        fin_cg = r.fin_base_m + root - from_leading_edge
    components = (
        (r.dry_mass_kg - r.nose_mass_kg - fin_mass, body_length / 2),
        (r.nose_mass_kg, body_length + nose[1] * r.nose_length_m),
        (fin_mass, fin_cg),
        (r.counterweight_kg, r.length_m),
    )
    return sum(m * x for m, x in components) / sum(m for m, _ in components)


def get_cp(rocket, nose=TANGENT_NOSE):
    """Estima el centro de presión con las ecuaciones de Barrowman.

    Son válidas a velocidad subsónica y ángulo de ataque pequeño. En ese caso el
    fuselaje cilíndrico no genera sustentación: interviene con su longitud y su
    diámetro. Los alerones se suponen trapezoidales.

    Args:
        rocket: Cohete validado, con la geometría de los componentes.
        nose: Forma de la ojiva: `TANGENT_NOSE` o `CONICAL_NOSE`.

    Returns:
        Posición desde la base, en m, o `nan` si faltan datos.
    """
    r = rocket
    if get_missing_cp_data(r):
        return nan
    nose_force = 2
    nose_cp = r.length_m - nose[0] * r.nose_length_m
    if not r.fin_count:
        return nose_cp
    root, tip, span = r.fin_root_chord_m, r.fin_tip_chord_m, r.fin_span_m
    radius = r.body_diameter_m / 2
    mid_chord_line = hypot(span, r.fin_sweep_m + (tip - root) / 2)
    # Con seis alerones, la interferencia con el fuselaje es la mitad.
    interference = 1 + (0.5 if r.fin_count == 6 else 1) * radius / (span + radius)
    fin_force = (
        interference * 4 * r.fin_count * (span / r.body_diameter_m) ** 2
        / (1 + sqrt(1 + (2 * mid_chord_line / (root + tip)) ** 2))
    )
    from_leading_edge = (
        r.fin_sweep_m * (root + 2 * tip) / (3 * (root + tip))
        + (root + tip - root * tip / (root + tip)) / 6
    )
    fin_cp = r.fin_base_m + root - from_leading_edge
    return (nose_force * nose_cp + fin_force * fin_cp) / (nose_force + fin_force)


def get_stability_margin(cg, cp, diameter):
    """Calcula el margen de estabilidad estática.

    Args:
        cg: Centro de gravedad desde la base, en m.
        cp: Centro de presión desde la base, en m.
        diameter: Diámetro exterior del cuerpo, en m.

    Returns:
        Distancia del CP al CG, en calibres (diámetros). Es positiva si el CG
        está más cerca de la punta, es decir, si el cohete es estable, y `nan`
        si falta alguna posición. Equivale a (CP - CG) / diámetro con ambas
        posiciones medidas desde la punta.
    """
    return (cg - cp) / diameter
