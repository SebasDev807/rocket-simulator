"""Simula el ascenso vertical de un cohete de agua o de combustible sólido."""

import argparse

import matplotlib.pyplot as plt
import numpy as np

from propulsion.solid import SolidRocket, simulate_solid
from propulsion.thrust_csv import read_thrust_curve
from visualization.plots import plot_results


def print_summary(result):
    """Imprime en consola los valores principales del vuelo.

    Args:
        result: `FlightResult` del vuelo.
    """
    print(f"Altura máxima: {result.altitudes[-1]:.2f} m a los {result.times[-1]:.3f} s")
    print(f"Velocidad máxima: {np.max(result.velocities):.2f} m/s")
    print(f"Aceleración vertical máxima: {np.max(result.accelerations):.2f} m/s²")
    print(f"Tramo de ascenso con empuje: {result.powered_ascent_end:.3f} s")
    print(f"CG desde la punta: {100 * result.cg_from_tip[0]:.1f} → {100 * result.cg_from_tip[-1]:.1f} cm")


def main():
    """Abre la ventana o simula un motor sólido.

    Sin opciones abre la ventana, con ambos modos. Con `--curva` simula un motor sólido y
    muestra su gráfica; si además se usa `--guardar`, la escribe en un PNG en
    lugar de abrir una ventana.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--curva", dest="thrust_curve", metavar="CSV",
        help="Simula un motor sólido comercial con su curva de empuje en CSV.",
    )
    parser.add_argument(
        "--guardar", dest="save_path", metavar="PNG",
        help="Guarda la gráfica de --curva en un archivo PNG.",
    )
    args = parser.parse_args()
    if not args.thrust_curve:
        if args.save_path:
            parser.error("--guardar solo se puede usar junto con --curva.")
        # Se importa aquí para que el modo de consola no necesite Tkinter.
        from interface.water_app import run_water_app
        run_water_app()
        return
    try:
        result = simulate_solid(SolidRocket(), read_thrust_curve(args.thrust_curve))
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))
    print_summary(result)
    figure = plot_results(result, "Simulación de un cohete de combustible sólido")
    if args.save_path:
        figure.savefig(args.save_path, dpi=160)
    else:
        plt.show()


if __name__ == "__main__":
    main()
