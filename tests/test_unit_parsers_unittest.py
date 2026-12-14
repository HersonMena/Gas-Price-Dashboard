import unittest
from datetime import datetime
import numpy as np
import pandas as pd

from app import (
    limpiar_numero,
    normalizar_nombre_producto,
    parsear_fecha_recope,
)


class TestUnitParsersUnittest(unittest.TestCase):
    """Suite 1: Pruebas unitarias de limpieza, normalización y fechas históricas de RECOPE."""

    def test_parsear_fecha_recope_formatos_historicos_espanol(self):
        casos = [
            ("12 DE ENERO 1994", pd.Timestamp("1994-01-12")),
            ("03 DE NOVIEMBRE DEL 2026", pd.Timestamp("2026-11-03")),
            ("29 DE MARZO 2019", pd.Timestamp("2019-03-29")),
            ("29-MAR-2019", pd.Timestamp("2019-03-29")),
            ("15 ABRIL 2019", pd.Timestamp("2019-04-15")),
            ("03-NOV-2026", pd.Timestamp("2026-11-03")),
            ("18 DE SETIEMBRE 2021", pd.Timestamp("2021-09-18")),
            ("22 DE SEPTIEMBRE DEL 2022", pd.Timestamp("2022-09-22")),
            ("05 DE DICIEMBRE 2020 (Nota al pie)*", pd.Timestamp("2020-12-05")),
            ("10-ENE-98", pd.Timestamp("1998-01-10")),
            ("01-FEB-25", pd.Timestamp("2025-02-01")),
        ]
        for entrada, esperado in casos:
            with self.subTest(entrada=entrada):
                resultado = parsear_fecha_recope(entrada)
                self.assertEqual(resultado, esperado)

    def test_parsear_fecha_recope_seriales_excel_y_objetos_fecha(self):
        # 34346 en serial Excel (origen 1899-12-30) corresponde a 1994-01-12
        # 46329 en serial Excel corresponde a 2026-11-03
        casos = [
            (34346, pd.Timestamp("1994-01-12")),
            (46329.0, pd.Timestamp("2026-11-03")),
            ("46329", pd.Timestamp("2026-11-03")),
            ("46329.5", pd.Timestamp("2026-11-03")),
            (datetime(2026, 11, 3, 14, 30), pd.Timestamp("2026-11-03")),
            (pd.Timestamp("2026-11-03 08:15:00"), pd.Timestamp("2026-11-03")),
            ("2026-11-03", pd.Timestamp("2026-11-03")),
            ("03/11/2026", pd.Timestamp("2026-11-03")),
        ]
        for entrada, esperado in casos:
            with self.subTest(entrada=entrada):
                resultado = parsear_fecha_recope(entrada)
                self.assertEqual(resultado, esperado)

    def test_parsear_fecha_recope_valores_nulos_e_invalidos(self):
        casos_nulos = [
            None,
            np.nan,
            pd.NaT,
            "",
            "   ",
            "nan",
            "NaT",
            "None",
            "FECHA INVALIDA",
            99999,  # Fuera de rango 30000..60000
            1500,   # Fuera de rango 30000..60000
            True,   # Booleano debe descartarse
        ]
        for entrada in casos_nulos:
            with self.subTest(entrada=entrada):
                resultado = parsear_fecha_recope(entrada)
                self.assertTrue(pd.isna(resultado))

    def test_normalizar_nombre_producto(self):
        casos = [
            ("GASOLINA SUPER", "Gasolina Súper"),
            ("Gasolina Súper 95", "Gasolina Súper"),
            ("gasolina 95 octanos", "Gasolina Súper"),
            ("GASOLINA REGULAR", "Gasolina Regular"),
            ("Gasolina Plus 91", "Gasolina Regular"),
            ("DIESEL 50", "Diésel 50"),
            ("Diésel Automotriz", "Diésel 50"),
            ("DIESEL PESADO", "Diesel Pesado"),
            ("DIESEL MARINO", "Diesel Marino"),
            ("QUEROSENO", "Queroseno"),
            ("Kerosene", "Queroseno"),
            ("JET A-1", "Jet A-1"),
            ("Jet A1", "Jet A-1"),
            ("AV-GAS", "Av-Gas"),
            ("avgas 100ll", "Av-Gas"),
            ("GLP", "Gas Licuado de Petróleo (GLP)"),
            ("Gas Licuado", "Gas Licuado de Petróleo (GLP)"),
            ("bunker c", "Bunker C"),
            (None, "Otro"),
            (123, "Otro"),
        ]
        for entrada, esperado in casos:
            with self.subTest(entrada=entrada):
                self.assertEqual(normalizar_nombre_producto(entrada), esperado)

    def test_limpiar_numero(self):
        casos_validos = [
            ("₡612.00", 612.0),
            ("₡ 612,50 ", 612.5),
            ("CRC 590.25", 590.25),
            ("  ₡  1234,75  ", 1234.75),
            (615, 615.0),
            (580.45, 580.45),
        ]
        for entrada, esperado in casos_validos:
            with self.subTest(entrada=entrada):
                self.assertAlmostEqual(limpiar_numero(entrada), esperado, places=2)

        casos_nan = [None, np.nan, "", "₡---", "N/A", "sin dato"]
        for entrada in casos_nan:
            with self.subTest(entrada=entrada):
                self.assertTrue(np.isnan(limpiar_numero(entrada)))


if __name__ == "__main__":
    unittest.main()