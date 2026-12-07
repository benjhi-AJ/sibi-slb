"""Voz: texto a voz con pyttsx3 (RF-06) y voz a texto con SpeechRecognition (RF-07).

pyttsx3 usa las voces instaladas en Windows (SAPI5) y funciona sin internet.
Para voz a texto sin internet (RNF-04) se usa Vosk a través de
SpeechRecognition, con un modelo en español descargado en ``modelos/vosk-es``.
Si Vosk no está, se intenta el reconocedor de Google (requiere internet).
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[2]


class Sintetizador:
    def __init__(self) -> None:
        self._bloqueo = threading.Lock()

    def decir(self, texto: str) -> None:
        """Habla en un hilo aparte para no congelar la interfaz."""
        threading.Thread(target=self._decir, args=(texto,), daemon=True).start()

    def _decir(self, texto: str) -> None:
        try:
            import pyttsx3
        except ImportError:
            return
        with self._bloqueo:
            motor = pyttsx3.init()
            for voz in motor.getProperty("voices"):
                if "spanish" in voz.name.lower() or "español" in voz.name.lower() or "es" in str(voz.languages).lower():
                    motor.setProperty("voice", voz.id)
                    break
            motor.say(texto)
            motor.runAndWait()
            motor.stop()


def escuchar(segundos: float = 6.0) -> str:
    """Graba del micrófono y devuelve el texto reconocido (vacío si no entendió)."""
    import speech_recognition as sr

    r = sr.Recognizer()
    with sr.Microphone() as fuente:
        r.adjust_for_ambient_noise(fuente, duration=0.5)
        audio = r.listen(fuente, phrase_time_limit=segundos)
    modelo_vosk = RAIZ_REPO / "modelos" / "vosk-es"
    try:
        if modelo_vosk.exists():
            from vosk import KaldiRecognizer, Model

            rec = KaldiRecognizer(Model(str(modelo_vosk)), 16000)
            rec.AcceptWaveform(audio.get_raw_data(convert_rate=16000, convert_width=2))
            return json.loads(rec.FinalResult()).get("text", "")
        return r.recognize_google(audio, language="es-BO")
    except (sr.UnknownValueError, sr.RequestError):
        return ""
