"""Autorización PKCE y consultas de solo lectura a Spotify Web API."""
import asyncio
import base64
import hashlib
import secrets
import time
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

REDIRECT_URI = "http://127.0.0.1:43821/callback"
API = "https://api.spotify.com/v1"
CUENTAS = "https://accounts.spotify.com"


class AutorizacionSpotify:
    def __init__(self, client_id):
        self.client_id = client_id
        self.verificador = secrets.token_urlsafe(64)
        self.estado = secrets.token_urlsafe(32)
        self.resultado = asyncio.get_running_loop().create_future()

    def url(self):
        reto = hashlib.sha256(self.verificador.encode("ascii")).digest()
        return CUENTAS + "/authorize?" + urlencode({
            "client_id": self.client_id, "response_type": "code", "redirect_uri": REDIRECT_URI,
            "state": self.estado, "code_challenge_method": "S256",
            "code_challenge": base64.urlsafe_b64encode(reto).decode("ascii").rstrip("="),
            "scope": "playlist-read-private playlist-read-collaborative",
        })

    def recibir(self, url):
        partes = urlsplit(url)
        if partes._replace(query="", fragment="").geturl() != REDIRECT_URI:
            raise ValueError("La dirección de retorno no coincide.")
        valores = parse_qs(partes.query)
        if valores.get("state") != [self.estado] or self.resultado.done():
            raise ValueError("La dirección no corresponde a esta autorización.")
        if "error" in valores:
            self.resultado.set_exception(ValueError("Spotify no autorizó el acceso."))
        elif len(valores.get("code", [])) == 1:
            self.resultado.set_result(valores["code"][0])
        else:
            raise ValueError("Falta el código de autorización.")

    async def esperar(self, abrir):
        async def responder(lector, escritor):
            try:
                linea = await asyncio.wait_for(lector.readline(), 5)
                metodo, ruta, _ = linea.decode("ascii").split()
                if metodo != "GET" or not ruta.startswith("/callback?"):
                    raise ValueError()
                self.recibir(REDIRECT_URI + "?" + ruta.split("?", 1)[1])
                estado, texto = "200 OK", "Puedes volver a AR Player."
            except (ValueError, TimeoutError):
                estado, texto = "400 Bad Request", "Dirección de retorno no válida."
            try:
                escritor.write((f"HTTP/1.1 {estado}\r\nContent-Type: text/plain; charset=utf-8\r\n"
                                f"Cache-Control: no-store\r\nConnection: close\r\n\r\n{texto}").encode())
                await escritor.drain()
            finally:
                escritor.close()

        destino = urlsplit(REDIRECT_URI)
        async with await asyncio.start_server(responder, destino.hostname, destino.port):
            await abrir(self.url())
            return await asyncio.wait_for(self.resultado, 300)


class Spotify:
    def __init__(self, client_id, guardar_refresco, refresco=None):
        self.client_id = client_id
        self.guardar_refresco = guardar_refresco
        self.refresco = refresco
        self.acceso = None
        self.caduca = 0
        self.cerrojo = asyncio.Lock()

    async def _token(self, datos):
        async with httpx.AsyncClient(timeout=15) as http:
            respuesta = await http.post(CUENTAS + "/api/token", data={"client_id": self.client_id, **datos})
        if respuesta.status_code == 400:
            raise ValueError("Spotify rechazó la autorización. Vuelve a conectar tu cuenta.")
        respuesta.raise_for_status()
        token = respuesta.json()
        self.acceso = token["access_token"]
        self.caduca = time.monotonic() + int(token["expires_in"]) - 30
        nuevo = token.get("refresh_token")
        if nuevo and nuevo != self.refresco:
            self.refresco = nuevo
            await self.guardar_refresco(self.client_id, nuevo)

    async def conectar(self, codigo, verificador):
        await self._token({"grant_type": "authorization_code", "code": codigo,
                           "code_verifier": verificador, "redirect_uri": REDIRECT_URI})

    async def _credencial(self, rechazada=None):
        async with self.cerrojo:
            if not self.acceso or self.acceso == rechazada or self.caduca <= time.monotonic():
                if not self.refresco:
                    raise ValueError("Conecta tu cuenta en la pestaña Spotify.")
                await self._token({"grant_type": "refresh_token", "refresh_token": self.refresco})
            return self.acceso

    async def consultar(self, ruta, **parametros):
        url = API + ruta
        token = await self._credencial()
        async with httpx.AsyncClient(timeout=15) as http:
            respuesta = await http.get(url, params=parametros, headers={"Authorization": f"Bearer {token}"})
            if respuesta.status_code == 401:
                token = await self._credencial(rechazada=token)
                respuesta = await http.get(url, params=parametros, headers={"Authorization": f"Bearer {token}"})
        if respuesta.status_code == 403:
            raise ValueError("Spotify no permite consultar este recurso con tu cuenta.")
        if respuesta.status_code == 429:
            raise ValueError("Spotify ha limitado las consultas. Vuelve a intentarlo más tarde.")
        respuesta.raise_for_status()
        return respuesta.json()

    async def listar(self, ruta):
        elementos = []
        offset = 0
        while True:
            pagina = await self.consultar(ruta, offset=offset, limit=50)
            items = pagina["items"]
            elementos.extend(item for item in items if item)
            if not pagina.get("next") or not items:
                return elementos
            offset += len(items)


def consulta_pista(pista):
    artistas = ", ".join(a["name"] for a in pista.get("artists", []) if a.get("name"))
    titulo = pista["name"]
    return f"{artistas} - {titulo}" if artistas else titulo
