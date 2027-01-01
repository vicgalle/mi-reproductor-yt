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


def energia_audio(ruta, final):
    """Lee hasta 40 segundos con AVFAudio en intervalos de 10 ms para el modo DJ."""
    from rubicon.objc.runtime import autoreleasepool

    load_library("AVFAudio")
    with autoreleasepool():
        url = ObjCClass("NSURL").fileURLWithPath(ruta)
        archivo = ObjCClass("AVAudioFile").alloc().initForReading_error_(url, None)
        if not archivo:
            raise OSError("AVFAudio no pudo abrir la pista")
        formato = archivo.processingFormat
        frecuencia = int(formato.sampleRate)
        inicio = max(0, archivo.length - 40 * frecuencia) if final else 0
        archivo.framePosition = inicio
        bloque = ObjCClass("AVAudioPCMBuffer").alloc().initWithPCMFormat_frameCapacity_(
            formato, frecuencia
        )
        energia = []
        for _ in range(40):
            if not archivo.readIntoBuffer_error_(bloque, None) or not bloque.frameLength:
                break
            # AVAudioFile entrega PCM Float32 no entrelazado por defecto.
            canal = bloque.floatChannelData[0]
            for i in range(100):
                a, b = i * frecuencia // 100, (i + 1) * frecuencia // 100
                if b > bloque.frameLength:
                    break
                energia.append(sum(map(abs, canal[a:b])))
        return energia, inicio / frecuencia


def salida_auriculares(es_mac):
    """Identifica la salida activa para detectar el paso de auriculares a altavoz."""
    if not es_mac:
        load_library("AVFAudio")
        sesion = ObjCClass("AVAudioSession").sharedInstance()
        for puerto in sesion.currentRoute.outputs:
            if str(puerto.portType) in {"Headphones", "BluetoothA2DPOutput", "BluetoothHFP",
                                        "BluetoothLE", "USBAudio"}:
                return str(puerto.UID)
        return None

    from ctypes import byref, c_uint32, sizeof

    core = load_library("CoreAudio")

    def propiedad(objeto, selector, ambito=b"glob"):
        # AudioObjectPropertyAddress contiene selector, ámbito y elemento principal.
        direccion = (c_uint32 * 3)(int.from_bytes(selector, "big"), int.from_bytes(ambito, "big"), 0)
        valor = c_uint32()
        tamano = c_uint32(sizeof(valor))
        if core.AudioObjectGetPropertyData(objeto, direccion, 0, None, byref(tamano), byref(valor)):
            return None
        return valor.value

    dispositivo = propiedad(1, b"dOut")  # kAudioObjectSystemObject
    if dispositivo:
        transporte = propiedad(dispositivo, b"tran")
        if transporte and transporte.to_bytes(4, "big") in {b"blue", b"blea", b"usb "}:
            return dispositivo
        flujo = propiedad(dispositivo, b"stm#", b"outp")
        if flujo and propiedad(flujo, b"term") == int.from_bytes(b"hdph", "big"):
            return dispositivo
    return None
