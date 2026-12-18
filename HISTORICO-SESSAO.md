# Histórico e Resumo do Chat — J.A.R.V.I.S

Este documento registra tudo o que foi conversado, construído e decidido nesta sessão com o assistente J.A.R.V.I.S.

---

## 1. Visão Geral do Projeto Evoluído
- **Assistente:** J.A.R.V.I.S. em Python 3.14 (PyQt6 HUD + Gemini 2.5 Flash + Faster-Whisper offline + Edge-TTS/Piper).
- **Ambiente:** Linux (Kali/XFCE), com persistência via `tmux` (sessão `jarvis`) e bloqueio de suspensão via `systemd-inhibit` (`JARVIS_KEEP_AWAKE=1`).

---

## 2. Evoluções Realizadas nesta Sessão

### A. Modo Ativação / Toggle por Voz (Push-to-Talk Falado)
- **Início em espera e oculto:** O app inicia sem mostrar janela (`JARVIS_START_ACTIVE=0`), rodando discretamente na bandeja do sistema (`QSystemTrayIcon`).
- **Ativação por palavra-chave:** Dizer **"Jarvis"** traz a interface para frente (com suporte EWMH nativo via `wmctrl`/`xdotool` para vencer o bloqueio de foco do XFCE) e o assistente responde *"Sim, Alex? Pode falar."*.
- **Pausa confiável:** Dizer sozinho **"pausa"**, **"para"**, **"desliga"**, **"silencio"** ou **"Jarvis"** quando ativo **pausa de verdade**, fecha/esconde a janela e fica surdo a conversas alheias.
- **Menu da bandeja atualizado:** Opções para *Ativar (ouvir)*, *Pausar (parar de ouvir)* e *Sair de vez*.

### B. Reconhecimento de Voz (STT) e Tolerância
- **Modelo Whisper `small`** (`.env JARVIS_WHISPER_MODEL=small`): Correção de erros do modelo `base` (que ouvia "e já avise" em vez de "Ei Jarvis").
- **Similaridade Fonética por Token (`difflib`):** O sistema agora reconhece variações fonéticas comuns geradas pelo Whisper (como *Jornis*, *Jardim*, *Jardiz*, *Jervis*, *Jorvis*, *Jarvez*) aplicando regras de posição (forte em qualquer lugar, fraco/ambíguo apenas no início ou após saudação).
- **Remoção de `initial_prompt`:** Removida a sugestão inicial que causava alucinação de "Jarvis" em falas aleatórias.
- **Filtro de eco:** Compara a transcrição com a última fala do assistente (`_last_reply`) para evitar que ele responda à própria voz.
- **Filtro de alucinação suavizado:** Removidas palavras isoladas ("canal", "vídeo") do filtro para não bloquear comandos legítimos; mantidas apenas frases completas de spam do YouTube.

### C. Correção de Conflito de Saída vs. Pausa
- Removidas expressões ambíguas como *"pode parar"* e *"desligar a escuta"* de `EXIT_WORDS` para que não encerrem o aplicativo, sendo redirecionadas corretamente para a **pausa**.

### D. Refinamentos Técnicos e Segurança
- **Parsing seguro no `config.py`:** Funções de conversão para inteiros/floats com tratamento de valores inválidos.
- **Ferramenta de arquivos (`fs.py`):** Suporte a `dirs_exist_ok=True` no `copytree`, codificação UTF-8 explícita no `write` e proteção contra `PermissionError` no `find`.
- **`.env.example` completo:** Atualizado com todas as chaves documentadas.
- **`requirements.txt` atualizado:** Adicionado `piper-tts`.

---

## 3. Estrutura Atualizada do Projeto
```
jarvis/
├── main.py                  # Ponto de entrada (--gui, --text, --voice)
├── config.py                # Configurações centralizadas e prompt do sistema
├── run.sh                   # Launcher (cria venv, gerencia systemd-inhibit)
├── requirements.txt         # Dependências de produção
├── requirements-dev.txt     # Dependências de desenvolvimento (pytest)
├── .env / .env.example      # Segredos e parâmetros (permissão 600)
├── README.md                # Documentação principal atualizada
├── METODOLOGIA-ATIVACAO-VOZ.md # Metodologia detalhada da escuta/toggle
└── jarvis/
    ├── gui.py               # HUD Arc Core (PyQt6), Tray, Worker e Máquina de Estados
    ├── brain.py             # Integração Gemini, function calling e rotação de chaves
    ├── voice.py             # Listener (Whisper local + VAD por energia) e Speaker (TTS)
    ├── safety.py            # Regras de confirmação de ações destrutivas
    └── tools/
        ├── shell.py         # Terminal com auditoria (`audit.log`)
        ├── fs.py            # Gerenciamento de arquivos (seguro na pasta home)
        ├── web.py           # Controle do navegador
        ├── power.py         # Energia (desligar, reiniciar, suspender, bloquear)
        ├── system.py        # Volume, brilho e status do sistema
        └── appbuilder.py    # Geração de aplicativos por IA em ~/jarvis_projects
```

---

## 4. Configuração Recomendada (`.env`)
```env
GEMINI_API_KEY=sua_chave_aqui
JARVIS_START_ACTIVE=0
JARVIS_WAKE_WORD=jarvis
JARVIS_WAKE_WORD_ENABLED=1
JARVIS_AUTO_LISTEN=1
JARVIS_WHISPER_MODEL=small
JARVIS_KEEP_AWAKE=1
JARVIS_VOICE=pt-BR-FranciscaNeural
```
