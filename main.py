# -*- coding: utf-8 -*-
"""
Created on Tue Nov 24 09:05:34 2026

@author: Arh
"""

# MANOLO

import flet as ft
import yt_dlp
import threading
import os
import flet_audio as fta
import asyncio
import logging
import shutil
import tempfile
import urllib.parse
import urllib.request
import time
import re
import json
import random
import flet_secure_storage as fss
from spotify_api import AutorizacionSpotify, Spotify, REDIRECT_URI, consulta_pista


import certifi

os.environ.setdefault("SSL_CERT_FILE", certifi.where())


try:
    import flet_video as ftv
except ImportError:
    ftv = None


from concurrent.futures import ThreadPoolExecutor

EXTENSIONES_AUDIO = (".m4a", ".mp3", ".webm", ".opus", ".ogg", ".wav", ".flac", ".aac", ".mp4")


def importar_archivos(archivos, carpeta):
    importados = repetidos = fallidos = 0
    for archivo in archivos:
        nombre = os.path.basename(archivo.name)
        if not archivo.path or not nombre.lower().endswith(EXTENSIONES_AUDIO):
            fallidos += 1
            continue
        destino = os.path.join(carpeta, nombre)
        try:
            if os.path.exists(destino):
                repetidos += 1
                continue
            # Publicar sólo copias completas y conservar cualquier archivo homónimo.
            with tempfile.NamedTemporaryFile(dir=carpeta) as copia:
                with open(archivo.path, "rb") as origen:
                    shutil.copyfileobj(origen, copia)
                copia.flush()
                os.link(copia.name, destino)
            importados += 1
        except FileExistsError:
            repetidos += 1
        except OSError:
            fallidos += 1
    return importados, repetidos, fallidos


