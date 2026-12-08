# SIBI-SLB

**Sistema Inteligente Bidireccional de Interpretación de la Lengua de Señas Boliviana.**
Proyecto de Grado, Ingeniería de Sistemas.

Aplicación de escritorio para Windows que traduce en las dos direcciones:

- **LSB → texto y voz**: cámara web USB → OpenCV → MediaPipe (21 puntos de la mano) → MLP (alfabeto y números, señas estáticas) o GRU (señas con movimiento) → texto en pantalla y voz (pyttsx3).
- **Texto o voz → LSB**: teclado o micrófono → búsqueda de la seña (por glosa o por significado con Sentence-BERT + PostgreSQL) → imagen o video de la seña en una **segunda pantalla** frente al usuario sordo.

> **¿No conoce GitHub?** Siga [INICIO_RAPIDO.md](INICIO_RAPIDO.md): descargar el ZIP, instalar con doble clic y usar el programa.

## Estructura

```
sibi/
  modelo/        capa Modelo (sin interfaz)
    landmarks.py      MediaPipe Hand Landmarker y normalización (RF-02)
    camara.py         cámaras USB con OpenCV (RF-01, RF-34)
    clasificadores.py MLP y GRU con TensorFlow/Keras (RF-03, RF-04)
    reconocedor.py    de fotogramas a letras estables (RF-05)
    traductor_texto.py  texto → videos LSB, deletreo con letras (RF-09 a RF-12)
    voz.py            texto a voz y voz a texto (RF-06, RF-07)
    bd.py             consultas de traducción e historial en PostgreSQL (RF-10, RF-13)
    repositorio.py    usuarios, estado de señas, versiones y bitácora (PostgreSQL + copia local)
    repositorio_bd.py escritura en PostgreSQL de cada cambio del repositorio
    entrenamiento.py  reentrenar, validar umbrales y activar el modelo (RF-21)
    dataset.py        lectura del dataset y partición por personas
  vista/         capa Vista (PyQt5)
    tema.py                    colores, tipografía, iconos y estilos del Figma
    ventana_principal.py       monitor 1: barra superior y pantallas P01 a P10
    pantalla_*.py              Inicio, Traducir, Entrenar y Administración
    dialogos.py                ventanas flotantes V01 a V04 y Cámara y pantallas
    ventana_interpretacion.py  monitor 2, pantalla completa, sin controles (RF-30, RNF-17)
    pantallas.py               detección de monitores (RF-31 a RF-33, RNF-18)
  controlador/   capa Control: hilos y coordinación (MVC)
scripts/
  extraer_landmarks.py   dataset crudo (fotos y videos) → landmarks livianos
  entrenar.py            entrena MLP o GRU y mide la exactitud
  segmentar_dinamicas.py videos con la seña repetida → una secuencia por repetición (GRU provisional)
  activar_gru_provisional.py  activa esa GRU marcada como provisional y la registra en PostgreSQL
  generar_videos_letras.py    material de texto → seña: la mejor foto (recortada a la mano) o el mejor tramo de video por seña
  configurar_bd.py       crea la base sibi_lsb, el usuario sibi_app y las tablas (lo usa configurar_bd.bat)
  cargar_datos_bd.py     sube a PostgreSQL usuarios, señas, muestras, material y versiones de modelo
  crear_accesos_directos.py  accesos directos «SIBI-SLB» en el Escritorio y el menú Inicio
db/esquema.sql           modelo relacional de la tesis (sibi_lsb.dbml)
*.bat                    instalar, abrir_app, configurar_bd, inventario y extraer (doble clic)
tests/                   pruebas automáticas (pytest)
```

## 1. Instalación en Windows

