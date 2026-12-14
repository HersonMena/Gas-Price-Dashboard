import io
import re
from datetime import datetime
import numpy as np
import pandas as pd
import plotly.express as px
import requests
import streamlit as st

# ==============================================================================
# CONFIGURACIÓN DE PÁGINA (RNF-01)
# ==============================================================================
st.set_page_config(
    page_title="Monitor de Precios RECOPE | Costa Rica",
    page_icon="⛽",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.5rem; padding-bottom: 2rem; }
    div[data-testid="metric-container"] {
        background-color: #f8f9fa;
        border: 1px solid #e0e4e8;
        padding: 15px 20px;
        border-radius: 10px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.04);
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# FUENTES DE DATOS OFICIALES (RF-01)
# ==============================================================================
API_VIGENTE_URL = "https://api.recope.go.cr/ventas/precio/consumidor"

SHEET_ID = "1kdD53LyvRKK01IV4yDcsl-B-PYxq4JqssvQClPJe5oA"
EXCEL_HISTORICO_URL = (
    f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=xlsx"
)

PRODUCTOS_PRINCIPALES = [
    "Gasolina Súper",
    "Gasolina Regular",
    "Diésel 50",
    "Queroseno",
    "Jet A-1",
    "Av-Gas",
]

COLORES_PRODUCTO = {
    "Gasolina Súper": "#D90429",
    "Gasolina Regular": "#EF8354",
    "Diésel 50": "#2B2D42",
    "Queroseno": "#6C757D",
    "Jet A-1": "#0077B6",
    "Av-Gas": "#2B9348",
}

MESES_ES = {
    "enero": 1, "ene": 1,
    "febrero": 2, "feb": 2,
    "marzo": 3, "mar": 3,
    "abril": 4, "abr": 4,
    "mayo": 5, "may": 5,
    "junio": 6, "jun": 6,
    "julio": 7, "jul": 7,
    "agosto": 8, "ago": 8,
    "setiembre": 9, "septiembre": 9, "set": 9, "sep": 9,
    "octubre": 10, "oct": 10,
    "noviembre": 11, "nov": 11,
    "diciembre": 12, "dic": 12,
}


# ==============================================================================
# FUNCIONES DE LIMPIEZA Y PARSEO ROBUSTO DE FECHAS
# ==============================================================================
def normalizar_nombre_producto(nombre: str) -> str:
    if not isinstance(nombre, str):
        return "Otro"
    n = nombre.lower().strip()
    if "super" in n or "súper" in n or "95" in n:
        return "Gasolina Súper"
    if "regular" in n or "plus" in n or "91" in n:
        return "Gasolina Regular"
    if "diesel" in n or "diésel" in n:
        if "pesado" not in n and "marino" not in n:
            return "Diésel 50"
    if "queroseno" in n or "kerosene" in n:
        return "Queroseno"
    if "jet a-1" in n or "jet a1" in n:
        return "Jet A-1"
    if "av-gas" in n or "avgas" in n:
        return "Av-Gas"
    if "glp" in n or "licuado" in n:
        return "Gas Licuado de Petróleo (GLP)"
    return nombre.strip().title()


def limpiar_numero(valor) -> float:
    if pd.isna(valor):
        return np.nan
    if isinstance(valor, (int, float)):
        return float(valor)
    limpio = (
        str(valor)
        .replace("₡", "")
        .replace("CRC", "")
        .replace(" ", "")
        .replace(",", ".")
        .strip()
    )
    try:
        return float(limpio)
    except ValueError:
        return np.nan


