"""Pruebas del número de Mach y de los pasos por Mach 1 en la gráfica."""

import unittest
from dataclasses import replace

import numpy as np
from matplotlib.backend_bases import MouseEvent
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from propulsion.motor_catalog import load_catalog
from propulsion.solid import SolidDesign, get_solid_rocket, simulate_solid
from propulsion.water import WaterRocket, simulate_water
from simulation.atmosphere import get_air
from simulation.flight import get_drag_factor
from simulation.mach import (
    get_mach, get_mach_crossings, get_trajectory_mach, get_trajectory_mach_crossings,
)
from simulation.trajectory import Launch, Trajectory, simulate_trajectory
from visualization.plots import CURVES, draw_curve, draw_trajectory

VELOCITY = next(curve for curve in CURVES if curve.name == "velocities")


class MachTest(unittest.TestCase):
    """Comprueba los cruces y su dibujo con un vuelo supersónico y otro lento."""

    @classmethod
    def setUpClass(cls):
        """Simula una sola vez los vuelos que comparten las pruebas."""
        motor = load_catalog()["Jaguar I Supersonic"]
        design = SolidDesign(
            airframe_mass_kg=10, body_diameter_m=0.165, motor_length_m=0.515,
            loaded_motor_mass_kg=motor.loaded_mass_g / 1000,
            burned_motor_mass_kg=motor.burned_mass_g / 1000,
        )
        cls.fast = simulate_solid(get_solid_rocket(design), motor.curve)
        cls.drag_factor = get_drag_factor(design)
        cls.slow = simulate_water(WaterRocket())

    def draw(self, result):
        """Dibuja la velocidad de un vuelo y devuelve sus ejes."""
        axis = Figure(figsize=(6, 5), layout="constrained").subplots()
        self.canvas = FigureCanvasAgg(axis.figure)
        draw_curve(axis, result, VELOCITY)
        self.canvas.draw()
        return axis

    def test_crossings_of_a_flight(self):
        """Sube y baja de Mach 1 a la velocidad del sonido de cada altura."""
        rise, fall = get_mach_crossings(self.fast)
        self.assertTrue(rise.is_rising and not fall.is_rising)
        self.assertLess(rise.time, fall.time)
        for crossing in (rise, fall):
            for values, expected in (
                (self.fast.altitudes, crossing.altitude),
                (self.fast.velocities, crossing.velocity),
            ):
                value = np.interp(crossing.time, self.fast.times, values)
                self.assertAlmostEqual(value, expected, places=6)
            self.assertAlmostEqual(crossing.velocity, get_air(crossing.altitude)[1], places=2)
        # El aire más frío de la altura hace más lento el sonido.
        self.assertLess(fall.velocity, rise.velocity)

    def test_crossing_cases(self):
        """Interpola, admite muestras exactas y no inventa cruces."""
        sound = float(get_air(0)[1])
        for machs, expected in (
            ((0.9, 1.1, 0.9), [(0.5, True), (1.5, False)]), ((0.9, 1, 1.1), [(1, True)]),
            ((0.8, 0.95), []), ((1.2, 1.1), []),
        ):
            with self.subTest(machs):
                count = len(machs)
                result = replace(
                    self.slow, times=np.arange(count), altitudes=np.zeros(count),
                    velocities=sound * np.array(machs),
                )
                crossings = get_mach_crossings(result)
                self.assertEqual([crossing.is_rising for crossing in crossings],
                                 [rising for _, rising in expected])
                np.testing.assert_allclose(
                    [crossing.time for crossing in crossings], [time for time, _ in expected],
                )

    def test_plot_marks_crossings(self):
        """Señala cada paso con su tiempo y su altura, y el cursor da el Mach."""
        axis = self.draw(self.fast)
        rise, fall = get_mach_crossings(self.fast)
        # Antes de los puntos están las zonas de fondo, que no son dispersiones.
        points = [tuple(item.get_offsets()[0]) for item in axis.collections]
        self.assertEqual(points, [(rise.time, rise.velocity), (fall.time, fall.velocity)])
        self.assertEqual(
            axis.texts[0].get_text(),
            f"● Alcanza Mach 1: {rise.time:.2f} s, a {rise.altitude:.0f} m\n"
            f"○ Baja de Mach 1: {fall.time:.2f} s, a {fall.altitude:.0f} m\n"
            f"Máximo: Mach {get_mach(self.fast).max():.2f}",
        )
        x, y = axis.transData.transform((rise.time, 100))
        event = MouseEvent("motion_notify_event", self.canvas, x, y)
        self.canvas.callbacks.process(event.name, event)
        self.assertTrue(axis.texts[-1].get_text().endswith("Mach 1.000"))

    def test_altitude_marks_mach_one(self):
        """La altura señala solo el momento en que alcanza Mach 1."""
        axis = Figure().subplots()
        draw_curve(axis, self.fast, CURVES[0])
        rise = get_mach_crossings(self.fast)[0]
        self.assertEqual(
            tuple(axis.collections[1].get_offsets()[0]), (rise.time, rise.altitude),
        )
        self.assertEqual(
            axis.texts[1].get_text(),
            f"Alcanza Mach 1: {rise.time:.2f} s, a {rise.altitude:.0f} m",
        )

    def test_trajectory_marks_mach_one(self):
        """La trayectoria señala sus propios pasos, que recta coinciden con el ascenso."""
        path = simulate_trajectory(self.fast, self.drag_factor, Launch(angle_deg=0))
        rise, fall = get_trajectory_mach_crossings(path)
        for crossing, vertical in zip((rise, fall), get_mach_crossings(self.fast)):
            self.assertAlmostEqual(crossing.time, vertical.time, places=2)
            self.assertEqual(crossing.is_rising, vertical.is_rising)
        axis = Figure().subplots()
        draw_trajectory(axis, path)
        self.assertEqual(
            axis.texts[0].get_text(),
            f"● Alcanza Mach 1: {rise.time:.2f} s, a {rise.altitude:.0f} m\n"
            f"○ Baja de Mach 1: {fall.time:.2f} s, a {fall.altitude:.0f} m\n"
            f"Máximo: Mach {get_trajectory_mach(path).max():.2f}",
        )
        for crossing, item in zip((rise, fall), axis.collections[-2:]):
            np.testing.assert_allclose(
                item.get_offsets()[0], path.get_position(crossing.time),
            )
        self.assertNotIn("Mach", axis.get_xlabel())

    def test_wind_counts_for_mach(self):
        """El Mach usa la rapidez respecto al aire, no respecto al suelo."""
        still = np.zeros(2)
        path = Trajectory(np.arange(2), still, still, np.array((300, 330)), still)
        self.assertEqual(get_trajectory_mach_crossings(path), [])
        (crossing,) = get_trajectory_mach_crossings(replace(path, wind_m_s=-20))
        self.assertAlmostEqual(crossing.time, (340.294 - 320) / 30, places=3)

    def test_slow_flight_is_not_marked(self):
        """Un vuelo subsónico no muestra la línea ni los puntos."""
        axis = self.draw(self.slow)
        self.assertEqual(get_mach_crossings(self.slow), [])
        self.assertFalse(list(axis.collections))
        self.assertEqual([text.get_text() for text in axis.texts], [""])


if __name__ == "__main__":
    unittest.main()
