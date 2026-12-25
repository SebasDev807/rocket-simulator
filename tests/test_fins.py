"""Pruebas de los tipos de alerones, de su selector y de su dibujo."""

import tkinter as tk
import unittest
from dataclasses import replace

from interface.rocket_sketch import BASE_Y, HEIGHT, TIP_Y, WIDTH
from interface.water_app import (
    DESIGN_FIELDS, FIN_PRESETS, SHAPE_FIELDS, SOLID, WATER, WaterApp,
)
from propulsion.solid import SolidDesign
from propulsion.water import WaterRocket
from simulation.fins import (
    CLIPPED_DELTA, DELTA, NO_FINS, RECTANGULAR, SOLID_FINS, SWEPT, TRAPEZOIDAL, WATER_FINS,
    get_fin_geometry, get_fin_type,
)
from tests import load_demo_rocket


class FinTypeTest(unittest.TestCase):
    """Comprueba los ejemplos y el reconocimiento de la forma."""

    def test_presets_are_recognized_at_any_size(self):
        """Cada ejemplo se reconoce como su tipo con cualquier diámetro."""
        for presets in (WATER_FINS, SOLID_FINS):
            for name, preset in presets.items():
                for diameter in (0.018, 0.05, 0.13, 0.168):
                    with self.subTest(name, diameter=diameter):
                        rocket = replace(WaterRocket(), **get_fin_geometry(preset, diameter))
                        self.assertEqual(get_fin_type(rocket), name)

    def test_clipped_delta_is_the_default(self):
        """Los cohetes de ejemplo ya usan las medidas de la delta recortada."""
        for rocket, presets in ((WaterRocket(), WATER_FINS), (SolidDesign(), SOLID_FINS)):
            geometry = get_fin_geometry(presets[CLIPPED_DELTA], rocket.body_diameter_m)
            self.assertEqual(replace(rocket, **geometry), rocket)

    def test_missing_or_absent_fins(self):
        """Sin alerones lo indica, y con un dato ausente no supone ningún tipo."""
        self.assertEqual(get_fin_type(WaterRocket(fin_count=0)), NO_FINS)
        self.assertIsNone(get_fin_type(WaterRocket(fin_sweep_m=None)))


