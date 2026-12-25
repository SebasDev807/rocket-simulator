"""Pruebas de la atmósfera estándar y de la resistencia según el Mach."""

import unittest

import numpy as np

from simulation.atmosphere import BASE_ALTITUDES, get_air
from simulation.flight import G, acceleration, coast_to_apogee, get_drag_ratio


class AtmosphereTest(unittest.TestCase):
    """Comprueba la atmósfera con los valores publicados de la ISA."""

    def test_matches_published_values(self):
        """Reproduce la densidad y la velocidad del sonido de las tablas."""
        for altitude, density, speed_of_sound in (
            (0, 1.225, 340.29), (5000, 0.73612, 320.53), (11000, 0.36392, 295.07),
            (20000, 0.088035, 295.07), (32000, 0.013225, 303.13),
        ):
            with self.subTest(altitude):
                ratio, speed = get_air(altitude)
                self.assertAlmostEqual(1.225 * ratio / density, 1, places=3)
                self.assertAlmostEqual(speed, speed_of_sound, places=1)

    def test_is_continuous_and_vectorized(self):
        """No salta entre capas, y un arreglo da lo mismo que cada altura."""
        for base in BASE_ALTITUDES[1:]:
            below, above = get_air(base - 1e-6), get_air(base + 1e-6)
            np.testing.assert_allclose(below, above, rtol=1e-8)
        altitudes = np.array((-5, 0, 3000, 15000, 25000, 40000, 60000))
        expected = np.array([get_air(altitude) for altitude in altitudes]).T
        np.testing.assert_allclose(get_air(altitudes), expected)
        self.assertEqual(get_air(-5), get_air(0))


class DragTest(unittest.TestCase):
    """Comprueba la corrección de la resistencia y su efecto en el vuelo."""

    def test_drag_ratio(self):
        """No cambia a baja velocidad y en tierra; sube en el paso por Mach 1."""
        self.assertAlmostEqual(get_drag_ratio(50, 0), 1)
        self.assertAlmostEqual(get_drag_ratio(1.1 * 340.294, 0), 1.7, places=4)
        # A 5000 m: densidad de 0.73612 kg/m³ y sonido a 320.53 m/s.
        self.assertAlmostEqual(get_drag_ratio(320.53, 5000), 1.5 * 0.73612 / 1.225, places=3)

    def test_drag_opposes_motion(self):
        """La resistencia frena tanto al subir como al bajar."""
        up, down = (acceleration(0, speed, 2, 0, 0.01) for speed in (100, -100))
        self.assertAlmostEqual(up, -50 - G)
        self.assertAlmostEqual(down, 50 - G)

    def test_supersonic_coast(self):
        """Coincide con una integración independiente de paso fijo."""
        mass, factor, altitude, velocity, step = 15, 0.0065, 500.0, 500.0, 0.001

        def get_slope(height, speed):
            """Calcula la desaceleración con la fórmula de la troposfera, en m/s²."""
            temperature = 288.15 - 0.0065 * height
            density = (temperature / 288.15) ** 4.25588
            mach = speed / np.sqrt(1.4 * 287.05287 * temperature)
            rise = np.interp(
                mach, (0.8, 0.9, 1, 1.1, 1.2, 1.5, 2), (1, 1.1, 1.5, 1.7, 1.7, 1.5, 1.25),
            )
            return -factor * density * rise * speed**2 / mass - G

        times, altitudes, velocities = coast_to_apogee(0, altitude, velocity, mass, factor)
        while velocity > 0:
            middle = velocity + get_slope(altitude, velocity) * step / 2
            slope = get_slope(altitude + velocity * step / 2, middle)
            altitude += middle * step
            velocity += slope * step
        self.assertAlmostEqual(altitudes[-1], altitude, delta=0.1)
        self.assertAlmostEqual(velocities[-1], 0, places=6)


if __name__ == "__main__":
    unittest.main()
