import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace

from unittest.mock import AsyncMock, Mock, patch

import flet as ft

from main import importar_archivos, main


class BibliotecaAppleTest(unittest.TestCase):
    def test_importar_ios_conserva_archivos_existentes(self):
        with tempfile.TemporaryDirectory() as carpeta:
            destino = Path(carpeta, "Música")
            destino.mkdir()
            origen = Path(carpeta, "Niño #1.MP4")
            origen.write_bytes(b"primera copia")
            archivo = SimpleNamespace(name=origen.name, path=str(origen))
            invalido = SimpleNamespace(name="texto.txt", path=str(origen))
            self.assertEqual(importar_archivos([archivo, invalido], destino), (1, 0, 1))
            origen.write_bytes(b"otro contenido")
            self.assertEqual(importar_archivos([archivo], destino), (0, 1, 0))
            self.assertEqual((destino / origen.name).read_bytes(), b"primera copia")

    @unittest.skipUnless(sys.platform == "darwin", "Requiere AVFAudio")
    def test_energia_inicio_y_final(self):
        from apple_media import energia_audio

        with tempfile.TemporaryDirectory() as carpeta:
            ruta = str(Path(carpeta, "Ritmo.wav"))
            with wave.open(ruta, "wb") as audio:
                audio.setparams((1, 2, 8000, 0, "NONE", ""))
                audio.writeframes(bytes(8000 * 2 * 40) + b"\x00\x40" * 8000)
            inicio, tiempo = energia_audio(ruta, False)
            self.assertEqual((len(inicio), tiempo, sum(inicio)), (4000, 0, 0))
            final, tiempo = energia_audio(ruta, True)
            self.assertEqual((len(final), tiempo), (4000, 1))
            self.assertGreater(final[-1], 0)


class RutasIOSTest(unittest.IsolatedAsyncioTestCase):
    async def test_restaurar_subcarpeta_e_importar_sin_salir_de_musica(self):
        with tempfile.TemporaryDirectory() as carpeta:
            raiz = Path(carpeta)
            documentos = raiz / "Documents"
            musica = documentos / "Música"
            album = musica / "Álbum"
            album.mkdir(parents=True)
            soporte = raiz / "Library" / "Application Support"
            datos_app = soporte / "AR Player"
            datos_app.mkdir(parents=True)
            (datos_app / "ajustes_ar.json").write_text(json.dumps({"precarga": False}))
            origen = raiz / "Pista.m4a"
            origen.write_bytes(b"contenido")
            archivos = [SimpleNamespace(name=origen.name, path=str(origen))]
            datos = {"ultima_carpeta": "/ruta/antigua", "subcarpeta_ios": "Álbum"}
            prefs = Mock(get=AsyncMock(side_effect=datos.get), set=AsyncMock(side_effect=datos.__setitem__))
            page = Mock(platform=ft.PagePlatform.IOS)
            with (patch.object(ft.StoragePaths, "get_application_support_directory", return_value=str(soporte)),
                  patch.object(ft.StoragePaths, "get_application_documents_directory", return_value=str(documentos)),
                  patch.object(ft, "SharedPreferences", return_value=prefs),
                  patch.object(ft.FilePicker, "pick_files", return_value=archivos)):
                await main(page)
                tabs = page.add.call_args.args[0].content.controls[0]
                biblioteca = tabs.content.controls[1].controls[1].content
                boton = biblioteca.controls[0].controls[0]
                self.assertEqual(boton.tooltip, "Importar música")
                await boton.on_click(None)
                self.assertEqual((album / origen.name).read_bytes(), b"contenido")
                self.assertEqual(biblioteca.controls[-1].controls[0].content.title.value, "Pista")
                carpetas = biblioteca.controls[1]
                subir = carpetas.controls[0]
                self.assertEqual(subir.label.value, "..")
                subir.on_click(None)
                accion, destino = page.run_task.call_args.args
                await accion(destino)
                self.assertEqual(datos["subcarpeta_ios"], ".")
                self.assertEqual([c.label.value for c in carpetas.controls], ["Álbum"])
                await accion(str(documentos))
                self.assertEqual(datos["subcarpeta_ios"], ".")
                self.assertEqual(datos["ultima_carpeta"], "/ruta/antigua")
