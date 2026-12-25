"""Pruebas del boceto y de su sincronización, con la ventana oculta."""

import tkinter as tk
import unittest

import numpy as np
from matplotlib.backend_bases import LocationEvent, MouseEvent

from interface.rocket_sketch import BASE_Y, CP_COLOR, HEIGHT, TIP_Y, WIDTH
from interface.water_app import FIELDS, TRAJECTORY_TAB, WaterApp
from simulation.balance import get_cp
from tests import load_demo_rocket


class RocketSketchTest(unittest.TestCase):
    """Comprueba el boceto dentro de la aplicación."""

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
        self.sketch = self.app.sketch

    def text(self, item):
        """Devuelve el texto de un elemento del boceto."""
        return self.sketch.canvas.itemcget(item, "text")

    def ball_y(self, items):
        """Devuelve la altura del centro de una bola, en px."""
        _, top, _, bottom = self.sketch.canvas.coords(items[1])
        return (top + bottom) / 2

    def snapshot(self):
        """Devuelve los textos y las alturas que cambian con el tiempo."""
        s = self.sketch
        return (
            *(self.text(item) for item in (s.caption, s.weight, s.cg_items[2], s.cp_items[2])),
            self.ball_y(s.cg_items), self.ball_y(s.cp_items),
        )

    def move(self, time):
        """Mueve el mouse sobre la gráfica activa hasta un instante, en s."""
        self.app.canvas.draw()
        axis = self.app.figure.axes[0]
        x = axis.transData.transform((time, 0))[0]
        y = axis.transAxes.transform((0, 0.5))[1]
        event = MouseEvent("motion_notify_event", self.app.canvas, x, y)
        self.app.canvas.callbacks.process(event.name, event)

    def test_markers_are_proportional(self):
        """Las bolas se sitúan según su posición relativa a la longitud."""
        rocket, cg = self.app.rocket, self.app.result.cg[0]
        for items, position in (
            (self.sketch.cg_items, cg), (self.sketch.cp_items, get_cp(rocket)),
        ):
            expected = BASE_Y - position / rocket.length_m * (BASE_Y - TIP_Y)
            self.assertAlmostEqual(self.ball_y(items), expected, places=3)
        self.assertEqual(self.text(self.sketch.counterweight), "Contrapeso: 0 g")
        self.assertEqual(self.text(self.sketch.diameter), "Diámetro exterior: 13 cm")

    def test_follows_cursor_in_every_tab(self):
        """Sigue el cursor en cada pestaña y vuelve al estado inicial al salir."""
        initial = self.snapshot()
        result = self.app.result
        time = 0.4 * result.powered_ascent_end
        leave = LocationEvent("figure_leave_event", self.app.canvas, 0, 0)
        # La trayectoria no tiene el tiempo en X: se comprueba en su propio módulo.
        for tab in range(TRAJECTORY_TAB):
            with self.subTest(tab=tab):
                self.app.tabs.select(tab)
                self.app.show_plot()
                self.move(time)
                caption, weight, cg, cp, _, cp_y = self.snapshot()
                self.assertEqual(caption, f"Vuelo graficado: t = {time:.3f} s")
                expected = np.interp(time, result.times, result.weight)
                self.assertEqual(weight, f"Peso total: {expected:.2f} N")
                expected = 100 * np.interp(time, result.times, result.cg_from_tip)
                self.assertEqual(cg, f"CG\n{expected:.1f} cm")
                self.assertNotEqual(weight, initial[1])
                self.assertEqual((cp, cp_y), (initial[3], initial[5]))
                self.app.canvas.callbacks.process(leave.name, leave)
                self.assertEqual(self.snapshot(), initial)

    def test_counterweight_updates_sketch(self):
        """El contrapeso cambia el CG y el peso, pero no el CP ni la silueta."""
        before = self.snapshot()
        self.app.variables["counterweight_kg"].set("50")
        after = self.snapshot()
        self.assertEqual(self.text(self.sketch.counterweight), "Contrapeso: 50 g")
        self.assertNotEqual(after[1], before[1])
        self.assertLess(after[4], before[4])
        self.assertEqual((after[3], after[5]), (before[3], before[5]))
        self.app.run_simulation()
        self.assertEqual(self.snapshot(), after)

    def title(self):
        """Devuelve el aviso que aparece sobre la gráfica."""
        return self.app.figure.axes[0].get_title(loc="left").strip()

    def test_dry_preview_matches_depleted_flight(self):
        """Con 0 L, la vista previa coincide con el vuelo al agotarse el agua."""
        self.app.variables["counterweight_kg"].set("50")
        self.app.run_simulation()
        result = self.app.result
        self.assertEqual(self.title(), "")
        wet = self.snapshot()
        self.app.variables["water_volume_l"].set("0")
        dry = self.snapshot()
        self.assertEqual(dry[0], "Configuración actual")
        self.assertEqual(dry[1], f"Peso total: {0.33 * 9.81:.2f} N")
        self.assertNotEqual(dry[2], wet[2])
        self.assertEqual((dry[3], dry[5]), (wet[3], wet[5]))
        self.assertEqual(self.title(), "Última simulación válida")
        self.assertTrue(self.app.simulate_button.instate(["disabled"]))
        self.app.run_simulation()
        self.assertIs(self.app.result, result)
        self.move((result.powered_ascent_end + result.times[-1]) / 2)
        depleted = self.snapshot()
        self.assertEqual(depleted[1:4], dry[1:4])
        for actual, expected in zip(depleted[4:], dry[4:]):
            self.assertAlmostEqual(actual, expected, places=3)

    def test_cursor_uses_plotted_flight(self):
        """El cursor usa la geometría del vuelo aunque el formulario cambie."""
        self.move(0.3)
        flight = self.snapshot()
        # Editar con el mouse sobre la curva no abandona el vuelo.
        self.app.variables["fin_span_m"].set("15")
        self.assertEqual(self.snapshot(), flight)
        self.app.tabs.select(1)
        self.app.show_plot()
        self.assertEqual(self.title(), "Última simulación válida")
        preview = self.snapshot()
        self.assertEqual(preview[0], "Configuración actual")
        self.assertNotEqual(preview[3], flight[3])
        self.move(0.3)
        self.assertEqual(self.snapshot(), flight)
        self.app.variables["fin_span_m"].set("10")
        self.assertEqual(self.title(), "")

    def test_invalid_form_is_labeled(self):
        """Un formulario no válido no se presenta como configuración actual."""
        self.app.variables["length_m"].set("")
        self.assertEqual(self.snapshot()[0], "Última configuración válida")
        self.assertEqual(self.title(), "Última simulación válida")

    def test_missing_data(self):
        """Oculta los marcadores e indica los campos vacíos, sin cortar el texto."""
        for field in FIELDS:
            if field.optional:
                self.app.variables[field.name].set("")
        self.app.run_simulation()
        self.app.tabs.select(3)
        self.app.show_plot()
        self.move(0.1)
        notes = self.text(self.sketch.notes)
        self.assertEqual(notes.count("Datos insuficientes"), 2)
        self.assertIn("Masa de la ojiva", notes)
        for items in (self.sketch.cg_items, self.sketch.cp_items):
            self.assertEqual(self.sketch.canvas.itemcget(items[1], "state"), "hidden")
        self.assertIn("No disponible", self.app.figure.axes[0].texts[0].get_text())
        self.assertEqual(self.text(self.sketch.margin), "Margen: No disponible")
        self.assertIn("Simulación actualizada", self.app.message.cget("text"))
        box = self.sketch.canvas.bbox(self.sketch.notes)
        self.assertLessEqual(box[3], HEIGHT)
        self.assertGreaterEqual(box[1], self.sketch.canvas.bbox(self.sketch.margin)[3])

    def test_margin_follows_water(self):
        """El margen es negativo con el agua cargada y positivo al agotarse."""
        rocket, result = self.app.rocket, self.app.result
        self.assertIn("Cohete inestable", self.app.message.cget("text"))
        for time, rating in ((0, "inestable"), (result.times[-1], "bajo")):
            self.move(time)
            cg = np.interp(time, result.times, result.cg)
            margin = (cg - get_cp(rocket)) / rocket.body_diameter_m
            self.assertEqual(
                self.text(self.sketch.margin), f"Margen: {margin:.2f} calibres ({rating})",
            )
            self.assertEqual(self.sketch.canvas.itemcget(self.sketch.margin, "fill"), CP_COLOR)

    def test_stability_messages(self):
        """Tras simular avisa según el menor margen desde el despegue."""
        self.app.variables["gauge_pressure_bar"].set("4")
        self.app.variables["counterweight_kg"].set("300")
        for length, span, message in (
            ("62", "10", "Estabilidad baja"), ("120", "18", "Simulación actualizada"),
        ):
            with self.subTest(message):
                self.app.variables["length_m"].set(length)
                self.app.variables["fin_span_m"].set(span)
                self.app.run_simulation()
                self.assertIn(message, self.app.message.cget("text"))

    def test_overload_and_stability(self):
        """Con despegue tardío avisa de ambas cosas; si no despega, solo de eso."""
        for name, text in (
            ("bottle_volume_l", "8"), ("water_volume_l", "3.2"), ("gauge_pressure_bar", "4"),
            ("nozzle_diameter_m", "6"), ("body_diameter_m", "25"),
        ):
            self.app.variables[name].set(text)
        self.app.run_simulation()
        text = self.app.message.cget("text")
        self.assertIn("espera", text)
        self.assertIn("Además, es inestable", text)
        self.app.variables["counterweight_kg"].set("3000")
        self.app.run_simulation()
        self.assertIn("no despega", self.app.message.cget("text"))
        self.assertNotIn("inestable", self.app.message.cget("text"))

    def test_coincident_labels_do_not_overlap(self):
        """Si las bolas coinciden, las etiquetas quedan a lados opuestos."""
        self.app.variables["counterweight_kg"].set("1000")
        sketch, rocket = self.sketch, self.app.rocket
        sketch.show(rocket, get_cp(rocket), 10, "")
        self.assertAlmostEqual(self.ball_y(sketch.cg_items), self.ball_y(sketch.cp_items))
        cp_box, cg_box = (
            sketch.canvas.bbox(items[2]) for items in (sketch.cp_items, sketch.cg_items)
        )
        self.assertLess(cp_box[2], cg_box[0])
        self.assertGreaterEqual(cp_box[0], 0)
        self.assertLessEqual(sketch.canvas.bbox(sketch.counterweight)[2], WIDTH)


if __name__ == "__main__":
    unittest.main()
