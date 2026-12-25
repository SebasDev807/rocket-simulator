"""Pruebas del cohete de agua."""

import unittest
from dataclasses import replace

import numpy as np

from propulsion.water import WaterRocket, get_liftoff_water_limit, simulate_water


class SimulateWaterTest(unittest.TestCase):
    """Comprueba el vuelo y la validación del cohete de agua."""

    def test_default_flight(self):
        """El vuelo despega del suelo y termina en el apogeo."""
        result = simulate_water(WaterRocket())
        self.assertEqual(result.times[0], 0)
        self.assertAlmostEqual(result.altitudes[0], 0)
        self.assertAlmostEqual(result.velocities[-1], 0, places=6)
        self.assertAlmostEqual(result.altitudes[-1], result.altitudes.max())
        self.assertGreater(result.altitudes[-1], 0)
        self.assertTrue(0 < result.powered_ascent_end < result.times[-1])

    def test_series_share_length(self):
        """Todas las series tienen la misma longitud."""
        result = simulate_water(WaterRocket())
        for series in (result.altitudes, result.velocities, result.accelerations, result.cg):
            self.assertEqual(series.shape, result.times.shape)

    def test_burnout_instant_is_repeated(self):
        """El fin del empuje se repite para conservar el salto de aceleración."""
        result = simulate_water(WaterRocket())
        indices = np.flatnonzero(result.times == result.powered_ascent_end)
        self.assertEqual(indices.size, 2)
        before, after = result.accelerations[indices]
        self.assertGreater(before, after)

    def test_liftoff_water_limit(self):
        """El cohete despega de inmediato solo por debajo del límite de agua."""
        rocket = WaterRocket()
        limit = get_liftoff_water_limit(rocket)
        light = simulate_water(replace(rocket, water_volume_l=limit * 0.999))
        self.assertEqual(light.liftoff_time, 0)
        for factor in (1, 1.001):
            heavy = simulate_water(replace(rocket, water_volume_l=limit * factor))
            self.assertIsNone(heavy.liftoff_time)
            self.assertGreater(heavy.times[-1], 0)

    def test_overloaded_rocket_stays_on_pad(self):
        """Si el empuje nunca supera el peso, expulsa el agua sin moverse."""
        for changes in ({"water_volume_l": 1.5}, {"dry_mass_kg": 50}):
            with self.subTest(changes):
                result = simulate_water(replace(WaterRocket(), **changes))
                self.assertIsNone(result.liftoff_time)
                self.assertEqual(result.powered_ascent_end, result.times[-1])
                for series in (result.altitudes, result.velocities, result.accelerations):
                    self.assertEqual(series.shape, result.times.shape)
                    self.assertFalse(series.any())
                self.assertNotEqual(result.cg[0], result.cg[-1])

    def test_forces_explain_liftoff(self):
        """El empuje supera el peso al despegar y nunca si el cohete no despega."""
        light = simulate_water(WaterRocket())
        self.assertGreater(light.thrust[0], light.weight[0])
        self.assertEqual(light.thrust[-1], 0)
        self.assertAlmostEqual(light.weight[-1], 0.28 * 9.81)
        heavy = simulate_water(replace(WaterRocket(), water_volume_l=1.5))
        self.assertTrue((heavy.thrust < heavy.weight).all())
        self.assertEqual(heavy.thrust.shape, heavy.times.shape)
        late = simulate_water(replace(
            WaterRocket(), bottle_volume_l=8, water_volume_l=3.2, gauge_pressure_bar=4,
            nozzle_diameter_m=0.006, body_diameter_m=0.25,
        ))
        self.assertEqual(late.thrust.shape, late.times.shape)
        waiting = late.times < late.liftoff_time
        self.assertTrue((late.thrust[waiting] < late.weight[waiting]).all())
        liftoff = np.searchsorted(late.times, late.liftoff_time)
        self.assertAlmostEqual(late.thrust[liftoff], late.weight[liftoff], places=2)

    def test_slow_drain_finishes(self):
        """Una boquilla diminuta termina de vaciar aunque tarde minutos."""
        rocket = replace(WaterRocket(), dry_mass_kg=50, nozzle_diameter_m=0.0005)
        self.assertGreater(simulate_water(rocket).times[-1], 120)

    def test_late_liftoff(self):
        """Un cohete sobrecargado despega al perder suficiente agua."""
        rocket = replace(
            WaterRocket(), bottle_volume_l=8, water_volume_l=3.2, gauge_pressure_bar=4,
            nozzle_diameter_m=0.006, body_diameter_m=0.25,
        )
        self.assertGreater(rocket.water_volume_l, get_liftoff_water_limit(rocket))
        result = simulate_water(rocket)
        self.assertTrue(0 < result.liftoff_time < result.powered_ascent_end)
        waiting = result.times < result.liftoff_time
        for series in (result.altitudes, result.velocities, result.accelerations):
            self.assertEqual(series.shape, result.times.shape)
            self.assertFalse(series[waiting].any())
        self.assertTrue((np.diff(result.times) >= 0).all())
        self.assertGreater(result.altitudes[-1], 1)
        self.assertAlmostEqual(result.velocities[-1], 0, places=6)
        # El CG no salta al pasar de la plataforma al ascenso.
        liftoff = np.searchsorted(result.times, result.liftoff_time)
        self.assertAlmostEqual(result.cg[liftoff - 1], result.cg[liftoff], places=3)

    def test_tiny_hop_has_duration(self):
        """Un empuje apenas mayor que el peso da un brinco corto, no un vuelo nulo."""
        rocket = WaterRocket()
        limit = get_liftoff_water_limit(rocket)
        for margin in (1e-3, 5e-4, 3e-4):
            with self.subTest(margin):
                result = simulate_water(replace(rocket, water_volume_l=limit - margin))
                self.assertGreater(result.times[-1], 0)
                self.assertGreater(result.altitudes[-1], 0)

    def test_rejects_invalid_parameters(self):
        """Rechaza parámetros imposibles."""
        cases = (
            ({"water_volume_l": 3.0}, "volumen de agua"),
            ({"dry_mass_kg": 0}, "positivas"),
            ({"cd": -1}, "Cd"),
            ({"water_column_base_m": 0.61}, "columna de agua"),
        )
        for changes, message in cases:
            with self.subTest(changes), self.assertRaisesRegex(ValueError, message):
                simulate_water(replace(WaterRocket(), **changes))


if __name__ == "__main__":
    unittest.main()
