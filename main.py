import re
import sys
import time
import multiprocessing

import config
from jarvis.brain import Jarvis

YES_WORDS = ("sim", "pode", "confirmo", "claro", "yes", "ok", "isso", "manda")
NO_WORDS = ("nao", "não", "cancela", "deixa", "negativo", "no")


def _says_any(answer: str, words) -> bool:
    return any(w in answer.lower() for w in words)


def build_confirm(speaker, listener):
    def confirm(question: str) -> bool:
        speaker.say(question)
        time.sleep(0.3)
        for _ in range(3):
            answer = (listener.listen() or "").lower().strip()
            if not answer:
                continue
            if _says_any(answer, NO_WORDS):
                return False
            if _says_any(answer, YES_WORDS):
                return True
        speaker.say("Nao entendi. Cancelando por seguranca.")
        return False

    return confirm


def build_confirm_text():
    def confirm(question: str) -> bool:
        answer = input(f"\n[CONFIRMAR] {question} (sim/nao): ").strip().lower()
        return _says_any(answer, YES_WORDS) and not _says_any(answer, NO_WORDS)

    return confirm


def run_voice():
    from jarvis.voice import Listener, Speaker

    speaker = Speaker()
    listener = Listener()
    jarvis = Jarvis(confirm=build_confirm(speaker, listener))
    speaker.say("Jarvis online. Pode falar.")
    time.sleep(0.4)
    try:
        while True:
            print("(ouvindo...)", flush=True)
            text, audio = listener.listen_with_audio()
            if not text:
                continue
            if getattr(config, "VOICE_AUTH_ENABLED", False):
                try:
                    from jarvis import voice_auth
                    if voice_auth.is_enrolled():
                        ok, score = voice_auth.verify_audio(
                            audio, sample_rate=listener.samplerate
                        )
                        if not ok:
                            print(f"(voz NAO autorizada score={score:.3f})", flush=True)
                            continue
                        print(f"(voz verificada score={score:.3f})", flush=True)
                except Exception as exc:
                    print(f"(verificacao de voz indisponivel: {exc})", flush=True)
            print(f"Voce: {text}", flush=True)
            if config.is_exit(text):
                speaker.say("Ate logo, Alex.")
                break
            try:
                reply = jarvis.respond(text)
            except Exception as exc:
                speaker.say(f"Tive um problema: {exc}")
                continue
            speaker.say(reply)
            time.sleep(0.4)
    except KeyboardInterrupt:
        speaker.say("Encerrando.")


def run_text():
    jarvis = Jarvis(confirm=build_confirm_text())
    print("Jarvis (modo texto). Digite 'sair' para encerrar.\n")
    while True:
        try:
            text = input("Voce: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if config.is_exit(text):
            print("Jarvis: Ate logo, Alex.")
            break
        try:
            reply = jarvis.respond(text)
        except Exception as exc:
            print(f"Jarvis: Tive um problema: {exc}")
            continue
        print(f"Jarvis: {reply}\n")


def run_gui():
    from jarvis.gui import main as gui_main

    return gui_main(sys.argv[:1])


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    args = argv[1:]
    if "--text" in args or "-t" in args:
        run_text()
    elif "--voice" in args or "-v" in args:
        run_voice()
    elif "--help" in args or "-h" in args:
        print("Uso: main.py [--gui | --text | --voice]")
    else:
        run_gui()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