1. Instale **Python 3.11 o 3.12 de 64 bits** desde [python.org](https://www.python.org/downloads/windows/). En el instalador marque **«Add python.exe to PATH»**.
2. Instale **Git** desde [git-scm.com](https://git-scm.com/download/win).
3. Abra **PowerShell** y descargue el proyecto:

   ```powershell
   cd $HOME\Documents
   git clone https://github.com/benjhi-AJ/sibi-slb.git
   cd sibi-slb
   ```

4. Cree el entorno virtual e instale los paquetes (tarda varios minutos, TensorFlow pesa ~500 MB):

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

   Si PowerShell dice que «la ejecución de scripts está deshabilitada», ejecute una vez
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` y repita `Activate.ps1`.
   Cada vez que abra una nueva ventana de PowerShell, entre a la carpeta y active el entorno con `.\.venv\Scripts\Activate.ps1`.

## 2. Extraer los landmarks del dataset (en su computadora)

El dataset de fotos y videos (24 GB) **se queda en su computadora**: no se sube a GitHub ni a Drive. El script lo recorre y guarda solo los 21 puntos de la mano (unos pocos MB).

**Organización esperada de las carpetas** (una carpeta por seña y dentro una por persona):

```
D:\Dataset LSB\
  A\
    Estudiante01\  foto1.jpg  foto2.jpg ...   (~50 fotos)
    Estudiante02\  ...
  B\ ...
  J\
    Estudiante01\  j_video1.mp4 ...          (letras con movimiento)
  1\ ... 10\
```

**Subcarpetas con nombres genéricos** («Nueva carpeta», «Nueva carpeta (2)»…): el script identifica al estudiante por la **posición** de la subcarpeta, en el mismo orden que el Explorador de Windows (la 1.ª de A es la 1.ª de B, y así en todas las letras; «(10)» va después de «(9)»). Se guardan como Est01, Est02… Si alguna letra tiene distinta cantidad de subcarpetas, el inventario lo avisa: revise esa letra, porque ahí la posición podría no coincidir (si falta un estudiante, cree su subcarpeta vacía en el lugar que le corresponde). Para forzar un modo use `--persona-por posicion` o `--persona-por nombre`.

También funciona con `Persona\A\foto.jpg`. Si las fotos de todas las personas están mezcladas en la carpeta de la letra, el script no puede separar por persona: use `--patron-persona` (ver abajo) o, mejor, ordénelas en subcarpetas por persona.

**Paso 1. Revisar sin procesar** (rápido, solo cuenta archivos y avisa qué señas tienen menos de 5 personas):

```powershell
python scripts\extraer_landmarks.py --origen "D:\Dataset LSB" --solo-inventario
```

**Paso 2. Prueba corta** con 5 archivos por seña y persona (se guarda aparte, en `datos\landmarks_prueba`):

```powershell
python scripts\extraer_landmarks.py --origen "D:\Dataset LSB" --limite 5
```

**Paso 3. Extracción completa:**

```powershell
python scripts\extraer_landmarks.py --origen "D:\Dataset LSB" --procesos 4
```

- `--procesos 4` usa 4 núcleos del procesador. Con 8 núcleos o más puede poner 6.
- La primera vez descarga el modelo de MediaPipe (8 MB); después funciona sin internet.
- Si se corta (apagón, cierre la ventana), **vuelva a ejecutar el mismo comando**: continúa donde quedó.
- `--sobrescribir` rehace todo; `--repartir` vuelve a sortear qué personas van a prueba.
- Si los nombres de archivo dicen la persona (`juan_01.jpg`) y no hay subcarpetas: `--patron-persona "^(?P<persona>[^_]+)_"`.

**Qué genera** en `datos\landmarks\`:

| Archivo | Contenido |
| --- | --- |
| `estaticas\A\P01.npy` y `.csv` | Fotos de la letra A de la persona P01: N × 63 valores (x, y, z de 21 puntos). El `.csv` se abre en Excel. |
| `dinamicas\J\P01.npy` y `.csv` | Videos: cada uno se reduce a 30 fotogramas → M × 30 × 63. |
| `indice.csv` | Cuántas muestras hay por seña y persona. |
| `particion.json` | Qué personas van a entrenamiento, validación y prueba. |
| `personas_mapeo.csv` | Nombre real → código P01, P02… **Privado: no lo comparta.** |
| `revisar_sin_mano.csv` | Fotos donde MediaPipe no encontró la mano (revíselas: mala luz, mano cortada, formato HEIC). |

**Por qué se separa por persona.** Si fotos de la misma persona quedan en entrenamiento y en prueba, el modelo «memoriza» a esa persona y la exactitud sale inflada. Aquí cada persona está en una sola partición, así que la exactitud de prueba mide cómo funciona con gente que el modelo nunca vio. Con 15 estudiantes queda en 11 / 2 / 2. El mínimo del proyecto es **5 personas por seña** (3 entrenamiento, 1 validación, 1 prueba).

Las manos izquierdas se espejan para que todas las muestras queden como mano derecha (desactívelo con `--sin-espejo`).

## 3. Entrenar los modelos

```powershell
python scripts\entrenar.py --tipo estaticas    # MLP: A-Z y 1-10 (fotos)
python scripts\entrenar.py --tipo dinamicas    # GRU: letras con movimiento (videos)
```

Muestra precisión, exhaustividad y F1 por seña, guarda `modelos\mlp.keras` (o `gru.keras`) y la matriz de confusión en `modelos\mlp_confusion.csv`, y compara la exactitud con la meta: **85 %** estáticas (RNF-02) y **80 %** dinámicas (RNF-03).

### 3.1 Señas con movimiento: GRU provisional (mientras haya una sola persona)

Hoy las señas con movimiento (J, Z, CH, LL, Ñ, 10) tienen **un video de 10 s por seña, de una sola persona**, que repite la seña varias veces. Con eso se entrena una GRU **provisional de demostración**:

```powershell
python scripts\segmentar_dinamicas.py --origen "E:\fotos LSB"   # corta cada video en repeticiones
python scripts\entrenar.py --tipo dinamicas --no-activar          # entrena la candidata
python scripts\activar_gru_provisional.py                         # la activa y la registra como PROVISIONAL
```

- `segmentar_dinamicas.py` detecta cada repetición por la energía del movimiento y guarda ventanas de 30 fotogramas seguidos (lo que ve la cámara en vivo) en `dinamicas\<SEÑA>\V01-ent.npy`, `V01-val.npy` y `V01-pru.npy`. Las repeticiones se reparten en bloques: ~40 % entrenamiento, ~20 % validación, ~20 % prueba y el resto entrenamiento. En `datos\repeticiones\` deja un clip corto de cada repetición para revisar el corte, y en `datos\landmarks\repeticiones.csv` el detalle.
- También crea la clase auxiliar `_nada` (la mano se mueve sin hacer una seña dinámica, generada con los landmarks de las letras estáticas). Con ella el sistema no escribe una J o una Z cada vez que la mano se mueve: si la GRU dice `_nada`, decide el MLP. `_nada` no aparece como seña en la app ni en la base de datos.
- La GRU recibe la **trayectoria** de la muñeca además de la forma de la mano (`landmarks.normalizar_secuencia`); sin eso no se distingue una Z de un índice que solo se desplaza.
- **La exactitud de esta versión no vale para RNF-03**: prueba y entrenamiento son de la misma persona. En `modelos\gru.json` y en `version_modelo.observacion` queda marcada como provisional.

**Para reemplazarla por la definitiva:** en la app, **Entrenar → Señas con movimiento**, capture cada seña con **al menos 5 personas** (6 secuencias por persona; cada captura son 30 fotogramas, 1 s). Cuando haya 5 o más personas, borre los archivos `V01-*.npy` y reentrene con `python scripts\entrenar.py --tipo dinamicas`, que separa **por personas** como en las estáticas.

## 4. Ejecutar la aplicación

Doble clic en el icono **SIBI-SLB** del Escritorio o del menú Inicio (abre la app sin consola). Los accesos directos los crea `instalar.bat`, o a mano:

```powershell
.venv\Scripts\python scripts\crear_accesos_directos.py
```

También se puede abrir con `abrir_app.bat` o `python -m sibi` (con consola, útil para ver errores). Sin consola, los mensajes quedan en `%APPDATA%\SIBI-SLB\sibi.log`.

La interfaz sigue el Figma del proyecto (colores, tipografía Fredoka y Nunito, iconos y logo):

| Pantalla | Qué hace |
| --- | --- |
| P01 Inicio | Tarjetas TRADUCIR y ENTRENAR; botones «Cámara y pantallas» y «Administración». |
| P02 Traducir · De seña a texto o voz | Selector **Estáticas / Con movimiento / Ambas** (se recuerda en `config.json`), cámara USB con los 21 puntos, seña reconocida con su modelo y confianza, frase, ESCUCHAR. Con la cámara activa, la Pantalla 2 muestra la cámara, la seña que se ve y la frase en letras grandes. |
| P03 Traducir · De texto o voz a seña | Texto o GRABAR VOZ → videos en cola (chips), en esta ventana y en la Pantalla 2. |
| P04 Entrenar · Tipo de seña | Señas estáticas (MLP) o con movimiento (GRU); «Gestionar señas entrenadas». |
| P05 Entrenar · Captura de muestras | Glosa, CAPTURAR MUESTRA (10 fotogramas) o GRABAR SECUENCIA (cuenta 3-2-1 y 30 fotogramas), «+ Otra persona». ENTRENAR MODELO se habilita con 5 personas (200 muestras o 30 secuencias). |
| P06 / P07 Resultado | Exactitud global, caída de las clases previas (máx. 3 pp) y nueva seña. Si cumple: ACTIVAR o CONSERVAR VERSIÓN ANTERIOR. Si no: «se confunde con», CAPTURAR MÁS o DESCARTAR (3 intentos y queda «Rechazada»). |
| P08 Gestión de usuarios | Entrenadores y administradores (rol elegible): buscar, nuevo, editar, desactivar o activar, restablecer contraseña. Siempre queda al menos un administrador activo. «Cambiar mi contraseña» en el menú lateral. |
| P09 Señas entrenadas | Muestras y personas por seña; modificar, desactivar, eliminar con motivo. |
| P10 Versiones y bitácora | Versión activa y anterior de MLP y GRU, «Restaurar», bitácora. |
| V01 / V02 Acceso | Docente para Entrenar; administrador para Administración. |
| V03 / V04 | Nuevo usuario (rol, certificado adjunto para entrenadores) y Eliminar seña. |
| Pantalla 2 (usuario sordo) | Videos e imágenes de las señas (texto → seña) o la cámara y la frase (seña → texto). Tras 5 s sin traducir, salvapantallas con el logo; se quita al llegar una traducción o aparecer la mano. |
| Cámara y pantallas | Elegir la cámara USB, ver los monitores, «Identificar pantallas» y dónde mostrar las señas. |

**Primer ingreso:** usuario `admin`, contraseña `admin123` (la app pide cambiarla). Cree a entrenadores y administradores en Administración → Usuarios; la contraseña inicial de cada uno es su CI. Usuarios, estados de señas, versiones y bitácora se guardan en **PostgreSQL**; `datos\sistema.json` es una copia local, y los cambios hechos sin conexión se guardan en la base cuando vuelve.

- **Segunda pantalla:** conecte el monitor del usuario sordo (HDMI o DisplayPort), pulse **Windows + P** y elija **Extender**. La pantalla del usuario sordo se abre sola a pantalla completa en ese monitor. Si solo hay un monitor (o Windows está en Duplicar), aparece un aviso y las señas se muestran en la ventana principal. Si el monitor se conecta o desconecta mientras se usa, el sistema se adapta sin reiniciar.
- La cámara y la pantalla elegidas se guardan en `%APPDATA%\SIBI-SLB\config.json`.
- Las muestras capturadas desde la app se guardan en `datos\landmarks` con códigos C01, C02… y entran al entrenamiento junto con las del dataset.

**Material de señas (texto → LSB):** está en `datos\videos_lsb\`, una imagen o video por glosa (`A.webp`, `J.mp4`…). Lo genera `scripts\generar_videos_letras.py` a partir del dataset: para cada seña estática elige la foto con mayor confianza del MLP y la recorta a la mano (WebP 480×480); para las señas con movimiento, el tramo de 2,5 s con más movimiento, recortado a la mano (MP4). Se registra en la tabla `video_sena`. Para agregar una seña con video propio, copie `GLOSA.mp4` en esa carpeta. Si una palabra no tiene material, se deletrea con las letras.

## 5. Base de datos (PostgreSQL 18, puerto 5433)

En esta computadora la base es **PostgreSQL 18** (servicio `postgresql-x64-18`) en el **puerto 5433**, base `sibi_lsb`, usuario de la app `sibi_app` (con permisos solo sobre esa base). No usa pgvector: los embeddings se guardan como `real[768]`.

1. Instale PostgreSQL (15 o superior) con su instalador de Windows y anote la contraseña de `postgres`.
2. Doble clic en **`configurar_bd.bat`**: detecta el puerto (5432, 5433 o 5434), pide la contraseña de `postgres` (no se guarda), crea la base, el usuario `sibi_app` con una clave aleatoria, las tablas, y sube los datos actuales. La conexión queda en `%APPDATA%\SIBI-SLB\config.json`. Con `--recrear` borra la base y la vuelve a crear.
3. Copia de seguridad (Símbolo del sistema, en `C:\SIBI`):

   ```
   "C:\Program Files\PostgreSQL\18\bin\pg_dump.exe" -p 5433 -U postgres -F c -f sibi_lsb.backup sibi_lsb
   ```

Más detalles en [db/LEEME_BD.md](db/LEEME_BD.md). Búsqueda semántica con Sentence-BERT (descarga ~1 GB la primera vez): `pip install -r requirements-opcional.txt`.

## 6. Pruebas

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

## Privacidad (RNF-08)

`.gitignore` excluye fotos, videos, la carpeta `datos\` y los modelos. Nunca agregue al repositorio el dataset ni `personas_mapeo.csv`.

## Requisitos cubiertos en esta versión

| Requisito | Dónde |
| --- | --- |
| RF-01, RF-34 Cámara USB, elegir otra si se desconecta | `modelo/camara.py`, `controlador/hilos.py` |
| RF-02 21 landmarks con MediaPipe | `modelo/landmarks.py` |
| RF-03, RF-04 MLP y GRU | `modelo/clasificadores.py`, `scripts/entrenar.py` |
| RF-05, RF-06 Texto y voz | `modelo/reconocedor.py`, `modelo/voz.py` |
| RF-07, RF-08 Voz y teclado | `vista/ventana_principal.py`, `modelo/voz.py` |
| RF-09 a RF-12 Búsqueda y reproducción de videos | `modelo/traductor_texto.py`, `controlador/` |
| RF-13 Historial | `modelo/bd.py` |
| RF-30 a RF-33, RNF-17, RNF-18 Segunda pantalla | `vista/` |
| RNF-04 Sin internet | MediaPipe y modelos locales; Vosk opcional para voz |

**Pendiente:**

- **Señas con movimiento:** la GRU actual es **provisional** (videos de una sola persona; 77,1 % con repeticiones no vistas, Ñ débil). Para la definitiva hacen falta al menos 5 personas por seña (sección 3.1).
- **Exactitud estática:** el MLP está en 80,6 % con personas no vistas; la meta de RNF-02 es 85 %.
- **Vocabulario de palabras:** hoy el material de texto → seña son letras y números; faltan videos de palabras (HOLA, GRACIAS…) y sus embeddings en `embedding_sena` para la búsqueda por significado (RF-10, RF-14).
