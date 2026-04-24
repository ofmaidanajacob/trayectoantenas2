import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium
import numpy as np

# --- CONFIGURACIÓN DE LA PÁGINA ---
st.set_page_config(layout="wide", page_title="Software de Movilidad Forense")

# --- CSS PARA EVITAR SALTOS VISUALES ---
st.markdown("""
    <style>
        .block-container { padding-top: 2.5rem; padding-bottom: 0rem; }
        h1 { font-size: 22px !important; margin-top: -20px; }
        /* Suaviza la transición de los elementos */
        .stApp { transition: none !important; }
        header { visibility: visible !important; height: 3rem; }
    </style>
    """, unsafe_allow_html=True)

# --- FUNCIONES ---
def draw_sector(m, lat, lon, azimuth, beamwidth, radius_km, color="lime"):
    radius = radius_km / 111.32 
    start_angle = azimuth - (beamwidth / 2)
    end_angle = azimuth + (beamwidth / 2)
    points = [[lat, lon]]
    for angle in np.linspace(start_angle, end_angle, 20):
        rad = np.radians(90 - angle)
        points.append([lat + radius * np.sin(rad), lon + radius * np.cos(rad)])
    points.append([lat, lon])
    folium.Polygon(points, color=color, fill=True, fill_opacity=0.4, weight=2, interactive=False).add_to(m)

if 'waypoints' not in st.session_state:
    st.session_state.waypoints = []

# --- SIDEBAR ---
with st.sidebar:
    st.header("📂 Carga de Datos")
    file_antenas = st.file_uploader("Antenas (Excel)", type=['xlsx'])
    file_movimientos = st.file_uploader("Movimientos (Excel)", type=['xlsx'])
    
    st.divider()
    st.header("📍 Waypoints")
    wp_nombre = st.text_input("Nombre")
    wp_lat = st.text_input("Lat")
    wp_lon = st.text_input("Lon")
    if st.button("Añadir Punto"):
        if wp_nombre and wp_lat and wp_lon:
            try:
                st.session_state.waypoints.append({
                    "nombre": wp_nombre,
                    "lat": float(wp_lat.replace(',', '.')),
                    "lon": float(wp_lon.replace(',', '.'))
                })
                st.rerun()
            except: st.error("Error en coordenadas")

    if st.session_state.waypoints:
        if st.button("Limpiar Waypoints"):
            st.session_state.waypoints = []
            st.rerun()

    st.divider()
    tipo_mapa = st.radio("Mapa:", ["Satelital", "Común"])
    if st.button("Resetear Cámara"):
        if 'map_init_done' in st.session_state:
            del st.session_state['map_init_done']
            st.rerun()

# --- LÓGICA PRINCIPAL ---
if file_antenas and file_movimientos:
    try:
        df_ant = pd.read_excel(file_antenas)
        df_mov = pd.read_excel(file_movimientos)
        
        # Unión de datos (Esto se mantiene igual)
        df_ant.columns = df_ant.columns.str.strip()
        df_mov.columns = df_mov.columns.str.strip()
        col_abonado = 'Abonado' if 'Abonado' in df_mov.columns else df_mov.columns[0]
        nro_abonado = df_mov[col_abonado].iloc[0]

        for col in ['Lat', 'Long']:
            df_ant[col] = pd.to_numeric(df_ant[col].astype(str).str.replace(',', '.'), errors='coerce')
            df_ant[col] = df_ant[col].apply(lambda x: -abs(x) if x != 0 else x)

        df_final = pd.merge(df_mov, df_ant, left_on='Celda', right_on='CeldaID')
        df_final['Timestamp'] = pd.to_datetime(df_final['Fecha'].astype(str) + ' ' + df_final['Hora'].astype(str), dayfirst=True)
        df_final = df_final.dropna(subset=['Lat', 'Long']).sort_values('Timestamp').reset_index(drop=True)

        if not df_final.empty:
            # Filtros de tiempo
            col_t1, col_t2 = st.columns(2)
            with col_t1: dt_inicio = pd.to_datetime(f"{st.date_input('Desde:', df_final['Timestamp'].min().date())} {st.time_input('H1', df_final['Timestamp'].min().time(), label_visibility='collapsed')}")
            with col_t2: dt_fin = pd.to_datetime(f"{st.date_input('Hasta:', df_final['Timestamp'].max().date())} {st.time_input('H2', df_final['Timestamp'].max().time(), label_visibility='collapsed')}")

            # SLIDER (Usamos una key para mantener el estado)
            paso = st.slider("Línea de tiempo general:", 0, len(df_final) - 1, key="slider_tiempo")
            reg = df_final.iloc[paso]

            st.markdown(f"""<div class="metric-container"><h3 style='text-align: center; color: #1e3a8a; margin: 0;'>📅 {reg['Timestamp'].strftime('%d/%m/%Y %H:%M:%S')}</h3></div>""", unsafe_allow_html=True)

            # MAPA
            if 'map_center' not in st.session_state:
                st.session_state.map_center = [reg['Lat'], reg['Long']]
                st.session_state.map_zoom = 15

            tiles = 'https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}' if tipo_mapa == "Satelital" else 'OpenStreetMap'
            m = folium.Map(location=st.session_state.map_center, zoom_start=st.session_state.map_zoom, tiles=tiles, attr='Map')

            # Dibujar camino filtrado
            df_rastro = df_final[(df_final['Timestamp'] >= dt_inicio) & (df_final['Timestamp'] <= dt_fin)]
            if len(df_rastro) > 1:
                folium.PolyLine(df_rastro[['Lat', 'Long']].values.tolist(), color="red", weight=4, opacity=0.6).add_to(m)

            # Waypoints
            for wp in st.session_state.waypoints:
                folium.Marker([wp['lat'], wp['lon']], tooltip=wp['nombre'], icon=folium.Icon(color='blue', icon='home', prefix='fa')).add_to(m)

            # Antena actual
            draw_sector(m, reg['Lat'], reg['Long'], reg['Azimuth'], reg['A. Horiz'], reg['Rad Cob (KM)'])
            folium.Marker([reg['Lat'], reg['Long']], icon=folium.Icon(color='black', icon='signal', prefix='fa')).add_to(m)

            # --- USO DE ST_FOLIUM OPTIMIZADO ---
            # Agregamos use_container_width y solo pedimos center/zoom para evitar procesar clicks innecesarios
            output = st_folium(
                m, 
                width="100%", 
                height=450, 
                key="mapa_forense",
                returned_objects=["center", "zoom"],
                use_container_width=True 
            )

            # Actualizar estado solo si el mapa cambió realmente para evitar loops de refresco
            if output:
                new_lat = output.get("center", {}).get("lat")
                new_lng = output.get("center", {}).get("lng")
                new_zoom = output.get("zoom")
                
                if new_lat and [new_lat, new_lng] != st.session_state.map_center:
                    st.session_state.map_center = [new_lat, new_lng]
                if new_zoom and new_zoom != st.session_state.map_zoom:
                    st.session_state.map_zoom = new_zoom

            c1, c2, c3, c4 = st.columns(4)
            c1.caption(f"**Celda:** {reg['Celda']}")
            c2.caption(f"**Coordenadas:** {reg['Lat']}, {reg['Long']}")
            c3.caption(f"**Azimuth:** {reg['Azimuth']}°")
            c4.caption(f"**Radio:** {reg['Rad Cob (KM)']} KM")

    except Exception as e:
        st.error(f"Error: {e}")

st.markdown("<p style='text-align: center; color: gray; font-size: 10px; margin-top: 10px;'>By Oficial Maidana Jacob</p>", unsafe_allow_html=True)