def parsear_fecha_recope(valor) -> pd.Timestamp:
    """
    Parser universal para todas las variantes de fecha del Excel de RECOPE:
    - '12 DE ENERO 1994'
    - '29 DE MARZO 2019'
    - '03 DE NOVIEMBRE DEL 2026'
    - Fechas seriales de Excel y formatos DD/MM/YYYY o ISO.
    """
    if pd.isna(valor):
        return pd.NaT

    if isinstance(valor, (datetime, pd.Timestamp)):
        return pd.Timestamp(valor).normalize()

    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if 30000 <= valor <= 60000:
            try:
                return pd.to_datetime(valor, unit="D", origin="1899-12-30").normalize()
            except Exception:
                return pd.NaT
        return pd.NaT

    texto = str(valor).strip().lower()
    # Eliminar notas al pie entre paréntesis o asteriscos y normalizar espacios múltiples
    texto = re.sub(r"\(.*?\)|\*+", "", texto)
    texto = re.sub(r"\s+", " ", texto).strip()

    if not texto or texto in ("nan", "nat", "none"):
        return pd.NaT

    if re.fullmatch(r"\d{5}(\.\d+)?", texto):
        num = float(texto)
        if 30000 <= num <= 60000:
            return pd.to_datetime(num, unit="D", origin="1899-12-30").normalize()

    # Soporta: "12 DE ENERO 1994", "03 DE NOVIEMBRE DEL 2026", "15 ABRIL 2019", "03-NOV-2026"
    match_es = re.search(
        r"(\d{1,2})[\s\-/]+(?:de[\s\-/]+)?([a-záéíóú]+)[\s\-/,]+(?:del?[\s\-/]+)?(\d{2,4})",
        texto,
    )
    if match_es:
        dia = int(match_es.group(1))
        mes_txt = match_es.group(2).strip(".")
        anio = int(match_es.group(3))
        if anio < 100:
            anio += 2000 if anio < 50 else 1900
        mes = MESES_ES.get(mes_txt)
        if mes:
            try:
                return pd.Timestamp(year=anio, month=mes, day=dia)
            except ValueError:
                pass

    if re.match(r"^\d{4}[\-/]\d{1,2}[\-/]\d{1,2}", texto):
        dt = pd.to_datetime(texto, format="ISO8601", errors="coerce")
        if pd.notna(dt):
            return dt.normalize()

    dt = pd.to_datetime(texto, dayfirst=True, errors="coerce")
    return dt.normalize() if pd.notna(dt) else pd.NaT


# ==============================================================================
# 1. EXTRACCIÓN COMPLETA DEL EXCEL HISTÓRICO EN LÍNEA (SIN CACHÉ)
# ==============================================================================
def procesar_hoja_excel(df_raw: pd.DataFrame) -> list[dict]:
    """Extrae todos los registros históricos de una hoja del Excel de RECOPE."""
    if df_raw.empty or df_raw.shape[0] < 4:
        return []

    idx_header = None
    for idx in range(min(15, len(df_raw))):
        celda_a = str(df_raw.iloc[idx, 0]).strip().lower()
        if "fecha" in celda_a:
            idx_header = idx
            break

    if idx_header is None:
        return []

    fila_productos = df_raw.iloc[idx_header].ffill()
    fila_sub1 = (
        df_raw.iloc[idx_header + 1].fillna("").astype(str)
        if idx_header + 1 < len(df_raw)
        else pd.Series([""] * df_raw.shape[1])
    )
    fila_sub2 = (
        df_raw.iloc[idx_header + 2].fillna("").astype(str)
        if idx_header + 2 < len(df_raw)
        else pd.Series([""] * df_raw.shape[1])
    )

    mapa_columnas: dict[str, dict[str, int]] = {}
    for col_idx in range(1, df_raw.shape[1]):
        prod_raw = str(fila_productos.iloc[col_idx]).strip()
        if (
            not prod_raw
            or "pesquer" in prod_raw.lower()
            or "pescador" in prod_raw.lower()
            or prod_raw.lower() == "nan"
        ):
            continue

        prod_norm = normalizar_nombre_producto(prod_raw)
        sub_completo = f"{fila_sub1.iloc[col_idx]} {fila_sub2.iloc[col_idx]}".lower()

        if prod_norm not in mapa_columnas:
            mapa_columnas[prod_norm] = {}

        if "plantel" in sub_completo:
            mapa_columnas[prod_norm]["plantel"] = col_idx
        elif "impuesto" in sub_completo or "unico" in sub_completo:
            mapa_columnas[prod_norm]["impuesto"] = col_idx
        elif "cons" in sub_completo or "final" in sub_completo:
            mapa_columnas[prod_norm]["final"] = col_idx

    df_datos = df_raw.iloc[idx_header + 3 :].copy()
    df_datos["fecha_parsed"] = df_datos.iloc[:, 0].apply(parsear_fecha_recope)
    df_datos = df_datos.dropna(subset=["fecha_parsed"])

    registros = []
    for _, fila in df_datos.iterrows():
        fecha_val = fila["fecha_parsed"]
        for prod_norm, cols_idx in mapa_columnas.items():
            col_final = cols_idx.get("final")
            if col_final is None:
                continue

            p_final = limpiar_numero(fila.iloc[col_final])
            if pd.isna(p_final) or p_final <= 0:
                continue

            col_plantel = cols_idx.get("plantel")
            col_imp = cols_idx.get("impuesto")

            p_plantel = (
                limpiar_numero(fila.iloc[col_plantel]) if col_plantel is not None else np.nan
            )
            p_imp = (
                limpiar_numero(fila.iloc[col_imp]) if col_imp is not None else np.nan
            )

            if pd.notna(p_plantel) and pd.notna(p_imp):
                margen = round(max(0.0, p_final - p_plantel - p_imp), 2)
            else:
                p_plantel = p_final if pd.isna(p_plantel) else p_plantel
                p_imp = 0.0 if pd.isna(p_imp) else p_imp
                margen = 0.0

            registros.append(
                {
                    "fecha": fecha_val,
                    "producto": prod_norm,
                    "precio_sin_impuesto": round(float(p_plantel), 2),
                    "impuesto_unico": round(float(p_imp), 2),
                    "margen_comercializacion": margen,
                    "precio_total": round(float(p_final), 2),
                }
            )
    return registros


