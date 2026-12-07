# Inicio rápido en Windows (sin saber GitHub)

Esta guía sirve para descargar el programa y usarlo en su computadora. No hace falta Git ni la consola: todo se hace con doble clic.

## Paso 1. Instalar Python 3.11 (una sola vez)

1. Entre a <https://www.python.org/downloads/release/python-3119/> y, al final de la página, descargue **Windows installer (64-bit)**.
2. Abra el instalador. **Antes de pulsar «Install Now», marque la casilla «Add python.exe to PATH»** (abajo de la ventana).
3. Pulse **Install Now** y espere a que diga «Setup was successful».

> Use Python **3.11** (también sirve 3.12). Las versiones más nuevas pueden no tener todavía MediaPipe o TensorFlow.

## Paso 2. Descargar el programa

GitHub guarda el código en un repositorio. Para bajarlo como un archivo ZIP:

**Opción A (recomendada): fusionar primero el pull request**

1. Entre a <https://github.com/benjhi-AJ/sibi-slb/pull/1> (con su cuenta de GitHub).
2. Baje hasta el final y pulse el botón verde **Merge pull request** y luego **Confirm merge**. Así el código queda en la rama principal (`main`).
3. Vaya a <https://github.com/benjhi-AJ/sibi-slb>, pulse el botón verde **Code** y elija **Download ZIP**.

**Opción B: sin fusionar**, descargue directamente la rama del pull request:
<https://github.com/benjhi-AJ/sibi-slb/archive/refs/heads/base-software-sibi.zip>

Después:

1. Busque el ZIP en **Descargas**, haga clic derecho → **Extraer todo…** y elija una carpeta corta, por ejemplo `C:\SIBI`.
2. Entre a la carpeta extraída hasta ver los archivos `instalar.bat`, `README.md` y la carpeta `sibi`. Esa es la **carpeta del programa**.

> Evite extraerlo dentro de OneDrive o en rutas muy largas: a veces falla la instalación.

## Paso 3. Instalar los paquetes (una sola vez)

Haga doble clic en **`instalar.bat`**. Se abre una ventana negra que descarga TensorFlow, MediaPipe y PyQt5 (unos 1,5 GB). Tarda de 10 a 20 minutos. Al final dice **«Listo»**.

Si Windows muestra «Windows protegió su PC», pulse **Más información → Ejecutar de todas formas** (es el archivo del proyecto).

## Paso 4. Revisar el dataset (no modifica nada)

1. Doble clic en **`inventario.bat`**.
2. Cuando pida la carpeta, **arrastre con el mouse la carpeta del dataset** (la que tiene dentro A, B, C… y 1 a 10) hasta la ventana negra y presione **Enter**.
3. Verá una tabla con cuántas fotos, videos y estudiantes hay por letra, y el orden de las subcarpetas (Est01 = «Nueva carpeta», Est02 = «Nueva carpeta (2)»…).
4. Lea los **AVISO**: si una letra tiene más o menos subcarpetas que las demás, revísela antes de seguir.

## Paso 5. Extraer los puntos de la mano

1. Doble clic en **`extraer.bat`** y arrastre la misma carpeta del dataset.
2. Con 24 GB puede tardar varias horas. Puede dejarlo trabajando; si se corta, **vuelva a abrir `extraer.bat`**: continúa donde quedó.
3. El resultado queda en la carpeta del programa, en `datos\landmarks` (pocos MB). Las fotos originales no se mueven ni se suben a ningún lado.

## Paso 6. Entrenar los modelos

Abra la carpeta del programa, haga clic en la barra de direcciones del Explorador, escriba `cmd` y presione Enter. En la ventana negra escriba:

```
.venv\Scripts\python scripts\entrenar.py --tipo estaticas
.venv\Scripts\python scripts\entrenar.py --tipo dinamicas
```

Al final muestra la exactitud con estudiantes que el modelo no vio (meta: 85 % estáticas, 80 % dinámicas).

## Paso 7. Abrir la aplicación

Doble clic en **`abrir_app.bat`**.

- Para **Administración** o **Entrenar**: usuario `admin`, contraseña `admin123`.
- Para usar la segunda pantalla: conecte el monitor, presione **Windows + P** y elija **Extender**.

## Paso 8. Texto a seña

1. Doble clic en **`crear_videos_letras.bat`** y arrastre la carpeta del dataset: crea una imagen WebP recortada a la mano por letra y número (y un MP4 para J, Z, CH, LL, Ñ y 10). Si ya tenía letras de antes, agregue `--sobrescribir`.
2. En la app, **Administración → Videos de señas → + Agregar video** para grabar con la cámara las palabras (HOLA, GRACIAS…) y sus sinónimos.
3. En **Traducir → De texto o voz a seña**, escriba una frase: las palabras con video se muestran como seña y las demás se deletrean.

## Errores comunes

| Mensaje o problema | Qué hacer |
| --- | --- |
| `No se encontró Python` o `"py" no se reconoce` | Reinstale Python 3.11 marcando **Add python.exe to PATH**. Cierre y vuelva a abrir el `.bat`. |
| `No se encontró Python 3.11` | Tiene otra versión. Instale también la 3.11 (pueden convivir). |
| `No matching distribution found for mediapipe` o `tensorflow` | La versión de Python es muy nueva o de 32 bits. Instale Python 3.11 de **64 bits**, borre la carpeta `.venv` y vuelva a abrir `instalar.bat`. |
| La instalación se corta (`Read timed out`, `connection`) | Es la conexión a internet. Vuelva a abrir `instalar.bat`: retoma lo que falta. |
| `error: Microsoft Visual C++ 14.0 is required` (por PyAudio) | Solo afecta al micrófono. Instale «Microsoft C++ Build Tools» o ignore el error; el resto funciona. |
| `ImportError: DLL load failed` al abrir la app | Instale «Microsoft Visual C++ Redistributable» (x64) desde la página de Microsoft y reinicie. |
| `No se pudo iniciar MediaPipe` | Igual que el anterior, o falta internet la primera vez (descarga un modelo de 8 MB). |
| La ruta del dataset tiene espacios y falla | No la escriba: **arrástrela** a la ventana para que se ponga entre comillas. |
| `No se encontró ninguna cámara USB` | Conecte la cámara antes de abrir la app y pulse «Buscar cámaras de nuevo» en **Cámara y pantallas**. Cierre Zoom, Meet u otras apps que estén usando la cámara. |
| La ventana negra se cierra sola | Abra `cmd` en la carpeta del programa (paso 6) y escriba el nombre del `.bat` para ver el error. |

Si aparece otro error, copie el texto de la ventana negra (clic derecho → Seleccionar todo → Enter) y compártalo.
