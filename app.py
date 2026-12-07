import streamlit as st
import pandas as pd
import uuid
import qrcode
import io
import re
import zipfile
import openpyxl
from openpyxl.styles import Font
import os
import urllib.parse
import tempfile
import time
import datetime as dt
from datetime import datetime, timedelta
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import cm
from streamlit_qrcode_scanner import qrcode_scanner
from fpdf import FPDF

# ==============================================================================
# --- CONSTANTES GLOBALES ---
APP_NAME = "EduAsistencia-Pro"
APP_VERSION = "v2.3.11"
DEVELOPER_NAME = "Rubén Darío Ávila Sandoval"
IE_INITIALS = "I.E. S.A.P."
COLEGIO = "Institución Educativa San Antonio de Padua"
ESTADOS_ASISTENCIA = ["Presente", "Ausente", "Excusa Médica", "Permiso Institucional", "Llegada Tardía"]
TIPOS_OBSERVACION = ["🟢 Positiva (Convivencia/Participación)", "⚠️ De Atención (Llegada Tarde/Materiales)", "🔴 Negativa (Falta/Indisciplina)", "📄 Justificación Médica/Permiso"]
# ==============================================================================

# --- INTEGRACIÓN CON MÓDULOS ---
try:
    from modules.database import supabase, hash_password
    from modules.config import APP_NAME, COLEGIO, ESCUDO_PATH
except Exception as e:
    st.error(f"Error al cargar módulos: {e}")
    APP_NAME = "EduAsistencia-Pro"
    COLEGIO = "Institución Educativa San Antonio de Padua"
    ESCUDO_PATH = os.path.join("assets", "escudo.png") 

IE_INITIALS = "I.E. S.A.P."

# --- CONFIGURACIÓN DE PÁGINA ---
st.set_page_config(page_title=APP_NAME, layout="wide", initial_sidebar_state="expanded")

# --- INICIALIZACIÓN DE ESTADOS GLOBALES DE SESIÓN ---
if 'logueado' not in st.session_state: 
    st.session_state.logueado = False
if 'captura_finalizada' not in st.session_state: 
    st.session_state.captura_finalizada = False
if 'tema_clase_actual' not in st.session_state:
    st.session_state.tema_clase_actual = ""
if 'sel_curso_scan' not in st.session_state:
    st.session_state.sel_curso_scan = None

def resetear_estado_escaneo():
    """Limpia variables temporales asociadas al escáner e inactiva captura de forma segura."""
    for key in list(st.session_state.keys()):
        if key.startswith("sc_"):
            del st.session_state[key]
    st.session_state.captura_finalizada = False

def cerrar_clase_actual():
    """Restablece completamente la sesión de la clase activa."""
    st.session_state.captura_finalizada = False
    st.session_state.tema_clase_actual = ""
    st.session_state.sel_curso_scan = None
    resetear_estado_escaneo()

# --- FORMATEADOR DE FECHAS EN ESPAÑOL ---
def obtener_fecha_larga_espanol(fecha_obj):
    """Convierte un objeto fecha en formato: Viernes 13 de noviembre de 2026."""
    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    
    dia_sem = dias[fecha_obj.weekday()]
    dia_num = fecha_obj.day
    mes_str = meses[fecha_obj.month - 1]
    anio = fecha_obj.year
    
    return f"{dia_sem} {dia_num} de {mes_str} de {anio}"

# --- BLOQUE 1: AUTENTICACIÓN Y RECUPERACIÓN ---
if not st.session_state.logueado:
    _, col_central, _ = st.columns([1, 2, 1])
    with col_central:
        c1, c2 = st.columns([1, 4])
        with c1:
            if os.path.exists(ESCUDO_PATH): 
                st.image(ESCUDO_PATH, width=80)
        with c2:
            st.markdown(f"### {COLEGIO}")
            st.markdown(
                f"""
                <h1 style='margin:0;'>{APP_NAME}</h1>
                <p style='margin:0; color: grey; font-size: 0.9rem;'>
                    <b>Versión {APP_VERSION}</b> | Desarrollado por: <b>{DEVELOPER_NAME}</b>
                </p>
                """, 
                unsafe_allow_html=True
            )
        
        st.markdown("---")
        t1, t2, t3 = st.tabs(["🔐 Acceso", "📝 Registro", "🔑 Recuperar Clave"])
        
        with t1:
            u_l = st.text_input("Usuario", key="l_u")
            p_l = st.text_input("Contraseña", type="password", key="l_p")
            if st.button("🚀 INGRESAR", use_container_width=True, type="primary"):
                res = supabase.table("usuarios").select("nombre").eq("usuario", u_l).eq("password", hash_password(p_l)).execute()
                if res.data:
                    st.session_state.logueado, st.session_state.user, st.session_state.profe_nom = True, u_l, res.data[0]['nombre']
                    st.rerun()
                else: 
                    st.error("Credenciales incorrectas.")
        
        with t2:
            nu = st.text_input("Definir Usuario ID")
            nn = st.text_input("Nombre Completo")
            np = st.text_input("Definir Contraseña", type="password")
            st.info("Configura tu dato secreto para recuperación:")
            preg = st.selectbox("Pregunta de Seguridad", ["¿Nombre de su primera mascota?", "¿Ciudad de nacimiento?", "¿Comida favorita?"])
            resp = st.text_input("Respuesta Secreta")
            
            if st.button("✨ CREAR CUENTA", use_container_width=True):
                if nu and nn and np and resp:
                    try:
                        supabase.table("usuarios").insert({
                            "usuario": nu, "password": hash_password(np), "nombre": nn, 
                            "pregunta_seguridad": preg, "respuesta_seguridad": resp.strip().lower()
                        }).execute()
                        st.success("Cuenta creada exitosamente.")
                    except: 
                        st.error("El usuario ya existe.")
                else: 
                    st.warning("Complete todos los campos.")

        with t3:
            st.markdown("### Recuperar Acceso")
            ur = st.text_input("Ingrese su Usuario ID:", key="rec_user")
            if ur:
                u_data = supabase.table("usuarios").select("*").eq("usuario", ur).execute().data
                if u_data:
                    st.write(f"**Pregunta:** {u_data[0]['pregunta_seguridad']}")
                    r_int = st.text_input("Su respuesta secreta:", type="password")
                    n_p = st.text_input("Nueva Contraseña:", type="password")
                    if st.button("✅ ACTUALIZAR", use_container_width=True):
                        if r_int.strip().lower() == u_data[0]['respuesta_seguridad']:
                            supabase.table("usuarios").update({"password": hash_password(n_p)}).eq("usuario", ur).execute()
                            st.success("Contraseña actualizada.")
                        else: 
                            st.error("Respuesta incorrecta.")
    st.stop()

# --- BARRA LATERAL ---
with st.sidebar:
    st.title("📌 Menú")
    menu = st.radio("Navegación", ["📚 Cursos", "👤 Estudiantes", "📷 Scanner / Asistencia", "📋 Observador", "📊 Reportes", "⚙️ Reinicio"])
    st.markdown("---")
    if st.button("🚪 Cerrar Sesión", use_container_width=True, type="secondary"):
        st.session_state.logueado = False
        st.rerun()

# --- CABECERA ---
col_esc, col_txt = st.columns([1, 4])
with col_esc:
    if os.path.exists(ESCUDO_PATH): st.image(ESCUDO_PATH, width=90)
with col_txt:
    st.markdown(f"<h2 style='margin:0;'>{COLEGIO}</h2>", unsafe_allow_html=True)
    st.markdown(f"<p style='margin:0; color:#4F8BF9;'><b>{APP_NAME}</b> | Docente: {st.session_state.profe_nom}</p>", unsafe_allow_html=True)

