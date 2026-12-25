"""Pruebas del simulador de cohetes."""


def load_demo_rocket(app):
    """Cambia el cohete inicial de la ventana por el de demostración, que es inestable.

    Args:
        app: `WaterApp` recién creada, en el modo de agua.
    """
    # Se importan aquí para que las pruebas sin ventana no necesiten Tkinter.
    from interface.water_app import FIELDS
    from propulsion.water import WaterRocket

    app.restore_fields(FIELDS, WaterRocket())
    app.run_simulation()
