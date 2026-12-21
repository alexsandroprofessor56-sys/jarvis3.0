import sounddevice as sd
import numpy as np

def test_mic():
    print("Testando captura de microfone por 3 segundos...")
    try:
        # Tenta capturar 3 segundos de audio
        fs = 16000
        recording = sd.rec(int(3 * fs), samplerate=fs, channels=1)
        sd.wait()
        print("Captura finalizada com sucesso.")
        print(f"Volume medio: {np.abs(recording).mean()}")
        if np.abs(recording).mean() > 0:
            print("Microfone esta capturando audio!")
        else:
            print("Microfone capturou silencio (verifique o mute ou o dispositivo padrao).")
    except Exception as e:
        print(f"Erro ao capturar microfone: {e}")

if __name__ == "__main__":
    test_mic()
