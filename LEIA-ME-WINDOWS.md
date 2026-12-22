# Jarvis no Windows

Este projeto foi montado e testado no Windows com **Python 3.14**.

## Como iniciar

1. Interface gráfica:
   - Dê duplo clique em `iniciar_jarvis.bat`

2. Modo texto:
   - Dê duplo clique em `iniciar_jarvis_texto.bat`

3. Verificação:
   - Dê duplo clique em `verificar_windows.bat`

## Como reinstalar

Se o ambiente `.venv` for perdido:

1. Dê duplo clique em `install_windows.bat`
2. Configure suas chaves no arquivo `.env` (o arquivo atual já possui chaves preenchidas)
3. Inicie com `iniciar_jarvis.bat`

## Dependências externas instaladas

- Python 3.14
- FFmpeg/FFplay (voz neural via edge-tts)
- Playwright Chromium/WebKit (navegação/automação)
- Pacotes Python de `requirements.txt`, `requirements-vision.txt`, `requirements-dev.txt` e `pycaw`

## Observações

- `pactl`, `xdotool`, `wmctrl`, `mpv` e `systemd-inhibit` são utilitários de Linux; no Windows eles aparecem como `MISSING` em `check_env.py` e não são necessários para o uso básico.
- O controle de volume do Windows usa `pycaw`.
- O OCR com Tesseract é opcional. O instalador do Tesseract requer confirmação de administrador (UAC). Se quiser habilitar OCR, instale o Tesseract-OCR e adicione a pasta dele ao PATH.
- Biometria de voz começa sem cadastro (`voiceprints\` não vai no GitHub). Para cadastrar a sua voz, execute `voice_enroll.py` e ative `JARVIS_VOICE_AUTH_ENABLED=1` no `.env`.