async def main(page: ft.Page):
    page.title = "AR Player"
    page.vertical_alignment = ft.MainAxisAlignment.CENTER
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 0

    es_android = page.platform == ft.PagePlatform.ANDROID
    es_ios = page.platform == ft.PagePlatform.IOS
    es_mac = page.platform == ft.PagePlatform.MACOS
    prefs = ft.SharedPreferences()


    ultima_caratula_cache = (None, None)
    titulo_stream_actual = None
    caratula_stream_actual = None
    tarea_notif_pendiente = None

    ultimo_clic_notif = 0.0
    ultimo_guardado_pos = 0.0

    async def guardar_estado_reproduccion(pos_ms=None):
        if 0 <= indice_actual < len(canciones_locales):
            nombre = canciones_locales[indice_actual]
            if not es_ios:
                await prefs.set("ultima_carpeta", ruta_actual)
            await prefs.set("ultima_cancion", nombre)
            if pos_ms is not None:
                await prefs.set("ultima_posicion_ms", int(pos_ms))


    async def manejar_accion_notificacion(e):
        nonlocal ultimo_clic_notif
        ahora = time.monotonic()
        if ahora - ultimo_clic_notif < 0.15:
            return
        ultimo_clic_notif = ahora

        if e.action_id == "prev":
            page.run_task(anterior_cancion, None)
        elif e.action_id == "play_pause":
            page.run_task(toggle_play_pause, None)
        elif e.action_id == "next":
            page.run_task(siguiente_cancion, None)





    if es_android:
        import flet_notifications as ftn
        import flet_permission_handler as fph

        permisos = fph.PermissionHandler()
        notificaciones = ftn.Notifications(on_action=manejar_accion_notificacion)

    centro_multimedia = None

    async def _enviar_notificacion_async(titulo, ruta_caratula, reproduciendo):
        nonlocal ultima_caratula_cache
        await asyncio.sleep(0.15)

        texto_boton = "   ❚❚   " if reproduciendo else "   ▶   "
        large_icon = None

        if ruta_caratula and os.path.isfile(ruta_caratula):
            if ultima_caratula_cache[0] == ruta_caratula:
                large_icon = ultima_caratula_cache[1]
            else:
                try:
                    loop = asyncio.get_running_loop()
                    data = await loop.run_in_executor(None, lambda: open(ruta_caratula, "rb").read())
                    large_icon = ftn.AndroidBytesBitmap(data=data)
                    ultima_caratula_cache = (ruta_caratula, large_icon)
                except Exception:
                    large_icon = None

        try:
            await asyncio.wait_for(
                notificaciones.show(
                    id=1001,
                    title=titulo,
                    body="Reproduciendo" if reproduciendo else "En pausa",
                    actions=[
                        ftn.NotificationAction(
                            id="prev",
                            title="   ◀◀   ",
                            cancel_notification=False,
                            foreground=False,
                            require_authentication=False,
                        ),
                        ftn.NotificationAction(
                            id="play_pause",
                            title=texto_boton,
                            cancel_notification=False,
                            foreground=False,
                            require_authentication=False,
                        ),
                        ftn.NotificationAction(
                            id="next",
                            title="   ▶▶   ",
                            cancel_notification=False,
                            foreground=False,
                            require_authentication=False,
                        ),
                    ],
                    options=ftn.NotificationOptions(
                        android=ftn.AndroidOptions(
                            ongoing=reproduciendo,
                            silent=True,
                            only_alert_once=True,
                            large_icon=large_icon,
                            category=ftn.AndroidCategory.TRANSPORT,
                            visibility=ftn.AndroidVisibility.PUBLIC,
                        )
                    ),
                ),
                timeout=1.5,
            )
        except Exception:
            pass


    async def actualizar_notificacion_bloqueo(titulo_custom=None, caratula_custom=None):
        nonlocal tarea_notif_pendiente, titulo_stream_actual, caratula_stream_actual
        if titulo_custom:
            titulo_stream_actual = titulo_custom
            caratula_stream_actual = caratula_custom

        if 0 <= indice_actual < len(canciones_locales):
            nombre_archivo = canciones_locales[indice_actual]
            titulo = os.path.splitext(nombre_archivo)[0]
            ruta_caratula = obtener_caratula(nombre_archivo) if es_android else None
        elif titulo_stream_actual:
            titulo = titulo_stream_actual
            ruta_caratula = caratula_stream_actual
        else:
            return

        if centro_multimedia:
            centro_multimedia.actualizar(
                titulo, esta_reproduciendo, slider_progreso.value, slider_progreso.max
            )
        if not es_android:
            return

        if tarea_notif_pendiente and not tarea_notif_pendiente.done():
            tarea_notif_pendiente.cancel()

        tarea_notif_pendiente = page.run_task(
            _enviar_notificacion_async, titulo, ruta_caratula, esta_reproduciendo
        )

    
    if es_ios:
        documentos = await ft.StoragePaths().get_application_documents_directory()
        ruta_actual = os.path.join(documentos, "Música")
    elif es_mac:
        soporte = await ft.StoragePaths().get_application_support_directory()
        ruta_actual = os.path.join(soporte, "AR Player", "Música")
    elif es_android and os.path.isdir("/storage/emulated/0"):
        ruta_actual = "/storage/emulated/0/Download"
    else:
        ruta_actual = os.path.abspath("descargas")
    if not es_android:
        os.makedirs(ruta_actual, exist_ok=True)

    lbl_ruta_actual = ft.Text("AR Player / Música" if es_ios else ruta_actual, size=12, color=ft.Colors.GREY_400, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True)


    async def establecer_carpeta(nueva_ruta):
        nonlocal ruta_actual, indice_actual, esta_reproduciendo
        if os.path.isdir(nueva_ruta) and os.access(nueva_ruta, os.R_OK | os.X_OK):
            if nueva_ruta != ruta_actual and indice_actual >= 0:
                indice_actual = -1
                if video_player:
                    await video_player.pause()
                    video_player.playlist = []
                else:
                    await audio_player.pause()
                esta_reproduciendo = False
                btn_play_pause.icon = ft.Icons.PLAY_ARROW
                lbl_cancion_actual.value = "Ninguna canción"
                slider_progreso.value = 0
                lbl_tiempo.value = "00:00 / 00:00"
                if centro_multimedia:
                    centro_multimedia.vaciar()
            ruta_actual = nueva_ruta
            lbl_ruta_actual.value = ruta_actual
            await prefs.set("ultima_carpeta", nueva_ruta)
            escanear_canciones()
            status_text.value = f"Carpeta: {os.path.basename(ruta_actual)}"
        else:
            status_text.value = "No se pudo acceder a la carpeta."
        page.update()



    async def abrir_selector_carpeta(e=None):
        if es_ios:
            archivos = await file_picker.pick_files(
                dialog_title="Importar música",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=[ext[1:] for ext in EXTENSIONES_AUDIO],
                allow_multiple=True,
            )
            if archivos:
                nuevos, repetidos, fallidos = await asyncio.to_thread(importar_archivos, archivos, ruta_actual)
                escanear_canciones()
                page.show_dialog(ft.SnackBar(ft.Text(
                    f"Importados: {nuevos} · Ya en la biblioteca: {repetidos} · Fallidos: {fallidos}"
                )))
            return
        if es_android:
            await solicitar_permisos_almacenamiento()
        ruta_elegida = await file_picker.get_directory_path(dialog_title="Selecciona carpeta de música")
        if ruta_elegida:
            await establecer_carpeta(ruta_elegida)


    file_picker = ft.FilePicker()



    canciones_locales = []
    indice_actual = -1
    esta_reproduciendo = False
    arrastrando_slider = False

    lbl_cancion_actual = ft.Text("Ninguna canción", weight=ft.FontWeight.BOLD, size=14, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
    lbl_tiempo = ft.Text("00:00 / 00:00", size=12)
    slider_progreso = ft.Slider(min=0, max=100, value=0, expand=True)
    btn_play_pause = ft.IconButton(icon=ft.Icons.PLAY_ARROW, icon_size=32)
    lista_canciones_ui = ft.ListView(expand=True, spacing=4)

    def formatear_tiempo(ms):
        if not ms or ms < 0:
            return "00:00"
        s = int(ms // 1000)
        return f"{s // 60:02d}:{s % 60:02d}"

    async def on_position_changed(e: fta.AudioPositionChangeEvent):
        nonlocal ultimo_guardado_pos
        pos_ms = e.position.in_milliseconds if hasattr(e.position, "in_milliseconds") else int(e.position or 0)
        pos_ms = max(0, pos_ms)
        if not radio_actual_url and not arrastrando_slider and slider_progreso.max > 0:
            slider_progreso.value = min(pos_ms, slider_progreso.max)
            lbl_tiempo.value = f"{formatear_tiempo(pos_ms)} / {formatear_tiempo(slider_progreso.max)}"
            ahora = time.monotonic()
            if esta_reproduciendo and (ahora - ultimo_guardado_pos) >= 3.0:
                ultimo_guardado_pos = ahora
                page.run_task(guardar_estado_reproduccion, pos_ms)
            if not app_en_segundo_plano:
                page.update()

    
    async def on_duration_changed(e: fta.AudioDurationChangeEvent):
        dur_ms = e.duration.in_milliseconds if hasattr(e.duration, "in_milliseconds") else int(e.duration or 0)
        if not radio_actual_url and dur_ms > 0:
            slider_progreso.value = min(slider_progreso.value, dur_ms)
            slider_progreso.max = dur_ms
            lbl_tiempo.value = f"{formatear_tiempo(slider_progreso.value)} / {formatear_tiempo(dur_ms)}"
            if not app_en_segundo_plano:
                page.update()
       

    cambiando_pista = False
    ignorar_estados_hasta = 0.0

    async def on_state_changed(e: fta.AudioStateChangeEvent):
        nonlocal esta_reproduciendo
        ahora = time.monotonic()
        if e.state == fta.AudioState.COMPLETED:
            if cambiando_pista or ahora < ignorar_estados_hasta:
                return
            esta_reproduciendo = False
            btn_play_pause.icon = ft.Icons.PLAY_ARROW
            page.update()
            await siguiente_cancion(None, auto=True)
        elif e.state == fta.AudioState.PLAYING:
            esta_reproduciendo = True
            btn_play_pause.icon = ft.Icons.PAUSE
            if not app_en_segundo_plano:
                page.update()
            page.run_task(actualizar_notificacion_bloqueo)
        elif e.state in (fta.AudioState.PAUSED, fta.AudioState.STOPPED):
            if cambiando_pista or ahora < ignorar_estados_hasta:
                return
            esta_reproduciendo = False
            btn_play_pause.icon = ft.Icons.PLAY_ARROW
            page.run_task(guardar_estado_reproduccion, slider_progreso.value)
            if not app_en_segundo_plano:
                page.update()
            page.run_task(actualizar_notificacion_bloqueo)




    
    app_en_segundo_plano = False

    try:
        audio_context = fta.AudioContext(
            focus=fta.AudioFocus.GAIN,
            respect_silence=False,
            stay_awake=True,
        )
    except TypeError:
        audio_context = fta.AudioContext(
            focus=fta.AudioFocus.GAIN,
            respect_silence=False,
        )

    audio_player = fta.Audio(
        autoplay=False,
        release_mode=fta.ReleaseMode.STOP,
        context=audio_context,
        on_position_change=on_position_changed,
        on_duration_change=on_duration_changed,
        on_state_change=on_state_changed,
    )



    videos_yt_actuales = []
    indice_video_yt = -1
    reproduccion_lock = asyncio.Lock()
    token_reproduccion = 0
    modo_video_yt = False

    async def reproducir_indice(indice):
        nonlocal indice_actual, esta_reproduciendo, cambiando_pista, ignorar_estados_hasta, token_reproduccion, titulo_stream_actual

        if not canciones_locales or indice < 0 or indice >= len(canciones_locales):
            return

        nonlocal radio_actual_url, modo_video_yt
        modo_video_yt = False
        radio_actual_url = None
        slider_progreso.disabled = False
        token_reproduccion += 1
        mi_token = token_reproduccion
        anterior_idx = indice_actual
        indice_actual = indice
        titulo_stream_actual = None

        nombre = canciones_locales[indice_actual]
        lbl_cancion_actual.value = os.path.splitext(nombre)[0]
        slider_progreso.value = 0
        slider_progreso.max = 100

        if panel_lyrics_abierto:
            cargar_lyrics_cancion_actual()

        if panel_cola_abierto:
            actualizar_lista_cola_ui()


        if not app_en_segundo_plano:
            for pos in (anterior_idx, indice_actual):
                if 0 <= pos < len(lista_canciones_ui.controls):
                    tile = lista_canciones_ui.controls[pos]
                    if isinstance(tile.title, ft.Text):
                        tile.title.weight = ft.FontWeight.BOLD if pos == indice_actual else None
            page.update()

        await asyncio.sleep(0.22)
        if mi_token != token_reproduccion:
            return

        async with reproduccion_lock:
            if mi_token != token_reproduccion:
                return

            cambiando_pista = True
            ignorar_estados_hasta = time.monotonic() + 1.2
            ruta_completa = os.path.join(ruta_actual, nombre)

            try:
                if video_player:
                    configurar_modo_visual_video(False)
                    video_player.playlist = [ftv.VideoMedia(resource=ruta_completa)]
                    video_player.update()
                    await video_player.jump_to(0)
                    await video_player.play()
                    esta_reproduciendo = True
                    btn_play_pause.icon = ft.Icons.PAUSE
                    if not app_en_segundo_plano:
                        page.update()
                else:
                    audio_player.src = ruta_completa
                    audio_player.update()
                    await asyncio.sleep(0.05)
                    if mi_token != token_reproduccion:
                        return
                    await audio_player.play()
                    esta_reproduciendo = True
                    btn_play_pause.icon = ft.Icons.PAUSE
                    if not app_en_segundo_plano:
                        page.update()

                await actualizar_notificacion_bloqueo()
            finally:
                await asyncio.sleep(0.25)
                if mi_token == token_reproduccion:
                    ignorar_estados_hasta = time.monotonic() + 0.5
                cambiando_pista = False






    async def toggle_play_pause(e):
        nonlocal esta_reproduciendo
        if not radio_actual_url and not modo_video_yt and (indice_actual < 0 or indice_actual >= len(canciones_locales)):
            if canciones_locales:
                await reproducir_indice(0)
            return
        if video_player:
            if esta_reproduciendo:
                await video_player.pause()
                esta_reproduciendo = False
                await guardar_estado_reproduccion(slider_progreso.value)
            else:
                await video_player.play()
                esta_reproduciendo = True
            btn_play_pause.icon = ft.Icons.PAUSE if esta_reproduciendo else ft.Icons.PLAY_ARROW
            if not app_en_segundo_plano:
                page.update()
            await actualizar_notificacion_bloqueo()
        else:
            if esta_reproduciendo:
                await audio_player.pause()
            else:
                await audio_player.resume()

    modo_aleatorio = False
    modo_repetir = "all"  # Opciones: "all" (lista), "one" (una), "none" (no repetir)

    def toggle_aleatorio(e=None):
        nonlocal modo_aleatorio
        modo_aleatorio = not modo_aleatorio
        btn_aleatorio.icon_color = ft.Colors.AMBER_300 if modo_aleatorio else ft.Colors.GREY_500
        btn_aleatorio.tooltip = "Aleatorio: Activado" if modo_aleatorio else "Aleatorio: Desactivado"
        page.run_task(prefs.set, "modo_aleatorio", modo_aleatorio)
        page.update()

    def toggle_repetir(e=None):
        nonlocal modo_repetir
        ciclo = {"all": "one", "one": "none", "none": "all"}
        modo_repetir = ciclo[modo_repetir]

        if modo_repetir == "one":
            btn_repetir.icon = ft.Icons.REPEAT_ONE_ROUNDED
            btn_repetir.icon_color = ft.Colors.AMBER_300
            btn_repetir.tooltip = "Repetir: Canción actual"
        elif modo_repetir == "all":
            btn_repetir.icon = ft.Icons.REPEAT_ROUNDED
            btn_repetir.icon_color = ft.Colors.AMBER_300
            btn_repetir.tooltip = "Repetir: Toda la lista"
        else:
            btn_repetir.icon = ft.Icons.REPEAT_ROUNDED
            btn_repetir.icon_color = ft.Colors.GREY_500
            btn_repetir.tooltip = "Repetir: Desactivado"

        page.run_task(prefs.set, "modo_repetir", modo_repetir)
        page.update()

    btn_aleatorio = ft.IconButton(
        icon=ft.Icons.SHUFFLE_ROUNDED,
        icon_size=22,
        icon_color=ft.Colors.GREY_500,
        tooltip="Aleatorio: Desactivado",
        on_click=toggle_aleatorio,
    )

    btn_repetir = ft.IconButton(
        icon=ft.Icons.REPEAT_ROUNDED,
        icon_size=22,
        icon_color=ft.Colors.AMBER_300,
        tooltip="Repetir: Toda la lista",
        on_click=toggle_repetir,
    )

    async def siguiente_cancion(e, auto=False):
        nonlocal indice_video_yt
        if radio_actual_url:
            return
        if modo_video_yt and videos_yt_actuales:
            if auto and modo_repetir == "one" and 0 <= indice_video_yt < len(videos_yt_actuales):
                siguiente_idx = indice_video_yt
            elif modo_aleatorio and len(videos_yt_actuales) > 1:
                candidatos = [i for i in range(len(videos_yt_actuales)) if i != indice_video_yt]
                siguiente_idx = random.choice(candidatos)
            elif auto and modo_repetir == "none" and indice_video_yt == len(videos_yt_actuales) - 1:
                return
            else:
                siguiente_idx = (indice_video_yt + 1) % len(videos_yt_actuales)
            indice_video_yt = siguiente_idx
            v_url, titulo = videos_yt_actuales[indice_video_yt]
            await reproducir_video_youtube(v_url, titulo, idx_lista=indice_video_yt)
            return

        if canciones_locales:
            total = len(canciones_locales)
            base = indice_actual if 0 <= indice_actual < total else -1

            if auto and modo_repetir == "one" and base >= 0:
                await reproducir_indice(base)
                return

            if modo_aleatorio and total > 1:
                candidatos = [i for i in range(total) if i != base]
                await reproducir_indice(random.choice(candidatos))
                return

            if auto and modo_repetir == "none" and (base + 1) >= total:
                return

            await reproducir_indice((base + 1) % total)

    async def anterior_cancion(e):
        nonlocal indice_video_yt
        if radio_actual_url:
            return
        if modo_video_yt and videos_yt_actuales:
            anterior_idx = (indice_video_yt - 1) % len(videos_yt_actuales)
            indice_video_yt = anterior_idx
            v_url, titulo = videos_yt_actuales[indice_video_yt]
            await reproducir_video_youtube(v_url, titulo, idx_lista=indice_video_yt)
            return

        if canciones_locales:
            total = len(canciones_locales)
            base = indice_actual if 0 <= indice_actual < total else 0
            if modo_aleatorio and total > 1:
                candidatos = [i for i in range(total) if i != base]
                await reproducir_indice(random.choice(candidatos))
            else:
                await reproducir_indice((base - 1) % total)





    def on_slider_start(e):
        nonlocal arrastrando_slider
        arrastrando_slider = True

 
    async def on_slider_end(e):
        nonlocal arrastrando_slider
        arrastrando_slider = False
        ms_destino = int(e.control.value)
        destino = ft.Duration(milliseconds=ms_destino)
        page.run_task(guardar_estado_reproduccion, ms_destino)
        if video_player:
            await video_player.seek(destino)
        else:
            await audio_player.seek(destino)
        if centro_multimedia:
            await actualizar_notificacion_bloqueo()




    lyrics_buscadas = set()
    descargando_lyrics = False
    lineas_lrc_actuales = []   # Lista de tuplas (ms, texto)
    indice_linea_lrc = -1
    panel_lyrics_abierto = False

    def obtener_ruta_lyrics(nombre_archivo):
        base = os.path.splitext(nombre_archivo)[0]
        carpeta_lyrics = os.path.join(ruta_actual, ".lyrics")
        for carpeta in (carpeta_lyrics, ruta_actual):
            for ext in (".lrc", ".txt"):
                ruta_lyr = os.path.join(carpeta, base + ext)
                if os.path.isfile(ruta_lyr):
                    return ruta_lyr
        return None

    def parsear_lrc(contenido):
        patron = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)")
        resultado = []
        for linea in contenido.splitlines():
            m = patron.match(linea.strip())
            if m:
                mins = int(m.group(1))
                segs = float(m.group(2))
                texto = m.group(3).strip()
                ms = int((mins * 60 + segs) * 1000)
                if texto:
                    resultado.append((ms, texto))
        resultado.sort(key=lambda x: x[0])
        return resultado

    def _buscar_lyrics_online(titulo_busqueda):
        limpio = re.sub(r"\(.*?\)|\[.*?\]|official\s*(music\s*)?video|audio|lyrics|letra", "", titulo_busqueda, flags=re.IGNORECASE).strip()
        for consulta in dict.fromkeys([limpio, titulo_busqueda]):
            if not consulta:
                continue
            try:
                q = urllib.parse.quote(consulta)
                host = "lrclib.net"
                endpoint = "/api/search?q=" + q
                url_api = "https://" + host + endpoint
                req = urllib.request.Request(url_api, headers={"User-Agent": "DescargadorParalelo/1.0"})
                with urllib.request.urlopen(req, timeout=10) as resp:
                    datos = json.loads(resp.read().decode("utf-8", errors="ignore"))
                if isinstance(datos, list) and datos:
                    for item in datos:
                        if item.get("syncedLyrics"):
                            return item["syncedLyrics"], ".lrc"
                    for item in datos:
                        if item.get("plainLyrics"):
                            return item["plainLyrics"], ".txt"
            except Exception:
                continue
        return None, None


    def descargar_lyrics_faltantes():
        nonlocal descargando_lyrics
        if descargando_lyrics:
            return
        descargando_lyrics = True

        def _ini():
            btn_lyrics.disabled = True
            status_text.value = "Buscando letras (lyrics)..."
        ui_sync(_ini)

        try:
            carpeta_snap = ruta_actual
            carpeta_lyrics = os.path.join(carpeta_snap, ".lyrics")
            os.makedirs(carpeta_lyrics, exist_ok=True)
            pendientes = [
                f for f in list(canciones_locales)
                if (carpeta_snap, f) not in lyrics_buscadas and obtener_ruta_lyrics(f) is None
            ]
            if not pendientes:
                ui_sync(lambda: setattr(status_text, "value", "Letras al día"))
                return

            encontradas = 0
            total = len(pendientes)
            for idx, archivo in enumerate(pendientes):
                if ruta_actual != carpeta_snap:
                    return
                lyrics_buscadas.add((carpeta_snap, archivo))
                base_nombre = os.path.splitext(archivo)[0]
                ui_sync(lambda i=idx: setattr(status_text, "value", f"Letra {i + 1}/{total}..."))

                contenido, ext = _buscar_lyrics_online(base_nombre)
                if contenido:
                    with open(os.path.join(carpeta_lyrics, base_nombre + ext), "w", encoding="utf-8") as f:
                        f.write(contenido)
                    encontradas += 1

            ui_sync(lambda: setattr(status_text, "value", f"Letras encontradas: {encontradas}"))
            if panel_lyrics_abierto:
                ui_sync(cargar_lyrics_cancion_actual)
        finally:
            descargando_lyrics = False
            ui_sync(lambda: setattr(btn_lyrics, "disabled", False))

    def iniciar_descarga_lyrics(e=None):
        for k in [k for k in lyrics_buscadas if k[0] == ruta_actual]:
            lyrics_buscadas.discard(k)
        page.run_thread(descargar_lyrics_faltantes)



    
    

    btn_play_pause.on_click = lambda e: page.run_task(toggle_play_pause, e)
    slider_progreso.on_change_start = on_slider_start
    # slider_progreso.on_change_end = on_slider_end
    slider_progreso.on_change_end = lambda e: page.run_task(on_slider_end, e)

    caratulas_buscadas = set()
    descargando_caratulas = False



    def obtener_caratula(nombre_archivo):
        base = os.path.splitext(nombre_archivo)[0]
        carpeta_caratulas = os.path.join(ruta_actual, ".caratulas")

        for carpeta in (carpeta_caratulas, ruta_actual):
            for ext in (".jpg", ".jpeg", ".png", ".webp"):
                ruta_img = os.path.join(carpeta, base + ext)
                if os.path.isfile(ruta_img):
                    return ruta_img
        return None

    def extraer_caratula_embebida(nombre_archivo):
        base = os.path.splitext(nombre_archivo)[0]
        carpeta_caratulas = os.path.join(ruta_actual, ".caratulas")
        try:
            import mutagen
            ruta_audio = os.path.join(ruta_actual, nombre_archivo)
            audio = mutagen.File(ruta_audio)
            datos_img = None
            if audio and getattr(audio, "tags", None):
                for tag in audio.tags.values():
                    if hasattr(tag, "data"):
                        datos_img = tag.data
                        break
                if not datos_img and "covr" in audio.tags:
                    datos_img = bytes(audio.tags["covr"][0])
            if datos_img:
                os.makedirs(carpeta_caratulas, exist_ok=True)
                ruta_guardada = os.path.join(carpeta_caratulas, base + ".jpg")
                with open(ruta_guardada, "wb") as f:
                    f.write(datos_img)
                return ruta_guardada
        except Exception:
            pass
        return None

    def iniciar_descarga_caratulas(e=None):
        claves_carpeta = [k for k in caratulas_buscadas if k[0] == ruta_actual]
        for k in claves_carpeta:
            caratulas_buscadas.discard(k)
        page.run_thread(descargar_caratulas_faltantes)


    def escanear_canciones(e=None):
        nonlocal canciones_locales, indice_actual
        anterior = canciones_locales[indice_actual] if 0 <= indice_actual < len(canciones_locales) else None
        try:
            archivos = [
                f for f in os.listdir(ruta_actual)
                if os.path.isfile(os.path.join(ruta_actual, f)) and f.lower().endswith(EXTENSIONES_AUDIO)
            ]
            archivos.sort(key=lambda x: os.path.getmtime(os.path.join(ruta_actual, x)), reverse=True)
            canciones_locales = archivos
        except Exception as err:
            canciones_locales = []
            lista_canciones_ui.controls.clear()
            lista_canciones_ui.controls.append(
                ft.Text(f"No se pudo leer la carpeta de música. ({err})", color=ft.Colors.RED_300, size=12)
            )
            page.update()
            return

        
        indice_actual = canciones_locales.index(anterior) if anterior in canciones_locales else -1
        actualizar_lista_ui()




    
    def actualizar_lista_ui():
        lista_canciones_ui.controls.clear()
        for i, archivo in enumerate(canciones_locales):
            es_actual = (i == indice_actual)
            ruta_caratula = obtener_caratula(archivo)

            if ruta_caratula:
                img = ft.Image(
                    src=ruta_caratula,
                    width=42,
                    height=42,
                    fit=ft.BoxFit.COVER,
                )
                miniatura = ft.Container(
                    width=42,
                    height=42,
                    border_radius=6,
                    clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                    content=ft.Stack(
                        [
                            img,
                            ft.Container(
                                bgcolor=ft.Colors.BLACK_54,
                                alignment=ft.Alignment.CENTER,
                                content=ft.Icon(ft.Icons.GRAPHIC_EQ, size=20, color=ft.Colors.WHITE),
                            ),
                        ]
                    ) if es_actual else img,
                )
            else:
                miniatura = ft.Container(
                    width=42,
                    height=42,
                    border_radius=6,
                    bgcolor=ft.Colors.GREY_800,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Icon(
                        ft.Icons.GRAPHIC_EQ if es_actual else ft.Icons.MUSIC_NOTE,
                        size=20,
                    ),
                )

            lista_canciones_ui.controls.append(
                ft.ListTile(
                    dense=True,
                    content_padding=ft.Padding.symmetric(horizontal=4, vertical=2),
                    leading=miniatura,
                    title=ft.Text(
                        os.path.splitext(archivo)[0],
                        size=12,
                        weight=ft.FontWeight.BOLD if es_actual else None,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    on_click=lambda e, idx=i: page.run_task(reproducir_indice, idx),
                )
            )
        page.update()

    
           
    url_input = ft.TextField(
        label="Enlace de la lista de reproducción",
        hint_text="https://youtube.com...",
        expand=True
    )

    status_text = ft.Text("Listo para descargar", size=14)
    progress_bar = ft.ProgressBar(width=400, value=0, visible=False)
    log_column = ft.Column(scroll=ft.ScrollMode.AUTO, expand=True)

    
    ui_lock = threading.Lock()
    descarga_en_curso = False

    async def _ejecutar_en_ui(fn):
        try:
            fn()
            page.update()
        except Exception:
            pass

    def ui_sync(fn):
        try:
            page.run_task(_ejecutar_en_ui, fn)
        except Exception:
            pass

    def log(mensaje):
        def _agregar():
            log_column.controls.append(ft.Text(mensaje, size=12, selectable=True))
            if len(log_column.controls) > 150:
                log_column.controls = log_column.controls[-150:]
        ui_sync(_agregar)

    def _descargar_bytes_url(url_img):
        if not url_img:
            return None
        url_limpia = url_img.split("?")[0]
        candidatas = []
        if "i.ytimg.com" in url_limpia:
            url_jpg = url_limpia.replace("/vi_webp/", "/vi/").replace(".webp", ".jpg")
            candidatas.extend([url_jpg, url_limpia])
        else:
            candidatas.append(url_img)

        for u in dict.fromkeys(candidatas):
            try:
                req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = resp.read()
                    if data and len(data) > 500:
                        return data
            except Exception:
                continue
        return None

    def incrustar_caratula_en_audio(ruta_audio, thumb_url, carpeta_caratulas, base_nombre):
        os.makedirs(carpeta_caratulas, exist_ok=True)
        datos_img = None

        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            ruta_test = os.path.join(carpeta_caratulas, base_nombre + ext)
            if os.path.isfile(ruta_test):
                with open(ruta_test, "rb") as f:
                    datos_img = f.read()
                break

        if not datos_img and thumb_url:
            datos_img = _descargar_bytes_url(thumb_url)
            if datos_img:
                ext_out = ".webp" if datos_img[:4] == b"RIFF" else ".jpg"
                ruta_guardada = os.path.join(carpeta_caratulas, base_nombre + ext_out)
                with open(ruta_guardada, "wb") as f:
                    f.write(datos_img)

        if not datos_img:
            return False

        try:
            from mutagen.mp4 import MP4, MP4Cover
            from mutagen.id3 import ID3, APIC

            if ruta_audio.lower().endswith((".m4a", ".mp4")):
                audio = MP4(ruta_audio)
                fmt = MP4Cover.FORMAT_PNG if datos_img[:8] == b"\x89PNG\r\n\x1a\n" else MP4Cover.FORMAT_JPEG
                audio["covr"] = [MP4Cover(datos_img, imageformat=fmt)]
                audio.save()
            elif ruta_audio.lower().endswith(".mp3"):
                tags = ID3(ruta_audio)
                tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=datos_img))
                tags.save()
        except Exception:
            pass
        return True

    def _buscar_caratula_itunes(termino):
        try:
            q = urllib.parse.quote(termino)
            url_api = f"https://itunes.apple.com/search?term={q}&media=music&limit=1"
            data = _descargar_bytes_url(url_api)
            if not data:
                return None
            import json
            res = json.loads(data.decode("utf-8", errors="ignore"))
            items = res.get("results") or []
            if items and items[0].get("artworkUrl100"):
                return items[0]["artworkUrl100"].replace("100x100bb", "600x600bb")
        except Exception:
            pass
        return None

    def descargar_caratulas_faltantes():
        nonlocal descargando_caratulas
        if descargando_caratulas:
            return
        descargando_caratulas = True

        def _iniciar_ui():
            btn_caratulas.disabled = True
            status_text.value = "Buscando carátulas..."
        ui_sync(_iniciar_ui)

        try:
            carpeta_actual_snap = ruta_actual
            carpeta_caratulas = os.path.join(carpeta_actual_snap, ".caratulas")
            copia_canciones = list(canciones_locales)
            hubo_cambios = False

            for archivo in copia_canciones:
                if ruta_actual != carpeta_actual_snap:
                    return
                if obtener_caratula(archivo) is None:
                    if extraer_caratula_embebida(archivo):
                        hubo_cambios = True

            if hubo_cambios and ruta_actual == carpeta_actual_snap:
                ui_sync(actualizar_lista_ui)
                hubo_cambios = False

            pendientes = [
                f for f in copia_canciones
                if (carpeta_actual_snap, f) not in caratulas_buscadas and obtener_caratula(f) is None
            ]
            if not pendientes:
                ui_sync(lambda: setattr(status_text, "value", "Carátulas al día"))
                return

            opts = {
                "extract_flat": True,
                "quiet": True,
                "no_warnings": True,
                "ignoreerrors": True,
                "socket_timeout": 10,
            }
            yt_img_base = "https://i.ytimg.com/vi/"
            encontradas = 0
            ultimo_error = ""
            total_pendientes = len(pendientes)

            with yt_dlp.YoutubeDL(opts) as ydl:
                for idx_p, archivo in enumerate(pendientes):
                    if ruta_actual != carpeta_actual_snap:
                        return
                    caratulas_buscadas.add((carpeta_actual_snap, archivo))
                    base_nombre, _ = os.path.splitext(archivo)
                    ui_sync(lambda i=idx_p: setattr(status_text, "value", f"Carátula {i + 1}/{total_pendientes}..."))

                    thumb_url = None
                    try:
                        info = ydl.extract_info(f"ytsearch1:{base_nombre}", download=False)
                        entries = [e for e in (info.get("entries") or []) if e] if info else []
                        if entries:
                            primer_res = entries[0]
                            vid_id = primer_res.get("id")
                            thumbs = primer_res.get("thumbnails") or []
                            thumb_url = (
                                primer_res.get("thumbnail")
                                or (thumbs[-1].get("url") if thumbs and isinstance(thumbs[-1], dict) else None)
                                or (f"{yt_img_base}{vid_id}/hqdefault.jpg" if vid_id else None)
                            )
                    except Exception as err:
                        ultimo_error = str(err)[:45]

                    if not thumb_url:
                        thumb_url = _buscar_caratula_itunes(base_nombre)

                    if not thumb_url:
                        continue

                    ruta_audio = os.path.join(carpeta_actual_snap, archivo)
                    if incrustar_caratula_en_audio(ruta_audio, thumb_url, carpeta_caratulas, base_nombre):
                        encontradas += 1
                        hubo_cambios = True
                        if encontradas % 5 == 0 and ruta_actual == carpeta_actual_snap:
                            ui_sync(actualizar_lista_ui)
                            hubo_cambios = False

            if hubo_cambios and ruta_actual == carpeta_actual_snap:
                ui_sync(actualizar_lista_ui)

            msg_final = f"Carátulas encontradas: {encontradas}"
            if encontradas == 0 and ultimo_error:
                msg_final += f" ({ultimo_error})"
            ui_sync(lambda: setattr(status_text, "value", msg_final))
        finally:
            descargando_caratulas = False
            ui_sync(lambda: setattr(btn_caratulas, "disabled", False))


    def descargar_playlist(url, max_hilos, pistas=None):
        nonlocal descarga_en_curso
        if descarga_en_curso:
            log("⚠ Ya hay una descarga en curso. Espera a que termine.")
            return

        descarga_en_curso = True
        try:
            destino_descarga = ruta_actual
            os.makedirs(destino_descarga, exist_ok=True)

            def _prep_ui():
                btn_descargar.disabled = True
                log_column.controls = []
                status_text.value = "Extrayendo canciones de la lista..."
                progress_bar.visible = True
                progress_bar.value = None
            ui_sync(_prep_ui)

            ydl_extract_opts = {
                'extract_flat': 'in_playlist',
                'noplaylist': False,
                'quiet': True,
                'ignoreerrors': True,
                'no_warnings': True,
            }

            if pistas is not None:
                urls_videos = pistas
            else:
                urls_videos = []
                try:
                    with yt_dlp.YoutubeDL(ydl_extract_opts) as ydl:
                        info = ydl.extract_info(url, download=False)
                        if info and 'entries' in info and info['entries']:
                            for entry in info['entries']:
                                if not entry:
                                    continue
                                vid_id = entry.get('id')
                                v_url = entry.get('url')
                                if v_url and not v_url.startswith("http"):
                                    v_url = f"https://www.youtube.com/watch?v={v_url}"
                                elif not v_url and vid_id:
                                    v_url = f"https://www.youtube.com/watch?v={vid_id}"
                                if v_url:
                                    urls_videos.append((v_url, entry.get('title') or vid_id or "Vídeo"))
                        elif info:
                            urls_videos = [(url, info.get('title') or "Vídeo")]
                except Exception as e:
                    def _err_lista(mensaje=str(e)):
                        status_text.value = f"Error al leer lista: {mensaje[:65]}"
                        btn_descargar.disabled = False
                        progress_bar.visible = False
                    ui_sync(_err_lista)
                    return

            total = len(urls_videos)
            if total == 0:
                def _sin_videos():
                    status_text.value = "No se encontraron videos."
                    btn_descargar.disabled = False
                    progress_bar.visible = False
                ui_sync(_sin_videos)
                return

            completadas = 0
            exitosas = 0
            fallidas = 0

            def _inicio_desc():
                progress_bar.value = 0
                status_text.value = f"Descargando 0 de {total} ({max_hilos} hilos)..."
            ui_sync(_inicio_desc)

            def descargar_una(item):
                nonlocal completadas, exitosas, fallidas
                video_url, titulo_previo = item
                carpeta_caratulas = os.path.join(destino_descarga, ".caratulas")

                ydl_opts = {
                    'format': 'bestaudio[ext=m4a]/bestaudio/best[ext=mp4][acodec!=none]',
                    'noplaylist': True,
                    'outtmpl': {
                        'default': f'{destino_descarga}/%(title)s.%(ext)s',
                        'thumbnail': f'{carpeta_caratulas}/%(title)s.%(ext)s',
                    },
                    'writethumbnail': True,
                    'ignoreerrors': False,
                    'abort_on_error': False,
                    'quiet': True,
                    'no_warnings': True,
                    'retries': 3,
                    'fragment_retries': 3,
                }

                try:
                    os.makedirs(carpeta_caratulas, exist_ok=True)
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        info_video = ydl.extract_info(video_url, download=True)
                        if not info_video:
                            raise RuntimeError("Vídeo privado, eliminado o no disponible")
                        if "entries" in info_video:
                            info_video = next((p for p in info_video["entries"] if p), None)
                            if not info_video:
                                raise RuntimeError("Sin coincidencias en YouTube")
                        ruta_archivo = ydl.prepare_filename(info_video)
                        if not os.path.exists(ruta_archivo):
                            raise RuntimeError("No se generó el archivo descargado")
                        titulo_real = info_video.get('title') or titulo_previo
                        base_nombre, _ = os.path.splitext(os.path.basename(ruta_archivo))

                        try:
                            incrustar_caratula_en_audio(
                                ruta_archivo, info_video.get("thumbnail"), carpeta_caratulas, base_nombre
                            )
                        except Exception:
                            pass
                        with ui_lock:
                            exitosas += 1
                        log(f"✔ Descarga finalizada: {titulo_real}")
                except BaseException as e:
                    with ui_lock:
                        fallidas += 1
                    msg_error = str(e).replace("ERROR: ", "").strip() or "Error desconocido"
                    log(f"✖ Falló ({titulo_previo}): {msg_error[:75]}")
                finally:
                    with ui_lock:
                        completadas += 1
                        c_snap, e_snap, f_snap = completadas, exitosas, fallidas
                    def _prog():
                        progress_bar.value = c_snap / total
                        status_text.value = f"Progreso: {c_snap}/{total} (✔ {e_snap} | ✖ {f_snap})"
                    ui_sync(_prog)

            with ThreadPoolExecutor(max_workers=max_hilos) as executor:
                futures = [executor.submit(descargar_una, item) for item in urls_videos]
                for f in futures:
                    try:
                        f.result()
                    except BaseException:
                        pass

            def _fin_total():
                escanear_canciones()
                status_text.value = f"¡Finalizado! ✔ {exitosas} descargadas | ✖ {fallidas} fallidas"
                btn_descargar.disabled = False
            ui_sync(_fin_total)
        except OSError as err:
            def _error_destino(mensaje=str(err)):
                status_text.value = f"No se pudo escribir en la biblioteca: {mensaje}"
                btn_descargar.disabled = False
                progress_bar.visible = False
            ui_sync(_error_destino)
        finally:
            descarga_en_curso = False


    def iniciar_descarga_desde_busqueda(url_destino, hilos):
        url_input.value = url_destino
        tabs.selected_index = 2
        page.update()
        threading.Thread(target=descargar_playlist, args=(url_destino, hilos), daemon=True).start()

    def iniciar_click(e):
        url = url_input.value.strip()
        if not url:
            status_text.value = "Por favor, introduce un enlace válido."
            page.update()
            return
        max_hilos = os.cpu_count() or 4
        threading.Thread(target=descargar_playlist, args=(url, max_hilos), daemon=True).start()

    btn_descargar = ft.Button("Descargar Todo", icon=ft.Icons.DOWNLOAD, on_click=iniciar_click)

    # escanear_canciones()  # <-- AÑADIR ANTES DE page.add
    btn_caratulas = ft.Button("Carátulas", icon=ft.Icons.IMAGE_SEARCH, on_click=iniciar_descarga_caratulas)
    btn_lyrics = ft.Button("Lyrics", icon=ft.Icons.LYRICS, on_click=iniciar_descarga_lyrics)

    vista_biblioteca = ft.Container(
        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        expand=True,
        content=ft.Column([
            ft.Row([
                ft.Button("Importar música" if es_ios else "Elegir carpeta", icon=ft.Icons.FOLDER_OPEN, on_click=abrir_selector_carpeta),
                btn_caratulas,
                btn_lyrics,
                ft.IconButton(icon=ft.Icons.REFRESH, tooltip="Actualizar", on_click=escanear_canciones),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True),
            ft.Row([ft.Icon(ft.Icons.FOLDER, size=14, color=ft.Colors.GREY_400), lbl_ruta_actual]),
            ft.Divider(height=1),
            lista_canciones_ui
        ], expand=True, spacing=8)
    )


    vista_descargador = ft.Container(
        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        expand=True,
        content=ft.Column([
            ft.Row([url_input]),
            ft.Row([btn_descargar, status_text], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True),
            progress_bar,
            ft.Divider(height=1),
            log_column
        ], expand=True, spacing=10)
    )

    fuente_busqueda = "youtube"  # Opciones: "youtube" o "spotify"

    def cambiar_fuente_busqueda(e=None):
        nonlocal fuente_busqueda
        if fuente_busqueda == "youtube":
            fuente_busqueda = "spotify"
            btn_fuente_busqueda.icon = ft.Icons.ALBUM
            btn_fuente_busqueda.icon_color = ft.Colors.GREEN_400
            btn_fuente_busqueda.tooltip = "Buscando en Spotify (pulsa para cambiar a YouTube)"
            busqueda_input.label = "Buscar en Spotify"
            busqueda_input.hint_text = "Canciones o playlists en Spotify..."
        else:
            fuente_busqueda = "youtube"
            btn_fuente_busqueda.icon = ft.Icons.ONDEMAND_VIDEO
            btn_fuente_busqueda.icon_color = ft.Colors.RED_400
            btn_fuente_busqueda.tooltip = "Buscando en YouTube (pulsa para cambiar a Spotify)"
            busqueda_input.label = "Buscar en YouTube"
            busqueda_input.hint_text = "Artista, canción o vídeo..."
        marca_busqueda.visible = fuente_busqueda == "spotify"
        lista_resultados_yt.controls.clear()
        status_busqueda.value = "Escribe algo para buscar"
        page.update()

    btn_fuente_busqueda = ft.IconButton(
        icon=ft.Icons.ONDEMAND_VIDEO,
        icon_color=ft.Colors.RED_400,
        tooltip="Buscando en YouTube (pulsa para cambiar a Spotify)",
        on_click=cambiar_fuente_busqueda,
    )

    busqueda_input = ft.TextField(
        label="Buscar en YouTube",
        hint_text="Artista, canción o vídeo...",
        expand=True,
        on_submit=lambda e: ejecutar_busqueda(e),
    )
    marca_busqueda = ft.Image(src="spotify-white.png", width=90, visible=False)
    status_busqueda = ft.Text("Escribe algo para buscar", size=12, color=ft.Colors.GREY_400)
    lista_resultados_yt = ft.ListView(expand=True, spacing=6)


    async def on_video_position_change(e):
        nonlocal ultimo_guardado_pos
        pos_ms = e.data.in_milliseconds if hasattr(e.data, "in_milliseconds") else int(e.data or 0)
        pos_ms = max(0, pos_ms)
        if not radio_actual_url and not arrastrando_slider and slider_progreso.max > 0:
            slider_progreso.value = min(pos_ms, slider_progreso.max)
            lbl_tiempo.value = f"{formatear_tiempo(pos_ms)} / {formatear_tiempo(slider_progreso.max)}"
            ahora = time.monotonic()
            if esta_reproduciendo and not modo_video_yt and (ahora - ultimo_guardado_pos) >= 3.0:
                ultimo_guardado_pos = ahora
                page.run_task(guardar_estado_reproduccion, pos_ms)
            if panel_lyrics_abierto and lineas_lrc_actuales:
                actualizar_resaltado_lyrics(pos_ms)
            if not app_en_segundo_plano:
                page.update()


    async def on_video_duration_change(e):
        dur_ms = e.data.in_milliseconds if hasattr(e.data, "in_milliseconds") else int(e.data or 0)
        if not radio_actual_url and dur_ms > 0:
            slider_progreso.value = min(slider_progreso.value, dur_ms)
            slider_progreso.max = dur_ms
            lbl_tiempo.value = f"{formatear_tiempo(slider_progreso.value)} / {formatear_tiempo(dur_ms)}"
            if centro_multimedia:
                await actualizar_notificacion_bloqueo()
            if not app_en_segundo_plano:
                page.update()

    async def on_video_complete(e):
        nonlocal esta_reproduciendo, ignorar_estados_hasta
        ahora = time.monotonic()
        if not e.data or cambiando_pista or ahora < ignorar_estados_hasta:
            return
        ignorar_estados_hasta = ahora + 1.5  # Evita doble salto o bucle
        esta_reproduciendo = False
        btn_play_pause.icon = ft.Icons.PLAY_ARROW
        page.update()
        await siguiente_cancion(None, auto=True)


    video_player = ftv.Video(
        playlist=[],
        playlist_mode=ftv.PlaylistMode.NONE,  # <-- EVITA EL LOOP NATIVO
        aspect_ratio=16 / 9,
        autoplay=False,
        pause_upon_entering_background_mode=False,
        expand=True,
        fill_color=ft.Colors.BLACK,
        on_position_change=on_video_position_change,
        on_duration_change=on_video_duration_change,
        on_complete=on_video_complete,
    ) if ftv else None


    lbl_video_mini = ft.Text("", size=12, weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True)
    fila_cabecera_video = ft.Row([
        lbl_video_mini,
        ft.IconButton(
            icon=ft.Icons.CLOSE,
            icon_size=18,
            tooltip="Cerrar vídeo",
            on_click=lambda e: page.run_task(cerrar_reproductor_video, e),
        ),
    ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER, visible=False)

    box_video_surface = ft.Container(
        height=1,
        width=1,
        opacity=0,
        border_radius=6,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        content=video_player if video_player else ft.Container(),
    )

    contenedor_video_mini = ft.Container(
        visible=bool(video_player),
        bgcolor=ft.Colors.TRANSPARENT,
        border_radius=8,
        padding=0,
        content=ft.Column([fila_cabecera_video, box_video_surface], spacing=4),
    )

    def configurar_modo_visual_video(mostrar_video):
        fila_cabecera_video.visible = mostrar_video
        if mostrar_video:
            contenedor_video_mini.bgcolor = ft.Colors.BLACK
            contenedor_video_mini.padding = 6
            contenedor_video_mini.border = ft.Border.all(1, ft.Colors.GREY_800)
            box_video_surface.height = 180
            box_video_surface.width = None
            box_video_surface.opacity = 1
        else:
            contenedor_video_mini.bgcolor = ft.Colors.TRANSPARENT
            contenedor_video_mini.padding = 0
            contenedor_video_mini.border = None
            box_video_surface.height = 1
            box_video_surface.width = 1
            box_video_surface.opacity = 0

    async def cerrar_reproductor_video(e=None):
        nonlocal esta_reproduciendo, titulo_stream_actual, modo_video_yt, token_reproduccion
        token_reproduccion += 1
        if video_player and modo_video_yt:
            try:
                await video_player.pause()
                video_player.playlist = []
            except Exception:
                pass
            esta_reproduciendo = False
            titulo_stream_actual = None
            if centro_multimedia:
                centro_multimedia.vaciar()
            btn_play_pause.icon = ft.Icons.PLAY_ARROW
            lbl_cancion_actual.value = "Ninguna canción"
        modo_video_yt = False
        configurar_modo_visual_video(False)
        page.update()

    async def reproducir_video_youtube(video_url, titulo, idx_lista=None):
        nonlocal indice_actual, esta_reproduciendo, indice_video_yt, modo_video_yt, radio_actual_url, token_reproduccion
        token_reproduccion += 1
        mi_token = token_reproduccion
        radio_actual_url = None
        slider_progreso.disabled = False
        es_solo_audio_spotify = video_url.startswith("ytsearch1:")
        indice_actual = -1
        if idx_lista is not None:
            indice_video_yt = idx_lista
        lbl_cancion_actual.value = f"Cargando: {titulo}..."
        lbl_video_mini.value = titulo
        slider_progreso.value = 0
        slider_progreso.max = 100
        if panel_lyrics_abierto:
            cargar_lyrics_cancion_actual(titulo_custom=titulo)

        page.update()

        def extraer_stream():
            fmt = (
                "best[ext=mp4][vcodec!=none][acodec!=none]/"
                "best/bestvideo[height<=1080][ext=mp4][protocol=https]+bestaudio[ext=m4a][protocol=https]/"
                "bestvideo[protocol=https]+bestaudio[protocol=https]"
            ) if video_player and not es_solo_audio_spotify else "bestaudio[ext=m4a]/bestaudio/best"
            opts = {
                "format": fmt,
                "quiet": True,
                "no_warnings": True,
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(video_url, download=False)
                if info and "entries" in info:
                    info = next((p for p in info["entries"] if p), None)
                if not info:
                    return None, titulo, {}
                url_directa = info.get("url")
                headers = info.get("http_headers") or {}
                if not url_directa and info.get("requested_formats"):
                    # mpv reproduce las dos pistas sincronizadas sin invocar FFmpeg.
                    pistas = [f["url"] for f in info["requested_formats"]]
                    if not all(urllib.parse.urlsplit(u).scheme == "https" for u in pistas):
                        raise ValueError("Se esperaba una pista HTTPS")
                    recursos = [f"%{len(u.encode('utf-8'))}%{u}" for u in pistas]
                    url_directa = "edl://!no_clip;" + ";!new_stream;!no_clip;".join(recursos)
                    headers = info["requested_formats"][0].get("http_headers") or headers
                return url_directa, info.get("title", titulo), headers

        try:
            loop = asyncio.get_running_loop()
            stream_url, titulo_real, headers = await loop.run_in_executor(None, extraer_stream)
            if mi_token != token_reproduccion:
                return
            if not stream_url:
                status_busqueda.value = "No se pudo obtener el vídeo."
                page.update()
                return

            lbl_cancion_actual.value = titulo_real
            lbl_video_mini.value = titulo_real

            modo_video_yt = True

            if video_player:
                try:
                    await video_player.pause()
                except Exception:
                    pass

                if mi_token != token_reproduccion:
                    return
                configurar_modo_visual_video(not es_solo_audio_spotify)
                video_player.playlist = [ftv.VideoMedia(resource=stream_url, http_headers=headers)]
                video_player.update()
                await asyncio.sleep(0.1)
                await video_player.jump_to(0)
                await video_player.play()
                esta_reproduciendo = True
                btn_play_pause.icon = ft.Icons.PAUSE
                page.update()
            else:
                audio_player.src = stream_url
                audio_player.update()
                await asyncio.sleep(0.1)
                await audio_player.play()
                esta_reproduciendo = True
                btn_play_pause.icon = ft.Icons.PAUSE
                page.update()

            if panel_cola_abierto:
                actualizar_lista_cola_ui()
                page.update()
            page.run_task(actualizar_notificacion_bloqueo, titulo_custom=titulo_real)


        except Exception as err:
            if mi_token != token_reproduccion:
                return
            lbl_cancion_actual.value = "Error al reproducir vídeo"
            msg_err = str(err) or type(err).__name__
            status_busqueda.value = f"Error: {msg_err[:65]}"
            page.update()


    async def on_lifecycle_change(e: ft.AppLifecycleStateChangeEvent):
        nonlocal app_en_segundo_plano
        if e.state in (ft.AppLifecycleState.PAUSE, ft.AppLifecycleState.HIDE, ft.AppLifecycleState.INACTIVE):
            app_en_segundo_plano = True
        elif e.state == ft.AppLifecycleState.RESUME:
            app_en_segundo_plano = False
            try:
                page.update()
            except Exception:
                pass


    page.on_app_lifecycle_state_change = on_lifecycle_change



    async def reproducir_desde_cola(pistas, indice):
        nonlocal videos_yt_actuales
        videos_yt_actuales = pistas
        url, titulo = pistas[indice]
        await reproducir_video_youtube(url, titulo, indice)

    def buscar_youtube_click(e=None):
        query = busqueda_input.value.strip()
        if not query:
            return
        status_busqueda.value = "Buscando vídeos y colecciones en YouTube..."
        lista_resultados_yt.controls = []
        page.update()

        def tarea_busqueda():
            yt_watch_base = "https://www.youtube.com/watch?v="
            yt_playlist_base = "https://www.youtube.com/playlist?list="
            yt_img_base = "https://i.ytimg.com/vi/"

            ydl_search_opts = {
                "extract_flat": "in_playlist",
                "quiet": True,
                "no_warnings": True,
                "ignoreerrors": True,
                "socket_timeout": 10,
            }

            entries_listas = []
            entries_videos = []

            try:
                query_encoded = urllib.parse.quote(query)
                url_listas = f"https://www.youtube.com/results?search_query={query_encoded}&sp=EgIQAw%3D%3D"
                with yt_dlp.YoutubeDL({**ydl_search_opts, "playlistend": 8}) as ydl_pl:
                    res_pl = ydl_pl.extract_info(url_listas, download=False)
                    entries_listas = [e for e in ((res_pl or {}).get("entries") or []) if e]
            except Exception:
                entries_listas = []

            try:
                with yt_dlp.YoutubeDL(ydl_search_opts) as ydl:
                    res = ydl.extract_info(f"ytsearch25:{query}", download=False)
                    entries_videos = [e for e in ((res or {}).get("entries") or []) if e]
            except Exception as err:
                def _err_busq(mensaje=str(err)):
                    status_busqueda.value = f"Error de búsqueda: {mensaje[:65]}"
                ui_sync(_err_busq)
                return

            nuevos_controles = []
            nueva_lista_videos = []
            ids_vistos = set()

            for item in entries_listas + entries_videos:
                titulo = item.get("title") or "Sin título"
                canal = item.get("uploader") or item.get("channel") or ""
                vid_id = item.get("id") or ""
                entry_url = item.get("url") or ""
                ie_key = (item.get("ie_key") or "").lower()

                if not vid_id or vid_id in ids_vistos:
                    continue
                ids_vistos.add(vid_id)

                es_playlist = (
                    item.get("_type") == "playlist"
                    or "playlist" in ie_key
                    or "list=" in entry_url
                    or vid_id.startswith(("PL", "OLAK", "RD", "UU"))
                )

                if es_playlist:
                    v_url = entry_url if entry_url.startswith("http") else f"{yt_playlist_base}{vid_id}"
                    thumbs = item.get("thumbnails") or []
                    thumb_url = (
                        thumbs[-1].get("url")
                        if thumbs and isinstance(thumbs[-1], dict)
                        else item.get("thumbnail")
                    )
                    subtitulo = f"📑 COLECCIÓN / PLAYLIST • {canal}" if canal else "📑 COLECCIÓN DE CANCIONES"

                    portada = ft.Container(
                        width=76,
                        height=44,
                        border_radius=6,
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                        bgcolor=ft.Colors.GREY_800,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Stack([
                            ft.Image(src=thumb_url, width=76, height=44, fit=ft.BoxFit.COVER),
                            ft.Container(
                                alignment=ft.Alignment.CENTER,
                                bgcolor=ft.Colors.BLACK_45,
                                content=ft.Icon(ft.Icons.PLAYLIST_PLAY, color=ft.Colors.AMBER, size=24),
                            ),
                        ]) if thumb_url else ft.Icon(ft.Icons.PLAYLIST_PLAY, color=ft.Colors.AMBER, size=24),
                    )

                    nuevos_controles.append(
                        ft.ListTile(
                            dense=True,
                            content_padding=ft.Padding.symmetric(horizontal=4, vertical=2),
                            leading=portada,
                            title=ft.Text(titulo, size=13, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                            subtitle=ft.Text(subtitulo, size=11, color=ft.Colors.AMBER_200),
                            on_click=lambda _, u=v_url: iniciar_descarga_desde_busqueda(u, os.cpu_count() or 4),
                            trailing=ft.IconButton(
                                icon=ft.Icons.DOWNLOAD,
                                tooltip="Descargar todas las canciones",
                                on_click=lambda _, u=v_url: iniciar_descarga_desde_busqueda(u, os.cpu_count() or 4),
                            ),
                        )
                    )
                else:
                    v_url = entry_url if entry_url.startswith("http") else f"{yt_watch_base}{vid_id}"
                    thumb_url = f"{yt_img_base}{vid_id}/hqdefault.jpg" if vid_id else item.get("thumbnail")
                    dur = item.get("duration")
                    dur_str = f"{int(dur // 60)}:{int(dur % 60):02d}" if dur else ""

                    idx_vid = len(nueva_lista_videos)
                    nueva_lista_videos.append((v_url, titulo))

                    portada = ft.Container(
                        width=76,
                        height=44,
                        border_radius=6,
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                        bgcolor=ft.Colors.GREY_800,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Stack([
                            ft.Image(src=thumb_url, width=76, height=44, fit=ft.BoxFit.COVER),
                            ft.Container(
                                alignment=ft.Alignment.CENTER,
                                bgcolor=ft.Colors.BLACK_26,
                                content=ft.Icon(ft.Icons.PLAY_ARROW, color=ft.Colors.WHITE, size=20),
                            ),
                        ]) if thumb_url else ft.Icon(ft.Icons.PLAY_CIRCLE_FILL, color=ft.Colors.RED_400),
                    )

                    nuevos_controles.append(
                        ft.ListTile(
                            dense=True,
                            content_padding=ft.Padding.symmetric(horizontal=4, vertical=2),
                            leading=portada,
                            title=ft.Text(titulo, size=13, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                            subtitle=ft.Text(f"{canal} • {dur_str}".strip(" •"), size=11, color=ft.Colors.GREY_400),
                            on_click=lambda _, iv=idx_vid: page.run_task(
                                reproducir_desde_cola, nueva_lista_videos, iv
                            ),
                            trailing=ft.IconButton(
                                icon=ft.Icons.DOWNLOAD,
                                tooltip="Descargar audio",
                                on_click=lambda _, u=v_url: iniciar_descarga_desde_busqueda(u, 1),
                            ),
                        )
                    )

            def _pintar_resultados():
                if fuente_busqueda != "youtube" or query != (busqueda_input.value or "").strip():
                    return
                lista_resultados_yt.controls = nuevos_controles
                status_busqueda.value = f"{len(nuevos_controles)} resultados encontrados"
            ui_sync(_pintar_resultados)

        page.run_thread(tarea_busqueda)

    def fila_spotify(item, subtitulo, reproducir, descargar):
        url = f"https://open.spotify.com/{item['type']}/{item['id']}"
        return ft.ListTile(
            title=ft.Text(item["name"], max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            subtitle=ft.Text(subtitulo, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            on_click=reproducir,
            trailing=ft.Row([
                ft.IconButton(icon=ft.Icons.OPEN_IN_NEW, tooltip="Abrir en Spotify", url=url),
                ft.IconButton(icon=ft.Icons.DOWNLOAD, tooltip="Descargar desde YouTube", on_click=descargar),
            ], tight=True, spacing=0),
        )

    def fila_playlist(item, estado):
        return fila_spotify(
            item, "Lista de Spotify",
            lambda _: page.run_task(usar_playlist_spotify, item["id"], estado, False),
            lambda _: page.run_task(usar_playlist_spotify, item["id"], estado, True),
        )

    async def usar_playlist_spotify(identificador, estado, descargar):
        cliente = spotify
        if cliente is None:
            estado.value = "Conecta tu cuenta en la pestaña Spotify."
            page.update()
            return
        estado.value = "Cargando las pistas de la lista…"
        page.update()
        try:
            elementos = await cliente.listar(f"/playlists/{identificador}/items")
            if cliente is not spotify:
                return
            pistas = []
            for elemento in elementos:
                pista = elemento.get("item") or elemento.get("track") or {}
                if pista.get("type") == "track" and pista.get("name"):
                    titulo = consulta_pista(pista)
                    pistas.append((f"ytsearch1:{titulo}", titulo))
            if not pistas:
                raise ValueError("Esta lista no contiene canciones disponibles.")
            estado.value = f"{len(pistas)} canciones en la lista."
            if descargar:
                tabs.selected_index = 2
                page.run_thread(descargar_playlist, None, os.cpu_count() or 4, pistas)
            else:
                await reproducir_desde_cola(pistas, 0)
        except Exception as error:
            estado.value = str(error)
        page.update()

    async def buscar_spotify_async():
        query = (busqueda_input.value or "").strip()
        cliente = spotify
        if not query:
            return
        lista_resultados_yt.controls.clear()
        if cliente is None:
            status_busqueda.value = "Conecta tu cuenta en la pestaña Spotify."
            page.update()
            return
        status_busqueda.value = "Buscando en Spotify…"
        page.update()
        try:
            datos = await cliente.consultar("/search", q=query, type="track,playlist", limit=10)
            if cliente is not spotify or fuente_busqueda != "spotify" or query != (busqueda_input.value or "").strip():
                return
            filas = [fila_playlist(p, status_busqueda) for p in datos.get("playlists", {}).get("items", [])
                     if p and p.get("id") and p.get("name")]
            pistas = []
            for item in datos.get("tracks", {}).get("items", []):
                if not item or not item.get("id") or not item.get("name"):
                    continue
                titulo = consulta_pista(item)
                url = f"ytsearch1:{titulo}"
                indice = len(pistas)
                pistas.append((url, titulo))
                filas.append(fila_spotify(
                    item, titulo,
                    lambda _, i=indice: page.run_task(reproducir_desde_cola, pistas, i),
                    lambda _, u=url: iniciar_descarga_desde_busqueda(u, 1),
                ))
            lista_resultados_yt.controls = filas
            status_busqueda.value = f"{len(filas)} resultados en Spotify."
        except Exception as error:
            status_busqueda.value = str(error)
        page.update()


    def ejecutar_busqueda(e=None):
        if fuente_busqueda == "spotify":
            page.run_task(buscar_spotify_async)
        else:
            buscar_youtube_click(e)









    vista_buscador = ft.Container(
        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        expand=True,
        content=ft.Column([
            ft.Row([
                btn_fuente_busqueda,
                busqueda_input,
                ft.IconButton(icon=ft.Icons.SEARCH, on_click=ejecutar_busqueda),
            ]),
            ft.Row([marca_busqueda, status_busqueda], wrap=True),
            ft.Divider(height=1),
            lista_resultados_yt,
        ], expand=True, spacing=8)
    )



    lista_radios_ui = ft.ListView(expand=True, spacing=4, padding=10)
    radio_actual_url = None
    radio_actual_nombre = ""
    lbl_estado_radio = ft.Text("Selecciona una emisora para escuchar", size=12, color=ft.Colors.GREY_400)

    txt_buscar_radio = ft.TextField(
        hint_text="Buscar emisora (ej. Rock FM, Los 40, SER...)",
        expand=True,
        height=44,
        text_size=14,
        border=ft.OutlineInputBorder(border_radius=10),
        on_submit=lambda e: page.run_task(cargar_radios, txt_buscar_radio.value),
    )

    async def reproducir_radio(nombre, stream_url):
        nonlocal modo_video_yt, indice_actual, esta_reproduciendo
        nonlocal radio_actual_url, radio_actual_nombre, token_reproduccion
        token_reproduccion += 1
        indice_actual = -1

        if modo_video_yt:
            await cerrar_reproductor_video()

        radio_actual_url = stream_url
        radio_actual_nombre = nombre
        slider_progreso.disabled = True
        lbl_cancion_actual.value = f"📻 {nombre}"
        lbl_estado_radio.value = f"Sonando: {nombre}"
        lbl_tiempo.value = "EN DIRECTO"
        slider_progreso.value = 0
        slider_progreso.max = 100
        esta_reproduciendo = True
        btn_play_pause.icon = ft.Icons.PAUSE
        page.update()

        if video_player:
            configurar_modo_visual_video(False)
            video_player.playlist = [ftv.VideoMedia(resource=stream_url)]
            video_player.update()
            await asyncio.sleep(0.05)
            await video_player.jump_to(0)
            await video_player.play()
        else:
            audio_player.src = stream_url
            audio_player.update()
            await audio_player.play()

        if panel_cola_abierto:
            actualizar_lista_cola_ui()
            page.update()
        await actualizar_notificacion_bloqueo(titulo_custom=f"📻 {nombre}")

    async def configurar_token_audd(e=None):
        token_actual = await prefs.get("audd_api_token") or ""
        txt_token = ft.TextField(
            value=token_actual,
            label="Token de AudD (opcional)", password=True, can_reveal_password=True,
            hint_text="Pega tu api_token de dashboard.audd.io",
            text_size=13,
        )

        def _cerrar(dlg):
            page.pop_dialog()

        def _guardar(ev):
            val = txt_token.value.strip()
            page.run_task(prefs.set, "audd_api_token", val)
            lbl_estado_radio.value = "Token guardado." if val else "Usando modo prueba."
            _cerrar(dlg_tok)

        dlg_tok = ft.AlertDialog(
            title=ft.Text("Ajustes de reconocimiento", weight=ft.FontWeight.BOLD),
            content=ft.Column(
                tight=True,
                spacing=8,
                controls=[
                    ft.Text(
                        "Puedes usar tu propio token de dashboard.audd.io para identificar canciones.",
                        size=12,
                        color=ft.Colors.GREY_400,
                    ),
                    txt_token,
                ],
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: _cerrar(dlg_tok)),
                ft.Button("Guardar", on_click=_guardar),
            ],
        )
        page.show_dialog(dlg_tok)

    async def cargar_radios(filtro=""):
        lista_radios_ui.controls = [
            ft.Container(
                padding=20,
                alignment=ft.Alignment.CENTER,
                content=ft.ProgressRing(color=ft.Colors.AMBER_300),
            )
        ]
        page.update()

        def _fetch_radios():
            params = {
                "hidebroken": "true",
                "order": "clickcount",
                "reverse": "true",
                "limit": "35",
            }
            if filtro and filtro.strip():
                params["name"] = filtro.strip()
            else:
                params["countrycode"] = "ES"

            query_str = urllib.parse.urlencode(params)
            servidores = [
                "de1.api.radio-browser.info",
                "fi1.api.radio-browser.info",
                "at1.api.radio-browser.info",
            ]

            for host in servidores:
                try:
                    url = f"https://{host}/json/stations/search?{query_str}"
                    req = urllib.request.Request(
                        url,
                        headers={"User-Agent": "ARPlayer/1.0", "Accept": "application/json"},
                    )
                    with urllib.request.urlopen(req, timeout=8) as resp:
                        raw = resp.read().decode("utf-8", errors="ignore").strip()
                        if raw:
                            return json.loads(raw)
                except Exception:
                    continue
            raise RuntimeError("No se pudo conectar con los servidores de radio")

        try:
            emisoras = await asyncio.to_thread(_fetch_radios)
            items = []
            for st in emisoras:
                nombre = (st.get("name") or "Emisora").strip()
                stream = st.get("url_resolved") or st.get("url")
                tags = (st.get("tags") or "")[:40]
                if not stream or urllib.parse.urlsplit(stream).scheme not in {"https", "http"}:
                    continue
                items.append(
                    ft.ListTile(
                        leading=ft.Icon(ft.Icons.RADIO, color=ft.Colors.RED_400),
                        title=ft.Text(nombre, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                        subtitle=ft.Text(tags if tags else "Emisión en directo", size=12, color=ft.Colors.GREY_400),
                        trailing=ft.Icon(ft.Icons.PLAY_ARROW_ROUNDED, color=ft.Colors.AMBER_300),
                        on_click=lambda e, n=nombre, u=stream: page.run_task(reproducir_radio, n, u),
                    )
                )
            lista_radios_ui.controls = items if items else [ft.Text("No se encontraron emisoras.", color=ft.Colors.GREY_400)]
        except Exception as ex:
            lista_radios_ui.controls = [ft.Text(f"Error cargando emisoras: {ex}", color=ft.Colors.RED_400)]
        page.update()

    async def detectar_cancion_radio(e=None):
        if not radio_actual_url:
            lbl_estado_radio.value = "⚠ Primero pon una emisora de radio."
            page.update()
            return

        token_audd = (await prefs.get("audd_api_token")) or "test"
        lbl_estado_radio.value = "🎧 Escuchando 4 segundos de la radio..."
        page.update()

        def _reconocer_estilo_shazam(url_stream, api_token):
            import uuid

            # 1. Intento rápido por metadatos ICY
            try:
                req_icy = urllib.request.Request(
                    url_stream,
                    headers={"Icy-MetaData": "1", "User-Agent": "ARPlayer/1.0"},
                )
                with urllib.request.urlopen(req_icy, timeout=5) as resp:
                    metaint_str = resp.headers.get("icy-metaint")
                    if metaint_str:
                        metaint = int(metaint_str)
                        if not 0 < metaint <= 1024 * 1024:
                            raise ValueError("Intervalo ICY fuera de rango")
                        leidos = 0
                        while leidos < metaint:
                            trozo = resp.read(metaint - leidos)
                            if not trozo:
                                break
                            leidos += len(trozo)
                        largo_byte = resp.read(1)
                        if largo_byte:
                            meta_len = ord(largo_byte) * 16
                            if meta_len > 0:
                                meta_raw = resp.read(meta_len).decode("utf-8", errors="ignore")
                                m = re.search(r"StreamTitle='(.*?)';", meta_raw)
                                titulo_icy = m.group(1).strip() if m else ""
                                if titulo_icy and " - " in titulo_icy:
                                    return titulo_icy, "Metadatos en directo"
            except Exception:
                pass

            # 2. Huella acústica estilo Shazam (4.5s de audio)
            req_audio = urllib.request.Request(
                url_stream,
                headers={"User-Agent": "ARPlayer/1.0"},
            )
            buffer_audio = bytearray()
            inicio = time.monotonic()
            with urllib.request.urlopen(req_audio, timeout=8) as resp:
                while (time.monotonic() - inicio) < 4.5 and len(buffer_audio) < 160000:
                    bloque = resp.read(8192)
                    if not bloque:
                        break
                    buffer_audio.extend(bloque)

            if len(buffer_audio) < 16000:
                return None, "No se pudo capturar suficiente audio."

            boundary = f"----ARPlayerBoundary{uuid.uuid4().hex}"
            cuerpo = bytearray()
            cuerpo.extend(f"--{boundary}\r\n".encode())
            cuerpo.extend(b'Content-Disposition: form-data; name="api_token"\r\n\r\n')
            cuerpo.extend(f"{api_token}\r\n".encode())

            cuerpo.extend(f"--{boundary}\r\n".encode())
            cuerpo.extend(b'Content-Disposition: form-data; name="file"; filename="clip.mp3"\r\n')
            cuerpo.extend(b"Content-Type: audio/mpeg\r\n\r\n")
            cuerpo.extend(buffer_audio)
            cuerpo.extend(f"\r\n--{boundary}--\r\n".encode())

            req_api = urllib.request.Request(
                "https://api.audd.io/",
                data=bytes(cuerpo),
                headers={
                    "Content-Type": f"multipart/form-data; boundary={boundary}",
                    "User-Agent": "ARPlayer/1.0",
                },
            )
            with urllib.request.urlopen(req_api, timeout=15) as resp_api:
                raw_resp = resp_api.read().decode("utf-8", errors="ignore").strip()
                if not raw_resp:
                    return None, "Respuesta vacía del servidor."
                datos = json.loads(raw_resp)


            if datos.get("status") == "success" and datos.get("result"):
                res = datos["result"]
                artista = (res.get("artist") or "").strip()
                titulo = (res.get("title") or "").strip()
                return f"{artista} - {titulo}".strip(" -"), "Reconocimiento de AudD"

            if datos.get("status") == "error":
                err_msg = (datos.get("error") or {}).get("error_message", "Error API")
                return None, f"Límite alcanzado ({err_msg}). Configura tu token en 🔑."

            return None, "No se reconoció (puede haber locutor o anuncios)."

        try:
            cancion, origen = await asyncio.to_thread(_reconocer_estilo_shazam, radio_actual_url, token_audd)
        except Exception as ex:
            cancion, origen = None, f"Error de conexión: {str(ex)[:50]}"

        if not cancion:
            lbl_estado_radio.value = origen
            page.update()
            return

        lbl_estado_radio.value = f"🎵 {cancion}"
        txt_titulo_detectado = ft.TextField(
            value=cancion,
            label="Canción identificada",
            text_size=14,
        )

        def _cerrar_dlg(dlg):
            page.pop_dialog()

        def _accion_descargar(ev):
            q = txt_titulo_detectado.value.strip()
            _cerrar_dlg(dlg_detectada)
            if q:
                iniciar_descarga_desde_busqueda(f"ytsearch1:{q}", 1)

        def _accion_buscar(ev):
            q = txt_titulo_detectado.value.strip()
            _cerrar_dlg(dlg_detectada)
            if q:
                busqueda_input.value = q
                tabs.selected_index = 1
                if fuente_busqueda != "youtube":
                    cambiar_fuente_busqueda()
                buscar_youtube_click()

        dlg_detectada = ft.AlertDialog(
            title=ft.Text("¡Canción identificada!", weight=ft.FontWeight.BOLD),
            content=ft.Column(
                tight=True,
                spacing=10,
                controls=[
                    ft.Text(f"Emisora: {radio_actual_nombre} • {origen}", size=12, color=ft.Colors.GREY_400),
                    txt_titulo_detectado,
                ],
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: _cerrar_dlg(dlg_detectada)),
                ft.TextButton("Buscar en YT", on_click=_accion_buscar),
                ft.Button("Descargar (.m4a)", icon=ft.Icons.DOWNLOAD, on_click=_accion_descargar),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )

        page.show_dialog(dlg_detectada)

    vista_radio = ft.Column(
        expand=True,
        controls=[
            ft.Container(
                padding=ft.Padding.only(left=10, right=10, top=10, bottom=4),
                content=ft.Column(
                    spacing=6,
                    controls=[
                        ft.Row(
                            spacing=6,
                            controls=[
                                txt_buscar_radio,
                                ft.IconButton(
                                    icon=ft.Icons.SEARCH,
                                    bgcolor=ft.Colors.AMBER_300,
                                    icon_color=ft.Colors.BLACK,
                                    tooltip="Buscar emisora",
                                    on_click=lambda e: page.run_task(cargar_radios, txt_buscar_radio.value),
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.GRAPHIC_EQ_ROUNDED,
                                    bgcolor=ft.Colors.BLUE_600,
                                    icon_color=ft.Colors.WHITE,
                                    tooltip="Identificar canción",
                                    on_click=lambda e: page.run_task(detectar_cancion_radio, e),
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.VPN_KEY_OUTLINED,
                                    icon_size=18,
                                    tooltip="Configurar token AudD",
                                    on_click=lambda e: page.run_task(configurar_token_audd, e),
                                ),
                            ],
                        ),
                        lbl_estado_radio,
                    ],
                ),
            ),
            lista_radios_ui,
        ],
    )

    spotify = None
    solicitud_spotify = None
    almacen_spotify = fss.SecureStorage(macos_options=fss.MacOsOptions(uses_data_protection_keychain=False))
    navegador = ft.UrlLauncher()
    campo_cliente = ft.TextField(label="Client ID de Spotify", autocorrect=False)
    estado_spotify = ft.Text("Introduce el Client ID de tu aplicación de Spotify.")
    estado_almacen = ft.Text(visible=False)
    listas_spotify = ft.ListView(expand=True, spacing=2)

    def crear_cliente_spotify(client_id, refresco=None):
        intento = solicitud_spotify

        async def guardar(identificador, token):
            if spotify is cliente or (intento is not None and intento is solicitud_spotify):
                try:
                    await almacen_spotify.set(f"arplayer.spotify.{identificador}", token)
                except Exception:
                    estado_almacen.value = "El almacenamiento seguro no está disponible. La sesión durará hasta cerrar la app."
                    estado_almacen.visible = True

        cliente = Spotify(client_id, guardar, refresco)
        return cliente

    async def cargar_playlists_spotify(e=None):
        cliente = spotify
        if cliente is None:
            return
        estado_spotify.value = "Cargando tus listas…"
        page.update()
        try:
            datos = await cliente.listar("/me/playlists")
            if cliente is not spotify:
                return
            listas_spotify.controls = [fila_playlist(item, estado_spotify) for item in datos
                                       if item.get("id") and item.get("name")]
            estado_spotify.value = f"Mis listas de Spotify ({len(listas_spotify.controls)})"
        except Exception as error:
            if cliente is spotify:
                estado_spotify.value = str(error)
        page.update()

    def actualizar_cuenta_spotify():
        pendiente = solicitud_spotify is not None
        conectado = spotify is not None
        campo_cliente.disabled = pendiente or conectado
        btn_conectar.visible = not pendiente and not conectado
        btn_cancelar.visible = pendiente
        btn_desconectar.visible = conectado
        btn_actualizar_spotify.visible = conectado
        campo_retorno.visible = pendiente
        page.update()

    async def restaurar_spotify(client_id):
        nonlocal spotify
        campo_cliente.value = client_id
        try:
            token = await almacen_spotify.get(f"arplayer.spotify.{client_id}")
        except Exception:
            token = None
        if token:
            spotify = crear_cliente_spotify(client_id, token)
            actualizar_cuenta_spotify()
            await cargar_playlists_spotify()
        else:
            actualizar_cuenta_spotify()

    async def cancelar_spotify(e):
        if solicitud_spotify:
            solicitud_spotify.resultado.cancel()

    async def completar_retorno(e):
        if solicitud_spotify:
            try:
                solicitud_spotify.recibir((campo_retorno.value or "").strip())
            except ValueError as error:
                estado_spotify.value = str(error)
            campo_retorno.value = ""
            page.update()

    async def conectar_spotify(e):
        nonlocal spotify, solicitud_spotify
        client_id = (campo_cliente.value or "").strip()
        if solicitud_spotify or spotify:
            return
        if not re.fullmatch(r"[a-zA-Z0-9]{32}", client_id):
            estado_spotify.value = "Introduce el Client ID de 32 caracteres del panel de Spotify."
            page.update()
            return
        solicitud_spotify = AutorizacionSpotify(client_id)
        estado_almacen.visible = False
        estado_spotify.value = "Autoriza AR Player en el navegador y vuelve a la app."
        actualizar_cuenta_spotify()
        try:
            async def abrir(url):
                await navegador.launch_url(url, mode=ft.LaunchMode.EXTERNAL_APPLICATION)

            codigo = await solicitud_spotify.esperar(abrir)
            cliente = crear_cliente_spotify(client_id)
            await cliente.conectar(codigo, solicitud_spotify.verificador)
            await prefs.set("spotify_client_id", client_id)
            spotify = cliente
        except asyncio.CancelledError:
            estado_spotify.value = "Autorización cancelada."
        except (asyncio.TimeoutError, TimeoutError):
            estado_spotify.value = "La autorización ha caducado. Vuelve a conectar."
        except OSError:
            estado_spotify.value = "No se pudo abrir la dirección de retorno local. Cierra otras instancias de AR Player."
        except Exception as error:
            estado_spotify.value = str(error)
        finally:
            solicitud_spotify = None
            campo_retorno.value = ""
            actualizar_cuenta_spotify()
        if spotify:
            await cargar_playlists_spotify()

    async def desconectar_spotify(e):
        nonlocal spotify
        cliente = spotify
        if cliente is None:
            return
        spotify = None
        await prefs.remove("spotify_client_id")
        try:
            await almacen_spotify.remove(f"arplayer.spotify.{cliente.client_id}")
            estado_almacen.visible = False
        except Exception:
            estado_almacen.value = "No se pudo borrar la credencial del almacén. Puedes revocar el acceso desde tu cuenta de Spotify."
            estado_almacen.visible = True
        listas_spotify.controls.clear()
        estado_spotify.value = "Cuenta desconectada."
        actualizar_cuenta_spotify()

    campo_retorno = ft.TextField(
        label="Pega la dirección de retorno y pulsa Intro si el navegador no vuelve a la app",
        autocorrect=False, visible=False, on_submit=completar_retorno,
    )
    btn_conectar = ft.Button("Conectar con Spotify", on_click=conectar_spotify)
    btn_cancelar = ft.TextButton("Cancelar", visible=False, on_click=cancelar_spotify)
    btn_desconectar = ft.TextButton("Desconectar", visible=False, on_click=desconectar_spotify)
    btn_actualizar_spotify = ft.IconButton(icon=ft.Icons.REFRESH, tooltip="Actualizar mis listas", visible=False, on_click=cargar_playlists_spotify)
    vista_spotify = ft.Container(
        expand=True, padding=12, content=ft.Column([
            ft.Image(src="spotify-white.png", width=90), campo_cliente,
            ft.Row([btn_conectar, btn_cancelar, btn_desconectar, btn_actualizar_spotify], wrap=True),
            campo_retorno, estado_spotify, estado_almacen, listas_spotify,
        ], expand=True),
    )


    logo_ar_player = ft.Container(
        padding=ft.Padding.symmetric(horizontal=6, vertical=2),
        margin=ft.Margin.only(right=10, left=4),
        content=ft.Column(
            spacing=2,
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Text(
                    size=21,
                    spans=[
                        ft.TextSpan(
                            "A",
                            style=ft.TextStyle(
                                weight=ft.FontWeight.W_900,
                                color=ft.Colors.RED_600,
                                letter_spacing=-1.5,
                            ),
                        ),
                        ft.TextSpan(
                            "R",
                            style=ft.TextStyle(
                                weight=ft.FontWeight.W_900,
                                color=ft.Colors.BLUE_500,
                            ),
                        ),
                    ],
                ),
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=6, vertical=1),
                    bgcolor=ft.Colors.WHITE,
                    border_radius=3,
                    content=ft.Text(
                        "PLAYER",
                        size=7,
                        weight=ft.FontWeight.W_900,
                        color=ft.Colors.BLACK,
                        style=ft.TextStyle(letter_spacing=2.2),
                    ),
                ),
            ],
        ),
    )

    tabs = ft.Tabs(
        selected_index=0,
        length=5,
        on_change=lambda _: page.run_task(cargar_radios) if tabs.selected_index == 3 and not lista_radios_ui.controls else None,
        expand=True,
        content=ft.Column(
            expand=True,
            controls=[
                ft.Row(
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.TabBar(
                            expand=True,
                            scrollable=True,
                            tabs=[
                                ft.Tab(label="Mi Música", icon=ft.Icons.LIBRARY_MUSIC),
                                ft.Tab(label="Buscar", icon=ft.Icons.SEARCH),
                                ft.Tab(label="Descargar", icon=ft.Icons.CLOUD_DOWNLOAD),
                                ft.Tab(label="Radio", icon=ft.Icons.RADIO),
                                ft.Tab(label="Spotify", icon=ft.Icons.ALBUM),
                            ],
                        ),
                        logo_ar_player,
                    ],
                ),
                ft.TabBarView(
                    expand=True,
                    controls=[
                        vista_biblioteca,
                        vista_buscador,
                        vista_descargador,
                        vista_radio,
                        vista_spotify,
                    ],
                ),
            ],
        ),
    )






    lista_lyrics_ui = ft.ListView(expand=True, spacing=6, auto_scroll=False)

    def actualizar_resaltado_lyrics(pos_ms):
        nonlocal indice_linea_lrc
        if not lineas_lrc_actuales:
            return
        nuevo_idx = -1
        for i, (ms, _) in enumerate(lineas_lrc_actuales):
            if pos_ms >= ms:
                nuevo_idx = i
            else:
                break
        if nuevo_idx != indice_linea_lrc and 0 <= nuevo_idx < len(lista_lyrics_ui.controls):
            if 0 <= indice_linea_lrc < len(lista_lyrics_ui.controls):
                prev_txt = lista_lyrics_ui.controls[indice_linea_lrc]
                prev_txt.color = ft.Colors.GREY_400
                prev_txt.weight = None
                prev_txt.size = 13
            curr_txt = lista_lyrics_ui.controls[nuevo_idx]
            curr_txt.color = ft.Colors.AMBER_300
            curr_txt.weight = ft.FontWeight.BOLD
            curr_txt.size = 15
            indice_linea_lrc = nuevo_idx
            page.run_task(lista_lyrics_ui.scroll_to, scroll_key=f"lyr_{nuevo_idx}", duration=250)

    def cargar_lyrics_cancion_actual(titulo_custom=None):
        nonlocal lineas_lrc_actuales, indice_linea_lrc
        lineas_lrc_actuales = []
        indice_linea_lrc = -1
        lista_lyrics_ui.controls.clear()

        if 0 <= indice_actual < len(canciones_locales):
            nombre_archivo = canciones_locales[indice_actual]
            ruta_lyr = obtener_ruta_lyrics(nombre_archivo)
            if ruta_lyr:
                with open(ruta_lyr, "r", encoding="utf-8", errors="ignore") as f:
                    contenido = f.read()
                if ruta_lyr.endswith(".lrc"):
                    lineas_lrc_actuales = parsear_lrc(contenido)
                if lineas_lrc_actuales:
                    for i, (_, texto) in enumerate(lineas_lrc_actuales):
                        lista_lyrics_ui.controls.append(
                            ft.Text(texto, key=ft.ScrollKey(f"lyr_{i}"), size=13, color=ft.Colors.GREY_400, text_align=ft.TextAlign.CENTER)
                        )
                else:
                    for linea in contenido.splitlines():
                        if linea.strip():
                            lista_lyrics_ui.controls.append(
                                ft.Text(linea.strip(), size=13, color=ft.Colors.GREY_200, text_align=ft.TextAlign.CENTER)
                            )
                page.update()
                return

        titulo_buscar = titulo_custom or titulo_stream_actual or lbl_cancion_actual.value
        if not titulo_buscar or titulo_buscar == "Ninguna canción":
            lista_lyrics_ui.controls.append(ft.Text("Reproduce una canción para ver su letra.", size=12, color=ft.Colors.GREY_400))
            page.update()
            return

        lista_lyrics_ui.controls.append(ft.Text("Buscando letra...", size=12, color=ft.Colors.GREY_400))
        page.update()

        def _fetch_individual():
            contenido, ext = _buscar_lyrics_online(titulo_buscar)
            if contenido and 0 <= indice_actual < len(canciones_locales):
                carpeta_lyrics = os.path.join(ruta_actual, ".lyrics")
                os.makedirs(carpeta_lyrics, exist_ok=True)
                base_nombre = os.path.splitext(canciones_locales[indice_actual])[0]
                with open(os.path.join(carpeta_lyrics, base_nombre + ext), "w", encoding="utf-8") as f:
                    f.write(contenido)
            def _pintar():
                lista_lyrics_ui.controls.clear()
                if not contenido:
                    lista_lyrics_ui.controls.append(ft.Text("No se encontró letra para esta canción.", size=12, color=ft.Colors.GREY_400))
                    return
                if ext == ".lrc":
                    nonlocal lineas_lrc_actuales
                    lineas_lrc_actuales = parsear_lrc(contenido)
                    for i, (_, texto) in enumerate(lineas_lrc_actuales):
                        lista_lyrics_ui.controls.append(
                            ft.Text(texto, key=ft.ScrollKey(f"lyr_{i}"), size=13, color=ft.Colors.GREY_400, text_align=ft.TextAlign.CENTER)
                        )
                else:
                    for linea in contenido.splitlines():
                        if linea.strip():
                            lista_lyrics_ui.controls.append(
                                ft.Text(linea.strip(), size=13, color=ft.Colors.GREY_200, text_align=ft.TextAlign.CENTER)
                            )
            ui_sync(_pintar)

        page.run_thread(_fetch_individual)

    def toggle_panel_lyrics(e=None):
        nonlocal panel_lyrics_abierto
        panel_lyrics_abierto = not panel_lyrics_abierto
        panel_lyrics.visible = panel_lyrics_abierto
        btn_ver_lyrics.icon = ft.Icons.LYRICS if panel_lyrics_abierto else ft.Icons.LYRICS_OUTLINED
        btn_ver_lyrics.icon_color = ft.Colors.AMBER_300 if panel_lyrics_abierto else None
        if panel_lyrics_abierto:
            cargar_lyrics_cancion_actual()
        page.update()

    panel_lyrics = ft.Container(
        visible=False,
        height=170,
        padding=ft.Padding.symmetric(horizontal=10, vertical=8),
        margin=ft.Margin.only(bottom=6),
        bgcolor=ft.Colors.BLACK_54,
        border_radius=8,
        border=ft.Border.all(1, ft.Colors.GREY_800),
        content=lista_lyrics_ui,
    )

    btn_ver_lyrics = ft.IconButton(
        icon=ft.Icons.LYRICS_OUTLINED,
        icon_size=24,
        tooltip="Ver lyrics",
        on_click=toggle_panel_lyrics,
    )

    panel_cola_abierto = False
    lista_cola_ui = ft.ListView(expand=True, spacing=2)

    def actualizar_lista_cola_ui():
        lista_cola_ui.controls.clear()
        if radio_actual_url:
            lista_cola_ui.controls.append(ft.Text(f"En directo · {radio_actual_nombre}"))
        elif modo_video_yt and videos_yt_actuales:
            for i, (v_url, titulo) in enumerate(videos_yt_actuales):
                es_actual = (i == indice_video_yt)
                lista_cola_ui.controls.append(
                    ft.ListTile(
                        dense=True,
                        content_padding=ft.Padding.symmetric(horizontal=6, vertical=0),
                        leading=ft.Icon(
                            ft.Icons.GRAPHIC_EQ if es_actual else ft.Icons.MUSIC_NOTE,
                            size=16,
                            color=ft.Colors.AMBER_300 if es_actual else ft.Colors.GREY_500,
                        ),
                        title=ft.Text(
                            f"{i + 1}. {titulo}",
                            size=12,
                            weight=ft.FontWeight.BOLD if es_actual else None,
                            color=ft.Colors.AMBER_300 if es_actual else ft.Colors.GREY_200,
                            max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        on_click=lambda _, u=v_url, t=titulo, iv=i: page.run_task(
                            reproducir_video_youtube, u, t, iv
                        ),
                    )
                )
        elif not modo_video_yt and canciones_locales:
            for i, archivo in enumerate(canciones_locales):
                es_actual = (i == indice_actual)
                titulo = os.path.splitext(archivo)[0]
                lista_cola_ui.controls.append(
                    ft.ListTile(
                        dense=True,
                        content_padding=ft.Padding.symmetric(horizontal=6, vertical=0),
                        leading=ft.Icon(
                            ft.Icons.GRAPHIC_EQ if es_actual else ft.Icons.MUSIC_NOTE,
                            size=16,
                            color=ft.Colors.AMBER_300 if es_actual else ft.Colors.GREY_500,
                        ),
                        title=ft.Text(
                            f"{i + 1}. {titulo}",
                            size=12,
                            weight=ft.FontWeight.BOLD if es_actual else None,
                            color=ft.Colors.AMBER_300 if es_actual else ft.Colors.GREY_200,
                            max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        on_click=lambda _, idx=i: page.run_task(reproducir_indice, idx),
                    )
                )
        else:
            lista_cola_ui.controls.append(
                ft.Text("No hay ninguna lista activa.", size=12, color=ft.Colors.GREY_400)
            )

    def toggle_panel_cola(e=None):
        nonlocal panel_cola_abierto, panel_lyrics_abierto
        panel_cola_abierto = not panel_cola_abierto
        panel_cola.visible = panel_cola_abierto
        btn_ver_cola.icon_color = ft.Colors.AMBER_300 if panel_cola_abierto else None

        # Cerrar lyrics si se abre la cola para que no ocupen demasiado alto
        if panel_cola_abierto and panel_lyrics_abierto:
            panel_lyrics_abierto = False
            panel_lyrics.visible = False
            btn_ver_lyrics.icon = ft.Icons.LYRICS_OUTLINED
            btn_ver_lyrics.icon_color = None

        if panel_cola_abierto:
            actualizar_lista_cola_ui()
        page.update()

    panel_cola = ft.Container(
        visible=False,
        height=170,
        padding=ft.Padding.symmetric(horizontal=6, vertical=6),
        margin=ft.Margin.only(bottom=6),
        bgcolor=ft.Colors.BLACK_54,
        border_radius=8,
        border=ft.Border.all(1, ft.Colors.GREY_800),
        content=lista_cola_ui,
    )

    btn_ver_cola = ft.IconButton(
        icon=ft.Icons.QUEUE_MUSIC_ROUNDED,
        icon_size=24,
        tooltip="Ver lista de reproducción",
        on_click=toggle_panel_cola,
    )


    barra_reproductor = ft.Container(
        padding=ft.Padding.only(left=14, right=14, top=8, bottom=10),
        bgcolor=ft.Colors.GREY_900,
        border=ft.Border.only(top=ft.BorderSide(1, ft.Colors.GREY_800)),
        content=ft.Column([
            panel_lyrics,
            panel_cola,
            ft.Row([ft.Container(content=lbl_cancion_actual, expand=True), lbl_tiempo]),
            slider_progreso,
            ft.Row([
                btn_aleatorio,
                ft.Row([
                    ft.IconButton(icon=ft.Icons.SKIP_PREVIOUS_ROUNDED, icon_size=32, on_click=lambda e: page.run_task(anterior_cancion, e)),
                    btn_play_pause,
                    ft.IconButton(icon=ft.Icons.SKIP_NEXT_ROUNDED, icon_size=32, on_click=lambda e: page.run_task(siguiente_cancion, e)),
                    btn_ver_cola,
                ], alignment=ft.MainAxisAlignment.CENTER, spacing=8),
                ft.Row([btn_repetir, btn_ver_lyrics], spacing=0, tight=True),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
        ], spacing=0)
    )

    async def solicitar_permisos_almacenamiento():
        try:
            await permisos.request(fph.Permission.MANAGE_EXTERNAL_STORAGE)
            await permisos.request(fph.Permission.AUDIO)
            await permisos.request(fph.Permission.STORAGE)
        except Exception:
            pass

    async def accion_multimedia(accion):
        if accion == "next":
            await siguiente_cancion(None)
        elif accion == "prev":
            await anterior_cancion(None)
        elif (accion == "play_pause" or (accion == "play" and not esta_reproduciendo)
              or (accion == "pause" and esta_reproduciendo)):
            await toggle_play_pause(None)

    async def inicializar_app():
        nonlocal centro_multimedia
        if es_android:
            await solicitar_permisos_almacenamiento()
            try:
                await permisos.request(fph.Permission.IGNORE_BATTERY_OPTIMIZATIONS)
                await notificaciones.request_permissions()
            except Exception:
                pass
        elif es_mac or (es_ios and os.getenv("FLET_PLATFORM") == "ios"):
            try:
                from apple_media import CentroMultimedia
                centro_multimedia = CentroMultimedia(
                    lambda accion: page.run_task(accion_multimedia, accion), es_mac
                )
                page.on_close = lambda _: centro_multimedia.cerrar()
            except (ImportError, OSError, ValueError) as err:
                logging.warning("No se pudieron iniciar los controles del sistema: %s", err)

        # En iOS la ruta del contenedor puede cambiar tras actualizar la app.
        carpeta_guardada = None if es_ios else await prefs.get("ultima_carpeta")
        carpeta_music = "/storage/emulated/0/Music"
        if (carpeta_guardada and os.path.isdir(carpeta_guardada)
                and os.access(carpeta_guardada, os.R_OK | os.X_OK)):
            await establecer_carpeta(carpeta_guardada)
        elif es_android and os.path.isdir(carpeta_music) and os.access(carpeta_music, os.R_OK) and os.listdir(carpeta_music):
            await establecer_carpeta(carpeta_music)
        else:
            escanear_canciones()

        if await prefs.get("modo_aleatorio"):
            toggle_aleatorio()
        rep_guardado = await prefs.get("modo_repetir")
        if rep_guardado in ("all", "one", "none"):
            while modo_repetir != rep_guardado:
                toggle_repetir()

        client_id = await prefs.get("spotify_client_id")
        if client_id:
            campo_cliente.disabled = True
            btn_conectar.visible = False
            page.update()
            page.run_task(restaurar_spotify, client_id)

        # Restaurar última canción y posición guardada
        ultima_cancion = await prefs.get("ultima_cancion")
        ultima_pos = await prefs.get("ultima_posicion_ms")
        if ultima_cancion and ultima_cancion in canciones_locales:
            idx_restaurar = canciones_locales.index(ultima_cancion)
            pos_ms = int(ultima_pos or 0)
            await reproducir_indice(idx_restaurar)
            await asyncio.sleep(0.3)
            if pos_ms > 0:
                destino = ft.Duration(milliseconds=pos_ms)
                if video_player:
                    await video_player.seek(destino)
                else:
                    await audio_player.seek(destino)





    page.add(
        ft.SafeArea(
            expand=True,
            content=ft.Column([tabs, contenedor_video_mini, barra_reproductor], expand=True, spacing=0)
        )
    )


    await inicializar_app()


if __name__ == "__main__":
    ft.run(main, assets_dir="assets")