# --- DASHBOARD DE MÉTRICAS EN CABECERA ---
try:
    ahora_m_dash = datetime.now() - timedelta(hours=5)
    hoy_m_dash = ahora_m_dash.strftime("%Y-%m-%d")

    asist_hoy = (
        supabase.table("asistencia")
        .select("id, estudiante_id, grado")
        .eq("fecha", hoy_m_dash)
        .eq("profe_id", st.session_state.user)
        .execute()
        .data
    )

    m1, m2, m3 = st.columns(3)
    with m1:
        st.metric(label="📋 Registros de Asistencia Hoy", value=len(asist_hoy))
    with m2:
        clases_atendidas = len(set(a["grado"] for a in asist_hoy)) if asist_hoy else 0
        st.metric(label="👥 Cursos Atendidos Hoy", value=clases_atendidas)
    with m3:
        st.metric(label="🟢 Estado del Sistema", value="Conectado")
except Exception:
    st.caption("Cargando métricas del día...")

st.divider()

# --- HELPER FUNCTION: FILTRAR ESTUDIANTES ÚNICOS ---
def obtener_estudiantes_unicos(grado_sel):
    """Obtiene y depura la lista de estudiantes para evitar registros duplicados."""
    todos_est_raw = supabase.table("estudiantes").select("documento, nombre, grado, whatsapp")\
        .eq("profe_id", st.session_state.user).execute().data
    
    ga_objetivo = str(grado_sel).strip().upper()
    estudiantes_unicos = []
    docs_vistos = set()
    
    est_ordenados = sorted(todos_est_raw, key=lambda x: str(x.get('nombre', '')).strip().upper())
    
    for e in est_ordenados:
        grado_est = str(e.get('grado', '')).strip().upper()
        doc_est = str(e.get('documento', '')).strip()
        
        if grado_est == ga_objetivo and doc_est and doc_est not in docs_vistos:
            docs_vistos.add(doc_est)
            e['nombre'] = str(e.get('nombre', '')).strip().upper()
            estudiantes_unicos.append(e)
            
    return estudiantes_unicos


# --- HELPER FUNCTION: GENERAR ZIP DE FORMATOS EXCEL POR CURSO ---
def _limpiar_nombre_archivo_curso(nombre: str) -> str:
    limpio = re.sub(r'[\\/*?:"<>|]', '', str(nombre or '')).strip()
    return limpio if limpio else "Curso"

def _crear_excel_formato_qr_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Hoja1"
    ws.append(["ID_ESTUDIANTE", "NOMBRES Y APELLIDOS", "WHATSAPP"])
    for col_idx in range(1, 4):
        ws.cell(row=1, column=col_idx).font = Font(bold=True)
    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 39
    ws.column_dimensions["C"].width = 22
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    data = buf.getvalue()
    buf.close()
    return data

