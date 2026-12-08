# Base de datos PostgreSQL de SIBI-SLB

## Configurar (una sola vez)

1. Doble clic en **`configurar_bd.bat`** (carpeta del programa).
2. Escriba la contraseña del usuario **postgres**, la que eligió al instalar PostgreSQL. No se ve al escribirla y no se guarda.
3. El asistente crea:
   - el usuario propio de la app **`sibi_app`**, con una contraseña aleatoria (la app no usa al superusuario);
   - la base **`sibi_lsb`** y sus tablas (`db/esquema.sql`);
   - la conexión en `%APPDATA%\SIBI-SLB\config.json` (solo en este equipo; no se sube a GitHub).

Si la base ya existía con un esquema anterior, ejecute `configurar_bd.bat --recrear` (borra la base `sibi_lsb` y la crea de nuevo).

## pgvector

Si la extensión **pgvector** está instalada, la tabla `embedding_sena` usa `vector(768)` con índice HNSW. Si no lo está, usa `real[]` y la similitud coseno se calcula en Python (`db/esquema_embedding_simple.sql`). Con decenas o cientos de señas no hay diferencia de velocidad.

## Olvidé la contraseña de postgres

1. Abra como administrador el archivo `C:\Program Files\PostgreSQL\16\data\pg_hba.conf` con el Bloc de notas.
2. En las líneas que dicen `host all all 127.0.0.1/32 scram-sha-256` y `host all all ::1/128 scram-sha-256`, cambie `scram-sha-256` por `trust` y guarde.
3. Reinicie el servicio **postgresql-x64-16** (Servicios de Windows → clic derecho → Reiniciar).
4. Abra **SQL Shell (psql)**, pulse Enter en todo y escriba: `ALTER USER postgres PASSWORD 'su_nueva_clave';`
5. **Vuelva a poner `scram-sha-256`** en `pg_hba.conf` (si lo deja en `trust`, cualquiera entra sin contraseña) y reinicie el servicio.
