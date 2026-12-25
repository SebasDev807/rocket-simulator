"""Pruebas de la pestaña «Trayectoria», de su cursor y de su cálculo."""

import tkinter as tk
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np
from matplotlib.backend_bases import LocationEvent, MouseEvent
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from interface.water_app import SOLID, TRAJECTORY_TAB, WaterApp
from propulsion.solid import SolidRocket, simulate_solid
from propulsion.thrust_csv import read_thrust_curve
from propulsion.water import WaterRocket, simulate_water
from simulation.flight import G, get_drag_factor
from simulation.trajectory import Launch, Trajectory, simulate_trajectory, validate_launch
from visualization.plots import draw_trajectory
from tests import load_demo_rocket


CURVE_PATH = Path(__file__).resolve().parent.parent / "data" / "ejemplo_sintetico.csv"


def get_curved_path():
    """Crea un ascenso inventado de 40 m que se desvía 3 m en 4 s."""
    progress = np.linspace(0, 1, 81)
    return Trajectory(
        times=4 * progress, lateral=3 * progress**2,
        altitudes=40 * progress**2 * (3 - 2 * progress),
        lateral_velocities=1.5 * progress, vertical_velocities=60 * progress * (1 - progress),
    )


def move(canvas, axis, lateral, altitude):
    """Mueve el mouse hasta una posición de la gráfica, en m."""
    x, y = axis.transData.transform((lateral, altitude))
    event = MouseEvent("motion_notify_event", canvas, x, y)
    canvas.callbacks.process(event.name, event)


class TrajectoryTest(unittest.TestCase):
    """Comprueba el punto más cercano y el ángulo."""

    def test_nearest_point_is_perpendicular(self):
        """Proyecta sobre el tramo más cercano, no solo sobre las muestras."""
        path = Trajectory(np.array([0, 1, 2]), np.array([0, 0, 4]), np.array([0, 10, 10]))
        self.assertAlmostEqual(path.find_nearest_time(-3, 2.5), 0.25)
        self.assertAlmostEqual(path.find_nearest_time(3, 12), 1.75)
        self.assertAlmostEqual(path.find_nearest_time(9, 10), 2)
        self.assertEqual(path.get_position(1.75), (3, 10))
        self.assertTrue(np.isnan(path.get_angle(1)))

    def test_angle_from_upward_vertical(self):
        """0° es subir recto, 90° es horizontal y 180° es bajar recto."""
        for horizontal, vertical, expected in (
            (0, 5, 0), (5, 5, 45), (-5, 5, 45), (3, 0, 90), (0, -5, 180),
        ):
            with self.subTest(horizontal=horizontal, vertical=vertical):
                path = Trajectory(*(np.full(2, value) for value in (0, 0, 0, horizontal, vertical)))
                self.assertAlmostEqual(path.get_angle(0), expected)
        still = Trajectory(*(np.full(2, value) for value in (0, 0, 0, 0.01, 0.01)))
        self.assertTrue(np.isnan(still.get_angle(0)))


