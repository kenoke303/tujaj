# Catálogos de PelisJuanita para Suffixed

Este paquete contiene únicamente el generador de metadatos y un flujo de GitHub Actions. Se preparó para el repositorio `kenoke303/tujaj` y el release existente `juanit2sws`.

## Qué genera

- `peliculas.json`: títulos, imágenes, año, puntuación y enlace público de cada película.
- `series.json`: la misma información para series.

No guarda enlaces de vídeo, claves, sesiones ni contraseñas. Las fichas y la reproducción siguen dependiendo del sitio y su disponibilidad. El flujo consulta las páginas por separado y valida ambos catálogos antes de subirlos.

## Rutas en el repositorio

- `.github/workflows/actualizar-juanita.yml`
- `herramientas/juanita/generar_catalogos.py`
- `herramientas/juanita/tests/test_generador.py`

Estos archivos deben colocarse en la rama predeterminada del repositorio para que el horario de GitHub Actions funcione. Revisar que esas rutas no existan o no contengan trabajo que se quiera conservar antes de agregarlos. **No subir el proyecto Android ni su firma privada a un repositorio público.**

Al integrar los archivos en `main`, el flujo intentará generar y publicar ambos JSON. En una solicitud de cambios ejecuta las pruebas y guarda el resultado como artefacto, sin subirlo al release. También se puede ejecutar manualmente desde Actions. El flujo también está programado cada seis horas; GitHub puede retrasar las ejecuciones. El permiso `contents: write` debe estar permitido para GitHub Actions en el repositorio y el release debe admitir actualización de assets.

El comando actualiza solo los assets `peliculas.json` y `series.json` del release `juanit2sws`; otros archivos no se nombran. GitHub CLI con `--clobber` elimina cada asset anterior antes de subir el nuevo, de modo que puede haber una breve indisponibilidad y un fallo de subida puede dejar un archivo ausente. La app conserva la última copia válida mientras siga en caché. El reemplazo de los dos archivos no es una transacción atómica.

La aplicación está preparada para leer:

- `https://github.com/kenoke303/tujaj/releases/download/juanit2sws/peliculas.json`
- `https://github.com/kenoke303/tujaj/releases/download/juanit2sws/series.json`

Los JSON se publicaron correctamente en ese release. El repositorio y el release deben seguir siendo públicos para que las descargas funcionen sin credenciales en la app.

## Estado de prueba

Las seis pruebas con datos simulados y la generación real desde GitHub Actions terminaron correctamente el 18/12/2026. Se validaron 8.333 películas y 1.119 series, y los archivos se publicaron en el release. Las cantidades pueden variar. La lectura desde Android y la reproducción siguen pendientes de prueba. El sitio puede cambiar su formato o restringir peticiones. El flujo no resuelve protecciones ni agrega credenciales.
