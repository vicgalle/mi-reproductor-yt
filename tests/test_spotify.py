import base64
import hashlib
import unittest
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from spotify_api import AutorizacionSpotify, REDIRECT_URI, Spotify


class SpotifyTest(unittest.IsolatedAsyncioTestCase):
    async def test_autorizacion_pkce_y_retorno_local(self):
        solicitud = AutorizacionSpotify("cliente")

        async def abrir(url):
            partes = urlsplit(url)
            self.assertEqual((partes.scheme, partes.netloc, partes.path),
                             ("https", "accounts.spotify.com", "/authorize"))
            params = parse_qs(partes.query)
            reto = base64.urlsafe_b64encode(hashlib.sha256(solicitud.verificador.encode()).digest())
            self.assertEqual(params["code_challenge"], [reto.decode().rstrip("=")])
            self.assertEqual(params["code_challenge_method"], ["S256"])
            self.assertEqual(params["redirect_uri"], [REDIRECT_URI])
            async with httpx.AsyncClient(trust_env=False) as http:
                erronea = await http.get(REDIRECT_URI, params={"state": "otro", "code": "prueba"})
                self.assertEqual(erronea.status_code, 400)
                self.assertFalse(solicitud.resultado.done())
                correcta = await http.get(REDIRECT_URI, params={"state": params["state"][0], "code": "prueba"})
                self.assertEqual(correcta.status_code, 200)

        self.assertEqual(await solicitud.esperar(abrir), "prueba")
        with self.assertRaises(ValueError):
            solicitud.recibir(REDIRECT_URI + "?" + urlencode({"state": solicitud.estado, "code": "prueba"}))

    async def test_denegacion_de_acceso(self):
        solicitud = AutorizacionSpotify("cliente")
        solicitud.recibir(REDIRECT_URI + "?" + urlencode({"state": solicitud.estado, "error": "access_denied"}))
        with self.assertRaisesRegex(ValueError, "no autorizó"):
            await solicitud.resultado

    async def test_intercambio_renovacion_y_paginacion(self):
        guardar = AsyncMock()
        cliente = Spotify("cliente", guardar)
        paginas = []

        def responder(peticion):
            if peticion.url.path == "/api/token":
                self.assertEqual(peticion.url.host, "accounts.spotify.com")
                datos = parse_qs(peticion.content.decode())
                self.assertEqual(datos["client_id"], ["cliente"])
                if datos["grant_type"] == ["authorization_code"]:
                    self.assertEqual(datos["code_verifier"], ["verificador"])
                    self.assertEqual(datos["redirect_uri"], [REDIRECT_URI])
                    self.assertEqual(datos["code"], ["codigo"])
                    return httpx.Response(200, json={"access_token": "a1", "refresh_token": "r1", "expires_in": 3600})
                self.assertEqual(datos["grant_type"], ["refresh_token"])
                self.assertEqual(datos["refresh_token"], ["r1"])
                return httpx.Response(200, json={"access_token": "a2", "refresh_token": "r2", "expires_in": 3600})
            self.assertEqual(peticion.url.host, "api.spotify.com")
            self.assertEqual(peticion.url.path, "/v1/me/playlists")
            if peticion.headers["Authorization"] == "Bearer a1":
                return httpx.Response(401)
            self.assertEqual(peticion.headers["Authorization"], "Bearer a2")
            offset = int(peticion.url.params["offset"])
            paginas.append(offset)
            return httpx.Response(200, json={"items": [None, {"id": 1}] if offset == 0 else [{"id": 2}],
                                             "next": "siguiente" if offset == 0 else None})

        transporte = httpx.MockTransport(responder)
        http = httpx.AsyncClient
        with patch("spotify_api.httpx.AsyncClient", side_effect=lambda **kw: http(transport=transporte, **kw)):
            await cliente.conectar("codigo", "verificador")
            self.assertEqual(await cliente.listar("/me/playlists"), [{"id": 1}, {"id": 2}])
        self.assertEqual(paginas, [0, 2])
        self.assertEqual([llamada.args for llamada in guardar.await_args_list],
                         [("cliente", "r1"), ("cliente", "r2")])
