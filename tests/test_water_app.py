"""Pruebas de la lectura del formulario, sin abrir la ventana."""

import re
import unittest

from interface.water_app import (
    FIELDS, LENGTH_UNITS, SOLID_FIELDS, UnitInput, build_rocket, get_flight_message, get_weight_warning,
)
from propulsion.water import WaterRocket, simulate_water

FIELDS_BY_NAME = {field.name: field for field in FIELDS}
LENGTH_FIELDS = [field for field in FIELDS if field.units is LENGTH_UNITS]


def build_with(name, text, unit):
    """Crea el cohete de ejemplo con otro valor en un campo.

    Args:
        name: Nombre del campo que cambia.
        text: Texto de ese campo.
        unit: Unidad elegida en su selector.

    Returns:
        `WaterRocket` construido desde los textos del formulario.
    """
    rocket = WaterRocket()
    inputs = {field.name: UnitInput(field) for field in FIELDS}
    texts = {
        field.name: str(getattr(rocket, field.name) * field.factors[field.unit])
        for field in FIELDS
    }
    texts[name] = text
    inputs[name].unit = unit
    return build_rocket(texts, inputs)


class UnitInputTest(unittest.TestCase):
    """Comprueba las unidades y la validación de los campos."""

    def test_equivalent_pressures_reach_same_apogee(self):
        """La misma presión en psi, bar y kPa produce el mismo apogeo."""
        apogees = []
        for text, unit in (("90", "psi"), ("6,20528", "bar"), ("620,528", "kPa")):
            rocket = build_with("gauge_pressure_bar", text, unit)
            self.assertAlmostEqual(rocket.gauge_pressure_bar, 6.20528, places=5)
            apogees.append(simulate_water(rocket).altitudes[-1])
        self.assertAlmostEqual(apogees[0], apogees[1], delta=1e-4)
        self.assertAlmostEqual(apogees[1], apogees[2], delta=1e-4)

    def test_length_fields(self):
        """Todos los diámetros, longitudes y posiciones tienen selector."""
        self.assertEqual(
            {field.name for field in LENGTH_FIELDS},
            {field.name for field in FIELDS if field.name.endswith("_m")},
        )

    def test_equivalent_lengths_reach_same_apogee(self):
        """La misma medida en mm, cm y m produce el mismo apogeo."""
        expected = simulate_water(WaterRocket()).altitudes[-1]
        for field in LENGTH_FIELDS:
            meters = getattr(WaterRocket(), field.name)
            for unit, factor in (("mm", 1000), ("cm", 100), ("m", 1)):
                with self.subTest(field.name, unit=unit):
                    rocket = build_with(field.name, f"{meters * factor:.6g}", unit)
                    self.assertAlmostEqual(getattr(rocket, field.name), meters, places=12)
                    apogee = simulate_water(rocket).altitudes[-1]
                    self.assertAlmostEqual(apogee, expected, places=6)

    def test_equivalent_masses_reach_same_apogee(self):
        """La misma masa en g y kg produce el mismo apogeo."""
        expected = simulate_water(WaterRocket()).altitudes[-1]
        for text, unit in (("280", "g"), ("0,28", "kg")):
            with self.subTest(unit=unit):
                rocket = build_with("dry_mass_kg", text, unit)
                self.assertAlmostEqual(rocket.dry_mass_kg, 0.28, places=12)
                self.assertAlmostEqual(simulate_water(rocket).altitudes[-1], expected, places=6)

    def test_unit_change_keeps_exact_value(self):
        """Cambiar de unidad redondea el texto, pero no el valor."""
        cases = (
            ("gauge_pressure_bar", "psi", "90",
             (("bar", "6.20528"), ("kPa", "620.528"), ("psi", "90"))),
            ("nozzle_diameter_m", "mm", "21,5",
             (("cm", "2.15"), ("m", "0.0215"), ("mm", "21.5"))),
            ("dry_mass_kg", "g", "280.1234567", (("kg", "0.280123"), ("g", "280.123"))),
            ("length_m", "cm", "62.1234567",
             (("m", "0.621235"), ("mm", "621.235"), ("cm", "62.1235"))),
        )
        for name, start, text, steps in cases:
            unit_input = UnitInput(FIELDS_BY_NAME[name])
            unit_input.unit = start
            exact = unit_input.read(text)
            for unit, expected in steps:
                with self.subTest(name, unit=unit):
                    text = unit_input.change_unit(text, unit)
                    self.assertEqual(text, expected)
                    self.assertEqual(unit_input.read(text), exact)

    def test_every_dimension_has_units(self):
        """Solo los campos sin dimensiones carecen de selector, en ambos modos."""
        self.assertEqual(
            {field.target for field in FIELDS + SOLID_FIELDS if not field.units},
            {"cd", "fin_count"},
        )

    def test_new_units_are_equivalent(self):
        """Cada unidad de volumen, presión atmosférica y densidad da el mismo valor."""
        for name, expected, values in (
            ("bottle_volume_l", 2.5, (("2.5", "L"), ("2500", "mL"))),
            ("water_volume_l", 0.5, (("0.5", "L"), ("500", "mL"))),
            ("ambient_pressure_pa", 101325, (
                ("101325", "Pa"), ("101.325", "kPa"), ("1.01325", "bar"),
                ("14.69594878", "psi"), ("1", "atm"),
            )),
            ("air_density_kg_m3", 1.225, (("1.225", "kg/m³"), ("0.001225", "g/cm³"))),
            ("counterweight_kg", 0.05, (("50", "g"), ("0.05", "kg"))),
        ):
            self.assertEqual(set(FIELDS_BY_NAME[name].units), {unit for _, unit in values})
            for text, unit in values:
                with self.subTest(name, unit=unit):
                    actual = getattr(build_with(name, text, unit), name)
                    self.assertAlmostEqual(actual / expected, 1, places=8)

    def test_edit_after_unit_change(self):
        """Un texto nuevo se interpreta en la unidad actual."""
        unit_input = UnitInput(FIELDS_BY_NAME["gauge_pressure_bar"])
        unit_input.change_unit("1", "kPa")
        self.assertAlmostEqual(unit_input.read("250"), 2.5)

    def test_invalid_text_is_kept_on_unit_change(self):
        """Un texto no válido cambia de unidad sin convertirse."""
        unit_input = UnitInput(FIELDS_BY_NAME["length_m"])
        self.assertEqual(unit_input.change_unit("abc", "mm"), "abc")
        self.assertEqual(unit_input.unit, "mm")

    def test_rejects_invalid_values(self):
        """Rechaza textos no numéricos o no finitos, y valores no positivos."""
        for field in FIELDS:
            if not field.units:
                continue
            texts = ("abc", "nan", "inf") + (() if field.optional else ("",)) + (("0", "-3") if field.positive else ())
            for text in texts:
                for unit in field.units:
                    with self.subTest(field.name, text=text, unit=unit):
                        with self.assertRaisesRegex(ValueError, re.escape(field.label)):
                            build_with(field.name, text, unit)

    def test_positions_can_be_zero(self):
        """La base del agua y la de los alerones pueden coincidir con la del cohete."""
        for name in ("fin_base_m", "water_column_base_m"):
            self.assertEqual(getattr(build_with(name, "0", "mm"), name), 0)

    def test_optional_fields_can_be_empty(self):
        """Un campo opcional vacío vale `None` y sigue vacío al cambiar de unidad."""
        for field in FIELDS:
            if field.optional:
                self.assertIsNone(getattr(build_with(field.name, " ", field.unit), field.name))
        unit_input = UnitInput(FIELDS_BY_NAME["nose_length_m"])
        self.assertEqual(unit_input.change_unit("", "mm"), "")
        self.assertIsNone(unit_input.read(""))

    def test_counterweight_is_in_grams(self):
        """El contrapeso empieza en cero y se escribe en gramos."""
        self.assertEqual(WaterRocket().counterweight_kg, 0)
        self.assertAlmostEqual(build_with("counterweight_kg", "50", "g").counterweight_kg, 0.05)

    def test_overloaded_messages(self):
        """La sobrecarga se advierte antes y se explica después de simular."""
        for text, kind, warning, message in (
            ("0.9", "info", None, "permite el despegue"),
            ("1.5", "warning", "menos de 1.32 L", "no despega"),
        ):
            with self.subTest(text):
                rocket = build_with("water_volume_l", text, "L")
                if warning is None:
                    self.assertIsNone(get_weight_warning(rocket))
                else:
                    self.assertIn(warning, get_weight_warning(rocket))
                actual_kind, actual = get_flight_message(simulate_water(rocket))
                self.assertEqual(actual_kind, kind)
                self.assertIn(message, actual)


if __name__ == "__main__":
    unittest.main()
