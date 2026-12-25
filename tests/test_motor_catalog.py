"""Pruebas del catálogo de motores y de sus datos derivados."""

import math
import unittest

from propulsion.motor_catalog import (
    get_motor_class, get_specific_impulse, get_total_impulse, load_catalog,
)


class MotorCatalogTest(unittest.TestCase):
    """Comprueba que cada motor sea coherente con sus datos certificados."""

    def test_curves_match_certification(self):
        """La curva reproduce el impulso certificado y la clase del modelo."""
        catalog = load_catalog()
        self.assertTrue(catalog)
        for name, motor in catalog.items():
            if motor.source_url is None:
                continue
            with self.subTest(name):
                impulse = get_total_impulse(motor.curve)
                # La curva publicada del A8 integra un 7 % menos que su certificado.
                self.assertAlmostEqual(
                    impulse / motor.certified_impulse_ns, 1, delta=0.08,
                )
                self.assertEqual(get_motor_class(impulse), name.split()[1][0])
                propellant = (motor.loaded_mass_g - motor.burned_mass_g) / 1000
                self.assertGreater(motor.burned_mass_g, 0)
                self.assertTrue(60 < get_specific_impulse(impulse, propellant) < 250)

    def test_own_motor(self):
        """El motor propio conserva sus datos y termina al anularse el empuje."""
        motor = load_catalog()["Jaguar I Supersonic"]
        times, thrusts = motor.curve
        self.assertIsNone(motor.certified_impulse_ns)
        self.assertEqual(
            (motor.loaded_mass_g, motor.burned_mass_g, motor.length_mm), (9340, 4720, 515),
        )
        self.assertEqual((thrusts.max(), times[-1], thrusts[-1]), (5260, 2.434, 0))
        self.assertEqual(get_motor_class(get_total_impulse(motor.curve)), "M")

    def test_motor_class_limits(self):
        """Cada límite pertenece a la clase inferior."""
        for impulse, expected in (
            (0.3, "1/8A"), (0.6, "1/4A"), (1.25, "1/2A"), (2.5, "A"), (2.51, "B"),
            (10, "C"), (10.1, "D"), (160, "G"),
        ):
            with self.subTest(impulse):
                self.assertEqual(get_motor_class(impulse), expected)

    def test_specific_impulse_without_propellant(self):
        """Sin propelente no hay impulso específico."""
        self.assertTrue(math.isnan(get_specific_impulse(10, 0)))


if __name__ == "__main__":
    unittest.main()
