import asyncio
import sys
import tempfile
import unittest
import wave
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import flet as ft

from main import main


@unittest.skipUnless(sys.platform == "darwin", "Requiere el cliente de macOS")
class ReproduccionMacOSTest(unittest.TestCase):
    def test_biblioteca_y_controles(self):
        resultado = Future()
        with tempfile.TemporaryDirectory() as carpeta:
            for nombre in ("Niño #1.wav", "Pista 2.wav"):
                with wave.open(str(Path(carpeta, nombre)), "wb") as audio:
                    audio.setparams((1, 2, 8000, 0, "NONE", ""))
                    audio.writeframes(bytes(8000 * 2 * 12))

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

            async def comprobar(page):
                with patch.object(ft, "SharedPreferences", Preferencias):
                    await main(page)
                _, mini, barra = page.controls[0].content.controls
                video = mini.content.controls[1].content
                _, fila_titulo, progreso, controles = barra.content.controls
                titulo = fila_titulo.controls[0].content
                anterior, pausa, siguiente = controles.controls[1].controls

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

            async def sesion(page):
                try:
                    await asyncio.wait_for(comprobar(page), 30)
                except Exception as error:
                    resultado.set_exception(error)
                else:
                    resultado.set_result(None)
                finally:
                    await page.window.destroy()

            ft.run(sesion)
        resultado.result(timeout=0)
