"""Pruebas de las gráficas y de su cursor interactivo."""

import unittest

import numpy as np
from matplotlib.backend_bases import LocationEvent, MouseEvent
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from propulsion.water import WaterRocket, simulate_water
from visualization.plots import CURVES, draw_curve, draw_forces


class CurveCursorTest(unittest.TestCase):
    """Comprueba el cursor de cada curva con eventos de mouse simulados."""

    @classmethod
    def setUpClass(cls):
        """Simula una sola vez el vuelo que comparten las pruebas."""
        cls.result = simulate_water(WaterRocket())

    def draw(self, curve):
        """Dibuja una curva en una figura nueva y guarda sus elementos.

        Args:
            curve: Elemento de `CURVES` que se dibuja.
        """
        figure = Figure()
        self.canvas = FigureCanvasAgg(figure)
        self.axis = figure.subplots()
        self.disconnect = draw_curve(self.axis, self.result, curve)
        self.canvas.draw()
        self.line, self.marker = self.axis.lines[-2:]
        self.label = self.axis.texts[-1]

    def move(self, time, height=0.5):
        """Mueve el mouse.

        Args:
            time: Posición horizontal, en s.
            height: Posición vertical, como fracción de los ejes.
        """
        x = self.axis.transData.transform((time, 0))[0]
        y = self.axis.transAxes.transform((0, height))[1]
        event = MouseEvent("motion_notify_event", self.canvas, x, y)
        self.canvas.callbacks.process(event.name, event)

    def assert_visible(self, visible):
        """Comprueba que la línea, el punto y la etiqueta comparten visibilidad."""
        for artist in (self.line, self.marker, self.label):
            self.assertEqual(artist.get_visible(), visible)

    def test_follows_every_curve(self):
        """El punto interpola la curva y la etiqueta muestra tiempo y unidad."""
        times = self.result.times
        time = times[500] + 0.3 * (times[501] - times[500])
        for curve, unit in zip(CURVES, ("m", "m/s", "m/s²", "cm")):
            with self.subTest(curve.name):
                self.draw(curve)
                self.assert_visible(False)
                self.move(time)
                self.assert_visible(True)
                before, after = getattr(self.result, curve.name)[500:502] * curve.factor
                expected = before + 0.3 * (after - before)
                self.assertAlmostEqual(self.line.get_xdata()[0], time)
                self.assertAlmostEqual(self.marker.get_xdata()[0], time)
                self.assertAlmostEqual(self.marker.get_ydata()[0], expected)
                text = f"{time:.3f} s\n{expected:.2f} {unit}"
                if curve.name == "velocities":
                    text += f"\nMach {expected / 340.29:.3f}"
                self.assertEqual(self.label.get_text(), text)

    def test_apogee_label_is_clear(self):
        """El texto del apogeo queda dentro de la gráfica y por encima de la curva."""
        for size in ((6, 5), (4, 2.6)):
            with self.subTest(size):
                axis = Figure(figsize=size, layout="constrained").subplots()
                canvas = FigureCanvasAgg(axis.figure)
                draw_curve(axis, self.result, CURVES[0])
                canvas.draw()
                box = axis.texts[0].get_window_extent()
                apogee = axis.transData.transform((0, self.result.altitudes[-1]))[1]
                self.assertGreater(box.y0, apogee)
                self.assertLess(box.y1, axis.bbox.y1)
                self.assertTrue(axis.bbox.x0 < box.x0 and box.x1 < axis.bbox.x1)

    def test_vertical_position_is_ignored(self):
        """Solo la posición horizontal del mouse determina el punto."""
        self.draw(CURVES[0])
        self.move(1, 0.1)
        value = self.marker.get_ydata()[0]
        self.move(1, 0.9)
        self.assertAlmostEqual(self.marker.get_ydata()[0], value)

    def test_acceleration_jump(self):
        """A cada lado del fin del empuje se muestra el valor de su tramo."""
        self.draw(CURVES[2])
        end = self.result.powered_ascent_end
        before, after = self.result.accelerations[np.flatnonzero(self.result.times == end)]
        self.assertGreater(before - after, 1)
        for time, expected in ((end - 1e-6, before), (end + 1e-6, after)):
            self.move(time)
            self.assertAlmostEqual(self.marker.get_ydata()[0], expected, places=2)

    def test_hides_outside_the_flight(self):
        """Se oculta tras el apogeo, en los márgenes y al salir de la figura."""
        self.draw(CURVES[0])
        leave = LocationEvent("figure_leave_event", self.canvas, 0, 0)
        for action in (
            lambda: self.move(self.result.times[-1] * 1.02),
            lambda: self.move(1, -0.1),
            lambda: self.canvas.callbacks.process(leave.name, leave),
        ):
            self.move(1)
            self.assert_visible(True)
            action()
            self.assert_visible(False)

    def test_forces_cursor(self):
        """El cursor de fuerzas señala el empuje y el peso a la vez."""
        axis = Figure().subplots()
        canvas = FigureCanvasAgg(axis.figure)
        draw_forces(axis, self.result)
        canvas.draw()
        time = 0.5
        x, y = axis.transData.transform((time, 1))
        event = MouseEvent("motion_notify_event", canvas, x, y)
        canvas.callbacks.process(event.name, event)
        thrust, weight = (
            np.interp(time, self.result.times, values)
            for values in (self.result.thrust, self.result.weight)
        )
        thrust_marker, weight_marker = axis.lines[-2:]
        self.assertAlmostEqual(thrust_marker.get_ydata()[0], thrust)
        self.assertAlmostEqual(weight_marker.get_ydata()[0], weight)
        self.assertEqual(
            axis.texts[-1].get_text(),
            f"0.500 s\nEmpuje: {thrust:.2f} N\nPeso: {weight:.2f} N",
        )

    def test_disconnect(self):
        """Un cursor desconectado ya no responde al mouse."""
        self.draw(CURVES[0])
        self.disconnect()
        self.move(1)
        self.assert_visible(False)


if __name__ == "__main__":
    unittest.main()
