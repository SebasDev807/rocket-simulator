"""Pruebas del cohete de combustible sólido."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

from propulsion.solid import (
    SolidDesign, SolidRocket, get_missing_solid_cg_data, get_solid_cg, get_solid_rocket,
    simulate_solid, validate_solid_design,
)
from propulsion.thrust_csv import read_thrust_curve
from simulation.flight import G


class SimulateSolidTest(unittest.TestCase):
    """Comprueba el vuelo y la validación del cohete de combustible sólido."""

    def setUp(self):
        """Crea una carpeta temporal para las curvas de cada prueba."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "curve.csv"

    def write_curve(self, *samples):
        """Guarda las muestras `(tiempo en s, empuje en N)` en el CSV temporal."""
        rows = "".join(f"{time},{thrust}\n" for time, thrust in samples)
        self.path.write_text("time_s,thrust_n\n" + rows, encoding="utf-8")

    def test_flight_reaches_apogee(self):
        """El vuelo despega, agota el motor y termina en el apogeo."""
        self.write_curve((0, 10), (1, 10), (1.1, 0))
        rocket = SolidRocket()
        result = simulate_solid(rocket, read_thrust_curve(self.path))
        self.assertEqual(result.times[0], 0)
        self.assertEqual(result.altitudes[0], 0)
        self.assertAlmostEqual(result.velocities[-1], 0, places=6)
        self.assertAlmostEqual(result.powered_ascent_end, 1.1)
        self.assertGreater(result.times[-1], 1.1)
        self.assertAlmostEqual(result.cg[0], rocket.initial_cg_m)
        self.assertAlmostEqual(result.cg[-1], rocket.final_cg_m)
        for series in (result.altitudes, result.velocities, result.accelerations, result.cg):
            self.assertEqual(series.shape, result.times.shape)

    def test_matches_analytic_solution(self):
        """Sin resistencia y con masa constante coincide con la solución exacta."""
        self.write_curve((0, 10), (1, 0))
        mass = 0.5
        rocket = replace(SolidRocket(), initial_mass_kg=mass, final_mass_kg=mass, cd=0)
        result = simulate_solid(rocket, read_thrust_curve(self.path))
        # Empuje 10 * (1 - t): integrales exactas de velocidad y altura en t = 1 s.
        velocity = 5 / mass - G
        altitude = (10 / 3) / mass - G / 2
        self.assertAlmostEqual(
            result.altitudes[-1], altitude + velocity ** 2 / (2 * G), places=5,
        )

    def test_time_starts_at_liftoff(self):
        """El tiempo cero es el despegue y descuenta la espera en tierra."""
        self.write_curve((0, 0), (1, 10), (2, 0))
        rocket = replace(SolidRocket(), initial_mass_kg=0.3, final_mass_kg=0.3)
        result = simulate_solid(rocket, read_thrust_curve(self.path))
        self.assertEqual(result.times[0], 0)
        self.assertAlmostEqual(result.powered_ascent_end, 2 - 0.3 * G / 10)

    def test_missing_cg_keeps_flight(self):
        """Sin datos del CG, la serie es `nan` y el resto del vuelo no cambia."""
        self.write_curve((0, 10), (1, 0))
        expected = simulate_solid(SolidRocket(), read_thrust_curve(self.path))
        result = simulate_solid(replace(SolidRocket(), final_cg_m=None), read_thrust_curve(self.path))
        self.assertTrue(np.isnan(result.cg).all())
        self.assertEqual(result.cg.shape, result.times.shape)
        np.testing.assert_array_equal(result.altitudes, expected.altitudes)

    def test_rejects_invalid_parameters(self):
        """Rechaza masas, Cd o centros de gravedad imposibles."""
        self.write_curve((0, 10), (1, 0))
        cases = (
            ({"initial_mass_kg": 0}, "positivas"),
            ({"final_mass_kg": 1}, "masa final"),
            ({"cd": -1}, "Cd"),
            ({"final_cg_m": 1}, "centros de gravedad"),
        )
        for changes, message in cases:
            with self.subTest(changes), self.assertRaisesRegex(ValueError, message):
                simulate_solid(replace(SolidRocket(), **changes), read_thrust_curve(self.path))

    def test_rejects_insufficient_thrust(self):
        """Rechaza una curva cuyo empuje nunca supera el peso."""
        self.write_curve((0, 1), (1, 0))
        with self.assertRaisesRegex(ValueError, "nunca supera el peso"):
            simulate_solid(SolidRocket(), read_thrust_curve(self.path))


class SolidDesignTest(unittest.TestCase):
    """Comprueba las masas y el CG que se obtienen de los componentes."""

    def test_cg_adds_components(self):
        """El CG es el promedio ponderado, con el motor en la base."""
        # Alerón rectangular: su centroide está en la mitad de la cuerda.
        design = SolidDesign(
            counterweight_kg=0.01, fin_tip_chord_m=0.10, fin_sweep_m=0,
        )
        moments = (
            0.20 * 0.25 + 0.03 * (0.50 + 0.04) + 0.02 * 0.05 + 0.01 * 0.62 + 0.02 * 0.42
        )
        rocket = get_solid_rocket(design)
        self.assertAlmostEqual(rocket.initial_mass_kg, 0.33)
        self.assertAlmostEqual(rocket.final_mass_kg, 0.31)
        self.assertAlmostEqual(rocket.initial_cg_m, (moments + 0.05 * 0.035) / 0.33)
        self.assertAlmostEqual(rocket.final_cg_m, (moments + 0.03 * 0.035) / 0.31)

    def test_missing_cg_data(self):
        """Sin un dato necesario no hay CG; la posición de 0 g no hace falta."""
        design = SolidDesign(payload_position_m=None, motor_length_m=None)
        self.assertEqual(
            get_missing_solid_cg_data(design), ("motor_length_m", "payload_position_m"),
        )
        self.assertIsNone(get_solid_rocket(design).initial_cg_m)
        empty = SolidDesign(payload_position_m=None, payload_mass_kg=0)
        self.assertEqual(get_missing_solid_cg_data(empty), ())
        self.assertFalse(np.isnan(get_solid_cg(empty, 0.05)))

    def test_rejects_impossible_design(self):
        """Rechaza componentes que no caben o pesan de más."""
        validate_solid_design(SolidDesign())
        for changes, message in (
            ({"payload_position_m": 0.7}, "carga útil"),
            ({"motor_length_m": 0.7}, "motor debe caber"),
            ({"counterweight_kg": -0.01}, "contrapeso"),
            ({"nose_mass_kg": 0.3}, "superar la masa"),
            ({"fin_base_m": 0.45}, "caber"),
            ({"cd": -1}, "Cd"),
        ):
            with self.subTest(changes), self.assertRaisesRegex(ValueError, message):
                validate_solid_design(SolidDesign(**changes))


if __name__ == "__main__":
    unittest.main()
