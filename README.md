# 🎵 AR Player

[![Descargar IPA v1.1.0 sin firma](https://img.shields.io/badge/Descargar_IPA-v1.1.0_sin_firma-0969da?logo=apple&logoColor=white)](https://github.com/vicgalle/mi-reproductor-yt/releases/download/v1.1.0/AR-Player-1.1.0-ios-sin-firma.ipa)
[![Última versión](https://img.shields.io/github/v/release/vicgalle/mi-reproductor-yt?label=Release&logo=github&logoColor=white)](https://github.com/vicgalle/mi-reproductor-yt/releases/latest)
[![Compilación de macOS e iOS](https://img.shields.io/github/actions/workflow/status/vicgalle/mi-reproductor-yt/build_apple.yml?branch=main&label=macOS%20%2B%20iOS&logo=apple&logoColor=white)](https://github.com/vicgalle/mi-reproductor-yt/actions/workflows/build_apple.yml)
[![Compilación de Android](https://img.shields.io/github/actions/workflow/status/vicgalle/mi-reproductor-yt/build_apk.yml?branch=main&label=Android&logo=android&logoColor=white)](https://github.com/vicgalle/mi-reproductor-yt/actions/workflows/build_apk.yml)

Reproductor de música para Android, iOS y macOS. Puedes escuchar tu biblioteca, buscar en YouTube o Spotify y sintonizar emisoras en directo.

En iPhone y iPad puedes probar el IPA con [AltStore Classic o LiveContainer](#sideloading-con-altstore-classic-o-livecontainer) o [compilar y firmar la app en tu Mac](#compilar-y-firmar-en-mac).

## Novedades en macOS e iOS

Esta versión incorpora los cambios de [main del proyecto original hasta c666dcc](https://github.com/aRedondoH/mi-reproductor-yt/commit/c666dcc8153ef03a6092cfdb9a827b81219df8a6).

- **Para ti** prepara recomendaciones a partir del historial. Con la precarga activa, la app puede consultar nombres de artistas y canciones en Deezer, iTunes y YouTube al arrancar. Puedes desactivar la precarga en **Opciones** y borrar las reproducciones desde **Historial**.
- **Mi Música** permite navegar por subcarpetas, filtrar y ordenar pistas, marcar favoritas y crear listas. Toca el título en el reproductor para ver la carátula y ajustar la velocidad.
- **Coche** ofrece controles grandes. Puedes configurarlo como pantalla inicial en **Opciones**.
- En **Opciones**, activa el fundido entre canciones y elige una duración de 2 a 20 segundos. Para pistas locales, **Mezcla DJ** usa AVFAudio para analizar el ritmo. Si no puede sincronizarlo, aplica un fundido suave.

## Capturas de macOS

Las capturas muestran AR Player con música y emisoras de ejemplo. Pulsa una imagen para ampliarla.

| Para ti | Mi Música |
| :---: | :---: |
| [![Recomendaciones, mezclas y creación de una sesión a medida](.github/screenshots/macos-para-ti.png)](.github/screenshots/macos-para-ti.png) | [![Biblioteca con carátulas y «Horizonte de sal» en reproducción](.github/screenshots/macos-biblioteca.png)](.github/screenshots/macos-biblioteca.png) |
| **Cola de reproducción** | **Radio** |
| [![Cola con la pista actual resaltada y la duración de cada canción](.github/screenshots/macos-cola.png)](.github/screenshots/macos-cola.png) | [![Radio Coral en reproducción y emisoras favoritas marcadas con estrellas](.github/screenshots/macos-radio.png)](.github/screenshots/macos-radio.png) |
| **Modo coche** | **Opciones** |
| [![Carátula ampliada y controles de reproducción y volumen del modo coche](.github/screenshots/macos-coche.png)](.github/screenshots/macos-coche.png) | [![Mezcla DJ activada con una transición de ocho segundos](.github/screenshots/macos-opciones.png)](.github/screenshots/macos-opciones.png) |

---

## 📲 Descargar para Android
El APK de la versión 1.0.0 corresponde al proyecto original. Para instalar esa versión, descarga el archivo de la publicación. [Descargar ARPlayerV1.apk](https://github.com/aRedondoH/mi-reproductor-yt/releases/download/v1.0.0/ARPlayerV1.apk)

Para probar los cambios de este fork en Android, abre una ejecución de **Actions → Compilar APK Android** y descarga el artefacto `app-android-apk`.

### Cómo instalarla

1. Si descargaste el artefacto de Actions, descomprime el ZIP.
2. Abre el archivo `.apk` desde tus notificaciones o desde tu gestor de archivos.
3. Si Android muestra un aviso de seguridad, pulsa **Configuración** y activa **Permitir desde esta fuente**.
4. Toca **Instalar** y listo.

---

## Biblioteca, cola y radio

- Pulsa el icono de cola junto a los controles de reproducción para ver las pistas y saltar a una de ellas. Puedes activar el orden aleatorio o alternar entre repetir toda la lista, repetir una pista y desactivar la repetición.
- En **Radio** puedes elegir país y categoría, buscar emisoras por nombre y guardar favoritas con la estrella. Los controles de pista recorren tus emisoras favoritas. También hay un temporizador y un botón para grabar las emisiones compatibles. [Directorio Radio Browser](https://www.radio-browser.info/)
- Pulsa **Identificar canción** para leer el título que emite la estación. Si falta, AR Player envía unos segundos de la propia emisión a AudD. Puedes configurar tu token con el botón de la llave. Una vez identificada la canción, puedes buscarla en YouTube. [AudD](https://audd.io/)

## Conectar Spotify

1. Crea una aplicación con acceso a **Web API**. En sus ajustes, registra exactamente `http://127.0.0.1:43821/callback` como **Redirect URI** y copia el **Client ID**. [Panel de Spotify for Developers](https://developer.spotify.com/dashboard)
2. En la pestaña **Spotify** de AR Player, pega el Client ID y pulsa **Conectar con Spotify**. Autoriza la lectura de tus listas en el navegador. Si el navegador no vuelve a la app, copia la dirección de retorno completa, pégala en el campo que aparece en AR Player y pulsa Intro.
3. Selecciona una lista para reproducirla, o usa el selector de la pestaña **Buscar** para encontrar canciones y listas en Spotify. AR Player consulta los títulos y artistas en Spotify y busca coincidencias de audio en YouTube para reproducirlas o descargarlas. La grabación puede variar. El botón de enlace abre el original en Spotify.

La conexión usa OAuth con PKCE y se renueva mediante el almacén seguro del sistema cuando está disponible. **Desconectar** cierra la sesión en este dispositivo. [Autorización PKCE de Spotify](https://developer.spotify.com/documentation/web-api/tutorials/code-pkce-flow)

En modo de desarrollo, Spotify exige Premium al propietario de la aplicación y permite añadir usuarios desde **Users Management**. La API da acceso al contenido de las listas que posees o en las que colaboras. [Modo de desarrollo](https://developer.spotify.com/documentation/web-api/concepts/quota-modes) · [Acceso al contenido de listas](https://developer.spotify.com/documentation/web-api/reference/get-playlists-items)

## Descargar las compilaciones de GitHub Actions

[Compilar AR Player para Apple](https://github.com/vicgalle/mi-reproductor-yt/actions/workflows/build_apple.yml) genera las dos versiones cuando cambian el código de la app, los recursos, `pyproject.toml` o el propio flujo en `main`. Para compilar a mano, pulsa **Run workflow** y elige `ambas`, `macos` o `ipa`.

Abre la ejecución y descarga el paquete que necesites en **Artifacts**. Descomprime el ZIP de GitHub para acceder a su contenido.

| Paquete | Contenido |
| --- | --- |
| `AR-Player-macos` | Un ZIP con la aplicación `.app` para Mac, sin notarización de Apple. |
| `AR-Player-ios-sin-firma` | Un `.ipa` para iPhone y iPad que puedes importar en [AltStore Classic o LiveContainer](#sideloading-con-altstore-classic-o-livecontainer). |
| `AR-Player-xcarchive` | Un ZIP con el archivo de Xcode para exportar la app de iOS con tu certificado y perfil. |

## macOS

En **Mi Música**, pulsa **Elegir carpeta** para abrir una biblioteca existente. Las descargas, las carátulas y las letras se guardan en la carpeta activa. En el primer inicio se usa una carpeta propia de AR Player en Application Support.

Para ejecutar el proyecto desde el código fuente, instala las dependencias con [uv](https://docs.astral.sh/uv/) en la raíz del repositorio.

```sh
uv venv --python 3.13
source .venv/bin/activate
uv pip install -r pyproject.toml 'flet[cli,desktop]==1.1.4'
python main.py
```

Las pruebas abren el reproductor de macOS con una biblioteca temporal, comprueban la restauración y el fundido entre pistas y reproducen una emisora local. También simulan el selector de archivos de iOS y las respuestas de YouTube y Spotify.

```sh
python -m unittest discover -s tests
```

Para crear una app que puedas abrir desde Finder en un Mac de la misma arquitectura, ejecuta estos comandos en el entorno anterior.

```sh
uv pip install 'pyinstaller>=6,<7'
sh scripts/pack_macos.sh
open "dist/macos/AR Player.app"
```

Para generar la aplicación universal con Xcode y CocoaPods instalados, utiliza la compilación nativa de Flet. [Guía de compilación de Flet para macOS](https://flet.dev/docs/publish/macos/)

```sh
flet build macos --yes
open "build/macos/AR Player.app"
```

## iPhone y iPad

### Sideloading con AltStore Classic o LiveContainer

Descarga el archivo `.ipa` de la [última versión](https://github.com/vicgalle/mi-reproductor-yt/releases/latest) y guárdalo en **Archivos**. El IPA se publica sin firma. Puedes probar una de estas dos opciones sin compilar la app en Xcode.

**AltStore Classic** instala AR Player como una app independiente.

1. Configura AltStore Classic con AltServer siguiendo la guía para [macOS](https://faq.altstore.io/altstore-classic/how-to-install-altstore-macos) o [Windows](https://faq.altstore.io/altstore-classic/how-to-install-altstore-windows).
2. Con AltServer abierto y accesible por Wi-Fi o USB, abre **My Apps** en AltStore Classic, pulsa **+** y selecciona el IPA. AltStore lo firma con tu cuenta de Apple y lo instala.
3. Con una cuenta gratuita, la firma dura siete días. Puedes renovarla desde [My Apps → Refresh All](https://faq.altstore.io/altstore-classic/your-altstore) antes de que caduque.

**LiveContainer** permite abrir AR Player dentro del propio contenedor.

1. Instala la [versión oficial de LiveContainer](https://livecontainer.github.io/docs/installation/standalone) con AltStore Classic o SideStore. Sigue la guía para importar el certificado y comprobar el modo **JIT-Less**.
2. En LiveContainer, pulsa **+**, selecciona el IPA desde **Archivos** y elige **AR Player** para abrirlo. Si falla el selector al importar música, prueba [Fix File Picker](https://github.com/LiveContainer/LiveContainer#fix-file-picker--local-notification) en los ajustes de AR Player dentro de LiveContainer.

> Se ha verificado el contenido del IPA. La instalación y la reproducción en un dispositivo real con estos métodos siguen pendientes de prueba.

### Importar música

En **Mi Música**, pulsa **Importar música** para copiar archivos de audio a la biblioteca. También puedes añadir archivos desde **Archivos → En mi iPhone/iPad → AR Player → Música** y pulsar **Actualizar**. Las descargas se guardan en la subcarpeta activa. Si importas un archivo con un nombre que ya existe, se conserva la copia anterior.

### Compilar y firmar en Mac

Usa el entorno anterior en un Mac con Xcode y CocoaPods. El comando siguiente genera el archivo de Xcode `build/ipa/ar-player.xcarchive` sin firma.

```sh
flet build ipa --yes
```

Para obtener un `.ipa` instalable, usa el identificador de tu app y los datos de tu perfil de desarrollo. El certificado con su clave privada y el perfil correspondiente deben estar instalados en el Mac. [Guía de firma de Flet para iOS](https://flet.dev/docs/publish/ios/)

```sh
flet build ipa --yes --bundle-id "$BUNDLE_ID" --ios-team-id "$TEAM_ID" \
  --ios-provisioning-profile "$PROFILE_NAME" --ios-signing-certificate "Apple Development"
```

---

## ✨ Características principales

* 🎧 **Audio en segundo plano:** Sigue escuchando con la pantalla apagada o usando otras apps.
* 🎬 **Reproducción de vídeo:** Soporte integrado para contenido multimedia.
* 🔔 **Controles del sistema:** Gestiona la reproducción desde las notificaciones de Android o los controles multimedia de Apple.
* ⚡ **Compilación nativa:** Optimizado para dispositivos Android modernos (`arm64-v8a`).

---

## 🛠️ Tecnologías utilizadas

* **[Flet](https://flet.dev):** Interfaz de usuario multiplataforma desarrollada en Python.
* **Flutter & Android SDK:** Empaquetado nativo para Android.

---

## 📄 Licencia

El proyecto original indica la licencia MIT en su [README de la versión estable](https://github.com/aRedondoH/mi-reproductor-yt/blob/versionEstable/README.md).