def generar_zip_formatos_cursos(df_cursos: pd.DataFrame) -> bytes:
    buf_zip = io.BytesIO()
    plantilla_bytes = _crear_excel_formato_qr_bytes()
    nombres_usados = set()
    with zipfile.ZipFile(buf_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for _, r in df_cursos.iterrows():
            grado = str(r.get("grado", "")).strip()
            materia = str(r.get("materia", "")).strip()
            base = _limpiar_nombre_archivo_curso(f"{grado} {materia}".strip())
            nombre_xlsx = f"{base}.xlsx"
            idx = 2
            while nombre_xlsx in nombres_usados:
                nombre_xlsx = f"{base} ({idx}).xlsx"
                idx += 1
            nombres_usados.add(nombre_xlsx)
            zf.writestr(nombre_xlsx, plantilla_bytes)
    buf_zip.seek(0)
    data_zip = buf_zip.getvalue()
    buf_zip.close()
    return data_zip

# --- HELPER FUNCTION: SANITIZAR TEXTO PARA FPDF (LATIN-1) ---
def clean_latin1(texto):
    """Convierte cadenas de texto a formato seguro compatible con FPDF (latin-1)."""
    if not texto:
        return ""
    return str(texto).encode('latin-1', 'ignore').decode('latin-1')

# --- 1. CURSOS ---
if menu == "📚 Cursos":
    st.subheader("Configuración de Cursos")
    g, m = st.text_input("Grado"), st.text_input("Asignatura")
    if st.button("Añadir Curso"):
        if g.strip() and m.strip():
            supabase.table("cursos").insert({"grado": g.strip(), "materia": m.strip(), "profe_id": st.session_state.user}).execute()
            st.rerun()
        else:
            st.warning("Por favor ingresa tanto el Grado como la Asignatura.")
    
    res_c = supabase.table("cursos").select("*").eq("profe_id", st.session_state.user).execute()
    if res_c.data:
        df_c = pd.DataFrame(res_c.data)
        df_c = df_c.sort_values(by="grado", ascending=True)
        
        for _, r in df_c.iterrows():
            c1, c2 = st.columns([5, 1])
            c1.info(f"{r['grado']} - {r['materia']}")
            if c2.button("🗑️", key=f"del_{r['id']}"):
                supabase.table("cursos").delete().eq("id", r['id']).execute()
                st.rerun()

    if res_c.data:
        st.divider()
        with st.expander("📥 Descargar formatos Excel por curso para generar QR (Opcional)"):
            st.caption(
                "Descarga un archivo .zip con una plantilla Excel independiente por cada curso "
                "(ej. Grado 605 Informatica.xlsx) con las columnas ID_ESTUDIANTE, NOMBRES Y APELLIDOS y WHATSAPP."
            )
            zip_bytes = generar_zip_formatos_cursos(df_c)
            nombre_profe_archivo = _limpiar_nombre_archivo_curso(st.session_state.get("profe_nom", "Docente"))
            nombre_zip_final = f"Formato cursos QR_{nombre_profe_archivo}.zip"
            st.download_button(
                label=f"📥 Descargar {nombre_zip_final}",
                data=zip_bytes,
                file_name=nombre_zip_final,
                mime="application/zip",
                use_container_width=True,
            )

# --- 2. ESTUDIANTES, CARNETS Y GESTIÓN ---
elif menu == "👤 Estudiantes":
    st.subheader("Gestión de Estudiantes y Carnetización")

    cursos = supabase.table("cursos").select("grado, materia").eq("profe_id", st.session_state.user).execute().data
    if cursos:
        tab_carga, tab_nuevo, tab_retiro = st.tabs([
            "📥 Cargar / Generar Masivo (Excel)", 
            "➕ Ingresar Estudiante Nuevo", 
            "🚫 Retirar / Dar de Baja"
        ])
        
        # SUB-TAB 1: CARGA DE EXCEL MASIVA
        with tab_carga:
            opciones_cursos = sorted([f"{r['grado'].strip()} | {r['materia'].strip()}" for r in cursos])
            sel = st.selectbox("Curso:", opciones_cursos, key="sel_curso_carga")
            
            gs, ms = [x.strip() for x in sel.split(" | ")]
            f = st.file_uploader("Subir Excel", type=["xlsx"])
            
            if f and st.button("Procesar y Generar PDF"):
                df = pd.read_excel(f)
                df.columns = [str(c).strip().lower() for c in df.columns]
                
                pdf = io.BytesIO()
                canv = canvas.Canvas(pdf, pagesize=letter)
                ancho_pg, alto_pg = letter
                
                x, y, col = 1.5*cm, alto_pg - 5*cm, 0
                docs_procesados = set()
                
                for index, r in df.iterrows():
                    id_base = str(r.get('estudiante_id', r.get('documento', r.get('id', '')))).split('.')[0].strip()
                    
                    if not id_base or id_base.lower() in ['nan', 'none', '']:
                        e_id = f"EST-{uuid.uuid4().hex[:8].upper()}"
                    else:
                        e_id = f"{gs.replace(' ', '')}-{id_base}"
                    
                    if e_id in docs_procesados:
                        continue
                    docs_procesados.add(e_id)
                    
                    e_nm = str(r.get('nombres y apellidos', r.get('nombre', ''))).upper().strip()
                    e_ws = "".join(filter(str.isdigit, str(r.get('whatsapp', '')))).split('.')[0]
                    
                    supabase.table("estudiantes").upsert({
                        "documento": e_id, 
                        "nombre": e_nm, 
                        "whatsapp": e_ws, 
                        "grado": gs, 
                        "materia": ms, 
                        "profe_id": st.session_state.user
                    }, on_conflict="documento").execute()
                    
                    qr_engine = qrcode.QRCode(
                        version=1, 
                        error_correction=qrcode.constants.ERROR_CORRECT_H, 
                        box_size=10, 
                        border=4
                    )
                    qr_engine.add_data(str(e_id))
                    qr_engine.make(fit=True)
                    img_qr = qr_engine.make_image(fill_color="black", back_color="white")
                    
                    tmp_filename = f"qr_{gs}_{index}_{e_id}.png".replace("/", "_").replace("\\", "_")
                    tmp_qr_path = os.path.join(tempfile.gettempdir(), tmp_filename)
                    img_qr.save(tmp_qr_path)

                    canv.drawInlineImage(tmp_qr_path, x, y, 4*cm, 4*cm)
                    canv.setFont("Helvetica-Bold", 7)
                    canv.drawCentredString(x + 2*cm, y - 0.4*cm, e_nm[:25])
                    canv.setFont("Helvetica", 6)
                    canv.drawCentredString(x + 2*cm, y - 0.8*cm, f"Grado: {gs} - {IE_INITIALS}")
                    
                    if os.path.exists(tmp_qr_path):
                        try: os.remove(tmp_qr_path)
                        except: pass
                    
                    col += 1
                    if col >= 3:
                        x = 1.5*cm
                        y -= 6.0*cm
                        col = 0
                    else: 
                        x += 6.5*cm
                    
                    if y < 2*cm: 
                        canv.showPage()
                        x, y, col = 1.5*cm, alto_pg - 5*cm, 0
                    
                canv.save()
                st.success(f"Se procesaron {len(docs_procesados)} estudiantes únicos y se generaron sus carnets.")
                st.download_button("📥 Descargar Carnets", pdf.getvalue(), f"Carnets_{gs}.pdf")

        # SUB-TAB 2: INGRESAR ESTUDIANTE NUEVO (INDIVIDUAL)
        with tab_nuevo:
            st.markdown("### ➕ Registrar Alumno Nuevo")
            st.caption("Ingresa los datos del estudiante nuevo. Se integrará automáticamente en el orden alfabético sin afectar los carnets de los demás.")

            opciones_cursos_nuevo = sorted([f"{r['grado'].strip()} | {r['materia'].strip()}" for r in cursos])
            sel_curso_nuevo = st.selectbox("Seleccione el Curso:", opciones_cursos_nuevo, key="sel_curso_nuevo_ind")
            gs_n, ms_n = [x.strip() for x in sel_curso_nuevo.split(" | ")]

            with st.form("form_nuevo_estudiante"):
                n_nombre = st.text_input("Nombre Completo (Escribir primero APELLIDOS, luego Nombres):", placeholder="EJ: PÉREZ GÓMEZ JUAN CARLOS")
                n_doc = st.text_input("Número de Documento (Opcional - Si se deja vacío se autogenera):", placeholder="Ej: 1085123456")
                n_whatsapp = st.text_input("WhatsApp de contacto del acudiente (Opcional):", placeholder="Ej: 3101234567")

                btn_guardar_nuevo = st.form_submit_button("✨ Guardar y Generar Carnet QR", type="primary", use_container_width=True)

                if btn_guardar_nuevo:
                    if n_nombre.strip():
                        id_base = n_doc.strip()
                        if not id_base:
                            e_id = f"EST-{uuid.uuid4().hex[:8].upper()}"
                        else:
                            e_id = f"{gs_n.replace(' ', '')}-{id_base}"

                        e_nm = n_nombre.upper().strip()
                        e_ws = "".join(filter(str.isdigit, str(n_whatsapp))).split('.')[0]

                        try:
                            supabase.table("estudiantes").upsert({
                                "documento": e_id,
                                "nombre": e_nm,
                                "whatsapp": e_ws,
                                "grado": gs_n,
                                "materia": ms_n,
                                "profe_id": st.session_state.user
                            }, on_conflict="documento").execute()

                            st.success(f"✅ ¡Estudiante **{e_nm}** registrado con éxito en el grado **{gs_n}**!")

                            pdf_ind = io.BytesIO()
                            canv_i = canvas.Canvas(pdf_ind, pagesize=letter)
                            
                            qr_engine = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=10, border=4)
                            qr_engine.add_data(str(e_id))
                            qr_engine.make(fit=True)
                            img_qr_i = qr_engine.make_image(fill_color="black", back_color="white")
                            
                            tmp_path_i = os.path.join(tempfile.gettempdir(), f"qr_nuevo_{e_id}.png")
                            img_qr_i.save(tmp_path_i)

                            canv_i.drawInlineImage(tmp_path_i, 1.5*cm, 22*cm, 4*cm, 4*cm)
                            canv_i.setFont("Helvetica-Bold", 8)
                            canv_i.drawString(6*cm, 24.5*cm, f"Estudiante: {e_nm[:30]}")
                            canv_i.setFont("Helvetica", 8)
                            canv_i.drawString(6*cm, 23.5*cm, f"Grado: {gs_n} - Asignatura: {ms_n}")
                            canv_i.drawString(6*cm, 22.5*cm, f"Institución Educativa San Antonio de Padua")
                            
                            if os.path.exists(tmp_path_i):
                                try: os.remove(tmp_path_i)
                                except: pass

                            canv_i.save()

                            st.download_button(
                                label="📥 Descargar Carnet QR del Estudiante Nuevo",
                                data=pdf_ind.getvalue(),
                                file_name=f"Carnet_{e_nm.replace(' ', '_')}.pdf",
                                mime="application/pdf",
                                use_container_width=True
                            )
                        except Exception as e:
                            st.error(f"Error al registrar al estudiante en Supabase: {e}")
                    else:
                        st.warning("Por favor ingrese el nombre completo del estudiante.")

        # SUB-TAB 3: RETIRAR ESTUDIANTE DIRECTAMENTE
        with tab_retiro:
            st.info("Utilice esta opción para retirar a un estudiante de un grado. Dejará de aparecer en la asistencia y reportes sin afectar a sus compañeros.")
            
            opciones_cursos_ret = sorted(list(set([f"{r['grado'].strip()}" for r in cursos])))
            grado_ret_sel = st.selectbox("Seleccione el Grado:", opciones_cursos_ret, key="sel_grado_retiro")
            
            estudiantes_grado = obtener_estudiantes_unicos(grado_ret_sel)
            
            if estudiantes_grado:
                mapa_ret = {f"{e['nombre']} (Doc: {e['documento']})": e for e in estudiantes_grado}
                est_ret_lbl = st.selectbox("Seleccione el Estudiante a Retirar:", list(mapa_ret.keys()))
                est_ret_obj = mapa_ret[est_ret_lbl]
                
                if st.button("🔴 Marcar Estudiante como Retirado", type="primary", use_container_width=True):
                    supabase.table("estudiantes").update({
                        "grado": f"RETIRADO-{grado_ret_sel}"
                    }).eq("documento", est_ret_obj['documento']).eq("profe_id", st.session_state.user).execute()
                    
                    st.success(f"✅ El estudiante **{est_ret_obj['nombre']}** ha sido retirado del grado **{grado_ret_sel}** con éxito.")
                    time.sleep(1)
                    st.rerun()
            else:
                st.warning(f"No hay estudiantes activos matriculados en el grado {grado_ret_sel}.")