class SimulateTrajectoryTest(unittest.TestCase):
    """Comprueba el recorrido en dos dimensiones hasta la caída."""

    def fly(self, rocket=WaterRocket(), **launch):
        """Simula un cohete de agua y devuelve su vuelo vertical y su recorrido."""
        result = simulate_water(rocket)
        return result, simulate_trajectory(result, get_drag_factor(rocket), Launch(**launch))

    def test_vertical_launch_matches_flight(self):
        """Recto y sin viento reproduce el ascenso vertical y cae en X = 0."""
        late = WaterRocket(
            bottle_volume_l=8, water_volume_l=3.2, gauge_pressure_bar=4,
            nozzle_diameter_m=0.006, body_diameter_m=0.25,
        )
        self.assertGreater(simulate_water(late).liftoff_time, 0)
        solid = SolidRocket()
        solid_result = simulate_solid(solid, read_thrust_curve(CURVE_PATH))
        for result, path in (
            self.fly(angle_deg=0), self.fly(WaterRocket(water_volume_l=0.5), angle_deg=0),
            self.fly(late, angle_deg=0),
            (solid_result, simulate_trajectory(
                solid_result, get_drag_factor(solid), Launch(angle_deg=0),
            )),
        ):
            apogee = path.altitudes.argmax()
            self.assertAlmostEqual(path.altitudes[apogee] / result.altitudes[-1], 1, places=3)
            self.assertAlmostEqual(path.times[apogee], result.times[-1], delta=0.05)
            self.assertFalse(path.lateral.any())
            self.assertEqual(path.times[0], result.liftoff_time)
            self.assertEqual(path.altitudes[-1], 0)
            self.assertLess(path.vertical_velocities[-1], 0)
            self.assertAlmostEqual(path.get_angle(path.times[-1]), 180)

    def test_fall_without_air_is_a_parabola(self):
        """Sin resistencia, tras el empuje sigue la parábola exacta hasta el suelo."""
        result, path = self.fly(WaterRocket(water_volume_l=0.5, cd=0), angle_deg=10)
        start = np.searchsorted(path.times, result.powered_ascent_end)
        x, z, vx, vz = (
            values[start] for values in (
                path.lateral, path.altitudes, path.lateral_velocities, path.vertical_velocities,
            )
        )
        fall = (vz + np.sqrt(vz**2 + 2 * G * z)) / G
        self.assertAlmostEqual(path.times[-1], path.times[start] + fall, places=5)
        self.assertAlmostEqual(path.lateral[-1], x + vx * fall, places=5)

    def test_angle_deviates_symmetrically(self):
        """El cohete cae del lado al que se inclina, y más lejos con más ángulo."""
        rocket = WaterRocket(water_volume_l=0.5)
        right, left, far = (
            self.fly(rocket, angle_deg=angle)[1].lateral[-1] for angle in (5, -5, 10)
        )
        self.assertGreater(right, 0.1)
        self.assertAlmostEqual(left, -right, places=6)
        self.assertGreater(far, right)

    def test_wind(self):
        """Con empuje gira contra el viento; la resistencia lo arrastra a favor."""
        rocket = WaterRocket(water_volume_l=0.5)
        result, path = self.fly(rocket, angle_deg=0, wind_m_s=2)
        self.assertLess(np.interp(result.powered_ascent_end, path.times, path.lateral), 0)
        burned = path.times > result.powered_ascent_end
        self.assertTrue((np.diff(path.lateral_velocities[burned]) > 0).all())

    def test_never_lifts_off(self):
        """Un cohete que no despega se queda en el punto de lanzamiento."""
        _, path = self.fly(WaterRocket(water_volume_l=2.5))
        self.assertFalse(path.lateral.any() or path.altitudes.any())
        self.assertTrue(np.isnan(path.get_angle(0)))

    def test_rejects_invalid_launch(self):
        """Rechaza ángulos, guías y vientos fuera de los límites."""
        validate_launch(Launch())
        for changes, message in (
            ({"angle_deg": 60}, "ángulo"), ({"angle_deg": float("nan")}, "ángulo"),
            ({"rail_length_m": 0}, "guía"), ({"wind_m_s": -40}, "viento"),
        ):
            with self.subTest(changes), self.assertRaisesRegex(ValueError, message):
                validate_launch(Launch(**changes))


class DrawTrajectoryTest(unittest.TestCase):
    """Comprueba la escala y las etiquetas del dibujo."""

    def draw(self, trajectory):
        """Dibuja una trayectoria en una figura nueva."""
        self.axis = Figure(figsize=(6, 5), layout="constrained").subplots()
        self.canvas = FigureCanvasAgg(self.axis.figure)
        draw_trajectory(self.axis, trajectory)
        self.canvas.draw()

    def test_equal_scale_contains_path(self):
        """Un metro mide lo mismo en ambos ejes y toda la curva queda a la vista."""
        flight, overloaded = (
            simulate_trajectory(simulate_water(rocket), get_drag_factor(rocket), Launch())
            for rocket in (WaterRocket(), WaterRocket(water_volume_l=2.5))
        )
        demo = get_curved_path()
        wide = replace(demo, lateral=-40 * demo.lateral)
        for name, path in (
            ("vuelo", flight), ("no despega", overloaded), ("curva", demo), ("ancha", wide),
        ):
            with self.subTest(name):
                self.draw(path)
                origin, right, up = self.axis.transData.transform(((0, 0), (1, 0), (0, 1)))
                self.assertAlmostEqual(right[0] - origin[0], up[1] - origin[1])
                for values, limits in (
                    (path.lateral, self.axis.get_xlim()), (path.altitudes, self.axis.get_ylim()),
                    ((0, 0), self.axis.get_xlim()),
                ):
                    self.assertLessEqual(limits[0], min(values))
                    self.assertGreaterEqual(limits[1], max(values))
                self.assertEqual(list(self.axis.lines[0].get_xdata()), [0, 0])
                texts = [text.get_text() for text in self.axis.texts]
                self.assertEqual("Caída" in self.axis.get_xlabel(), name != "no despega")
                self.assertEqual("No despega" in texts, name == "no despega")

    def test_cursor_labels(self):
        """El cursor usa el punto más cercano y solo da ángulo si puede."""
        demo = get_curved_path()
        self.draw(demo)
        for time in (0, 1.37, 4):
            lateral, altitude = demo.get_position(time)
            move(self.canvas, self.axis, lateral, altitude)
            angle = demo.get_angle(time)
            shown = "Ángulo no disponible" if time == 0 else f"Ángulo: {angle:.1f}°"
            self.assertEqual(
                self.axis.texts[-1].get_text(),
                f"{time:.3f} s\nAltura: {altitude:.2f} m\nLateral: {lateral:.2f} m\n{shown}",
            )
        leave = LocationEvent("figure_leave_event", self.canvas, 0, 0)
        self.canvas.callbacks.process(leave.name, leave)
        self.assertFalse(self.axis.texts[-1].get_visible())
        self.draw(replace(demo, lateral_velocities=None))
        move(self.canvas, self.axis, 1, 20)
        self.assertNotIn("Ángulo", self.axis.texts[-1].get_text())


