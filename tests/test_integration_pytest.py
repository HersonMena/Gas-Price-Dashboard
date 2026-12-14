from unittest.mock import MagicMock, patch
import pandas as pd
import pytest
import requests

import app


@pytest.mark.integration
class TestProcesamientoExcelSintetico:
    """Pruebas de ingesta y limpieza estructural sobre el Excel combinado de RECOPE."""

    def test_procesar_hoja_excel_ignora_pescadores_y_extrae_productos(self, df_excel_crudo):
        registros = app.procesar_hoja_excel(df_excel_crudo)

        # Mínimo 9 registros base (3 fechas x 3 principales), pudiendo ser mayor si incluye otros combustibles válidos
        assert len(registros) >= 9

        productos_extraidos = {r["producto"] for r in registros}

        productos_base = {"Gasolina Súper", "Gasolina Regular", "Diésel 50"}
        productos_permitidos = productos_base | {"Queroseno", "Jet A-1", "Jet A", "Av-Gas"}

        # Verifica que estén los 3 combustibles principales y que todos los extraídos sean válidos
        assert productos_base.issubset(productos_extraidos)
        assert productos_extraidos.issubset(productos_permitidos)

        # Verifica que la columna PRECIOS PESCADORES haya sido ignorada
        assert all("pescador" not in p.lower() for p in productos_extraidos)

    def test_procesar_hoja_excel_desglose_fiscal_y_margen(self, df_excel_crudo):
        registros = app.procesar_hoja_excel(df_excel_crudo)
        df = pd.DataFrame(registros)

        reg_super_2026 = df[
            (df["producto"] == "Gasolina Súper")
            & (df["fecha"] == pd.Timestamp("2026-11-03"))
        ].iloc[0]

        assert reg_super_2026["precio_sin_impuesto"] == 340.00
        assert reg_super_2026["impuesto_unico"] == 260.00
        assert reg_super_2026["precio_total"] == 635.00
        # Margen = 635.00 - 340.00 - 260.00 = 35.00
        assert reg_super_2026["margen_comercializacion"] == 35.00

    def test_procesar_hoja_excel_vacio_o_sin_columna_fecha(self):
        assert app.procesar_hoja_excel(pd.DataFrame()) == []

        df_sin_fecha = pd.DataFrame([["ColA", "ColB"]] * 5)
        assert app.procesar_hoja_excel(df_sin_fecha) == []


@pytest.mark.integration
class TestMocksRedApiYExcel:
    """Pruebas de red simuladas con unittest.mock para API vigente y Excel histórico."""

    @pytest.fixture(autouse=True)
    def limpiar_cache_streamlit(self):
        app.obtener_precios_vigentes_api.clear()
        yield
        app.obtener_precios_vigentes_api.clear()

    @patch("app.requests.get")
    def test_obtener_precios_vigentes_api_200_ok(self, mock_get, mock_api_recope_payload):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = mock_api_recope_payload
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        df, msg, ok = app.obtener_precios_vigentes_api()

        assert ok is True
        assert "15/11/2026" in msg
        assert len(df) == 3
        super_row = df[df["producto"] == "Gasolina Súper"].iloc[0]
        assert super_row["precio_total"] == 645.00
        assert super_row["margen_comercializacion"] == 35.00

    @patch("app.requests.get")
    def test_obtener_precios_vigentes_api_timeout(self, mock_get):
        mock_get.side_effect = requests.exceptions.Timeout("Read timed out")

        df, msg, ok = app.obtener_precios_vigentes_api()

        assert ok is False
        assert df.empty
        assert "Tiempo de espera agotado" in msg

    @patch("app.requests.get")
    def test_obtener_precios_vigentes_api_http_503(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 503
        http_err = requests.exceptions.HTTPError("503 Service Unavailable", response=mock_resp)
        mock_resp.raise_for_status.side_effect = http_err
        mock_get.return_value = mock_resp

        df, msg, ok = app.obtener_precios_vigentes_api()

        assert ok is False
        assert df.empty
        assert "Error HTTP 503" in msg

    @patch("app.requests.get")
    def test_cargar_excel_historico_recope_200_ok(self, mock_get, excel_recope_bytes):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = excel_recope_bytes
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        df_hist, msg, ok = app.cargar_excel_historico_recope()

        assert ok is True
        assert len(df_hist) == 9
        assert "3 fechas de cambio" in msg
        assert "12/01/1994 al 03/11/2026" in msg

    @patch("app.requests.get")
    def test_cargar_excel_historico_recope_timeout(self, mock_get):
        mock_get.side_effect = requests.exceptions.Timeout("Connection timed out")

        df_hist, msg, ok = app.cargar_excel_historico_recope()

        assert ok is False
        assert df_hist.empty
        assert "Tiempo de espera agotado" in msg

    @patch("app.requests.get")
    def test_cargar_excel_historico_recope_http_503(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 503
        http_err = requests.exceptions.HTTPError("503 Service Unavailable", response=mock_resp)
        mock_resp.raise_for_status.side_effect = http_err
        mock_get.return_value = mock_resp

        df_hist, msg, ok = app.cargar_excel_historico_recope()

        assert ok is False
        assert df_hist.empty
        assert "Error HTTP 503" in msg

    def test_construir_resumen_kpi_calcula_deltas_correctamente(self):
        df_api = pd.DataFrame(
            [
                {
                    "producto": "Gasolina Súper",
                    "fecha": pd.Timestamp("2026-11-15"),
                    "precio_total": 645.0,
                    "precio_sin_impuesto": 350.0,
                    "impuesto_unico": 260.0,
                    "margen_comercializacion": 35.0,
                }
            ]
        )
        df_hist = pd.DataFrame(
            [
                {
                    "producto": "Gasolina Súper",
                    "fecha": pd.Timestamp("2026-11-03"),
                    "precio_total": 635.0,
                    "precio_sin_impuesto": 340.0,
                    "impuesto_unico": 260.0,
                    "margen_comercializacion": 35.0,
                },
                {
                    "producto": "Gasolina Súper",
                    "fecha": pd.Timestamp("2026-11-15"),
                    "precio_total": 645.0,
                    "precio_sin_impuesto": 350.0,
                    "impuesto_unico": 260.0,
                    "margen_comercializacion": 35.0,
                },
            ]
        )

        resumen = app.construir_resumen_kpi(df_api, df_hist)
        fila = resumen.iloc[0]

        assert fila["precio_vigente"] == 645.0
        assert fila["precio_previo"] == 635.0
        assert fila["delta_colones"] == 10.0
        assert fila["delta_pct"] == round((10.0 / 635.0) * 100, 2)