# --- 3. SCANNER QR, LISTA MANUAL Y MODIFICACIÓN (PROTECCIÓN WHATSAPP Y SESIÓN) ---
elif menu == "📷 Scanner / Asistencia":
    st.subheader("Captura y Gestión de Asistencia por Periodo")
    
    cursos = supabase.table("cursos").select("grado, materia").eq("profe_id", st.session_state.user).execute().data
    
    if cursos:
        col_tit, col_btn_cerrar = st.columns([3, 1])
        with col_btn_cerrar:
            if st.button("🔴 Cerrar Clase", use_container_width=True, help="Limpia la selección actual y el tema"):
                cerrar_clase_actual()
                st.rerun()

        col_c1, col_c2 = st.columns([2, 1])
        
        with col_c1:
            opciones_cursos = sorted(list(set([f"{str(r['grado']).strip()} | {str(r['materia']).strip()}" for r in cursos])))
            
            sel_as = st.selectbox(
                "Curso:", 
                opciones_cursos, 
                index=None, 
                placeholder="-- Seleccione un curso --", 
                key="sel_curso_scan",
                on_change=resetear_estado_escaneo
            )

        if sel_as is None:
            st.info("👈 Por favor, seleccione un curso para iniciar la clase.")
        else:
            ga, ma = [item.strip() for item in sel_as.split(" | ")]
            
            with col_c2:
                periodo_actual = st.number_input("Periodo Actual:", min_value=1, max_value=4, value=1, step=1, key="num_periodo")
            
            tema_input = st.text_input(
                "Tema de la clase (Sincronizado entre QR y Lista Manual):", 
                value=st.session_state.tema_clase_actual,
                placeholder="Ej: Introducción a la Multimedia", 
                key="input_tema_global"
            )
            st.session_state.tema_clase_actual = tema_input.strip()
            tema = st.session_state.tema_clase_actual

            tab_qr, tab_lista, tab_editar = st.tabs(["📷 Escáner QR", "🔢 Lista Manual", "✏️ Modificar Fechas Anteriores"])
            
            # --- TAB 1: ESCÁNER QR ---
            with tab_qr:
                if tema:
                    if not st.session_state.captura_finalizada:
                        st.info(f"📋 **{ga} - {ma}** | Periodo: **{periodo_actual}** | Tema: *{tema}*")
                        
                        if st.button("⏹️ Finalizar y Ver Ausentes", type="primary", use_container_width=True):
                            st.session_state.captura_finalizada = True
                            st.rerun()
                        
                        key_scanner = f"sc_{ga}_{ma}_{periodo_actual}".replace(" ", "_").replace("|", "_")
                        
                        try:
                            cod = qrcode_scanner(key=key_scanner)
                        except Exception:
                            cod = None
                            st.caption("Cargando módulo de escáner...")
                        
                        if cod:
                            id_cl = str(cod).strip()
                            res = supabase.table("estudiantes").select("documento, nombre, grado")\
                                .eq("documento", id_cl)\
                                .eq("profe_id", st.session_state.user).execute().data
                            
                            res_filtrado = [e for e in res if str(e.get('grado', '')).strip().upper() == ga.upper()]
                            
                            if res_filtrado:
                                estudiante_encontrado = res_filtrado[0]
                                doc = str(estudiante_encontrado['documento']).strip()
                                nom = estudiante_encontrado['nombre']
                                ahora_co = dt.datetime.now() - dt.timedelta(hours=5)
                                hoy = ahora_co.strftime("%Y-%m-%d")
                                
                                check = supabase.table("asistencia").select("id")\
                                    .eq("estudiante_id", doc)\
                                    .eq("fecha", hoy)\
                                    .eq("materia", ma)\
                                    .eq("periodo", periodo_actual).execute().data
                                
                                if not check:
                                    try:
                                        supabase.table("asistencia").insert({
                                            "estudiante_id": doc, 
                                            "fecha": hoy, 
                                            "hora": ahora_co.strftime("%H:%M:%S"), 
                                            "grado": ga, 
                                            "materia": ma, 
                                            "tema": tema, 
                                            "periodo": periodo_actual,
                                            "profe_id": st.session_state.user
                                        }).execute()
                                        
                                        st.toast(f"✅ Registrado (P{periodo_actual}): {nom}", icon="👤")
                                        st.success(f"👤 **Estudiante detectado ({ga}):** {nom}")
                                        
                                        if key_scanner in st.session_state:
                                            del st.session_state[key_scanner]
                                            
                                        time.sleep(0.5)
                                        st.rerun()
                                    except Exception as e:
                                        st.error(f"Error al guardar asistencia: {e}")
                                else:
                                    st.toast(f"ℹ {nom} ya registrado hoy", icon="✅")
                                    st.warning(f"El estudiante **{nom}** ya fue registrado previamente hoy.")
                            else:
                                st.toast(f"⚠️ Código {id_cl} no asignado a {ga}", icon="❌")
                                st.error(f"El código **{id_cl}** no se encuentra registrado en el grado **{ga}**.")
                    
                    else:
                        if st.button("🔄 Volver a escanear / Reabrir Clase", use_container_width=True):
                            st.session_state.captura_finalizada = False
                            st.rerun()

                        st.warning(f"⚠️ Estudiantes Ausentes en {ga} ({ma} - Periodo {periodo_actual}):")
                        
                        ahora_col = dt.datetime.now() - dt.timedelta(hours=5)
                        hoy_col = ahora_col.strftime("%Y-%m-%d")
                        fecha_larga_texto = obtener_fecha_larga_espanol(ahora_col)
                        hora_msj = ahora_col.strftime("%I:%M %p")
                        saludo = "Buenos días" if ahora_col.hour < 12 else ("Buenas tardes" if ahora_col.hour < 18 else "Buenas noches")
                        
                        estudiantes_curso = obtener_estudiantes_unicos(ga)
                        
                        asistieron_raw = supabase.table("asistencia").select("estudiante_id, tema")\
                            .eq("grado", ga)\
                            .eq("materia", ma)\
                            .eq("fecha", hoy_col)\
                            .eq("periodo", periodo_actual).execute().data
                        
                        registros_excluidos = set()
                        for r in asistieron_raw:
                            est_id = str(r.get('estudiante_id', '')).strip()
                            tema_r = str(r.get('tema', '')).strip()
                            if not ("[Ausente]" in tema_r):
                                registros_excluidos.add(est_id)

                        ausentes = [e for e in estudiantes_curso if str(e['documento']).strip() not in registros_excluidos]
                        
                        if ausentes:
                            st.write(f"Total ausentes: **{len(ausentes)}** de **{len(estudiantes_curso)}** matriculados.")
                            
                            for idx_a, aus in enumerate(ausentes):
                                col_a, col_b = st.columns([3, 1])
                                col_a.write(f"❌ **{aus['nombre']}**")
                                
                                cuerpo_msj = (
                                    f"{saludo}, estimado(a) acudiente.\n\n"
                                    f"La Institución Educativa San Antonio de Padua le saluda cordialmente. "
                                    f"Le informamos que el/la estudiante *{aus['nombre']}* ({ga}) no registra asistencia "
                                    f"a la sesión de *{ma}* del día de hoy.\n\n"
                                    f"📅 **Fecha:** {fecha_larga_texto}\n"
                                    f"📋 *Detalles de la sesión:*\n"
                                    f"• Hora del registro: {hora_msj}\n"
                                    f"• Tema abordado: {tema}\n\n"
                                    f"Agradecemos su atención y valioso acompañamiento en el proceso escolar.\n\n"
                                    f"Atentamente,\n"
                                    f"*{st.session_state.profe_nom}* - Docente"
                                )

                                msg_encoded = urllib.parse.quote(cuerpo_msj, safe='')
                                num_wa = str(aus.get('whatsapp', '')).strip()
                                link_wa = f"https://wa.me/57{num_wa}?text={msg_encoded}"
                                
                                with col_b:
                                    st.link_button(
                                        "📲 Notificar WA", 
                                        link_wa, 
                                        use_container_width=True, 
                                        help=f"Enviar WhatsApp al acudiente de {aus['nombre']}"
                                    )
                        else:
                            st.success("🎉 ¡No hay reportes de inasistencia pendientes hoy!")
                else:
                    st.info("Por favor ingresa el **Tema de la clase** arriba para activar el Escáner QR.")

            # --- TAB 2: LISTA MANUAL ---
            with tab_lista:
                st.info(f"Registro Manual para **{ga} - {ma}** | Periodo: **{periodo_actual}**")
                
                if tema:
                    ahora_co = dt.datetime.now() - dt.timedelta(hours=5)
                    hoy_m = ahora_co.strftime("%Y-%m-%d")
                    
                    estado_sel = st.selectbox("Estado del Registro:", ESTADOS_ASISTENCIA, index=0, key="sel_est_manual")
                    
                    estudiantes_curso = obtener_estudiantes_unicos(ga)

                    with st.expander("🔍 Herramienta de Inspección de Estudiantes", expanded=False):
                        st.caption(f"Mostrando **{len(estudiantes_curso)}** estudiantes asignados exactamente al grado **{ga}**:")
                        if estudiantes_curso:
                            st.dataframe(pd.DataFrame(estudiantes_curso)[['documento', 'nombre', 'grado']])
                        else:
                            st.warning(f"No hay estudiantes etiquetados exactamente con el grado '{ga}'.")

                    if not estudiantes_curso:
                        st.warning(f"No hay estudiantes registrados para el grado **{ga}**.")
                    else:
                        ya_registrados_raw = supabase.table("asistencia").select("estudiante_id")\
                            .eq("grado", ga)\
                            .eq("materia", ma)\
                            .eq("fecha", hoy_m)\
                            .eq("periodo", periodo_actual).execute().data
                        
                        ids_registrados = set(str(r['estudiante_id']).strip() for r in ya_registrados_raw)

                        estudiantes_pendientes = [
                            e for e in estudiantes_curso 
                            if str(e['documento']).strip() not in ids_registrados
                        ]

                        if not estudiantes_pendientes:
                            st.success("🎉 ¡Todos los estudiantes de este curso ya fueron registrados hoy!")
                        else:
                            nombres_estudiantes = [
                                f"{i+1}. {e['nombre']}" 
                                for i, e in enumerate(estudiantes_pendientes)
                            ]
                            
                            est_sel_nombre = st.selectbox(
                                f"Seleccione el estudiante ({len(estudiantes_pendientes)} pendientes de {len(estudiantes_curso)}):", 
                                nombres_estudiantes, 
                                key=f"sel_man_{ga}_{ma}".replace(" ", "_")
                            )
                            
                            idx_seleccionado = nombres_estudiantes.index(est_sel_nombre)
                            
                            if st.button("✅ Registrar Asistencia Manual", use_container_width=True, type="primary"):
                                est_sel = estudiantes_pendientes[idx_seleccionado]
                                doc_m, nom_m = str(est_sel['documento']).strip(), est_sel['nombre']
                                
                                tema_guardar = f"{tema} [{estado_sel}]" if estado_sel != "Presente" else tema
                                
                                payload_manual = {
                                    "estudiante_id": doc_m, 
                                    "fecha": hoy_m, 
                                    "hora": ahora_co.strftime("%H:%M:%S"), 
                                    "grado": ga, 
                                    "materia": ma, 
                                    "tema": tema_guardar, 
                                    "periodo": periodo_actual,
                                    "profe_id": st.session_state.user
                                }
                                
                                supabase.table("asistencia").insert(payload_manual).execute()
                                st.success(f"Guardado como **{estado_sel}**: {nom_m}")
                                time.sleep(0.3)
                                st.rerun()
                else:
                    st.info("Ingresa el **Tema de la clase** en el campo superior antes de seleccionar en lista.")

            # --- TAB 3: MODIFICAR FECHAS ANTERIORES ---
            with tab_editar:
                st.info(f"Edición / Corrección de Asistencia para **{ga} - {ma}** (Periodo {periodo_actual})")

                clases_previas = supabase.table("asistencia").select("fecha, tema")\
                    .eq("grado", ga)\
                    .eq("materia", ma)\
                    .eq("periodo", periodo_actual)\
                    .eq("profe_id", st.session_state.user)\
                    .order("fecha", desc=True).execute().data

                if clases_previas:
                    fechas_unicas = {}
                    for c in clases_previas:
                        f_str = c['fecha']
                        if f_str not in fechas_unicas:
                            t_base = str(c['tema']).split(" [")[0].strip()
                            fechas_unicas[f_str] = t_base

                    opciones_fechas = [f"📅 {fecha}  |  Tema: {tema_hist}" for fecha, tema_hist in fechas_unicas.items()]
                    
                    sel_fecha_lbl = st.selectbox("Seleccione la Clase Registrada a Modificar:", opciones_fechas, key="sel_f_historica")
                    
                    fecha_mod_str = sel_fecha_lbl.split(" | ")[0].replace("📅 ", "").strip()
                    tema_original = fechas_unicas[fecha_mod_str]

                    st.markdown(f"📖 **Tema de la Clase Seleccionada:** *{tema_original}*")

                    estudiantes_curso = obtener_estudiantes_unicos(ga)

                    if estudiantes_curso:
                        registros_existentes = supabase.table("asistencia").select("id, estudiante_id, tema")\
                            .eq("grado", ga)\
                            .eq("materia", ma)\
                            .eq("periodo", periodo_actual)\
                            .eq("fecha", fecha_mod_str)\
                            .eq("profe_id", st.session_state.user).execute().data

                        mapa_asistencia = {r['estudiante_id']: r for r in registros_existentes}

                        opciones_mod = []
                        mapa_opciones = {}

                        for e in estudiantes_curso:
                            doc = e['documento']
                            nombre = e['nombre']

                            if doc in mapa_asistencia:
                                reg = mapa_asistencia[doc]
                                tema_full = str(reg['tema'])
                                estado_actual = "Presente"
                                for est in ESTADOS_ASISTENCIA:
                                    if f"[{est}]" in tema_full:
                                        estado_actual = est
                                        break
                            else:
                                estado_actual = "Ausente"
                                reg = None

                            lbl = f"{nombre}  |  Estado actual: [{estado_actual}]"
                            opciones_mod.append(lbl)
                            mapa_opciones[lbl] = {"estudiante": e, "registro": reg, "estado_actual": estado_actual}

                        col_est, col_est_nuevo = st.columns([2, 1])
                        with col_est:
                            est_seleccionado_lbl = st.selectbox("Estudiante:", opciones_mod, key="sel_mod_est_tab")
                        with col_est_nuevo:
                            nuevo_estado = st.selectbox("Nuevo Estado:", ESTADOS_ASISTENCIA, key="sel_nuevo_est_tab")

                        datos_sel = mapa_opciones[est_seleccionado_lbl]

                        if st.button("💾 Guardar Cambio de Estado", type="primary", use_container_width=True):
                            tema_guardar = f"{tema_original} [{nuevo_estado}]" if nuevo_estado != "Presente" else tema_original
                            doc_est = datos_sel["estudiante"]["documento"]
                            reg = datos_sel["registro"]

                            if reg:
                                supabase.table("asistencia").update({
                                    "tema": tema_guardar
                                }).eq("id", reg['id']).execute()
                            else:
                                ahora_mod = dt.datetime.now() - dt.timedelta(hours=5)
                                supabase.table("asistencia").insert({
                                    "estudiante_id": doc_est,
                                    "fecha": fecha_mod_str,
                                    "hora": ahora_mod.strftime("%H:%M:%S"),
                                    "grado": ga,
                                    "materia": ma,
                                    "tema": tema_guardar,
                                    "periodo": periodo_actual,
                                    "profe_id": st.session_state.user
                                }).execute()

                            st.success(f"✅ Estado de **{datos_sel['estudiante']['nombre']}** actualizado a **{nuevo_estado}**.")
                            time.sleep(1)
                            st.rerun()
                    else:
                        st.warning(f"No hay estudiantes matriculados en el grado **{ga}**.")
                else:
                    st.warning(f"No hay clases registradas previamente para **{ga} - {ma}** en el Periodo {periodo_actual}.")
    else:
        st.error("No tienes cursos asignados. Por favor, crea un curso primero en la configuración.")

