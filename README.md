# Jarvis - Assistente de Voz, Visão e Automação Multiplataforma

O **Jarvis** é um assistente inteligente com suporte a voz (ASR/TTS), visão computacional, navegação web autônoma, gerenciamento de lembretes, memória persistente e integração com Google Workspace e Telegram. Funciona nativamente em **Linux** e **Windows**.

> 📖 **NOVO USUÁRIO:** Comece pelo **[COMO_CONFIGURAR.md](COMO_CONFIGURAR.md)** — guia completo para configurar suas próprias chaves de API e credenciais. O projeto foi entregue limpo, sem nenhuma credencial do desenvolvedor anterior.

---

## 🚀 Instalação Rápida (GitHub)

### 1. Clonar o Repositório
```bash
git clone https://github.com/seu-usuario/jarvis.git
cd jarvis
```

### 2. Executar o Instalador Automático

* **No Linux / macOS:**
  ```bash
  chmod +x install.sh
  ./install.sh
  ```

* **No Windows (Prompt de Comando ou PowerShell):**
  ```cmd
  install.bat
  ```

### 3. Configurar o arquivo `.env`
Crie um arquivo `.env` na raiz do projeto com suas chaves de API e configurações:
```env
# Chaves de IA
OPENAI_API_KEY=sua_chave_openai_aqui
GEMINI_API_KEY=sua_chave_gemini_aqui

# Telegram (opcional)
TELEGRAM_BOT_TOKEN=seu_token_telegram_aqui
TELEGRAM_ALLOWED_USERS=seu_id_numerico
```

### 4. Executar o Jarvis

* **Linux / macOS:**
  ```bash
  source .venv/bin/activate
  python main.py
  ```

* **Windows:**
  ```cmd
  .venv\Scripts\activate
  python main.py
  ```

---

## 🛠️ Principais Recursos
- **Voz e Áudio:** Reconhecimento de fala, barge-in (interrupção imediata) e síntese de voz natural.
- **Visão e Navegador:** Controle multi-abas, extração de páginas limpas (`clean_page_text`), resumos automáticos e automação web.
- **Memória e Lembretes:** Persistência em JSON (`memory.json`, `reminders.json`) com suporte a fatos, notas e tarefas.
- **Google Workspace & Telegram:** Integração segura com Gmail, Calendar, Drive, Sheets, Docs e bot do Telegram.
