"""Controles del sistema para la reproducción en iOS y macOS."""

from rubicon.objc import Block, NSInteger, ObjCClass, objc_const, objc_id
from rubicon.objc.runtime import load_library


class CentroMultimedia:
    def __init__(self, ejecutar, es_mac):
        media = load_library("MediaPlayer")
        self.centro = ObjCClass("MPNowPlayingInfoCenter").defaultCenter()
        self.es_mac = es_mac
        self.titulo = str(objc_const(media, "MPMediaItemPropertyTitle"))
        self.duracion = str(objc_const(media, "MPMediaItemPropertyPlaybackDuration"))
        self.posicion = str(objc_const(media, "MPNowPlayingInfoPropertyElapsedPlaybackTime"))
        self.velocidad = str(objc_const(media, "MPNowPlayingInfoPropertyPlaybackRate"))
        self.controles = []
        remoto = ObjCClass("MPRemoteCommandCenter").sharedCommandCenter()

        def manejador(accion):
            def recibir(evento):
                ejecutar(accion)
                return 0  # MPRemoteCommandHandlerStatusSuccess
            return Block(recibir, NSInteger, objc_id)

        for comando, accion in (
            (remoto.playCommand, "play"),
            (remoto.pauseCommand, "pause"),
            (remoto.togglePlayPauseCommand, "play_pause"),
            (remoto.nextTrackCommand, "next"),
            (remoto.previousTrackCommand, "prev"),
        ):
            bloque = manejador(accion)
            token = comando.addTargetWithHandler(bloque)
            self.controles.append((comando, token, bloque))

    def actualizar(self, titulo, reproduciendo, posicion_ms, duracion_ms):
        self.centro.nowPlayingInfo = {
            self.titulo: titulo,
            self.velocidad: 1.0 if reproduciendo else 0.0,
            self.posicion: posicion_ms / 1000,
            self.duracion: duracion_ms / 1000,
        }
        if self.es_mac:
            self.centro.playbackState = 1 if reproduciendo else 2  # playing / paused

    def vaciar(self):
        self.centro.nowPlayingInfo = None
        if self.es_mac:
            self.centro.playbackState = 0

    def cerrar(self):
        for comando, token, _ in self.controles:
            comando.removeTarget(token)
        self.controles.clear()
        self.vaciar()