# --- 4. MÓDULO: OBSERVADOR DEL ESTUDIANTE ---
elif menu == "📋 Observador":
    st.subheader("📋 Observador del Estudiante - Novedades y Seguimiento")
    st.caption("Registra novedades disciplinarias, académicas o positivas de forma rápida y limpia.")

    cursos = supabase.table("cursos").select("grado, materia").eq("profe_id", st.session_state.user).execute().data
    
    if cursos:
        opciones_cursos_obs = sorted(list(set([f"{str(r['grado']).strip()} | {str(r['materia']).strip()}" for r in cursos])))
        sel_obs_curso = st.selectbox("Filtrar por Curso:", opciones_cursos_obs, key="sel_curso_obs")
        ga_obs, ma_obs = [item.strip() for item in sel_obs_curso.split(" | ")]
        
        estudiantes_obs = obtener_estudiantes_unicos(ga_obs)
        
        if estudiantes_obs:
            with st.form("form_nueva_observacion", clear_on_submit=True):
                st.markdown("### 📝 Añadir Nueva Observación/Anotación")
                col_o1, col_o2, col_o3 = st.columns([2, 2, 1])
                
                with col_o1:
                    dict_est = {f"{e['nombre']} ({e['documento']})": e for e in estudiantes_obs}
                    est_sel_lbl = st.selectbox("Seleccionar Estudiante:", list(dict_est.keys()))
                    est_obj = dict_est[est_sel_lbl]
                    
                with col_o2:
                    tipo_obs = st.selectbox("Tipo de Novedad:", TIPOS_OBSERVACION)
                    
                with col_o3:
                    periodo_obs = st.number_input("Periodo:", min_value=1, max_value=4, value=1, step=1)

                col_f1, _ = st.columns([2, 2])
                with col_f1:
                    fecha_obs_input = st.date_input("Fecha de la Novedad:", value=datetime.now().date())
                
                txt_observacion = st.text_area("Descripción de la Novedad (Máx. 500 caracteres):", placeholder="Escriba los detalles de la situación u observación relevante...")
                
                btn_guardar_obs = st.form_submit_button("✍️ Guardar Anotación en Observador", type="primary", use_container_width=True)
                
                if btn_guardar_obs:
                    if txt_observacion.strip():
                        ahora_obs = dt.datetime.now() - dt.timedelta(hours=5)
                        payload_obs = {
                            "estudiante_id": est_obj['documento'],
                            "nombre_estudiante": est_obj['nombre'],
                            "grado": ga_obs,
                            "materia": ma_obs,
                            "tipo": tipo_obs,
                            "observacion": txt_observacion.strip(),
                            "periodo": periodo_obs,
                            "fecha": fecha_obs_input.strftime("%Y-%m-%d"),
                            "hora": ahora_obs.strftime("%H:%M:%S"),
                            "profe_id": st.session_state.user
                        }
                        
                        try:
                            supabase.table("observador").insert(payload_obs).execute()
                            st.success(f"✅ Anotación registrada correctamente para **{est_obj['nombre']}**.")
                            time.sleep(0.5)
                            st.rerun()
                        except Exception as e:
                            st.error(f"Error detallado de Supabase al guardar: {e}")
                    else:
                        st.warning("Por favor ingrese el texto de la observación.")

            st.success("💡 Las observaciones se almacenan de forma segura y se compilan directamente en el **Módulo de Reportes** en formato PDF por periodo.")
        else:
            st.warning(f"No hay estudiantes registrados en el grado {ga_obs}.")
    else:
        st.error("No tienes cursos creados para gestionar el observador.")

