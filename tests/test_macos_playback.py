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

            async def comprobar(page):
                with patch.object(ft, "SharedPreferences", Preferencias):
                    await main(page)
                tabs, mini, barra = page.controls[0].content.controls
                video = mini.content.controls[1].content
                _, cola, fila_titulo, progreso, controles = barra.content.controls
                titulo = fila_titulo.controls[0].content
                anterior, pausa, siguiente, ver_cola = controles.controls[1].controls

                self.assertEqual(tabs.length, 5)
                ver_cola.on_click(None)
                self.assertTrue(cola.visible)
                self.assertEqual([fila.title.value for fila in cola.content.controls], ["1. Niño #1", "2. Pista 2"])
                aleatorio = controles.controls[0]
                repetir = controles.controls[2].controls[0]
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

                radio = tabs.content.controls[1].controls[3]
                catalogo = [{"name": "Radio de prueba", "url_resolved": url_radio}]
                with patch("main.urllib.request.urlopen", return_value=io.BytesIO(json.dumps(catalogo).encode())):
                    tabs.selected_index = 3
                    await tabs.on_change(None)
                emisora = radio.controls[1].controls[0]
                self.assertEqual(emisora.title.value, "Radio de prueba")
                await emisora.on_click(None)
                self.assertTrue(await video.is_playing())
                self.assertTrue(progreso.disabled)
                self.assertEqual(cola.content.controls[0].value, "En directo · Radio de prueba")
                await pausa.on_click(None)
                self.assertFalse(await video.is_playing())
                await siguiente.on_click(None)
                self.assertEqual(titulo.value, "📻 Radio de prueba")
                biblioteca = tabs.content.controls[1].controls[0]
                await biblioteca.content.controls[-1].controls[0].on_click(None)
                self.assertFalse(progreso.disabled)
                self.assertEqual(titulo.value, "Niño #1")
                self.assertEqual(cola.content.controls[0].title.value, "1. Niño #1")

                cuenta = tabs.content.controls[1].controls[4].content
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
                    extractor.return_value.__enter__.return_value.extract_info.return_value = {
                        "entries": [{"url": url_radio, "title": "Artista - Canción"}]
                    }
                    await conectar.on_click(None)
                    self.assertEqual(datos["spotify_client_id"], campo.value)
                    guardar.assert_awaited_once_with(f"arplayer.spotify.{campo.value}", "refresco")
                    self.assertEqual(estado.value, "Mis listas de Spotify (1)")
                    await listas.controls[0].on_click(None)
                    self.assertEqual(titulo.value, "Artista - Canción")
                    self.assertTrue(await video.is_playing())
                    self.assertEqual(cola.content.controls[0].title.value, "1. Artista - Canción")
                    self.assertEqual(paginas.await_args_list[-1].args, ("/playlists/p1/items",))

                    buscar = tabs.content.controls[1].controls[1].content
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

            async def sesion(page):
                try:
                    await asyncio.wait_for(comprobar(page), 30)
                except Exception as error:
                    resultado.set_exception(error)
                else:
                    resultado.set_result(None)
                finally:
                    await page.window.destroy()

            ft.run(sesion, assets_dir=str(Path(__file__).resolve().parents[1] / "assets"))
        resultado.result(timeout=0)
