# Catálogos Modo+Cine

Este generador guarda fichas públicas de películas y series en el release separado `modocine-catalogos`. No guarda enlaces temporales, sesiones, claves ni tokens de reproducción. Las series y sus episodios deben consultarse al abrir la ficha.

La primera ejecución y la ejecución completa semanal recorren el catálogo. Las demás actualizan las primeras diez páginas y conservan los títulos antiguos. El proceso se detiene ante respuestas 403/429 o cambios inesperados, sin sustituir la publicación anterior por resultados incompletos.

En Actions, elegir **Actualizar catálogos Modo+Cine** y **Run workflow** para ejecutarlo manualmente. Activar `completo` para reconstruir desde cero. La descarga inicial puede demorar bastante. Los enlaces de los archivos existen después de la primera publicación satisfactoria:

- `https://github.com/kenoke303/tujaj/releases/download/modocine-catalogos/peliculas.json`
- `https://github.com/kenoke303/tujaj/releases/download/modocine-catalogos/series.json`

Los archivos publicados no garantizan que un título siga disponible ni que el proveedor permita su reproducción. Comprobar la ejecución en Actions si el sitio rechaza solicitudes desde GitHub.