# --- 5. SECCIÓN DE REPORTES ---
elif menu == "📊 Reportes":
    def formatear_fecha_reporte(fecha_str):
        if not fecha_str: return ""
        try:
            fecha_obj = dt.datetime.strptime(fecha_str, "%Y-%m-%d")
            return fecha_obj.strftime("%d-%m")
        except ValueError:
            return fecha_str

    st.subheader("Generación de Reportes Detallados por Periodo (PDF)")

    cursos = supabase.table("cursos").select("grado, materia").eq("profe_id", st.session_state.user).execute().data

    if cursos:
        tab_rep_asist, tab_rep_obs = st.tabs(["📊 Sábana de Asistencia y Notas", "📋 Reporte del Observador (Con Anotaciones)"])
        
        # --- SUB-PESTAÑA 1: REPORTE DE ASISTENCIA ---
        with tab_rep_asist:
            col_r1, col_r2, col_r3 = st.columns([2, 1, 1])

            with col_r1:
                opciones_cursos_rep = sorted([f"{r['grado'].strip()} | {r['materia'].strip()}" for r in cursos])
                sel_as_rep = st.selectbox("Seleccione el Curso:", opciones_cursos_rep, key="sel_curso_rep")
                ga_rep, ma_rep = [item.strip() for item in sel_as_rep.split(" | ")]

            with col_r2:
                periodo_rep = st.number_input("Filtrar por Periodo Académico:", min_value=1, max_value=4, value=1, step=1, key="num_periodo_rep")

            with col_r3:
                st.write("")
                st.write("")
                btn_generar = st.button("📊 Generar Reporte PDF", type="primary", use_container_width=True)

            if btn_generar:
                with st.spinner(f"Generando sábana detallada con Porcentajes y Notas de {ga_rep} ({ma_rep}) - Periodo {periodo_rep}..."):
                    todos_est = obtener_estudiantes_unicos(ga_rep)

                    asistencia_data = supabase.table("asistencia").select("estudiante_id, fecha, tema")\
                        .eq("grado", ga_rep)\
                        .eq("materia", ma_rep)\
                        .eq("periodo", periodo_rep)\
                        .eq("profe_id", st.session_state.user).order("fecha").execute().data

                if todos_est:
                    df_reporte = pd.DataFrame(todos_est)
                    df_reporte['nombre'] = df_reporte['nombre'].apply(clean_latin1)
                    df_reporte = df_reporte.set_index('documento')
                    
                    columnas_dinamicas = []
                    reporte_final = df_reporte.copy()

                    check_pi_latin = clean_latin1('V')

                    if asistencia_data:
                        df_asistencia = pd.DataFrame(asistencia_data)
                        df_asistencia['tema_limpio'] = df_asistencia['tema'].apply(lambda x: x.split(" [")[0].strip() if " [" in str(x) else str(x).strip())
                        df_clases = df_asistencia[['fecha', 'tema_limpio']].drop_duplicates().sort_values('fecha')

                        for _, clase in df_clases.iterrows():
                            fecha_fmt = formatear_fecha_reporte(clase['fecha'])
                            tema_clean = clean_latin1(clase['tema_limpio'])
                            encabezado_col = f"{tema_clean}\n{fecha_fmt}"
                            
                            columnas_dinamicas.append(encabezado_col)
                            reporte_final[encabezado_col] = 'X' 

                        for registro in asistencia_data:
                            id_est = registro['estudiante_id']
                            if id_est in reporte_final.index:
                                tema_full = str(registro['tema'])
                                tema_reg = tema_full.split(" [")[0].strip() if " [" in tema_full else tema_full.strip()
                                fecha_fmt_reg = formatear_fecha_reporte(registro['fecha'])
                                
                                col_pi = f"{clean_latin1(tema_reg)}\n{fecha_fmt_reg}"
                                
                                if col_pi in reporte_final.columns:
                                    if "[Excusa Médica]" in tema_full:
                                        val_marcar = 'E'
                                    elif "[Permiso Institucional]" in tema_full:
                                        val_marcar = 'P'
                                    elif "[Llegada Tardía]" in tema_full:
                                        val_marcar = 'T'
                                    elif "[Ausente]" in tema_full:
                                        val_marcar = 'X'
                                    else:
                                        val_marcar = check_pi_latin
                                        
                                    reporte_final.loc[id_est, col_pi] = val_marcar

                        df_aux = reporte_final[columnas_dinamicas]
                        reporte_final['Asist'] = (df_aux == check_pi_latin).sum(axis=1)
                        reporte_final['Ausen.'] = (df_aux == 'X').sum(axis=1)
                        
                        total_clases_periodo = len(columnas_dinamicas)
                        if total_clases_periodo > 0:
                            porcentajes = (reporte_final['Asist'] / total_clases_periodo) * 100
                            reporte_final['% Asist'] = porcentajes.apply(lambda x: f"{x:.1f}%")
                            notas = (porcentajes / 100) * 5.0
                            reporte_final['Nota Asis'] = notas.apply(lambda x: f"{x:.1f}")
                        else:
                            reporte_final['% Asist'] = "0.0%"
                            reporte_final['Nota Asis'] = "0.0"
                    else:
                        reporte_final['Asist'] = 0
                        reporte_final['Ausen.'] = 0
                        reporte_final['% Asist'] = "0.0%"
                        reporte_final['Nota Asis'] = "0.0"

                    reporte_final['Asist'] = reporte_final['Asist'].astype(str)
                    reporte_final['Ausen.'] = reporte_final['Ausen.'].astype(str)
                    
                    reporte_final = reporte_final.reset_index()
                    reporte_final = reporte_final.rename(columns={'nombre': 'ESTUDIANTE'})
                    reporte_final.insert(0, 'N°', range(1, 1 + len(reporte_final)))
                    reporte_final['N°'] = reporte_final['N°'].astype(str)

                    pdf = FPDF('L', 'mm', 'Legal')
                    pdf.add_page()
                    pdf.set_margins(10, 10, 10)
                    
                    escudo_path = os.path.join("assets", "escudo.png")
                    if os.path.exists(escudo_path):
                        pdf.image(escudo_path, 10, 8, 25, 25)
                    
                    pdf.set_font("Arial", 'B', 16)
                    if os.path.exists(escudo_path):
                        pdf.set_x(40)
                    
                    pdf.cell(0, 12, clean_latin1("Institución Educativa San Antonio de Padua"), 0, 1, 'C')
                    pdf.set_font("Arial", '', 11)
                    if os.path.exists(escudo_path):
                        pdf.set_x(40)
                    
                    pdf.cell(100, 7, clean_latin1(f"Materia: {ma_rep}"), 0, 0)
                    pdf.cell(80, 7, clean_latin1(f"Grado: {ga_rep}"), 0, 0)
                    pdf.cell(0, 7, clean_latin1(f"Docente: {st.session_state.profe_nom}"), 0, 1)
                    
                    if os.path.exists(escudo_path):
                        pdf.set_x(40)
                    
                    pdf.set_font("Arial", 'B', 11)
                    ahora_co = dt.datetime.now() - dt.timedelta(hours=5)
                    pdf.cell(100, 7, f"Fecha Reporte: {ahora_co.strftime('%d/%m/%Y')}", 0, 0)
                    pdf.cell(0, 7, clean_latin1(f"Periodo Académico Consultando: {periodo_rep}"), 0, 1)
                    
                    pdf.ln(5)

                    num_clases = len(columnas_dinamicas)
                    w_num, w_est, w_totales, w_metricas = 10, 62, 14, 16 
                    ancho_usado_fijo = w_num + w_est + (w_totales * 2) + (w_metricas * 2)
                    ancho_disponible_dinamico = 335 - ancho_usado_fijo
                    
                    w_clase = (ancho_disponible_dinamico / num_clases) if num_clases > 0 else ancho_disponible_dinamico

                    pdf.set_font("Arial", 'B', 8)
                    pdf.set_fill_color(240, 240, 240)
                    
                    pdf.cell(w_num, 14, "N°", 1, 0, 'C', 1) 
                    pdf.cell(w_est, 14, "ESTUDIANTE", 1, 0, 'C', 1)
                    
                    x_col, y_col = pdf.get_x(), pdf.get_y()
                    if num_clases > 0:
                        for enc_completo in columnas_dinamicas:
                            pdf.multi_cell(w_clase, 7, enc_completo, 1, 'C', 1)
                            x_col += w_clase
                            pdf.set_xy(x_col, y_col)
                    else:
                        pdf.cell(ancho_disponible_dinamico, 14, clean_latin1("Sin registros de asistencia en este periodo"), 1, 0, 'C', 1)

                    pdf.cell(w_totales, 14, "Asist", 1, 0, 'C', 1)
                    pdf.cell(w_totales, 14, "Ausen.", 1, 0, 'C', 1)
                    pdf.cell(w_metricas, 14, "% Asist", 1, 0, 'C', 1)
                    pdf.cell(w_metricas, 14, "Nota Asis", 1, 1, 'C', 1)

                    pdf.set_font("Arial", '', 8)
                    
                    for _, fila in reporte_final.iterrows():
                        pdf.cell(w_num, 7, fila['N°'], 1, 0, 'C')
                        pdf.cell(w_est, 7, fila['ESTUDIANTE'], 1, 0)
                        
                        if num_clases > 0:
                            for col_din in columnas_dinamicas:
                                pdf.cell(w_clase, 7, fila[col_din], 1, 0, 'C')
                        else:
                            pdf.cell(ancho_disponible_dinamico, 7, "", 1, 0)
                            
                        pdf.cell(w_totales, 7, fila['Asist'], 1, 0, 'C')
                        pdf.cell(w_totales, 7, fila['Ausen.'], 1, 0, 'C')
                        pdf.cell(w_metricas, 7, fila['% Asist'], 1, 0, 'C')
                        pdf.cell(w_metricas, 7, fila['Nota Asis'], 1, 1, 'C')
                        
                        if pdf.get_y() > 185: 
                            pdf.add_page()
                            pdf.set_font("Arial", 'B', 8)
                            pdf.set_fill_color(240, 240, 240)
                            pdf.cell(w_num, 14, "N°", 1, 0, 'C', 1) 
                            pdf.cell(w_est, 14, "ESTUDIANTE", 1, 0, 'C', 1)
                            if num_clases > 0:
                                x_col_pg, y_col_pg = pdf.get_x(), pdf.get_y()
                                for enc_completo_pg in columnas_dinamicas:
                                    pdf.multi_cell(w_clase, 7, enc_completo_pg, 1, 'C', 1)
                                    x_col_pg += w_clase
                                    pdf.set_xy(x_col_pg, y_col_pg)
                            pdf.cell(w_totales, 14, "Asist", 1, 0, 'C', 1)
                            pdf.cell(w_totales, 14, "Ausen.", 1, 0, 'C', 1)
                            pdf.cell(w_metricas, 14, "% Asist", 1, 0, 'C', 1)
                            pdf.cell(w_metricas, 14, "Nota Asis", 1, 1, 'C', 1)
                            pdf.set_font("Arial", '', 8)

                    st.info(f"📉 Sábana detallada con % y Nota (P{periodo_rep} - OFICIO/8PT) generada correctamente para {ga_rep} - {ma_rep}.")
                    
                    pdf_output_bytes = pdf.output(dest='S')
                    pdf_file = io.BytesIO(pdf_output_bytes)
                    
                    st.download_button(
                        label="📥 Descargar Reporte PDF con % de Asistencia y Nota (OFICIO)",
                        data=pdf_file,
                        file_name=f"Sabana_Asistencia_Notas_{ga_rep}_{ma_rep}_P{periodo_rep}_{ahora_co.strftime('%Y%m%d_%H%M')}.pdf",
                        mime="application/pdf",
                        use_container_width=True
                    )
                else:
                    st.error(f"No hay estudiantes matriculados en el grado {ga_rep}.")

        # --- SUB-PESTAÑA 2: REPORTE DEL OBSERVADOR ---
        with tab_rep_obs:
            st.markdown("### Generar Reporte PDF del Observador por Periodo")
            st.caption("Este reporte incluirá **únicamente** a los estudiantes que posean observaciones registradas en el periodo seleccionado, mostrando todas las anotaciones.")

            col_ro1, col_ro2, col_ro3 = st.columns([2, 1, 1])
            with col_ro1:
                opciones_cursos_obs_rep = sorted([f"{r['grado'].strip()} | {r['materia'].strip()}" for r in cursos])
                sel_obs_rep = st.selectbox("Seleccione Curso para Reporte:", opciones_cursos_obs_rep, key="sel_curso_obs_rep")
                ga_or, ma_or = [item.strip() for item in sel_obs_rep.split(" | ")]
            with col_ro2:
                periodo_obs_rep = st.number_input("Periodo:", min_value=1, max_value=4, value=1, step=1, key="num_periodo_obs_rep")
            with col_ro3:
                st.write("")
                st.write("")
                btn_generar_obs_pdf = st.button("📄 Generar PDF Observador", type="primary", use_container_width=True)

            if btn_generar_obs_pdf:
                with st.spinner(f"Consultando observaciones de {ga_or} para el Periodo {periodo_obs_rep}..."):
                    obs_periodo_data = supabase.table("observador").select("*")\
                        .eq("grado", ga_or)\
                        .eq("periodo", periodo_obs_rep)\
                        .eq("profe_id", st.session_state.user)\
                        .order("fecha", desc=False).order("id", desc=False).execute().data

                if obs_periodo_data:
                    estudiantes_con_obs = {}
                    for o in obs_periodo_data:
                        est_id = o['estudiante_id']
                        est_nombre = o['nombre_estudiante']
                        if est_id not in estudiantes_con_obs:
                            estudiantes_con_obs[est_id] = {"nombre": est_nombre, "anotaciones": []}
                        estudiantes_con_obs[est_id]["anotaciones"].append(o)

                    pdf_obs = FPDF('P', 'mm', 'Letter')
                    pdf_obs.set_margins(15, 15, 15)
                    pdf_obs.add_page()

                    escudo_path = os.path.join("assets", "escudo.png")
                    if os.path.exists(escudo_path):
                        pdf_obs.image(escudo_path, 15, 12, 20, 20)

                    pdf_obs.set_font("Arial", 'B', 14)
                    if os.path.exists(escudo_path):
                        pdf_obs.set_x(40)
                    pdf_obs.cell(0, 8, clean_latin1(COLEGIO), 0, 1, 'C')
                    
                    pdf_obs.set_font("Arial", 'B', 11)
                    if os.path.exists(escudo_path):
                        pdf_obs.set_x(40)
                    pdf_obs.cell(0, 6, clean_latin1(f"REPORTE DE OBSERVADOR DEL ESTUDIANTE - PERIODO {periodo_obs_rep}"), 0, 1, 'C')
                    
                    pdf_obs.set_font("Arial", '', 10)
                    pdf_obs.ln(4)
                    pdf_obs.cell(100, 6, clean_latin1(f"Grado: {ga_or} | Materia: {ma_or}"), 0, 0)
                    ahora_co = dt.datetime.now() - dt.timedelta(hours=5)
                    pdf_obs.cell(0, 6, clean_latin1(f"Fecha: {ahora_co.strftime('%d/%m/%Y')}"), 0, 1, 'R')
                    
                    pdf_obs.ln(4)
                    pdf_obs.set_draw_color(100, 100, 100)
                    pdf_obs.line(15, pdf_obs.get_y(), 195, pdf_obs.get_y())
                    pdf_obs.ln(6)

                    for est_id, datos in estudiantes_con_obs.items():
                        if pdf_obs.get_y() > 240:
                            pdf_obs.add_page()

                        pdf_obs.set_font("Arial", 'B', 10)
                        pdf_obs.set_fill_color(230, 235, 245)
                        pdf_obs.cell(0, 7, clean_latin1(f"Estudiante: {datos['nombre']} (Doc: {est_id})"), 1, 1, 'L', 1)
                        
                        pdf_obs.set_font("Arial", 'B', 9)
                        pdf_obs.cell(25, 6, "Fecha", 1, 0, 'C', 0)
                        pdf_obs.cell(45, 6, "Tipo de Novedad", 1, 0, 'C', 0)
                        pdf_obs.cell(115, 6, "Observación / Descripción", 1, 1, 'C', 0)

                        pdf_obs.set_font("Arial", '', 9)
                        for anotacion in datos["anotaciones"]:
                            if pdf_obs.get_y() > 250:
                                pdf_obs.add_page()
                            
                            tipo_limpio = anotacion['tipo'].split(" (")[0].replace("🟢 ", "").replace("⚠️ ", "").replace("🔴 ", "").replace("📄 ", "")
                            txt_obs_clean = clean_latin1(anotacion['observacion'])
                            
                            x_ini = pdf_obs.get_x()
                            y_ini = pdf_obs.get_y()
                            
                            pdf_obs.set_xy(x_ini + 70, y_ini)
                            pdf_obs.multi_cell(115, 6, txt_obs_clean, 1, 'L')
                            y_fin = pdf_obs.get_y()
                            alto_fila = max(6, y_fin - y_ini)
                            
                            pdf_obs.set_xy(x_ini, y_ini)
                            pdf_obs.cell(25, alto_fila, clean_latin1(anotacion['fecha']), 1, 0, 'C')
                            pdf_obs.cell(45, alto_fila, clean_latin1(tipo_limpio), 1, 0, 'L')
                            
                            pdf_obs.set_xy(x_ini, y_fin)
                        
                        pdf_obs.ln(4)

                    st.success(f"✅ Reporte generado con éxito. Se incluyeron **{len(estudiantes_con_obs)}** estudiantes con un total de **{len(obs_periodo_data)}** anotaciones en el Periodo {periodo_obs_rep}.")
                    
                    pdf_obs_bytes = pdf_obs.output(dest='S')
                    pdf_obs_file = io.BytesIO(pdf_obs_bytes)

                    st.download_button(
                        label="📥 Descargar PDF de Observaciones del Periodo",
                        data=pdf_obs_file,
                        file_name=f"Observador_{ga_or}_Periodo{periodo_obs_rep}_{ahora_co.strftime('%Y%m%d')}.pdf",
                        mime="application/pdf",
                        use_container_width=True
                    )
                else:
                    st.warning(f"⚠️ No hay ninguna observación registrada para el grado **{ga_or}** en el **Periodo {periodo_obs_rep}**.")
    else:
        st.error("No tienes cursos creados. Ve a la sección de Configuración.")

