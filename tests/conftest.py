import io
import openpyxl
import pandas as pd
import pytest


@pytest.fixture
def excel_recope_bytes() -> bytes:
    """
    Genera un libro Excel (.xlsx) en memoria con openpyxl replicando la estructura
    real de encabezados combinados de 3 niveles de RECOPE:
      - Fila 1: Título del reporte
      - Fila 2 (idx_header): Fecha | Gasolina Súper (cols B:D) | Gasolina Regular (cols E:G) | Diésel 50 (cols H:J) | PRECIOS PESCADORES (cols K:L)
      - Fila 3 (sub1): Sub-encabezados nivel 1 (Plantel, Impuesto, Consumidor)
      - Fila 4 (sub2): Sub-encabezados nivel 2 (Único, Final)
      - Filas 5+: Registros históricos con distintos formatos de fecha y moneda
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Histórico 1994-2026"

    # Fila 1: Banner superior antes del encabezado real
    ws["A1"] = "REFINADORA COSTARRICENSE DE PETRÓLEO - SERIE HISTÓRICA DE PRECIOS"

    # Fila 2 (idx_header = 1 en DataFrame 0-indexed): Nombres de productos en celdas combinadas
    ws["A2"] = "Fecha"
    ws["B2"] = "Gasolina Súper"
    ws.merge_cells("B2:D2")

    ws["E2"] = "Gasolina Regular"
    ws.merge_cells("E2:G2")

    ws["H2"] = "Diésel 50"
    ws.merge_cells("H2:J2")

    ws["K2"] = "PRECIOS PESCADORES"
    ws.merge_cells("K2:L2")

    # Filas 3 y 4: Sub-encabezados de componentes tarifarios
    subheaders_r3 = [
        "",
        "Precio Plantel", "Impuesto", "Precio Consumidor",
        "Precio Plantel", "Impuesto", "Precio Consumidor",
        "Precio Plantel", "Impuesto", "Precio Consumidor",
        "Precio Plantel", "Precio Consumidor",
    ]
    subheaders_r4 = [
        "",
        "Sin Impuesto", "Único", "Final (₡/L)",
        "Sin Impuesto", "Único", "Final (₡/L)",
        "Sin Impuesto", "Único", "Final (₡/L)",
        "Exonerado", "Final Pescadores",
    ]
    ws.append(subheaders_r3)
    ws.append(subheaders_r4)

    # Filas 5+: Datos históricos
    filas_datos = [
        [
            "12 DE ENERO 1994",
            "₡ 38,50", "₡ 12,00", "₡ 55,00",
            "₡ 36,00", "₡ 11,50", "₡ 52,00",
            "₡ 30,00", "₡ 8,00", "₡ 42,00",
            "₡ 25,00", "₡ 28,00",
        ],
        [
            "29-MAR-2019",
            410.00, 255.00, 695.00,
            395.00, 244.00, 669.00,
            380.00, 144.00, 554.00,
            350.00, 380.00,
        ],
        [
            "03 DE NOVIEMBRE DEL 2026",
            "₡ 340.00", "₡ 260.00", "₡ 635.00",
            "₡ 325.00", "₡ 248.00", "₡ 608.00",
            "₡ 310.00", "₡ 148.00", "₡ 493.00",
            "₡ 290.00", "₡ 310.00",
        ],
    ]
    for fila in filas_datos:
        ws.append(fila)

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


@pytest.fixture
def df_excel_crudo(excel_recope_bytes: bytes) -> pd.DataFrame:
    """Lee el Excel sintético en memoria sin encabezados tal como lo hace app.py."""
    return pd.read_excel(
        io.BytesIO(excel_recope_bytes),
        sheet_name="Histórico 1994-2026",
        header=None,
        engine="openpyxl",
    )


@pytest.fixture
def mock_api_recope_payload() -> list[dict]:
    """Payload JSON simulado del endpoint oficial de tarifas vigentes de RECOPE."""
    return [
        {
            "nomprod": "GASOLINA SUPER",
            "preciototal": "645.00",
            "impuesto": "260.00",
            "preciosinimp": "350.00",
            "fecha": "15/11/2026",
        },
        {
            "nomprod": "GASOLINA REGULAR",
            "preciototal": "618.00",
            "impuesto": "248.00",
            "preciosinimp": "335.00",
            "fecha": "15/11/2026",
        },
        {
            "nomprod": "DIESEL 50",
            "preciototal": "502.00",
            "impuesto": "148.00",
            "preciosinimp": "319.00",
            "fecha": "15/11/2026",
        },
    ]