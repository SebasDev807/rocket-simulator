"""Pruebas de los cohetes de ejemplo y de su menú, con la ventana oculta."""

import tkinter as tk
import unittest

from interface.rocket_sketch import RECOMMENDED_MARGIN
from interface.water_app import (
    INITIAL_EXAMPLE, NO_EXAMPLE, OTHER_MOTOR, SOLID, WATER, WaterApp, get_fit_warning,
    get_lowest_margin, get_weight_warning,
)
from propulsion.examples import SOLID_EXAMPLES, WATER_EXAMPLES, get_example_design
from propulsion.motor_catalog import load_catalog
from propulsion.solid import get_solid_cp, get_solid_rocket, simulate_solid, validate_solid_design
from propulsion.water import simulate_water
from simulation.balance import get_stability_margin
from simulation.mach import get_mach

# Margen a partir del cual un cohete se considera demasiado estable, en calibres.
MAX_MARGIN = 2


class ExamplesTest(unittest.TestCase):
    """Comprueba que los ejemplos son posibles y estables."""

    def test_water_examples_are_stable(self):
        """Cada cohete de agua despega de inmediato, es estable y sube entre 20 y 75 m."""
        for name, rocket in WATER_EXAMPLES.items():
            with self.subTest(name):
                self.assertIsNone(get_weight_warning(rocket))
                result = simulate_water(rocket)
                self.assertTrue(20 <= result.altitudes[-1] <= 75)
                margin = get_lowest_margin(rocket, result)
                self.assertTrue(RECOMMENDED_MARGIN <= margin <= MAX_MARGIN)

    def test_solid_examples_are_stable(self):
        """Hay un cohete por motor: el motor cabe, levanta el peso y el vuelo es estable."""
        catalog = load_catalog()
        self.assertEqual(
            sorted(example.motor for example in SOLID_EXAMPLES.values()), sorted(catalog),
        )
        for name, example in SOLID_EXAMPLES.items():
            with self.subTest(name):
                motor = catalog[example.motor]
                design = get_example_design(example, motor)
                validate_solid_design(design)
                self.assertIsNone(get_fit_warning(design, motor))
                result = simulate_solid(get_solid_rocket(design), motor.curve)
                for cg in (result.cg.min(), result.cg.max()):
                    margin = get_stability_margin(
                        cg, get_solid_cp(design), design.body_diameter_m,
                    )
                    self.assertTrue(RECOMMENDED_MARGIN <= margin <= MAX_MARGIN)
                # Empuje de sobra para dejar la guía con rapidez.
                self.assertGreater(result.thrust.max(), 5 * result.weight[0])
                self.assertEqual(get_mach(result).max() > 1, name == "Supersónico")


class ExampleMenuTest(unittest.TestCase):
    """Comprueba el menú de ejemplos en la aplicación."""

    def setUp(self):
        """Crea la aplicación sin mostrar la ventana."""
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"No hay pantalla disponible: {error}")
        self.addCleanup(root.destroy)
        root.withdraw()
        self.app = WaterApp(root)

    def select(self, mode):
        """Elige un modo como lo haría el selector."""
        self.app.mode.set(mode)
        self.app.change_mode()

    def load_all(self, labels):
        """Elige cada opción del menú y comprueba que se simula sin avisos."""
        menu = self.app.example_menu
        self.app.fill_example_menu()
        self.assertEqual(menu.index("end") + 1, len(labels))
        for index, (name, detail) in enumerate(labels):
            with self.subTest(name):
                self.assertEqual(menu.entrycget(index, "label"), f"{name} · {detail}")
                menu.invoke(index)
                self.assertEqual(self.app.example_name.get(), name)
                self.assertIn("Simulación actualizada", self.app.message.cget("text"))
                self.assertTrue(self.app.is_form_simulated())
                sketch = self.app.sketch
                self.assertIn("(estable)", sketch.canvas.itemcget(sketch.margin, "text"))
                # Desde la punta, el CG va antes que el CP: en el dibujo y en los textos.
                cg_items, cp_items = sketch.cg_items, sketch.cp_items
                self.assertLess(
                    sketch.canvas.coords(cg_items[0])[1], sketch.canvas.coords(cp_items[0])[1],
                )
                cg, cp = (
                    float(sketch.canvas.itemcget(items[2], "text").split()[1])
                    for items in (cg_items, cp_items)
                )
                diameter = 100 * self.app.rocket.body_diameter_m
                self.assertTrue(RECOMMENDED_MARGIN <= (cp - cg) / diameter <= MAX_MARGIN)

    def test_loads_every_example(self):
        """Cada ejemplo rellena su modo, con su motor, y queda simulado."""
        self.assertEqual(self.app.example_name.get(), INITIAL_EXAMPLE)
        self.load_all([(n, f"{r.bottle_volume_l:g} L") for n, r in WATER_EXAMPLES.items()])
        self.select(SOLID)
        self.assertEqual(self.app.example_name.get(), NO_EXAMPLE)
        self.load_all([(n, example.motor) for n, example in SOLID_EXAMPLES.items()])
        self.assertEqual(self.app.shown_motor, "Jaguar I Supersonic")

    def test_name_follows_form(self):
        """El nombre desaparece al editar, vuelve al deshacer y es propio de cada modo."""
        self.app.load_example("Géiser")
        length = self.app.variables["length_m"]
        length.set("")
        self.assertEqual(self.app.example_name.get(), NO_EXAMPLE)
        length.set("150")
        self.assertEqual(self.app.example_name.get(), "Géiser")
        self.app.units["length_m"].set("mm")
        self.app.change_unit("length_m")
        self.assertEqual(self.app.example_name.get(), "Géiser")
        self.select(SOLID)
        self.app.load_example("Halcón")
        self.app.motor_name.set("Estes B6")
        self.app.choose_motor()
        self.assertEqual(self.app.example_name.get(), NO_EXAMPLE)
        self.select(WATER)
        self.assertEqual(self.app.example_name.get(), "Géiser")
        self.app.reset()
        self.assertEqual(self.app.example_name.get(), INITIAL_EXAMPLE)

    def test_keeps_launch_and_custom_motor(self):
        """Cargar un ejemplo conserva el lanzamiento y el motor escrito a mano."""
        self.select(SOLID)
        self.app.variables["solid_wind"].set("3")
        self.app.curve_table.set_rows([("0", "0"), ("1", "9")])
        self.app.load_example("Centella")
        self.assertEqual(self.app.form_launch.wind_m_s, 3)
        self.app.motor_name.set(OTHER_MOTOR)
        self.app.choose_motor()
        self.assertEqual(self.app.curve_table.get_rows()[:2], [("0", "0"), ("1", "9")])


if __name__ == "__main__":
    unittest.main()