def cargar_excel_historico_recope() -> tuple[pd.DataFrame, str, bool]:
    """
    Descarga el Excel completo de RECOPE cada vez que se ejecuta la app
    y recorre todas sus pestañas para recuperar hasta el último registro disponible.
    """
    headers = {"User-Agent": "MonitorPreciosRECOPE-Streamlit/5.0"}
    try:
        resp = requests.get(EXCEL_HISTORICO_URL, headers=headers, timeout=25)
        resp.raise_for_status()

        # Leer todas las hojas del libro de Excel
        todas_las_hojas = pd.read_excel(
            io.BytesIO(resp.content),
            sheet_name=None,
            header=None,
            engine="openpyxl",
        )

        registros_totales = []
        hojas_procesadas = []

        for nombre_hoja, df_hoja in todas_las_hojas.items():
            regs = procesar_hoja_excel(df_hoja)
            if regs:
                registros_totales.extend(regs)
                hojas_procesadas.append(f"{nombre_hoja} ({len(regs):,})")

        if not registros_totales:
            return pd.DataFrame(), "No se encontraron registros válidos en las hojas del Excel.", False

        df_hist = (
            pd.DataFrame(registros_totales)
            .sort_values(["fecha", "producto"])
            .drop_duplicates(subset=["producto", "fecha"], keep="last")
            .reset_index(drop=True)
        )

        n_fechas_unicas = df_hist["fecha"].nunique()
        f_min = df_hist["fecha"].min().strftime("%d/%m/%Y")
        f_max = df_hist["fecha"].max().strftime("%d/%m/%Y")
        msg = (
            f"Excel procesado: **{n_fechas_unicas} fechas de cambio** "
            f"(**{len(df_hist):,} registros** producto-fecha, del {f_min} al {f_max})."
        )
        return df_hist, msg, True

    except requests.exceptions.Timeout:
        return pd.DataFrame(), "Tiempo de espera agotado al descargar el Excel de Google Sheets.", False
    except requests.exceptions.HTTPError as e:
        return pd.DataFrame(), f"Error HTTP {e.response.status_code} al descargar el Excel.", False
    except Exception as e:
        return pd.DataFrame(), f"Error procesando el archivo Excel: {str(e)}", False


