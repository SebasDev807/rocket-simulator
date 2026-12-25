"""Pruebas de lectura y validación de curvas de empuje."""

import tempfile
import unittest
from pathlib import Path

from propulsion.thrust_csv import read_thrust_curve


class ReadThrustCurveTest(unittest.TestCase):
    """Comprueba los formatos aceptados y rechazados del CSV."""

    def read(self, text, encoding="utf-8"):
        """Escribe `text` en un CSV temporal y devuelve la curva leída."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "curve.csv"
            path.write_text(text, encoding=encoding)
            return read_thrust_curve(path)

    def test_accepts_both_headers(self):
        """Acepta encabezados en inglés y en español, también con BOM."""
        for header in ("time_s,thrust_n", "tiempo_s,empuje_n"):
            for encoding in ("utf-8", "utf-8-sig"):
                with self.subTest(header=header, encoding=encoding):
                    times, thrust = self.read(f"{header}\n0,5\n\n1,0\n", encoding)
                    self.assertEqual(times.tolist(), [0, 1])
                    self.assertEqual(thrust.tolist(), [5, 0])

    def test_rejects_invalid_content(self):
        """Rechaza cada incumplimiento del formato con su mensaje."""
        header = "time_s,thrust_n\n"
        cases = {
            "encabezado": ("t,f\n0,5\n1,0\n", "encabezado"),
            "una muestra": (header + "0,0\n", "dos muestras"),
            "tres columnas": (header + "0,5,1\n1,0,1\n", "dos números"),
            "texto": (header + "0,abc\n1,0\n", "dos números"),
            "filas desiguales": (header + "0,5\n1\n", "dos números"),
            "no finito": (header + "0,nan\n1,0\n", "dos números"),
            "inicio distinto de cero": (header + "0.1,5\n1,0\n", "empezar en cero"),
            "tiempo repetido": (header + "0,5\n1,3\n1,0\n", "crecientes"),
            "empuje negativo": (header + "0,5\n1,-1\n2,0\n", "no negativo"),
            "final con empuje": (header + "0,5\n1,2\n", "terminar en cero"),
        }
        for name, (text, message) in cases.items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, message):
                self.read(text)

    def test_rejects_other_encodings(self):
        """Explica en español que el archivo no es texto UTF-8."""
        with self.assertRaisesRegex(ValueError, "UTF-8"):
            self.read("año,empuje\n0,5\n", "latin-1")

    def test_missing_file(self):
        """Propaga el error del sistema si el archivo no existe."""
        with self.assertRaises(OSError):
            read_thrust_curve("no_existe.csv")


if __name__ == "__main__":
    unittest.main()
