# SIBI-SLB

**Sistema Inteligente Bidireccional de Interpretación de la Lengua de Señas Boliviana.**
Proyecto de Grado, Ingeniería de Sistemas.

Aplicación de escritorio para Windows que traduce en las dos direcciones:

- **LSB → texto y voz**: cámara web USB → OpenCV → MediaPipe (21 puntos de la mano) → MLP (alfabeto y números, señas estáticas) o GRU (señas con movimiento) → texto en pantalla y voz (pyttsx3).
- **Texto o voz → LSB**: teclado o micrófono → búsqueda de la seña (Sentence-BERT + PostgreSQL/pgvector, o por glosa) → video de la seña en una **segunda pantalla** frente al usuario sordo.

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
    bd.py             PostgreSQL + pgvector, historial (RF-10, RF-13)
    repositorio.py    usuarios, estado de señas, versiones y bitácora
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
  crear_bd.py            crea las tablas en PostgreSQL
db/esquema.sql           modelo relacional de la tesis (sibi_lsb.dbml)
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

## 4. Ejecutar la aplicación

```powershell
python -m sibi
```

La interfaz sigue el Figma del proyecto (colores, tipografía Fredoka y Nunito, iconos y logo):

| Pantalla | Qué hace |
| --- | --- |
| P01 Inicio | Tarjetas TRADUCIR y ENTRENAR; botones «Cámara y pantallas» y «Administración». |
| P02 Traducir · De seña a texto o voz | Cámara USB con los 21 puntos, seña reconocida con su modelo y confianza, frase, ESCUCHAR. |
| P03 Traducir · De texto o voz a seña | Texto o GRABAR VOZ → videos en cola (chips), en esta ventana y en la Pantalla 2. |
| P04 Entrenar · Tipo de seña | Señas estáticas (MLP) o con movimiento (GRU); «Gestionar señas entrenadas». |
| P05 Entrenar · Captura de muestras | Glosa, CAPTURAR MUESTRA (10 fotogramas) o GRABAR SECUENCIA (cuenta 3-2-1 y 30 fotogramas), «+ Otra persona». ENTRENAR MODELO se habilita con 5 personas (200 muestras o 30 secuencias). |
| P06 / P07 Resultado | Exactitud global, caída de las clases previas (máx. 3 pp) y nueva seña. Si cumple: ACTIVAR o CONSERVAR VERSIÓN ANTERIOR. Si no: «se confunde con», CAPTURAR MÁS o DESCARTAR (3 intentos y queda «Rechazada»). |
| P08 Gestión de entrenadores | Buscar, nuevo, editar, desactivar o activar (solo administrador). |
| P09 Señas entrenadas | Muestras y personas por seña; modificar, desactivar, eliminar con motivo. |
| P10 Versiones y bitácora | Versión activa y anterior de MLP y GRU, «Restaurar», bitácora. |
| V01 / V02 Acceso | Docente para Entrenar; administrador para Administración. |
| V03 / V04 | Nuevo entrenador (con certificado adjunto) y Eliminar seña. |
| Cámara y pantallas | Elegir la cámara USB, ver los monitores, «Identificar pantallas» y dónde mostrar las señas. |

**Primer ingreso:** usuario `admin`, contraseña `admin123`. Cree a los docentes en Administración → Entrenadores; la contraseña inicial de cada uno es su CI. Usuarios, estados de señas y bitácora se guardan en `datos\sistema.json` (local, no se sube a GitHub).

- **Segunda pantalla:** conecte el monitor del usuario sordo (HDMI o DisplayPort), pulse **Windows + P** y elija **Extender**. La pantalla del usuario sordo se abre sola a pantalla completa en ese monitor. Si solo hay un monitor (o Windows está en Duplicar), aparece un aviso y las señas se muestran en la ventana principal. Si el monitor se conecta o desconecta mientras se usa, el sistema se adapta sin reiniciar.
- La cámara y la pantalla elegidas se guardan en `%APPDATA%\SIBI-SLB\config.json`.
- Las muestras capturadas desde la app se guardan en `datos\landmarks` con códigos C01, C02… y entran al entrenamiento junto con las del dataset.

