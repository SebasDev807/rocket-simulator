"""Lectura y validación de curvas de empuje en CSV."""

import numpy as np


def validate_thrust_curve(times, thrusts):
    """Comprueba una curva de empuje, venga de un CSV, de una tabla o del catálogo.

    Los tiempos empiezan en cero y crecen estrictamente. El empuje nunca es
    negativo y termina en cero.

    Args:
        times: Tiempos desde el encendido, en s.
        thrusts: Empujes, en N, uno por cada tiempo.

    Returns:
        Tupla `(tiempos, empujes)` de arreglos, en s y N.

    Raises:
        ValueError: Si la curva no cumple lo descrito.
    """
    times = np.array(times, dtype=float)
    thrusts = np.array(thrusts, dtype=float)
    if times.size < 2:
        raise ValueError("La curva requiere al menos dos muestras.")
    if not (np.isfinite(times).all() and np.isfinite(thrusts).all()):
        raise ValueError("Cada fila debe contener dos números finitos.")
    if times[0] != 0 or np.any(np.diff(times) <= 0):
        raise ValueError("Los tiempos deben empezar en cero y ser estrictamente crecientes.")
    if np.any(thrusts < 0) or thrusts[-1] != 0:
        raise ValueError("El empuje debe ser no negativo y terminar en cero.")
    return times, thrusts


def read_thrust_curve(path):
    """Lee y valida la curva de empuje de un motor.

    El encabezado debe ser `time_s,thrust_n` o `tiempo_s,empuje_n`. Los puntos
    deben cumplir lo que exige `validate_thrust_curve`.

    Args:
        path: Ruta del archivo CSV, codificado en UTF-8.

    Returns:
        Tupla `(tiempos, empujes)` de arreglos, en s y N.

    Raises:
        OSError: Si no se puede abrir el archivo.
        ValueError: Si el contenido no cumple el formato descrito.
    """
    try:
        with open(path, encoding="utf-8-sig") as stream:
            header, *rows = stream.read().split("\n")
    except UnicodeDecodeError as error:
        raise ValueError("El archivo debe ser un CSV de texto en UTF-8.") from error
    columns = [column.strip() for column in header.split(",")]
    if columns not in (["time_s", "thrust_n"], ["tiempo_s", "empuje_n"]):
        raise ValueError("El encabezado debe ser time_s,thrust_n o tiempo_s,empuje_n.")
    rows = [line for line in rows if line.strip()]
    if len(rows) < 2:
        raise ValueError("La curva requiere al menos dos muestras.")
    try:
        data = np.loadtxt(rows, delimiter=",", ndmin=2, comments=None)
    except ValueError:
        # NumPy describe en inglés los textos y las filas de distinta longitud.
        data = None
    if data is None or data.shape[1] != 2:
        raise ValueError("Cada fila debe contener dos números finitos.")
    return validate_thrust_curve(*data.T)
