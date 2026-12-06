# 🎵 AR Player

> Reproductor de música para Android, iOS y macOS con búsqueda en YouTube, descarga de listas y reproducción local.

---

## 📲 Descargar para Android
Obtén la última versión estable:

[![Descargar APK](https://shields.io)](https://github.com/aRedondoH/mi-reproductor-yt/releases/tag/v1.0.0)

### Cómo instalarla
1. Pulsa el botón verde **Descargar APK** (la descarga empezará al instante).
2. Abre el archivo `mi-reproductor-yt.apk` desde tus notificaciones o desde tu gestor de archivos.
3. Si Android muestra un aviso de seguridad, pulsa **Configuración** y activa **Permitir desde esta fuente**.
4. Toca **Instalar** y listo.

---

## macOS

En **Mi Música**, pulsa **Elegir carpeta** para abrir una biblioteca existente. Las descargas, las carátulas y las letras se guardan en la carpeta activa. En el primer inicio se usa una carpeta propia de AR Player en Application Support.

Para ejecutar el proyecto desde el código fuente, instala las dependencias con [uv](https://docs.astral.sh/uv/) en la raíz del repositorio.

```sh
uv venv --python 3.13
source .venv/bin/activate
uv pip install -r pyproject.toml 'flet[cli,desktop]==1.1.4'
python main.py
```

La prueba local abre el reproductor de macOS y comprueba la restauración de la pista, la pausa, los saltos y el avance automático con dos archivos de audio temporales.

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

En **Mi Música**, pulsa **Importar música** para copiar archivos de audio a la biblioteca. También puedes añadir archivos desde **Archivos → En mi iPhone/iPad → AR Player → Música** y pulsar **Actualizar**. Las descargas se guardan en esa misma carpeta.

Para compilar para un dispositivo, usa el entorno anterior en un Mac con Xcode y CocoaPods. El comando siguiente genera un archivo de Xcode en `build/ipa/`.

```sh
flet build ipa --yes
```

Para obtener un `.ipa` instalable, usa el identificador de tu app y los datos de tu perfil de desarrollo. El certificado con su clave privada y el perfil correspondiente deben estar instalados en el Mac. [Guía de firma de Flet para iOS](https://flet.dev/docs/publish/ios/)

```sh
flet build ipa --yes --bundle-id "$BUNDLE_ID" --ios-team-id "$TEAM_ID" \
  --ios-provisioning-profile "$PROFILE_NAME" --ios-signing-certificate "Apple Development"
```

También puedes generar la app de Mac o el archivo de Xcode para iOS desde **Actions → Compilar AR Player para Apple → Run workflow**.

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

Este proyecto está bajo la licencia MIT. Consulta el archivo `LICENSE` para más detalles.