class TrajectoryAppTest(unittest.TestCase):
    """Comprueba la pestaña dentro de la aplicación, con la ventana oculta."""

    def setUp(self):
        """Crea la aplicación y abre la pestaña de la trayectoria."""
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"No hay pantalla disponible: {error}")
        self.addCleanup(root.destroy)
        root.withdraw()
        self.app = WaterApp(root)
        load_demo_rocket(self.app)
        self.app.tabs.select(TRAJECTORY_TAB)
        self.app.show_plot()

    def caption(self):
        """Devuelve el texto del boceto que indica qué representa."""
        return self.app.sketch.canvas.itemcget(self.app.sketch.caption, "text")

    def test_sketch_follows_nearest_point(self):
        """El boceto muestra el instante del punto señalado, aunque esté lejos."""
        self.app.canvas.draw()
        axis, result = self.app.figure.axes[0], self.app.result
        time = 0.5 * result.powered_ascent_end
        path = self.app.session.trajectory
        # Un poco a la izquierda de la subida, que es el lado contrario a la caída.
        lateral, altitude = path.get_position(time)
        move(self.app.canvas, axis, lateral - 0.1, altitude)
        self.assertEqual(self.caption(), f"Vuelo graficado: t = {self.app.cursor_time:.3f} s")
        self.assertAlmostEqual(self.app.cursor_time, time, delta=0.05)
        self.assertIn("Ángulo: 5.0°", axis.texts[-1].get_text())

    def test_launch_fields(self):
        """Cambiar el lanzamiento exige simular y solo altera la trayectoria."""
        result, before = self.app.result, self.app.session.trajectory
        metrics = [metric.cget("text") for metric in self.app.metrics.values()]
        self.assertGreater(before.lateral[-1], 0)
        self.app.variables["water_launch_angle"].set("-5")
        axis = self.app.figure.axes[0]
        self.assertEqual(axis.get_title(loc="left"), "Última simulación válida")
        self.app.run_simulation()
        self.assertLess(self.app.session.trajectory.lateral[-1], 0)
        self.assertEqual([m.cget("text") for m in self.app.metrics.values()], metrics)
        np.testing.assert_array_equal(self.app.result.altitudes, result.altitudes)
        for name, text, message in (
            ("water_launch_angle", "60", "ángulo"), ("water_rail_length", "0", "guía"),
            ("water_wind", "abc", "Viento"),
        ):
            with self.subTest(name):
                previous = self.app.variables[name].get()
                self.app.variables[name].set(text)
                self.assertIn(message, self.app.message.cget("text"))
                self.assertTrue(self.app.simulate_button.instate(["disabled"]))
                self.app.variables[name].set(previous)
        self.app.reset()
        self.assertEqual(self.app.variables["water_launch_angle"].get(), "5")

    def test_launch_units(self):
        """Las unidades convierten el texto sin cambiar el lanzamiento."""
        launch = self.app.form_launch
        for name, unit, text in (
            ("water_launch_angle", "rad", "0.0872665"), ("water_rail_length", "cm", "100"),
            ("water_wind", "km/h", "0"),
        ):
            self.app.units[name].set(unit)
            self.app.change_unit(name)
            self.assertEqual(self.app.variables[name].get(), text)
            self.assertEqual(self.app.form_launch, launch)

    def test_solid_mode(self):
        """También representa los vuelos de combustible sólido."""
        self.app.mode.set(SOLID)
        self.app.change_mode()
        self.assertEqual(self.app.figure.axes[0].texts[0].get_text(), "Sin simulación")
        self.app.motor_name.set("Estes C6")
        self.app.choose_motor()
        self.app.run_simulation()
        line = self.app.figure.axes[0].lines[1]
        np.testing.assert_array_equal(line.get_ydata(), self.app.session.trajectory.altitudes)
        # Cada modo conserva su lanzamiento y su trayectoria.
        self.app.variables["solid_launch_angle"].set("10")
        self.assertEqual(self.app.variables["water_launch_angle"].get(), "5")


if __name__ == "__main__":
    unittest.main()