# ==============================================================================
# 2. EXTRACCIÓN DE PRECIOS VIGENTES DESDE LA API DE RECOPE (CACHÉ 15 MIN)
# ==============================================================================
@st.cache_data(ttl=900, show_spinner=False)
def obtener_precios_vigentes_api() -> tuple[pd.DataFrame, str, bool]:
    """
    Consulta exclusivamente https://api.recope.go.cr/ventas/precio/consumidor
    para obtener el precio vigente actual de los combustibles.
    """
    headers = {
        "User-Agent": "MonitorPreciosRECOPE-Streamlit/5.0",
        "Accept": "application/json",
    }
    try:
        resp = requests.get(API_VIGENTE_URL, headers=headers, timeout=10)
        resp.raise_for_status()
        payload = resp.json()

        if isinstance(payload, list):
            datos = payload
        elif isinstance(payload, dict):
            datos = payload.get("data") or payload.get("precios") or []
        else:
            datos = []

        if not datos:
            return pd.DataFrame(), "La API vigente respondió sin registros.", False

        df_raw = pd.DataFrame(datos)
        cols = {c.lower().strip(): c for c in df_raw.columns}

        col_prod = next(
            (cols[k] for k in cols if any(x in k for x in ["nomprod", "producto", "combustible", "nombre"])),
            None,
        )
        col_precio = next(
            (cols[k] for k in cols if any(x in k for x in ["preciototal", "precio_total", "precio", "tarifa"])),
            None,
        )
        col_fecha = next(
            (cols[k] for k in cols if any(x in k for x in ["fecha", "vigencia", "fec", "date"])),
            None,
        )
        col_imp = next(
            (cols[k] for k in cols if any(x in k for x in ["impuesto", "imp_unico"])),
            None,
        )
        col_sin_imp = next(
            (cols[k] for k in cols if any(x in k for x in ["sinimp", "sin_imp", "plantel", "base"])),
            None,
        )

        if not col_prod or not col_precio:
            return pd.DataFrame(), "Esquema JSON de la API vigente no reconocido.", False

        df = pd.DataFrame()
        df["producto"] = df_raw[col_prod].apply(normalizar_nombre_producto)
        df["precio_total"] = df_raw[col_precio].apply(limpiar_numero)

        if col_fecha:
            df["fecha"] = df_raw[col_fecha].apply(parsear_fecha_recope)
            df["fecha"] = df["fecha"].fillna(pd.Timestamp.today().normalize())
        else:
            df["fecha"] = pd.Timestamp.today().normalize()

        df["impuesto_unico"] = (
            df_raw[col_imp].apply(limpiar_numero).fillna(0.0) if col_imp else 0.0
        )
        df["precio_sin_impuesto"] = (
            df_raw[col_sin_imp].apply(limpiar_numero)
            if col_sin_imp
            else (df["precio_total"] - df["impuesto_unico"]).clip(lower=0)
        )
        df["margen_comercializacion"] = (
            df["precio_total"] - df["precio_sin_impuesto"] - df["impuesto_unico"]
        ).clip(lower=0)

        df = df.dropna(subset=["producto", "precio_total", "fecha"])
        df = df[df["precio_total"] > 0].drop_duplicates(subset=["producto"], keep="last")

        fecha_vig_str = df["fecha"].max().strftime("%d/%m/%Y")
        return (
            df.reset_index(drop=True),
            f"API vigente conectada ({API_VIGENTE_URL}) · Vigencia: {fecha_vig_str}",
            True,
        )

    except requests.exceptions.Timeout:
        return pd.DataFrame(), "Tiempo de espera agotado al consultar la API vigente de RECOPE.", False
    except requests.exceptions.HTTPError as e:
        return pd.DataFrame(), f"Error HTTP {e.response.status_code} en la API vigente.", False
    except requests.exceptions.ConnectionError:
        return pd.DataFrame(), "No se pudo conectar con api.recope.go.cr.", False
    except Exception as e:
        return pd.DataFrame(), f"Error inesperado en API vigente: {str(e)}", False


# ==============================================================================
# CAPA DE ANALÍTICA Y CONSOLIDACIÓN (PANDAS)
# ==============================================================================
def construir_resumen_kpi(
    df_vigente_api: pd.DataFrame, df_historico: pd.DataFrame
) -> pd.DataFrame:
    productos = []
    if not df_vigente_api.empty:
        productos.extend(df_vigente_api["producto"].tolist())
    if not df_historico.empty:
        productos.extend(df_historico["producto"].unique().tolist())

    productos_unicos = list(dict.fromkeys(productos))
    ordenados = [p for p in PRODUCTOS_PRINCIPALES if p in productos_unicos] + [
        p for p in sorted(productos_unicos) if p not in PRODUCTOS_PRINCIPALES
    ]

    resumen = []
    for prod in ordenados:
        fila_api = (
            df_vigente_api[df_vigente_api["producto"] == prod]
            if not df_vigente_api.empty
            else pd.DataFrame()
        )
        sub_hist = (
            df_historico[df_historico["producto"] == prod].sort_values("fecha")
            if not df_historico.empty
            else pd.DataFrame()
        )

        if not fila_api.empty:
            v = fila_api.iloc[-1]
            precio_vig = float(v["precio_total"])
            fecha_vig = v["fecha"]
            p_sin_imp = float(v["precio_sin_impuesto"])
            imp_unico = float(v["impuesto_unico"])
            margen = float(v["margen_comercializacion"])
        elif not sub_hist.empty:
            v = sub_hist.iloc[-1]
            precio_vig = float(v["precio_total"])
            fecha_vig = v["fecha"]
            p_sin_imp = float(v["precio_sin_impuesto"])
            imp_unico = float(v["impuesto_unico"])
            margen = float(v["margen_comercializacion"])
        else:
            continue

        if not sub_hist.empty:
            anteriores = sub_hist[sub_hist["fecha"] < fecha_vig]
            if not anteriores.empty:
                precio_prev = float(anteriores.iloc[-1]["precio_total"])
            elif len(sub_hist) >= 2:
                precio_prev = float(sub_hist.iloc[-2]["precio_total"])
            else:
                precio_prev = float(sub_hist.iloc[-1]["precio_total"])
        else:
            precio_prev = precio_vig

        delta_colones = round(precio_vig - precio_prev, 2)
        delta_pct = (
            round((delta_colones / precio_prev) * 100, 2) if precio_prev > 0 else 0.0
        )

        resumen.append(
            {
                "producto": prod,
                "fecha_vigencia": fecha_vig.strftime("%d/%m/%Y"),
                "precio_vigente": precio_vig,
                "precio_previo": precio_prev,
                "delta_colones": delta_colones,
                "delta_pct": delta_pct,
                "precio_sin_impuesto": p_sin_imp,
                "impuesto_unico": imp_unico,
                "margen_comercializacion": margen,
            }
        )

    return pd.DataFrame(resumen)