**Texto → LSB (Pipeline B):** los videos viven en `datos\videos_lsb\` (no se suben a GitHub).

1. **Letras y números para deletrear:** doble clic en `crear_videos_letras.bat` y arrastre la carpeta del dataset. Por cada letra elige, entre todos los estudiantes, la foto que el modelo reconoce con más seguridad (confianza de MediaPipe × probabilidad del MLP), recorta solo la mano (no sale la cara) y la guarda como imagen WebP de 480×480, de 20 a 40 KB (una seña estática no necesita video; la app la muestra 1,2 s). Las señas con video suelto en su carpeta (J, Z, CH, LL, Ñ, 10) usan ese video, recortado a la mano y a los 2,5 s de más movimiento (MP4). La foto elegida para cada letra queda anotada en `datos\videos_lsb\elegidas.csv`. Con `--estudiante 3` se limita a un solo estudiante y con `--excluir Alm3,Alm7` deja fuera a esos estudiantes.
2. **Palabras:** en Administración → **Videos de señas** → «+ Agregar video», escriba la glosa (GRACIAS) y sus sinónimos (muchas gracias, te agradezco), y elija un archivo o **grábelo con la cámara** (cuenta 3‑2‑1). También puede copiar a mano `HOLA.mp4` en esa carpeta.
3. **Cómo traduce:** busca primero las glosas y sinónimos más largos («por favor» es una sola seña), con plural y femenino («casas» → CASA); lo que no encuentra lo busca por significado con Sentence-BERT (PostgreSQL + pgvector si está configurado; si no, búsqueda local con `pip install -r requirements-opcional.txt`), y si tampoco, lo deletrea.

## 5. Base de datos PostgreSQL

Sin base de datos la app funciona igual con `datos\sistema.json` (RNF-04). Para usar PostgreSQL:

1. Instale PostgreSQL 15 o superior (anote la contraseña del usuario `postgres`). pgvector es opcional: si no está, la búsqueda por significado se hace en Python.
2. Doble clic en **`configurar_postgres.bat`**. Pide la contraseña **sin mostrarla** y la guarda en el archivo estándar de PostgreSQL (`%APPDATA%\postgresql\pgpass.conf`), nunca en el código. Luego crea la base `sibi_lsb`, sus tablas y pasa ahí los usuarios, estados de señas, bitácora, landmarks y videos. Se puede ejecutar varias veces sin duplicar.
3. Abra la app: si la base responde, la usa; si no, vuelve a `sistema.json` con un aviso.

Qué se guarda en cada tabla:

| Tabla | Contenido |
| --- | --- |
| `usuario`, `rol` | administradores y entrenadores (contraseña PBKDF2-SHA256, CI, certificado) |
| `sena`, `categoria` | cada seña con su tipo, estado, versión y motivo de eliminación |
| `muestra_dataset` | un registro por archivo de landmarks: seña, **código anónimo** (P01, C01…), partición y cantidad de muestras. Las coordenadas siguen en los `.npy` (no se guardan fotos) |
| `video_sena` | la imagen o video de cada seña para texto → LSB (ruta relativa a `datos\`) |
| `embedding_sena` | embeddings Sentence-BERT (768) de las palabras con video (`configurar_postgres.bat --embeddings`) |
| `bitacora_entrenamiento` | quién hizo qué y cuándo |
| `historial_traduccion` | cada traducción en ambas direcciones con su confianza y tiempo |

Los ajustes respecto al diagrama ER de la tesis están explicados al inicio de `db\ajustes_app.sql`.

Para probar con una base de pruebas: `set SIBI_BD_PRUEBA=postgresql://postgres:CLAVE@localhost:5432/sibi_prueba` y `python -m pytest`.

## 6. Pruebas

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

## Privacidad (RNF-08)

`.gitignore` excluye fotos, videos, la carpeta `datos\` y los modelos. Nunca agregue al repositorio el dataset ni `personas_mapeo.csv`.

## Requisitos cubiertos en esta versión base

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

Pendiente para siguientes versiones: guardar usuarios, señas y bitácora en PostgreSQL (hoy en `datos\sistema.json`), carga de videos y embeddings a la base de datos (RF-14) y adjuntar el video de referencia de cada seña nueva.