class FinSelectorTest(unittest.TestCase):
    """Comprueba el selector y el boceto, con la ventana oculta."""

    def setUp(self):
        """Crea la aplicación sin mostrar la ventana."""
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"No hay pantalla disponible: {error}")
        self.addCleanup(root.destroy)
        root.withdraw()
        self.app = WaterApp(root)
        load_demo_rocket(self.app)

    def select_mode(self, mode):
        """Elige un modo como lo haría el selector."""
        self.app.mode.set(mode)
        self.app.change_mode()

    def choose(self, name):
        """Elige un tipo de alerones como lo haría el selector."""
        self.app.fin_types[self.app.shown_mode].set(name)
        self.app.choose_fins()

    def variable(self, target):
        """Devuelve la variable del modo visible que modifica un atributo."""
        return self.app.variables[SHAPE_FIELDS[self.app.shown_mode][target].name]

    def fin(self):
        """Devuelve los vértices del alerón derecho, en px."""
        coords = self.app.sketch.canvas.coords(self.app.sketch.fins[1])
        return list(zip(coords[::2], coords[1::2]))

    def label(self):
        """Devuelve el texto del boceto que describe los alerones."""
        return self.app.sketch.canvas.itemcget(self.app.sketch.fin_type, "text")

    def is_drawn(self):
        """Indica si se ven los alerones."""
        sketch = self.app.sketch
        return {sketch.canvas.itemcget(fin, "state") for fin in sketch.fins} == {"normal"}

    def test_every_type_is_drawn(self):
        """Cada tipo rellena el formulario y cambia el boceto en ambos modos."""
        for mode in (WATER, SOLID):
            self.select_mode(mode)
            shapes = set()
            for name in FIN_PRESETS[mode]:
                with self.subTest(name, mode=mode):
                    self.choose(name)
                    self.assertEqual(self.app.fin_types[mode].get(), name)
                    self.assertIn(name.lower(), self.label())
                    self.assertTrue(self.is_drawn())
                    root_top, tip_top, tip_bottom, root_bottom = self.fin()
                    shapes.add(tuple(self.fin()))
                    self.assertEqual(root_bottom[1], BASE_Y)
                    if name == DELTA:
                        self.assertAlmostEqual(tip_top[1], tip_bottom[1])
                    if name == RECTANGULAR:
                        self.assertAlmostEqual(root_top[1], tip_top[1])
                    if name in (DELTA, CLIPPED_DELTA, RECTANGULAR):
                        self.assertAlmostEqual(tip_bottom[1], BASE_Y)
                    if name == SWEPT:
                        self.assertGreater(tip_bottom[1], BASE_Y)
                    if name == TRAPEZOIDAL:
                        self.assertLess(tip_bottom[1], BASE_Y)
            self.assertEqual(len(shapes), len(FIN_PRESETS[mode]))

    def test_drawing_uses_the_marker_scale(self):
        """La altura del alerón usa la misma escala que el CP y el CG."""
        rocket = self.app.rocket
        expected = rocket.fin_root_chord_m / rocket.length_m * (BASE_Y - TIP_Y)
        self.assertAlmostEqual(BASE_Y - self.fin()[0][1], expected, places=3)
        self.variable("fin_span_m").set("500")
        self.variable("fin_sweep_m").set("300")
        labels = self.app.sketch.canvas
        box = labels.bbox(self.app.sketch.fins[0], self.app.sketch.fins[1])
        self.assertLess(box[2], labels.bbox(self.app.sketch.cg_items[2])[0])
        self.assertGreater(box[0], labels.bbox(self.app.sketch.cp_items[2])[2])
        self.assertLess(box[3], labels.bbox(self.app.sketch.weight)[1] + 1)

    def test_keeps_count_units_and_material(self):
        """Conserva el número, las unidades y la masa por área."""
        self.variable("fin_count").set("3")
        name = SHAPE_FIELDS[WATER]["fin_span_m"].name
        self.app.units[name].set("mm")
        self.app.change_unit(name)
        self.variable("fin_mass_kg").set("90")
        self.choose(DELTA)
        rocket = self.app.form_rocket
        self.assertEqual(rocket.fin_count, 3)
        self.assertEqual(self.variable("fin_span_m").get(), "110")
        # Áreas de un alerón: 95 cm² antes y 143 x 110 / 2 mm² ahora.
        self.assertAlmostEqual(rocket.fin_mass_kg, 0.09 * 78.65 / 95, places=4)

    def test_custom_fins_and_flight(self):
        """Reconoce lo escrito a mano; el tipo solo mueve los centros."""
        result = self.app.result
        self.variable("fin_tip_chord_m").set("0")
        self.assertEqual(self.app.fin_types[WATER].get(), DELTA)
        self.app.run_simulation()
        self.assertEqual(self.app.result.altitudes[-1], result.altitudes[-1])
        self.variable("fin_count").set("0")
        self.assertEqual(self.label(), NO_FINS)
        self.assertFalse(self.is_drawn())
        self.choose(SWEPT)
        self.assertEqual(self.app.form_rocket.fin_count, 4)
        self.variable("fin_span_m").set("")
        self.assertEqual(self.app.fin_types[WATER].get(), "")
        self.assertEqual(self.label(), "Alerones: No disponible")
        self.choose(RECTANGULAR)
        self.assertTrue(self.is_drawn())
        self.variable("body_diameter_m").set("")
        self.choose(DELTA)
        self.assertIn("diámetro", self.app.message.cget("text"))
        self.assertEqual(self.variable("fin_tip_chord_m").get(), "9.8")

    def test_solid_fins_without_motor(self):
        """Se dibujan aunque aún no se haya elegido un motor."""
        self.select_mode(SOLID)
        self.assertIsNone(self.app.rocket)
        self.choose(DELTA)
        self.assertTrue(self.is_drawn())
        self.assertIn("3, delta", self.label())
        self.assertEqual(self.app.fin_types[WATER].get(), CLIPPED_DELTA)
        self.assertLessEqual(self.app.sketch.canvas.bbox(self.app.sketch.fin_type)[2], WIDTH)

    def test_solid_notes_fit_without_data(self):
        """Con todos los datos opcionales vacíos, el aviso cabe y no tapa el margen."""
        self.select_mode(SOLID)
        self.app.motor_name.set("Estes C6")
        self.app.choose_motor()
        for field in DESIGN_FIELDS:
            if field.optional:
                self.app.variables[field.name].set("")
        sketch = self.app.sketch
        notes = sketch.canvas.bbox(sketch.notes)
        self.assertIn("Falta", sketch.canvas.itemcget(sketch.notes, "text"))
        self.assertGreaterEqual(notes[1], sketch.canvas.bbox(sketch.margin)[3])
        self.assertLessEqual(notes[3], HEIGHT)


if __name__ == "__main__":
    unittest.main()
