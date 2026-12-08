# Inicio rápido en Windows (sin saber GitHub)

Todo se hace con doble clic. En la computadora del proyecto la app **ya está instalada** en `C:\SIBI`: vaya directo a **«Usar la aplicación»**.

## Usar la aplicación

**Abrir:** doble clic en el icono **SIBI-SLB** del Escritorio, o búsquelo en el menú Inicio. No aparece ninguna ventana negra. Antes de abrir, conecte la cámara USB y, si hay segundo monitor, pulse **Windows + P → Extender**.

**Primer ingreso:** usuario `admin`, contraseña `admin123`. Cámbiela en Administración → **Cambiar mi contraseña**.

| Qué quiero hacer | Dónde |
| --- | --- |
| Traducir señas a texto | Traducir → **De seña a texto o voz**. Elija **Estáticas** (alfabeto y números, la recomendada), **Con movimiento** (J, Z, CH, LL, Ñ, 10) o **Ambas**, y pulse ACTIVAR CÁMARA. La Pantalla 2 muestra la cámara y la frase en grande. |
| Traducir texto o voz a señas | Traducir → **De texto o voz a seña**. Escriba o pulse GRABAR VOZ y luego TRADUCIR A SEÑAS. Las señas se ven en la Pantalla 2. |
| Elegir cámara o monitor | Botón **Cámara y pantallas** (arriba a la derecha). |
| Crear entrenadores o administradores | Administración → **Usuarios** → «+ Nuevo usuario» (elija el rol). La contraseña inicial es su CI. |
| Capturar una seña nueva y entrenar | **Entrenar** (con usuario de entrenador o administrador). |

**Pantalla 2 (usuario sordo):** si pasan 5 segundos sin traducir nada, muestra un salvapantallas con el logo; se quita solo cuando llega una traducción o aparece una mano frente a la cámara.

## Instalar en otra computadora

1. **Python 3.11 de 64 bits**: descárguelo de <https://www.python.org/downloads/release/python-3119/> (Windows installer 64-bit). **Antes de «Install Now» marque «Add python.exe to PATH».**
2. **Carpeta del programa**: copie la carpeta `C:\SIBI` a la otra computadora, en una ruta corta (por ejemplo `C:\SIBI`). No hace falta copiar la carpeta `.venv`, que se crea de nuevo. Las carpetas `datos` y `modelos` llevan los datos y los modelos entrenados. Son privadas: **no las suba a internet**.
3. **Paquetes**: doble clic en **`instalar.bat`**. Descarga TensorFlow, MediaPipe y PyQt5 (unos 1,5 GB, 10 a 20 minutos) y al final crea el icono **SIBI-SLB** en el Escritorio y en el menú Inicio. Si Windows dice «Windows protegió su PC», pulse **Más información → Ejecutar de todas formas**.
4. **Base de datos**: instale PostgreSQL (18 o desde 15) y luego doble clic en **`configurar_bd.bat`**. Pide la contraseña de `postgres` una vez, crea la base `sibi_lsb` y sube los datos. Detalles en `db\LEEME_BD.md`. Sin base de datos la app también funciona, con la copia local.

## Volver a procesar el dataset (solo si cambian las fotos)

1. **`inventario.bat`**: arrastre la carpeta del dataset (la que tiene A, B, C… y 1 a 10) y presione Enter. Solo cuenta archivos y avisa problemas.
2. **`extraer.bat`**: la misma carpeta. Guarda solo los puntos de la mano en `datos\landmarks` (las fotos no se mueven ni se suben). Si se corta, vuelva a abrirlo: continúa donde quedó.
3. **Entrenar**: en la carpeta del programa, escriba `cmd` en la barra de direcciones del Explorador y luego:

   ```
   .venv\Scripts\python scripts\entrenar.py --tipo estaticas
   .venv\Scripts\python scripts\segmentar_dinamicas.py --origen "E:\fotos LSB"
   .venv\Scripts\python scripts\entrenar.py --tipo dinamicas --no-activar
   .venv\Scripts\python scripts\activar_gru_provisional.py
   ```

   Las tres últimas líneas son para las señas con movimiento mientras solo hay videos de una persona (ver README, sección 3.1).

## Errores comunes

| Mensaje o problema | Qué hacer |
| --- | --- |
| El icono SIBI-SLB no abre nada | Abra `abrir_app.bat` para ver el error en la ventana negra, o revise `%APPDATA%\SIBI-SLB\sibi.log`. |
| `No se encontró Python` o `"py" no se reconoce` | Reinstale Python 3.11 marcando **Add python.exe to PATH**. Cierre y vuelva a abrir el `.bat`. |
| `No matching distribution found for mediapipe` o `tensorflow` | Python muy nuevo o de 32 bits. Instale Python 3.11 de **64 bits**, borre la carpeta `.venv` y vuelva a abrir `instalar.bat`. |
| La instalación se corta (`Read timed out`) | Es la conexión a internet. Vuelva a abrir `instalar.bat`: retoma lo que falta. |
| `ImportError: DLL load failed` | Instale «Microsoft Visual C++ Redistributable» (x64) y reinicie. |
| «Sin conexión a la base de datos» | En `services.msc` revise que el servicio **postgresql-x64-18** esté «En ejecución». Mientras tanto la app guarda los cambios y los sube cuando vuelve la conexión. |
| `No se encontró ninguna cámara USB` | Conecte la cámara antes de abrir la app y pulse «Buscar cámaras de nuevo» en **Cámara y pantallas**. Cierre Zoom, Meet u otras apps que usen la cámara. |
| La Pantalla 2 no aparece | **Windows + P → Extender** (no «Duplicar»), luego **Cámara y pantallas**. |
| La ruta del dataset tiene espacios y falla | No la escriba: **arrástrela** a la ventana. |