# ==============================================================================
# INTERFAZ DE USUARIO (RF-02 a RF-06)
# ==============================================================================
def main():
    col_titulo, col_accion = st.columns([4, 1])
    with col_titulo:
        st.title("⛽ Monitor de Precios de Combustibles — RECOPE")
        st.caption(
            "Precios vigentes en tiempo real (API RECOPE) + Serie Histórica Completa (Excel RECOPE)"
        )
    with col_accion:
        st.write("")
        if st.button("🔄 Actualizar Todo", use_container_width=True, type="primary"):
            st.cache_data.clear()
            st.rerun()

    # 1. Consultar API vigente (con caché de 15 minutos)
    with st.spinner("Consultando precios vigentes en api.recope.go.cr..."):
        df_vigente_api, msg_api, ok_api = obtener_precios_vigentes_api()

    # 2. Descargar y procesar Excel histórico completo en cada ejecución
    with st.spinner("Descargando y procesando todas las filas del Excel histórico..."):
        df_excel, msg_excel, ok_excel = cargar_excel_historico_recope()

    # Consolidar el Excel histórico con el punto vigente de la API para que
    # la línea de tiempo siempre llegue hasta el último día disponible
    if not df_excel.empty and not df_vigente_api.empty:
        df_historico = (
            pd.concat([df_excel, df_vigente_api], ignore_index=True)
            .sort_values(["fecha", "producto"])
            .drop_duplicates(subset=["producto", "fecha"], keep="last")
            .reset_index(drop=True)
        )
    elif not df_excel.empty:
        df_historico = df_excel
    else:
        df_historico = df_vigente_api

    col_st1, col_st2 = st.columns(2)
    with col_st1:
        if ok_api:
            st.success(f"✅ **Tarifa Vigente:** {msg_api} (Caché 15 min)")
        else:
            st.error(f"⚠️ **API Vigente:** {msg_api}")
    with col_st2:
        if ok_excel:
            st.info(f"📊 **Histórico Excel:** {msg_excel}")
        else:
            st.error(f"⚠️ **Histórico Excel:** {msg_excel}")

    if df_historico.empty:
        st.stop()

    df_resumen = construir_resumen_kpi(df_vigente_api, df_historico)
    todos_los_productos = df_resumen["producto"].tolist()

    # --------------------------------------------------------------------------
    # BARRA LATERAL: FILTROS Y CALCULADORA SIN LÍMITES DE FECHA
    # --------------------------------------------------------------------------
    with st.sidebar:
        st.header("⚙️ Filtros y Herramientas")

        incluir_todos = st.checkbox(
            f"Todos los combustibles ({len(todos_los_productos)} disponibles)",
            value=False,
        )

        if incluir_todos:
            productos_seleccionados = todos_los_productos
        else:
            default_prods = [
                p for p in ["Gasolina Súper", "Gasolina Regular", "Diésel 50"]
                if p in todos_los_productos
            ] or todos_los_productos[:3]

            productos_seleccionados = st.multiselect(
                "Combustibles a visualizar:",
                options=todos_los_productos,
                default=default_prods,
            )
            if not productos_seleccionados:
                productos_seleccionados = default_prods

        st.divider()

        # Rango de fechas abierto hasta el último registro disponible
        fecha_min = df_historico["fecha"].min().date()
        fecha_max = df_historico["fecha"].max().date()

        st.subheader("📅 Rango de Fechas")
        modo_fecha = st.radio(
            "Seleccionar periodo:",
            options=[
                "Todo el histórico disponible",
                "Rango personalizado (Calendario libre)",
                "Últimos 10 años",
                "Últimos 5 años",
                "Últimos 12 meses",
            ],
            index=0,
        )

        if modo_fecha == "Todo el histórico disponible":
            f_ini_sel, f_fin_sel = fecha_min, fecha_max
        elif modo_fecha == "Últimos 10 años":
            f_ini_sel = max(fecha_min, (pd.Timestamp(fecha_max) - pd.DateOffset(years=10)).date())
            f_fin_sel = fecha_max
        elif modo_fecha == "Últimos 5 años":
            f_ini_sel = max(fecha_min, (pd.Timestamp(fecha_max) - pd.DateOffset(years=5)).date())
            f_fin_sel = fecha_max
        elif modo_fecha == "Últimos 12 meses":
            f_ini_sel = max(fecha_min, (pd.Timestamp(fecha_max) - pd.DateOffset(years=1)).date())
            f_fin_sel = fecha_max
        else:
            col_f1, col_f2 = st.columns(2)
            with col_f1:
                f_ini_sel = st.date_input(
                    "Desde:",
                    value=fecha_min,
                    format="DD/MM/YYYY",
                )
            with col_f2:
                f_fin_sel = st.date_input(
                    "Hasta:",
                    value=fecha_max,
                    format="DD/MM/YYYY",
                )
            if f_ini_sel > f_fin_sel:
                st.error("La fecha 'Desde' no puede ser posterior a 'Hasta'.")
                f_ini_sel, f_fin_sel = f_fin_sel, f_ini_sel

        st.caption(
            f"Mostrando: **{f_ini_sel.strftime('%d/%m/%Y')}** al **{f_fin_sel.strftime('%d/%m/%Y')}**"
        )

        st.divider()

        # RF-05: Calculadora de impacto en tanque
        st.subheader("🚗 Calculadora de Llenado")
        opciones_calc = [
            p for p in ["Gasolina Súper", "Gasolina Regular", "Diésel 50"]
            if p in todos_los_productos
        ] or todos_los_productos

        prod_calc = st.selectbox("Combustible:", options=opciones_calc)
        modo_calc = st.radio(
            "Calcular según:",
            options=["Capacidad del tanque (Litros)", "Presupuesto fijo (Colones ₡)"],
        )

        fila_calc = df_resumen[df_resumen["producto"] == prod_calc].iloc[0]
        precio_vig = fila_calc["precio_vigente"]
        precio_prev = fila_calc["precio_previo"]

        if modo_calc == "Capacidad del tanque (Litros)":
            litros = st.number_input(
                "Litros a cargar:", min_value=1.0, max_value=500.0, value=45.0, step=1.0
            )
            costo_actual = litros * precio_vig
            diferencia_llenado = costo_actual - (litros * precio_prev)
            st.metric(
                label=f"Costo llenar {litros:.0f} L hoy",
                value=f"₡{costo_actual:,.2f}",
                delta=f"{diferencia_llenado:+,.2f} ₡ vs ajuste previo",
                delta_color="inverse",
            )
        else:
            monto_crc = st.number_input(
                "Monto a cargar (₡):",
                min_value=1000.0,
                max_value=500000.0,
                value=20000.0,
                step=1000.0,
            )
            litros_hoy = monto_crc / precio_vig
            diff_litros = litros_hoy - (monto_crc / precio_prev)
            st.metric(
                label=f"Litros recibidos por ₡{monto_crc:,.0f}",
                value=f"{litros_hoy:.2f} L",
                delta=f"{diff_litros:+.2f} L vs ajuste previo",
                delta_color="normal",
            )

        st.divider()

        df_filtrado = df_historico[
            (df_historico["producto"].isin(productos_seleccionados))
            & (df_historico["fecha"] >= pd.Timestamp(f_ini_sel))
            & (df_historico["fecha"] <= pd.Timestamp(f_fin_sel))
        ].copy()

        csv_buffer = df_filtrado.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            label=f"📥 Descargar CSV ({len(df_filtrado):,} filas)",
            data=csv_buffer,
            file_name=f"historico_recope_{f_ini_sel}_{f_fin_sel}.csv",
            mime="text/csv",
            use_container_width=True,
        )

    # --------------------------------------------------------------------------
    # SECCIÓN 1: TARJETAS KPI VIGENTES (API RECOPE)
    # --------------------------------------------------------------------------
    st.subheader("📊 Precios Vigentes por Litro (API en Tiempo Real RECOPE)")

    kpis_principales = ["Gasolina Súper", "Gasolina Regular", "Diésel 50"]
    cols_kpi = st.columns(3)

    for idx, nombre_prod in enumerate(kpis_principales):
        fila = df_resumen[df_resumen["producto"] == nombre_prod]
        with cols_kpi[idx]:
            if not fila.empty:
                r = fila.iloc[0]
                st.metric(
                    label=f"{r['producto']} (Vigencia: {r['fecha_vigencia']})",
                    value=f"₡{r['precio_vigente']:,.2f} / L",
                    delta=f"{r['delta_colones']:+,.2f} ₡ ({r['delta_pct']:+.2f}%)",
                    delta_color="inverse",
                )
            else:
                st.metric(label=nombre_prod, value="Sin datos en API")

    st.divider()

    df_resumen_filtrado = df_resumen[df_resumen["producto"].isin(productos_seleccionados)]

    # --------------------------------------------------------------------------
    # SECCIÓN 2: VISUALIZACIONES ANALÍTICAS (RF-04)
    # --------------------------------------------------------------------------
    st.subheader(
        f"1. Evolución Histórica Completa ({f_ini_sel.strftime('%d/%m/%Y')} al {f_fin_sel.strftime('%d/%m/%Y')})"
    )
    if df_filtrado.empty:
        st.info("No hay registros históricos disponibles para los filtros seleccionados.")
    else:
        fig_linea = px.line(
            df_filtrado,
            x="fecha",
            y="precio_total",
            color="producto",
            markers=len(df_filtrado) <= 150,
            color_discrete_map=COLORES_PRODUCTO,
            labels={
                "fecha": "Fecha de Cambio",
                "precio_total": "Precio Consumidor Final (₡/L)",
                "producto": "Combustible",
            },
            hover_data={"precio_total": ":,.2f"},
        )
        fig_linea.update_xaxes(rangeslider_visible=True)
        fig_linea.update_layout(
            hovermode="x unified",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            margin=dict(l=20, r=20, t=40, b=20),
        )
        st.plotly_chart(fig_linea, use_container_width=True)

    col_g2, col_g3 = st.columns(2)

    with col_g2:
        st.subheader("2. Comparativa: Tarifa Vigente (API) vs. Ajuste Previo")
        df_comp = df_resumen_filtrado.melt(
            id_vars=["producto"],
            value_vars=["precio_previo", "precio_vigente"],
            var_name="Estado",
            value_name="Precio",
        )
        df_comp["Estado"] = df_comp["Estado"].map(
            {"precio_previo": "Ajuste Previo (Excel)", "precio_vigente": "Tarifa Vigente (API)"}
        )
        fig_barras_agrup = px.bar(
            df_comp,
            x="producto",
            y="Precio",
            color="Estado",
            barmode="group",
            text_auto=".2f",
            color_discrete_map={
                "Ajuste Previo (Excel)": "#8D99AE",
                "Tarifa Vigente (API)": "#0077B6",
            },
            labels={"producto": "Combustible", "Precio": "Precio (₡/L)"},
        )
        fig_barras_agrup.update_layout(
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            margin=dict(l=20, r=20, t=40, b=20),
        )
        st.plotly_chart(fig_barras_agrup, use_container_width=True)

    with col_g3:
        st.subheader("3. Variación Neta por Ajuste (₡/L y %)")
        df_div = df_resumen_filtrado.sort_values("delta_colones", ascending=True).copy()
        df_div["color_var"] = np.where(
            df_div["delta_colones"] > 0, "Alza (+₡)", "Baja / Estable (-₡)"
        )
        df_div["etiqueta"] = df_div.apply(
            lambda r: f"{r['delta_colones']:+.2f} ₡ ({r['delta_pct']:+.2f}%)", axis=1
        )
        fig_divergente = px.bar(
            df_div,
            x="delta_colones",
            y="producto",
            orientation="h",
            color="color_var",
            text="etiqueta",
            color_discrete_map={
                "Alza (+₡)": "#D90429",
                "Baja / Estable (-₡)": "#2B9348",
            },
            labels={
                "delta_colones": "Variación Neta (₡/L)",
                "producto": "Producto",
                "color_var": "Dirección",
            },
        )
        fig_divergente.add_vline(x=0, line_width=1.5, line_color="#333333")
        fig_divergente.update_traces(textposition="outside")
        fig_divergente.update_layout(
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            margin=dict(l=20, r=40, t=40, b=20),
        )
        st.plotly_chart(fig_divergente, use_container_width=True)

    col_g4, col_g5 = st.columns(2)

    with col_g4:
        st.subheader("4. Estructura Tarifaria Vigente (Desglose Fiscal)")
        df_est = df_resumen_filtrado.melt(
            id_vars=["producto"],
            value_vars=[
                "precio_sin_impuesto",
                "impuesto_unico",
                "margen_comercializacion",
            ],
            var_name="Componente",
            value_name="Colones",
        )
        df_est["Componente"] = df_est["Componente"].map(
            {
                "precio_sin_impuesto": "Precio Plantel (RECOPE)",
                "impuesto_unico": "Impuesto Único",
                "margen_comercializacion": "Margen Comercialización / Flete",
            }
        )
        fig_apilada = px.bar(
            df_est,
            x="producto",
            y="Colones",
            color="Componente",
            barmode="stack",
            text_auto=".1f",
            color_discrete_map={
                "Precio Plantel (RECOPE)": "#2B2D42",
                "Impuesto Único": "#EF233C",
                "Margen Comercialización / Flete": "#FFB703",
            },
            labels={"producto": "Combustible", "Colones": "Composición (₡/L)"},
        )
        fig_apilada.update_layout(
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            margin=dict(l=20, r=20, t=40, b=20),
        )
        st.plotly_chart(fig_apilada, use_container_width=True)

    with col_g5:
        st.subheader("5. Brecha Histórica Real: Gasolina Súper vs. Regular")
        if not df_filtrado.empty:
            df_piv = (
                df_filtrado[
                    df_filtrado["producto"].isin(["Gasolina Súper", "Gasolina Regular"])
                ]
                .pivot(index="fecha", columns="producto", values="precio_total")
                .dropna()
                .reset_index()
            )
            if not df_piv.empty and "Gasolina Súper" in df_piv and "Gasolina Regular" in df_piv:
                df_piv["brecha_colones"] = (
                    df_piv["Gasolina Súper"] - df_piv["Gasolina Regular"]
                )
                brecha_ultima = df_piv["brecha_colones"].iloc[-1]

                fig_area = px.area(
                    df_piv,
                    x="fecha",
                    y="brecha_colones",
                    markers=len(df_piv) <= 100,
                    labels={
                        "fecha": "Fecha de Cambio",
                        "brecha_colones": "Diferencia Súper - Regular (₡/L)",
                    },
                )
                fig_area.update_traces(
                    line_color="#7209B7", fillcolor="rgba(114, 9, 183, 0.2)"
                )
                fig_area.add_annotation(
                    x=df_piv["fecha"].iloc[-1],
                    y=brecha_ultima,
                    text=f"Última brecha: ₡{brecha_ultima:,.2f}/L",
                    showarrow=True,
                    arrowhead=2,
                )
                fig_area.update_layout(margin=dict(l=20, r=20, t=40, b=20))
                st.plotly_chart(fig_area, use_container_width=True)
            else:
                st.info(
                    "Selecciona tanto Gasolina Súper como Gasolina Regular para visualizar su brecha histórica."
                )

    with st.expander(f"📋 Ver tabla histórica completa ({len(df_filtrado):,} registros)"):
        if not df_filtrado.empty:
            df_tabla = df_filtrado.sort_values(["fecha", "producto"], ascending=[False, True]).copy()
            df_tabla["fecha"] = df_tabla["fecha"].dt.strftime("%d/%m/%Y")
            st.dataframe(
                df_tabla.style.format(
                    {
                        "precio_total": "₡{:,.2f}",
                        "precio_sin_impuesto": "₡{:,.2f}",
                        "impuesto_unico": "₡{:,.2f}",
                        "margen_comercializacion": "₡{:,.2f}",
                    }
                ),
                use_container_width=True,
                height=450,
            )


if __name__ == "__main__":
    main()