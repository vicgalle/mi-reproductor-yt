import asyncio
import io
import json
import os
import sys
import tempfile
import unittest
import wave
from concurrent.futures import Future
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlencode, urlsplit

import flet as ft

from main import main
from spotify_api import REDIRECT_URI


@unittest.skipUnless(sys.platform == "darwin", "Requiere el cliente de macOS")
class ReproduccionMacOSTest(unittest.TestCase):
    def test_biblioteca_y_controles(self):
        resultado = Future()
        with tempfile.TemporaryDirectory() as carpeta:
            for nombre in ("Niño #1.wav", "Pista 2.wav"):
                with wave.open(str(Path(carpeta, nombre)), "wb") as audio:
                    audio.setparams((1, 2, 8000, 0, "NONE", ""))
                    audio.writeframes(bytes(8000 * 2 * 12))

            os.utime(Path(carpeta, "Pista 2.wav"), (1, 1))

            class ServidorAudio(SimpleHTTPRequestHandler):
                def copyfile(self, source, outputfile):
                    try:
                        super().copyfile(source, outputfile)
                    except (BrokenPipeError, ConnectionResetError):
                        pass  # El reproductor puede cerrar una petición de sondeo.

                def log_message(self, format, *args):
                    pass

            servidor = ThreadingHTTPServer(("127.0.0.1", 0), partial(ServidorAudio, directory=carpeta))
            Thread(target=servidor.serve_forever, daemon=True).start()
            self.addCleanup(servidor.server_close)
            self.addCleanup(servidor.shutdown)
            url_radio = f"http://127.0.0.1:{servidor.server_port}/Pista%202.wav"
            datos = {
                "ultima_carpeta": carpeta,
                "ultima_cancion": "Niño #1.wav",
                "ultima_posicion_ms": 2000,
            }

            class Preferencias:
                async def get(self, clave):
                    return datos.get(clave)

                async def set(self, clave, valor):
                    datos[clave] = valor

                async def remove(self, clave):
                    datos.pop(clave, None)

            soporte = Path(carpeta, ".soporte")
            datos_app = soporte / "AR Player"
            datos_app.mkdir(parents=True)
            (datos_app / "ajustes_ar.json").write_text(json.dumps({"precarga": False}))

            async def comprobar(page):
                with (patch.object(ft, "SharedPreferences", Preferencias),
                      patch.object(ft.StoragePaths, "get_application_support_directory", return_value=str(soporte))):
                    await main(page)
                tabs, mini, barra = page.controls[0].content.controls
                capas = mini.content.controls[1].content.controls
                video = capas[0].content
                _, _, _, cola, fila_titulo, progreso, controles = barra.content.controls
                titulo = fila_titulo.controls[0].content.controls[1].content
                anterior, pausa, siguiente, ver_cola = controles.controls[1].controls

                self.assertEqual(tabs.length, 9)
                ver_cola.on_click(None)
                self.assertTrue(cola.visible)
                self.assertEqual([fila.title.value for fila in cola.content.controls], ["1. Niño #1", "2. Pista 2"])
                aleatorio, repetir = controles.controls[2].controls
                aleatorio.on_click(None)
                self.assertEqual(aleatorio.tooltip, "Aleatorio: Activado")
                aleatorio.on_click(None)
                for esperado in ["Canción actual", "Desactivado", "Toda la lista"]:
                    repetir.on_click(None)
                    self.assertEqual(repetir.tooltip, f"Repetir: {esperado}")

                self.assertEqual(titulo.value, "Niño #1")
                self.assertTrue(await video.is_playing())
                self.assertGreaterEqual((await video.get_current_position()).in_milliseconds, 1900)
                self.assertEqual(progreso.max, 12000)
                await pausa.on_click(None)
                self.assertFalse(await video.is_playing())
                await siguiente.on_click(None)
                self.assertEqual(titulo.value, "Pista 2")
                await anterior.on_click(None)
                self.assertEqual(titulo.value, "Niño #1")
                progreso.value = 10500
                await progreso.on_change_end(SimpleNamespace(control=progreso))
                while titulo.value != "Pista 2":
                    await asyncio.sleep(0.1)

                while not await video.is_playing():
                    await asyncio.sleep(0.05)

                radio = tabs.content.controls[1].controls[3]
                catalogo = [{"name": "Radio de prueba", "url_resolved": url_radio}]
                with patch("main.urllib.request.urlopen", return_value=io.BytesIO(json.dumps(catalogo).encode())):
                    tabs.selected_index = 3
                    await tabs.on_change(None)
                emisora = radio.controls[-1].controls[0]
                self.assertEqual(emisora.content.controls[1].value, "Radio de prueba")
                await asyncio.wrap_future(emisora.on_click(None))
                self.assertEqual(titulo.value, "📻 Radio de prueba")
                self.assertTrue(progreso.disabled)
                for _ in range(40):
                    if await video.is_playing():
                        break
                    await asyncio.sleep(0.05)
                self.assertTrue(await video.is_playing(), video.playlist)
                self.assertEqual(cola.content.controls[0].value, "En directo · Radio de prueba")
                await pausa.on_click(None)
                self.assertFalse(await video.is_playing())
                await siguiente.on_click(None)
                self.assertEqual(titulo.value, "📻 Radio de prueba")
                biblioteca = tabs.content.controls[1].controls[1]
                await asyncio.wrap_future(biblioteca.content.controls[-1].controls[0].content.on_click(None))
                self.assertFalse(progreso.disabled)
                self.assertEqual(titulo.value, "Niño #1")
                self.assertEqual(cola.content.controls[0].title.value, "1. Niño #1")

                estrella = emisora.content.controls[0].content.controls[2]
                estrella.on_click(None)
                favoritas = json.loads((datos_app / ".radios_favoritas.json").read_text())
                self.assertEqual(favoritas[url_radio]["name"], "Radio de prueba")
                historial = tabs.content.controls[1].controls[6].controls[-1]
                self.assertIn("📻 Radio de prueba", [fila.title.value for fila in historial.controls])

                # Al hacer el fundido las dos pistas deben sonar a la vez y luego
                # el primer reproductor debe quedar pausado.
                opciones = tabs.content.controls[1].controls[8].content
                transicion = opciones.controls[0].content.controls
                activar = transicion[0].controls[-1]
                segundos = transicion[-1]
                segundos.value = 2
                segundos.on_change(SimpleNamespace(control=segundos))
                activar.value = True
                activar.on_change(SimpleNamespace(control=activar))
                progreso.value = 9100
                await progreso.on_change_end(SimpleNamespace(control=progreso))
                entrante = capas[1].content
                while not await entrante.is_playing():
                    await asyncio.sleep(0.05)
                self.assertTrue(await video.is_playing())
                self.assertEqual(titulo.value, "Pista 2")
                while entrante.volume < 100 or await video.is_playing():
                    await asyncio.sleep(0.1)
                video = entrante
                activar.value = False
                activar.on_change(SimpleNamespace(control=activar))

                cuenta = tabs.content.controls[1].controls[5].content
                _, campo, botones, retorno, estado, _, listas = cuenta.controls
                conectar, _, desconectar, _ = botones.controls
                campo.value = "a" * 32

                async def autorizar(url, **kwargs):
                    params = parse_qs(urlsplit(url).query)
                    retorno.value = REDIRECT_URI + "?" + urlencode({"state": params["state"][0], "code": "prueba"})
                    await retorno.on_submit(None)

                async def conectar_cliente(cliente, codigo, verificador):
                    self.assertEqual(codigo, "prueba")
                    await cliente.guardar_refresco(cliente.client_id, "refresco")

                lista = {"id": "p1", "type": "playlist", "name": "Mi lista"}
                pista = {"id": "t1", "type": "track", "name": "Canción", "artists": [{"name": "Artista"}]}
                paginas = AsyncMock(side_effect=[[lista], [{"item": pista}]])
                with (patch("main.ft.UrlLauncher.launch_url", side_effect=autorizar),
                      patch("main.Spotify.conectar", conectar_cliente),
                      patch("main.Spotify.listar", paginas),
                      patch("main.fss.SecureStorage.set", new_callable=AsyncMock) as guardar,
                      patch("main.fss.SecureStorage.remove", new_callable=AsyncMock) as borrar,
                      patch("main.yt_dlp.YoutubeDL") as extractor):
                    extractor.return_value.extract_info.return_value = {
                        "entries": [{"url": url_radio, "title": "Artista - Canción"}]
                    }
                    await conectar.on_click(None)
                    self.assertEqual(datos["spotify_client_id"], campo.value)
                    guardar.assert_awaited_once_with(f"arplayer.spotify.{campo.value}", "refresco")
                    self.assertEqual(estado.value, "Mis listas de Spotify (1)")
                    await asyncio.wrap_future(listas.controls[0].on_click(None))
                    self.assertEqual(titulo.value, "Artista - Canción")
                    self.assertTrue(await video.is_playing())
                    self.assertEqual(cola.content.controls[0].title.value, "1. Artista - Canción")
                    self.assertEqual(paginas.await_args_list[-1].args, ("/playlists/p1/items",))

                    buscar = tabs.content.controls[1].controls[2].content
                    selector, texto, boton = buscar.controls[0].controls
                    selector.on_click(None)
                    texto.value = "Canción"
                    with patch("main.Spotify.consultar", new_callable=AsyncMock,
                               return_value={"tracks": {"items": [pista]}, "playlists": {"items": []}}):
                        boton.on_click(None)
                        while not buscar.controls[-1].controls:
                            await asyncio.sleep(0.01)
                        self.assertEqual(buscar.controls[-1].controls[0].title.value, "Canción")
                    await desconectar.on_click(None)
                    borrar.assert_awaited_once_with(f"arplayer.spotify.{campo.value}")
                    self.assertNotIn("spotify_client_id", datos)
                    self.assertEqual(listas.controls, [])

                    # Buscar otra lista no debe cambiar la cola que ya está sonando.
                    selector.on_click(None)
                    texto.value = "Lista de prueba"
                    extraer = extractor.return_value.__enter__.return_value.extract_info
                    extraer.side_effect = [
                        {"entries": [{"id": "PL1", "title": "Lista de prueba", "_type": "playlist"}]},
                        {"entries": []},
                        {"entries": [
                            {"id": "a", "title": "Primera"},
                            {"id": "b", "title": "[Private video]"},
                            {"id": "c", "title": "Última"},
                        ]},
                    ]
                    boton.on_click(None)
                    while not buscar.controls[-1].controls:
                        await asyncio.sleep(0.01)
                    self.assertEqual(cola.content.controls[0].title.value, "1. Artista - Canción")
                    extractor.return_value.extract_info.return_value = {"url": url_radio, "title": "Primera"}
                    await asyncio.wrap_future(buscar.controls[-1].controls[0].on_click(None))
                    self.assertEqual(titulo.value, "Primera")
                    self.assertEqual([fila.title.value for fila in cola.content.controls],
                                     ["1. Primera", "2. Última"])
                    self.assertTrue(await video.is_playing())

            async def sesion(page):
                try:
                    await asyncio.wait_for(comprobar(page), 45)
                except Exception as error:
                    resultado.set_exception(error)
                else:
                    resultado.set_result(None)
                finally:
                    await page.window.destroy()

            ft.run(sesion, assets_dir=str(Path(__file__).resolve().parents[1] / "assets"))
        resultado.result(timeout=0)