# --- 6. REINICIO Y PANEL ADMIN ---
elif menu == "⚙️ Reinicio":
    st.subheader("Mantenimiento")
    if st.button("⚠ BORRAR MIS DATOS"):
        supabase.table("asistencia").delete().eq("profe_id", st.session_state.user).execute()
        supabase.table("estudiantes").delete().eq("profe_id", st.session_state.user).execute()
        supabase.table("cursos").delete().eq("profe_id", st.session_state.user).execute()
        try:
            supabase.table("observador").delete().eq("profe_id", st.session_state.user).execute()
        except:
            pass
        st.success("Datos eliminados correctamente.")
        st.rerun()

    st.markdown("<br><br>", unsafe_allow_html=True)
    with st.expander("🛠️ Panel Programador"):
        m_k = st.text_input("Clave Master", type="password")
        if m_k == "AdminEdu2026":
            st.info("🔓 Sesión Admin")
            usuarios_data = supabase.table("usuarios").select("usuario, nombre, pregunta_seguridad").execute().data
            if usuarios_data:
                df_u = pd.DataFrame(usuarios_data)
                st.dataframe(df_u)
                st.markdown("### Resetear Clave")
                u_sel = st.selectbox("Seleccione el Profesor:", df_u['usuario'].tolist())
                n_pass = st.text_input("Nueva clave temporal:", type="password")
                if st.button("Actualizar Clave"):
                    supabase.table("usuarios").update({"password": hash_password(n_pass)}).eq("usuario", u_sel).execute()
                    st.success(f"Clave actualizada para {u_sel}.")

# --- PIE DE PÁGINA GLOBAL ---
st.markdown("---")
footer_html = f"""
    <div style='text-align: center; color: grey; font-size: 0.8rem;'>
        <b>{APP_NAME}</b> {APP_VERSION} | 
        Desarrollado por <b>{DEVELOPER_NAME}</b> | 
        &copy; 2026
    </div>
"""
st.markdown(footer_html, unsafe_allow_html=True)
