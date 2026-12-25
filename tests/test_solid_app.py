"""Pruebas del selector y del modo de combustible sólido, con la ventana oculta."""

import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from matplotlib.backend_bases import MouseEvent

from interface.rocket_sketch import BASE_Y, HEIGHT, TIP_Y
from interface.water_app import FIELDS, OTHER_MOTOR, SOLID, SOLID_FIELDS, WATER, WaterApp
from propulsion.solid import get_solid_cg, get_solid_cp
from simulation.flight import G
from tests import load_demo_rocket

MASSES = ("loaded_motor_mass_kg", "burned_motor_mass_kg")
CURVE = "tiempo_s,empuje_n\n0,0\n0.1,12\n0.8,6\n1,0\n"


class SolidAppTest(unittest.TestCase):
    """Comprueba el modo sólido y el cambio de modo en la aplicación."""

    def setUp(self):
        """Crea la aplicación oculta y una curva sintética temporal."""
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"No hay pantalla disponible: {error}")
        self.addCleanup(root.destroy)
        root.withdraw()
        self.app = WaterApp(root)
        load_demo_rocket(self.app)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "curva.csv"
        self.path.write_text(CURVE, encoding="utf-8")

    def select(self, mode):
        """Elige un modo como lo haría el selector."""
        self.app.mode.set(mode)
        self.app.change_mode()

    def message(self):
        """Devuelve el mensaje del formulario."""
        return self.app.message.cget("text")

    def metrics(self):
        """Devuelve los textos del resumen."""
        return [metric.cget("text") for metric in self.app.metrics.values()]

    def totals(self):
        """Devuelve las masas calculadas que muestra el formulario."""
        return [variable.get() for variable in self.app.calculated_masses.values()]

    def choose(self, name):
        """Elige un motor como lo haría el selector."""
        self.app.motor_name.set(name)
        self.app.choose_motor()

    def set_masses(self, *masses):
        """Escribe las masas del motor cargado y quemado, en g."""
        for name, text in zip(MASSES, masses):
            self.app.variables[name].set(text)

    def load_custom(self):
        """Importa la curva temporal con las masas de un motor inventado."""
        self.app.import_curve(self.path)
        self.set_masses("40", "30")

    def can_simulate(self):
        """Indica si el botón «Simular» está habilitado."""
        return self.app.simulate_button.instate(["!disabled"])

    def assert_empty(self):
        """Comprueba que no quedan resultados ni curvas en ninguna pestaña."""
        self.assertIsNone(self.app.result)
        self.assertEqual(self.metrics(), ["–"] * 4)
        for tab in range(self.app.tabs.index("end")):
            self.app.tabs.select(tab)
            self.app.show_plot()
            self.assertEqual(len(self.app.figure.axes[0].lines), 0)

    def test_flight_in_every_tab(self):
        """La curva sintética genera las pestañas y el cursor sigue cada una."""
        self.select(SOLID)
        self.load_custom()
        for _ in range(2):
            self.app.run_simulation()
        result = self.app.result
        self.assertGreater(result.altitudes[-1], 0)
        time = 0.5 * result.powered_ascent_end
        for tab, name in enumerate(("altitudes", "velocities", "accelerations", "cg_from_tip", "thrust")):
            with self.subTest(name):
                self.app.tabs.select(tab)
                self.app.show_plot()
                self.app.canvas.draw()
                axis = self.app.figure.axes[0]
                if name == "cg_from_tip":
                    self.assertEqual(axis.texts[0].get_text(), "No disponible")
                    continue
                x = axis.transData.transform((time, 0))[0]
                y = axis.transAxes.transform((0, 0.5))[1]
                event = MouseEvent("motion_notify_event", self.app.canvas, x, y)
                self.app.canvas.callbacks.process(event.name, event)
                marker = next(line for line in axis.lines if line.get_marker() == "o")
                self.assertTrue(marker.get_visible())
                expected = np.interp(time, result.times, getattr(result, name))
                self.assertAlmostEqual(marker.get_ydata()[0], expected)

    def move(self, time):
        """Mueve el mouse sobre la gráfica activa hasta un instante, en s."""
        self.app.canvas.draw()
        axis = self.app.figure.axes[0]
        x = axis.transData.transform((time, 0))[0]
        y = axis.transAxes.transform((0, 0.5))[1]
        event = MouseEvent("motion_notify_event", self.app.canvas, x, y)
        self.app.canvas.callbacks.process(event.name, event)

    def sketch_texts(self):
        """Devuelve los textos visibles del boceto activo."""
        canvas = self.app.sketch.canvas
        return [
            canvas.itemcget(item, "text") for item in canvas.find_all()
            if canvas.type(item) == "text" and canvas.itemcget(item, "state") != "hidden"
        ]

    def outline(self):
        """Devuelve las coordenadas de la silueta, sin los marcadores."""
        canvas = self.app.sketch.canvas
        return [
            canvas.coords(item) for item in canvas.find_all()
            if canvas.type(item) in ("polygon", "rectangle")
        ]

    def title(self):
        """Devuelve el aviso que aparece sobre la gráfica."""
        return self.app.figure.axes[0].get_title(loc="left").strip()

    def snapshot(self):
        """Reúne lo que cada modo debe recuperar: resumen, curva, boceto y mensaje."""
        return (
            self.metrics(), self.app.figure.axes[0].lines[0].get_ydata().tolist(),
            self.sketch_texts(), self.outline(), self.title(), self.message(),
            self.app.sketch.canvas.winfo_manager(),
        )

    def test_each_mode_keeps_its_state(self):
        """Alternar recupera el formulario, el vuelo y la silueta de cada modo."""
        self.app.variables["water_volume_l"].set("0.5")
        self.app.run_simulation()
        water, water_result = self.snapshot(), self.app.result
        self.select(SOLID)
        self.assert_empty()
        # `assert_empty` recorre las pestañas: se vuelve a la de la altura.
        self.app.tabs.select(0)
        self.choose("Estes D12")
        self.app.run_simulation()
        solid, solid_result = self.snapshot(), self.app.result
        self.assertNotEqual(water[3], solid[3])
        for _ in range(2):
            self.select(WATER)
            self.assertEqual(self.app.sketches[SOLID].canvas.winfo_manager(), "")
            self.assertEqual(self.snapshot(), water)
            self.assertIs(self.app.result, water_result)
            self.assertEqual(self.app.variables["water_volume_l"].get(), "0.5")
            self.select(SOLID)
            self.assertEqual(self.app.sketches[WATER].canvas.winfo_manager(), "")
            self.assertEqual(self.snapshot(), solid)
            self.assertIs(self.app.result, solid_result)
            self.assertEqual(self.app.motor_name.get(), "Estes D12")

    def test_outdated_flight_survives_mode_change(self):
        """Un formulario editado sigue identificado como tal al volver."""
        self.app.variables["water_volume_l"].set("0.5")
        self.select(SOLID)
        self.assertEqual(self.title(), "")
        self.select(WATER)
        self.assertEqual(self.title(), "Última simulación válida")
        self.assertIn("Configuración actual", self.sketch_texts())

    def test_sketch_previews_form_and_follows_flight(self):
        """El boceto muestra el formulario y, con el cursor, el vuelo guardado."""
        self.select(SOLID)
        self.assertIn("Configuración incompleta", self.sketch_texts())
        self.assertEqual(self.app.sketch.canvas.itemcget(self.app.sketch.cap, "state"), "hidden")
        self.choose("Estes C6")
        outline = self.outline()
        for text in (
            "Configuración actual", "Motor: Estes C6", "Diámetro exterior: 5 cm",
            f"Peso total: {0.2941 * G:.2f} N", "Contrapeso: 0 g",
        ):
            self.assertIn(text, self.sketch_texts())
        self.app.run_simulation()
        result = self.app.result

        self.choose("Estes D12")
        self.app.variables["solid_body_diameter_m"].set("6")
        texts = self.sketch_texts()
        for text in (
            "Configuración actual", "Motor: Estes D12", "Diámetro exterior: 6 cm",
            f"Peso total: {0.314 * G:.2f} N",
        ):
            self.assertIn(text, texts)
        self.assertEqual(self.title(), "Última simulación válida")

        time = 0.5 * result.powered_ascent_end
        for tab in (0, 1, 2, 4):
            self.app.tabs.select(tab)
            self.app.show_plot()
            self.move(time)
            weight = np.interp(time, result.times, result.weight)
            for text in (
                f"Vuelo graficado: t = {time:.3f} s", "Motor: Estes C6",
                "Diámetro exterior: 5 cm", f"Peso total: {weight:.2f} N",
            ):
                self.assertIn(text, self.sketch_texts())
            self.assertEqual(self.outline(), outline)
        self.select(WATER)
        self.assertIsNone(self.app.cursor_time)
        self.select(SOLID)
        self.assertEqual(self.sketch_texts(), texts)

    def test_invalid_solid_form_keeps_last_configuration(self):
        """Sin masas válidas se muestra la última configuración real, sin mezclar."""
        self.select(SOLID)
        self.choose("Estes C6")
        self.choose(OTHER_MOTOR)
        self.assertIn("Última configuración válida", self.sketch_texts())
        self.assertIn("Motor: Estes C6", self.sketch_texts())
        self.set_masses("90", "")
        self.choose("Estes D12")
        self.choose(OTHER_MOTOR)
        self.assertIn("Motor: Estes D12", self.sketch_texts())
        self.assertIn(f"Peso total: {0.314 * G:.2f} N", self.sketch_texts())

    def marker_y(self, items):
        """Devuelve la altura del centro de una bola del boceto, en px."""
        _, top, _, bottom = self.app.sketch.canvas.coords(items[1])
        return (top + bottom) / 2

    def test_sketch_places_cg_and_cp(self):
        """Las bolas se sitúan desde la base y el CG sigue el vuelo graficado."""
        self.select(SOLID)
        self.choose("Estes D12")
        self.app.run_simulation()
        sketch, design, result = self.app.sketch, self.app.rocket, self.app.result
        cp = get_solid_cp(design)

        def check(cg):
            """Comprueba las alturas, las etiquetas y el margen para un CG, en m."""
            for items, position in ((sketch.cg_items, cg), (sketch.cp_items, cp)):
                expected = BASE_Y - position / 0.62 * (BASE_Y - TIP_Y)
                self.assertAlmostEqual(self.marker_y(items), expected, places=3)
            margin = (cg - cp) / 0.05
            self.assertIn(f"Margen: {margin:.2f} calibres (estable)", self.sketch_texts())

        check(get_solid_cg(design, 0.044))
        self.assertFalse(np.isnan(result.cg).any())
        self.assertGreater(result.cg[-1], result.cg[0])
        time = 0.5 * result.powered_ascent_end
        self.app.tabs.select(3)
        self.app.show_plot()
        self.move(time)
        check(np.interp(time, result.times, result.cg))

    def test_missing_geometry_is_listed(self):
        """Sin geometría se oculta cada marcador, se indica qué falta y cabe."""
        self.select(SOLID)
        self.choose("Estes C6")
        for field in SOLID_FIELDS:
            if field.optional and field.name != "motor_length_m":
                self.app.variables[field.name].set("")
        sketch = self.app.sketch
        for items in (sketch.cg_items, sketch.cp_items):
            self.assertEqual(sketch.canvas.itemcget(items[1], "state"), "hidden")
        notes = sketch.canvas.itemcget(sketch.notes, "text")
        self.assertEqual(notes.count("No disponible"), 2)
        self.assertIn("Carga útil desde la base", notes)
        self.assertIn("Margen: No disponible", self.sketch_texts())
        self.assertLessEqual(sketch.canvas.bbox(sketch.notes)[3], HEIGHT)
        self.app.run_simulation()
        self.assertGreater(self.app.result.altitudes[-1], 0)

    def test_stability_warnings(self):
        """Tras simular, avisa si el margen es bajo o el cohete es inestable."""
        self.select(SOLID)
        self.choose("Estes C6")
        self.app.run_simulation()
        self.assertIn("Simulación actualizada", self.message())
        for span, message in (("3.5", "Estabilidad baja"), ("0.5", "inestable")):
            self.app.variables["solid_fin_span_m"].set(span)
            self.assertEqual(self.title(), "Última simulación válida")
            self.app.run_simulation()
            self.assertIn(message, self.message())

    def test_metric_units(self):
        """El resumen cambia de unidad sin simular y la conserva en ambos modos."""
        result = self.app.result
        altitude, velocity = result.altitudes[-1], result.velocities.max()
        self.assertEqual(self.metrics()[:2], [f"{altitude:.2f}", f"{velocity:.2f}"])
        for name, unit, index, text in (
            ("altitude", "km", 0, f"{altitude / 1000:.3f}"),
            ("velocity", "km/h", 1, f"{velocity * 3.6:.2f}"),
            ("velocity", "km/s", 1, f"{velocity / 1000:.4f}"),
        ):
            with self.subTest(unit):
                self.app.metric_units[name].set(unit)
                self.app.show_metrics()
                self.assertEqual(self.metrics()[index], text)
        self.assertIs(self.app.result, result)
        shown = self.metrics()
        self.select(SOLID)
        self.assertEqual(self.metrics(), ["–"] * 4)
        self.select(WATER)
        self.assertEqual(self.metrics(), shown)

    def test_motor_that_does_not_fit(self):
        """Avisa antes y después de simular, sin impedirlo, si el motor no cabe."""
        self.select(SOLID)
        self.choose("Jaguar I Supersonic")
        self.assertIn("158 mm de diámetro y el cuerpo, 50 mm", self.message())
        self.assertTrue(self.can_simulate())
        self.app.run_simulation()
        self.assertIn("El motor no cabe", self.message())
        diameter = self.app.variables["solid_body_diameter_m"]
        unit = self.app.inputs["solid_body_diameter_m"].unit
        factor = {"mm": 1, "cm": 0.1, "m": 0.001}[unit]
        for size, fits in ((158, False), (158.1, True)):
            with self.subTest(size):
                diameter.set(f"{size * factor:.10g}")
                self.assertEqual("no cabe" not in self.message(), fits)
                self.app.run_simulation()
                self.assertEqual("no cabe" not in self.message(), fits)
        diameter.set(f"{50 * factor:.10g}")
        self.choose("Estes C6")
        self.assertNotIn("no cabe", self.message())
        # De un motor fuera del catálogo no se conoce el diámetro.
        self.load_custom()
        self.assertNotIn("no cabe", self.message())

    def test_counterweight_adds_mass_and_stability(self):
        """El contrapeso suma a las masas totales, sube el CG y no mueve el CP."""
        self.select(SOLID)
        self.choose("Estes C6")
        sketch = self.app.sketch
        cg, cp = self.marker_y(sketch.cg_items), self.marker_y(sketch.cp_items)
        self.app.variables["solid_counterweight_kg"].set("20")
        self.assertEqual(self.totals(), ["314.1 g", "303.3 g", "10.8 g"])
        self.assertLess(self.marker_y(sketch.cg_items), cg)
        self.assertEqual(self.marker_y(sketch.cp_items), cp)
        self.assertEqual(sketch.canvas.itemcget(sketch.cap, "state"), "normal")
        self.assertIn("Contrapeso: 20 g", self.sketch_texts())

    def test_mode_change_with_invalid_water_form(self):
        """Volver a un formulario de agua no válido muestra su error."""
        self.app.variables["length_m"].set("")
        self.select(SOLID)
        self.select(WATER)
        self.assertIn("Longitud total", self.message())
        self.assertEqual(self.title(), "Última simulación válida")
        self.assertIn("Última configuración válida", self.sketch_texts())

    def test_invalid_csv_changes_nothing(self):
        """Un CSV no válido explica su error y conserva el motor anterior."""
        self.select(SOLID)
        self.choose("Estes C6")
        rows = self.app.curve_table.get_rows()
        self.path.write_text("time_s,thrust_n\n0,5\n1,2\n", encoding="utf-8")
        for path, message in (
            (self.path, "terminar en cero"),
            (self.path.with_name("no_existe.csv"), "No se pudo abrir"),
        ):
            self.app.import_curve(path)
            self.assertIn(message, self.message())
            self.assertEqual(self.app.motor_name.get(), "Estes C6")
            self.assertEqual(self.app.curve_table.get_rows(), rows)

    def test_invalid_masses_are_explained(self):
        """Rechaza masas imposibles y no muestra totales hasta corregirlas."""
        self.select(SOLID)
        self.load_custom()
        for name, text, message in (
            ("airframe_mass_kg", "0", "mayor que cero"),
            ("payload_mass_kg", "-1", "carga útil"),
            ("payload_mass_kg", "", "número válido"),
            ("loaded_motor_mass_kg", "0", "mayor que cero"),
            ("burned_motor_mass_kg", "0", "mayor que cero"),
            ("burned_motor_mass_kg", "60", "no puede superar"),
        ):
            with self.subTest(name=name, text=text):
                variable = self.app.variables[name]
                valid = variable.get()
                variable.set(text)
                self.assertIn(message, self.message())
                self.assertFalse(self.can_simulate())
                self.assertEqual(self.totals(), ["–"] * 3)
                variable.set(valid)
                self.assertTrue(self.can_simulate())

    def test_totals_follow_fields(self):
        """Los totales suman cada parte, también sin curva, y llegan al vuelo."""
        self.select(SOLID)
        self.assertEqual(self.totals(), ["–"] * 3)
        for name, text in (
            ("airframe_mass_kg", "180,5"), ("payload_mass_kg", "0"),
            ("loaded_motor_mass_kg", "44"), ("burned_motor_mass_kg", "21.3"),
        ):
            self.app.variables[name].set(text)
        self.assertEqual(self.totals(), ["224.5 g", "201.8 g", "22.7 g"])
        self.app.import_curve(self.path)
        self.app.run_simulation()
        weight = self.app.result.weight
        self.assertAlmostEqual(self.app.form_rocket.initial_mass_kg, 0.2245)
        self.assertAlmostEqual(weight[-1], 0.2018 * G)
        # En el despegue ya se quemó una parte pequeña del propelente.
        self.assertLess(weight[0], 0.2245 * G)
        self.assertGreater(weight[0], 0.22 * G)

    def test_new_curve_marks_flight_as_outdated(self):
        """Cargar otra curva avisa de que la gráfica es de la anterior."""
        self.select(SOLID)
        self.load_custom()
        self.app.run_simulation()
        self.assertEqual(self.app.figure.axes[0].get_title(loc="left").strip(), "")
        self.path.write_text(CURVE.replace("12", "11"), encoding="utf-8")
        self.load_custom()
        self.assertEqual(self.app.figure.axes[0].get_title(loc="left"), "Última simulación válida")

    def test_dialog(self):
        """El botón importa el archivo elegido y no cambia nada si se cancela."""
        self.select(SOLID)
        with patch("interface.water_app.filedialog.askopenfilename") as dialog:
            dialog.return_value = ""
            self.app.choose_curve()
            self.assertIsNone(self.app.form_curve)
            dialog.return_value = str(self.path)
            self.app.choose_curve()
        self.assertEqual(self.app.form_curve[1].tolist(), [0, 12, 6, 0])

    def test_reset_only_affects_visible_mode(self):
        """Restablecer el modo sólido quita el motor y conserva el agua."""
        self.app.variables["water_volume_l"].set("0.5")
        self.select(SOLID)
        self.choose("Estes C6")
        self.app.variables["airframe_mass_kg"].set("100")
        self.app.run_simulation()
        self.app.reset()
        self.assert_empty()
        self.assertEqual(self.app.motor_name.get(), OTHER_MOTOR)
        self.assertEqual(self.app.curve_table.get_rows(), [("", "")])
        self.assertEqual(self.app.variables["loaded_motor_mass_kg"].get(), "")
        self.assertEqual(self.app.variables["airframe_mass_kg"].get(), "250")
        self.assertEqual(self.app.variables["water_volume_l"].get(), "0.5")

    def test_catalog_motor_fills_form(self):
        """Elegir un motor carga su curva y sus masas, de solo lectura."""
        self.select(SOLID)
        self.choose("Estes C6")
        table = self.app.curve_table
        self.assertEqual(self.app.variables["loaded_motor_mass_kg"].get(), "24.1")
        self.assertEqual(self.app.variables["burned_motor_mass_kg"].get(), "13.3")
        np.testing.assert_array_equal(
            self.app.form_curve, self.app.catalog["Estes C6"].curve,
        )
        self.assertIn("(C)", self.app.motor_data["impulse"].get())
        self.assertEqual(str(self.app.entries["loaded_motor_mass_kg"]["state"]), "readonly")
        table.edit(table.tree.get_children()[0], "time")
        self.assertIsNone(table.cell)
        self.app.run_simulation()
        self.assertGreater(self.app.result.altitudes[-1], 0)

    def test_three_sources_fly_the_same(self):
        """La misma curva da el mismo vuelo desde el catálogo, la tabla y un CSV."""
        self.select(SOLID)
        self.choose("Estes D12")
        self.app.run_simulation()
        expected = self.app.result.altitudes
        rows = self.app.curve_table.get_rows()
        masses = [self.app.variables[name].get() for name in MASSES]

        self.choose(OTHER_MOTOR)
        self.assertFalse(self.can_simulate())
        table = self.app.curve_table
        table.edit(table.tree.get_children()[0], "time")
        for row in rows:
            for text in row:
                table.text.set(text)
                table.edit_next()
        self.set_masses(*masses)
        self.app.run_simulation()
        np.testing.assert_array_equal(self.app.result.altitudes, expected)

        self.app.reset()
        lines = "".join(f"{time},{thrust}\n" for time, thrust in rows)
        self.path.write_text("time_s,thrust_n\n" + lines, encoding="utf-8")
        self.app.import_curve(self.path)
        self.set_masses(*masses)
        self.app.run_simulation()
        np.testing.assert_array_equal(self.app.result.altitudes, expected)

    def test_custom_motor_survives_catalog(self):
        """Consultar el catálogo no borra ni mezcla los datos escritos a mano."""
        self.select(SOLID)
        self.load_custom()
        rows, totals = self.app.curve_table.get_rows(), self.totals()
        self.choose("Estes A8")
        self.assertNotEqual(self.totals(), totals)
        self.choose(OTHER_MOTOR)
        self.assertEqual(self.app.curve_table.get_rows(), rows)
        self.assertEqual(self.totals(), totals)
        self.assertTrue(self.can_simulate())

    def set_unit(self, name, unit):
        """Elige la unidad de un campo como lo haría su selector."""
        self.app.units[name].set(unit)
        self.app.change_unit(name)

    def test_mass_units_keep_the_flight(self):
        """Pasar las masas a kg convierte el texto, pero no cambia el cohete."""
        self.select(SOLID)
        self.choose("Estes C6")
        self.app.variables["solid_counterweight_kg"].set("5")
        self.app.run_simulation()
        totals = self.totals()
        texts = {
            "airframe_mass_kg": "0.25", "payload_mass_kg": "0.02",
            "solid_counterweight_kg": "0.005", "loaded_motor_mass_kg": "0.0241",
            "burned_motor_mass_kg": "0.0133",
        }
        for name, text in texts.items():
            with self.subTest(name):
                self.set_unit(name, "kg")
                self.assertEqual(self.app.variables[name].get(), text)
                self.assertEqual(self.totals(), totals)
                self.assertEqual(self.title(), "")
        self.app.variables["airframe_mass_kg"].set("0,3")
        self.assertEqual(self.app.form_rocket.airframe_mass_kg, 0.3)

    def test_every_unit_change_keeps_both_rockets(self):
        """Recorrer todas las unidades de ambos modos no modifica ningún cohete."""
        for mode, fields in ((WATER, FIELDS), (SOLID, SOLID_FIELDS)):
            self.select(mode)
            if mode == SOLID:
                self.choose("Estes C6")
            self.app.run_simulation()
            rocket = self.app.form_rocket
            for field in fields:
                for unit in (*(field.units or ()), *((field.unit,) if field.units else ())):
                    with self.subTest(field.name, unit=unit):
                        self.set_unit(field.name, unit)
                        self.assertEqual(self.app.form_rocket, rocket)
                        self.assertEqual(self.title(), "")

    def test_motor_units_survive_selection(self):
        """El catálogo usa la unidad elegida y el motor propio recupera la suya."""
        self.select(SOLID)
        self.load_custom()
        self.set_unit("loaded_motor_mass_kg", "kg")
        self.choose("Estes D12")
        self.assertEqual(self.app.variables["loaded_motor_mass_kg"].get(), "0.044")
        self.assertEqual(self.app.form_rocket.loaded_motor_mass_kg, 0.044)
        self.set_unit("loaded_motor_mass_kg", "g")
        self.choose(OTHER_MOTOR)
        self.assertEqual(self.app.units["loaded_motor_mass_kg"].get(), "kg")
        self.assertEqual(self.app.variables["loaded_motor_mass_kg"].get(), "0.04")
        self.assertEqual(self.app.form_rocket.loaded_motor_mass_kg, 0.04)
        self.app.reset()
        self.assertEqual(self.app.units["loaded_motor_mass_kg"].get(), "g")

    def test_import_does_not_keep_catalog_masses(self):
        """Importar un CSV desde un motor del catálogo exige las masas del nuevo."""
        self.select(SOLID)
        self.choose("Estes C6")
        self.app.import_curve(self.path)
        self.assertEqual(self.app.motor_name.get(), OTHER_MOTOR)
        self.assertIn("Motor cargado", self.message())
        self.assertFalse(self.can_simulate())

    def test_table_errors_name_the_row(self):
        """Los errores de la tabla usan la validación común e indican la fila."""
        self.select(SOLID)
        self.load_custom()
        table = self.app.curve_table
        second = table.tree.get_children()[1]
        table.edit(second, "thrust")
        for text, message in (
            ("abc", "Empuje, fila 2"), ("", "Empuje, fila 2"), ("-1", "no negativo"),
        ):
            table.text.set(text)
            self.assertIn(message, self.message())
            self.assertFalse(self.can_simulate())
        table.cancel()
        self.assertTrue(self.can_simulate())
        table.tree.selection_set(table.tree.get_children()[3])
        table.delete_row()
        self.assertIn("terminar en cero", self.message())

    def test_aerodynamics_change_flight(self):
        """El diámetro, el Cd y la densidad del aire modifican el apogeo."""
        self.select(SOLID)
        self.choose("Estes D12")
        self.app.run_simulation()
        height = self.app.result.altitudes[-1]
        for name, text in (
            ("solid_body_diameter_m", "10"), ("solid_cd", "1"),
            ("solid_air_density_kg_m3", "2"),
        ):
            with self.subTest(name):
                previous = self.app.variables[name].get()
                self.app.variables[name].set(text)
                self.app.run_simulation()
                self.assertLess(self.app.result.altitudes[-1], height)
                self.app.variables[name].set(previous)
        self.app.variables["solid_cd"].set("-1")
        self.assertIn("Cd", self.message())

    def test_suspicious_masses_are_flagged(self):
        """Un impulso específico imposible pide revisar las masas."""
        self.select(SOLID)
        self.load_custom()
        self.assertNotIn("⚠", self.app.motor_data["specific"].get())
        self.set_masses("50", "49")
        self.assertIn("⚠", self.app.motor_data["specific"].get())


if __name__ == "__main__":
    unittest.main()
