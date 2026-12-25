"""Pruebas del centro de gravedad y del centro de presión."""

import unittest
from dataclasses import replace

import numpy as np

from propulsion.water import (
    WaterRocket, get_initial_cg_and_weight, get_liftoff_water_limit, simulate_water,
    validate_rocket,
)
from simulation.balance import (
    CONICAL_NOSE, get_cp, get_dry_cg, get_missing_cg_data, get_missing_cp_data,
    get_stability_margin,
)
from simulation.flight import G

ROCKET = WaterRocket()


class BalanceTest(unittest.TestCase):
    """Comprueba los cálculos por componentes y los datos ausentes."""

    def test_dry_cg_adds_components(self):
        """El CG sin agua es el promedio ponderado de los componentes."""
        # Alerón rectangular: su centroide está en la mitad de la cuerda.
        rocket = replace(ROCKET, fin_tip_chord_m=0.12, fin_sweep_m=0, counterweight_kg=0.1)
        moments = 0.195 * 0.235 + 0.04 * (0.47 + 0.05625) + 0.045 * 0.06 + 0.1 * 0.62
        self.assertAlmostEqual(get_dry_cg(rocket), moments / 0.38)

    def test_initial_cg_includes_water(self):
        """El agua inicial desplaza el CG y suma su peso."""
        cg, weight = get_initial_cg_and_weight(ROCKET)
        water_cg = 0.04 + 0.0009 / (2 * np.pi * 0.065**2)
        self.assertAlmostEqual(cg, (0.28 * get_dry_cg(ROCKET) + 0.9 * water_cg) / 1.18)
        self.assertAlmostEqual(weight, 1.18 * G)
        result = simulate_water(ROCKET)
        self.assertAlmostEqual(result.cg[0], cg)
        self.assertAlmostEqual(result.weight[0], weight)

    def test_depleted_flight_matches_dry_rocket(self):
        """Al agotarse el agua, el CG y el peso son los del cohete con 0 L."""
        rocket = replace(ROCKET, counterweight_kg=0.05)
        dry = replace(rocket, water_volume_l=0)
        cg, weight = get_initial_cg_and_weight(dry)
        self.assertAlmostEqual(cg, get_dry_cg(rocket), places=12)
        self.assertAlmostEqual(weight, 0.33 * G)
        result = simulate_water(rocket)
        burnout = np.searchsorted(result.times, result.powered_ascent_end)
        for index in (burnout, -1):
            self.assertAlmostEqual(result.cg[index], cg, places=6)
            self.assertAlmostEqual(result.weight[index], weight, places=6)
        self.assertEqual(get_cp(dry), get_cp(rocket))
        with self.assertRaisesRegex(ValueError, "mayor que cero"):
            simulate_water(dry)

    def test_counterweight_is_added_once(self):
        """El contrapeso suma su peso una vez, sube el CG y no mueve el CP."""
        heavy = replace(ROCKET, counterweight_kg=0.05)
        light_flight, heavy_flight = simulate_water(ROCKET), simulate_water(heavy)
        for index in (0, -1):
            self.assertAlmostEqual(
                heavy_flight.weight[index] - light_flight.weight[index], 0.05 * G,
            )
            self.assertGreater(heavy_flight.cg[index], light_flight.cg[index])
        self.assertEqual(get_cp(heavy), get_cp(ROCKET))
        self.assertAlmostEqual(
            get_liftoff_water_limit(ROCKET) - get_liftoff_water_limit(heavy), 0.05,
        )
        # En vuelo equivale a la misma masa repartida en cualquier otro sitio.
        same_mass = simulate_water(replace(ROCKET, dry_mass_kg=0.33))
        self.assertAlmostEqual(heavy_flight.altitudes[-1], same_mass.altitudes[-1])

    def test_cp_matches_barrowman(self):
        """El CP coincide con las ecuaciones de Barrowman resueltas a mano."""
        # d = S = cuerdas = 0,1 m: fuerza de los alerones = (4/3) * 16 / (1 + √2).
        rocket = replace(
            ROCKET, length_m=1.0, body_diameter_m=0.1, nose_length_m=0.2,
            fin_root_chord_m=0.1, fin_tip_chord_m=0.1, fin_span_m=0.1, fin_sweep_m=0,
        )
        fin_force = 4 / 3 * 16 / (1 + 2**0.5)
        expected = (2 * (1 - 0.0932) + fin_force * 0.075) / (2 + fin_force)
        self.assertAlmostEqual(get_cp(rocket), expected)

    def test_conical_nose(self):
        """Un cono tiene el CP a 2/3 de la punta y el CG a 1/3 de su base."""
        rocket = replace(ROCKET, fin_count=0)
        self.assertAlmostEqual(get_cp(rocket, CONICAL_NOSE), 0.62 - 0.10)
        moments = 0.24 * 0.235 + 0.04 * (0.47 + 0.05)
        self.assertAlmostEqual(get_dry_cg(rocket, CONICAL_NOSE), moments / 0.28)

    def test_stability_margin(self):
        """El margen es positivo con el CG más cerca de la punta que el CP."""
        self.assertAlmostEqual(get_stability_margin(0.3, 0.2, 0.05), 2)
        self.assertLess(get_stability_margin(0.1, 0.2, 0.05), 0)

    def test_missing_data(self):
        """Cada cálculo indica solo los datos que necesita."""
        rocket = replace(ROCKET, nose_mass_kg=None, fin_span_m=None)
        self.assertEqual(get_missing_cg_data(rocket), ("nose_mass_kg",))
        self.assertEqual(get_missing_cp_data(rocket), ("fin_span_m",))
        self.assertTrue(np.isnan(get_cp(rocket)))
        result = simulate_water(rocket)
        self.assertTrue(np.isnan(result.cg).all())
        self.assertAlmostEqual(result.altitudes[-1], simulate_water(ROCKET).altitudes[-1])

    def test_rocket_without_fins(self):
        """Sin alerones no hacen falta sus datos y el CP queda en la ojiva."""
        rocket = replace(
            ROCKET, fin_count=0, fin_root_chord_m=None, fin_tip_chord_m=None,
            fin_span_m=None, fin_sweep_m=None, fin_base_m=None, fin_mass_kg=None,
        )
        validate_rocket(rocket)
        self.assertAlmostEqual(get_cp(rocket), 0.62 - 0.466 * 0.15)
        self.assertFalse(np.isnan(get_dry_cg(rocket)))

    def test_rejects_impossible_structure(self):
        """Rechaza componentes que no caben, pesan de más o son negativos."""
        for changes, message in (
            ({"counterweight_kg": -0.01}, "contrapeso"),
            ({"nose_length_m": 0.62}, "ojiva"),
            ({"fin_count": 5}, "número de alerones"),
            ({"nose_mass_kg": 0.25}, "superar la masa"),
            ({"fin_mass_kg": -0.01}, "negativas"),
            ({"fin_span_m": 0}, "envergadura"),
            ({"fin_base_m": 0.4}, "caber"),
        ):
            with self.subTest(changes), self.assertRaisesRegex(ValueError, message):
                validate_rocket(replace(ROCKET, **changes))


if __name__ == "__main__":
    unittest.main()
