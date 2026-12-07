# modelos/

Carpeta local, no se sube a GitHub.

- `hand_landmarker.task`: modelo de MediaPipe (se descarga solo la primera vez).
- `mlp.keras`, `mlp.json`: modelo de señas estáticas y sus etiquetas (lo crea `scripts/entrenar.py --tipo estaticas`).
- `gru.keras`, `gru.json`: modelo de señas dinámicas.
- `vosk-es/`: modelo opcional de voz a texto sin internet.
