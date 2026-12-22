# 🤖 JARVIS — Guia de Configuração para Novo Usuário

Bem-vindo! Este projeto foi entregue **limpo**, sem nenhuma credencial ou chave de API do desenvolvedor anterior. Você precisa configurar as **suas próprias** chaves para usar o Jarvis.

---

## ⚠️ IMPORTANTE — O que NÃO fazer

- ❌ **Nunca** faça commit do arquivo `.env` no GitHub (ele já está no `.gitignore`)
- ❌ **Nunca** compartilhe `credentials.json`, `token.json` ou `providers.json`
- ❌ **Nunca** coloque suas chaves diretamente no código
- ✅ Cada usuário deve gerar as **suas próprias** chaves e credenciais

---

## 📋 Passo a Passo

### 1️⃣ Instalar Python

- Baixe e instale o Python 3.11+ em https://www.python.org/downloads/
- **Marque a opção "Add Python to PATH" durante a instalação**

### 2️⃣ Instalar as dependências

**Windows:**
```cmd
install_windows.bat
```

**Linux/macOS:**
```bash
chmod +x install.sh
./install.sh
```

### 3️⃣ Configurar as chaves de API (`.env`)

Copie o modelo:
```cmd
copy .env.example .env        (Windows)
cp .env.example .env          (Linux/macOS)
```

Abra o `.env` com um editor de texto e preencha:

#### 🔑 Gemini (OBRIGATÓRIO para o cérebro do Jarvis)
1. Acesse https://aistudio.google.com/app/apikey
2. Faça login com sua conta Google
3. Clique em **"Create API key"**
4. Copie a chave e cole no `.env`:
```env
GEMINI_API_KEY=sua_chave_copiada_aqui
AI_PROVIDER_ORDER=gemini
```

#### 🔑 NVIDIA (OPCIONAL — alternativa ao Gemini)
1. Acesse https://integrate.api.nvidia.com/
2. Crie uma conta e gere uma API key
3. Cole no `.env`:
```env
NVIDIA_API_KEY=sua_chave_nvidia_aqui
```

#### 🔑 Groq (OPCIONAL — free tier, muito rápido)
1. Acesse https://console.groq.com/keys
2. Crie uma conta e gere uma API key (começa com `gsk_`)
3. Cole no `.env`:
```env
GROQ_API_KEY=sua_chave_groq_aqui
GROQ_MODEL=openai/gpt-oss-20b
AI_PROVIDER_ORDER=nvidia,groq,gemini,gemma_local
```
> 💡 O modelo `openai/gpt-oss-20b` suporta as ferramentas do Jarvis e responde em ~1s.

#### 🔑 ElevenLabs (OPCIONAL — voz natural em PT-BR)
1. Acesse https://elevenlabs.io/
2. Crie conta e vá em **Profile → API Keys**
3. Cole no `.env`:
```env
ELEVENLABS_API_KEY=sua_chave_elevenlabs_aqui
```

#### 🤖 Telegram (OPCIONAL — controlar o Jarvis pelo celular)
1. No Telegram, converse com **@BotFather**
2. Envie `/newbot` e siga as instruções
3. Copie o token e cole no `.env`:
```env
TELEGRAM_BOT_TOKEN=seu_token_do_bot_aqui
TELEGRAM_ALLOWED_USERS=seu_id_telegram
```

> 💡 Para saber seu ID no Telegram, converse com @userinfobot

### 4️⃣ (OPCIONAL) Google Workspace — Gmail, Agenda, Drive

Se quiser que o Jarvis acesse seu Gmail, Calendar, Drive, Sheets e Docs:

1. Acesse https://console.cloud.google.com/
2. Crie um **novo projeto**
3. Ative as APIs: Gmail, Calendar, Drive, Sheets, Docs, People
4. Vá em **Credenciais → Criar Credencial → ID do cliente OAuth**
5. Escolha **"Aplicativo de desktop"**
6. Baixe o JSON e **substitua** o arquivo `credentials.json` da pasta
7. Na primeira execução, faça login com sua conta Google
8. O arquivo `token.json` será gerado automaticamente

> ⚠️ O `credentials.json` e `token.json` atuais são apenas **modelos vazios**. Substitua pelos seus!

### 5️⃣ (OPCIONAL) Modelo local com Ollama — sem API key

Se preferir **não usar nenhuma chave paga**, use um modelo local:

1. Instale o Ollama: https://ollama.ai
2. Baixe o modelo: `ollama pull hermes3`
3. Inicie: `ollama serve`
4. No `.env`, use:
```env
AI_PROVIDER_ORDER=gemma_local
```

> 💡 O Jarvis também funciona com `gemma_local` como fallback automático quando não há internet.

---

## 🚀 Como Executar

**Modo texto (recomendado para começar):**
```cmd
iniciar_jarvis_texto.bat
```
```bash
python main.py --text
```

**Modo voz (com wake word "Jarvis"):**
```cmd
iniciar_jarvis.bat
```
```bash
python main.py --gui
```

**Modo silencioso (segundo plano, sem janela):**
- Duplo clique em `Jarvis_Silencioso.vbs`

**Bot do Telegram:**
```bash
python telegram_bot.py
```

Para sair, digite `sair` ou pressione `Ctrl+C`.

---

## 🛠️ Auto-Correção de Erros (IA Self-Healing)

O Jarvis já corrige vários problemas sozinho:
- **Erros de API** (400/401/403/429/503): troca automaticamente de provedor (NVIDIA → Groq → Gemini → Ollama)
- **Quota/rate limit**: espera e tenta novamente
- **Travamento do processo**: o orquestrador reinicia em 5s

Além disso, você pode ativar a **correção automática de código por IA** no `.env`:
```env
JARVIS_AUTO_FIX=1
```

Quando ocorrer um **Traceback Python**, o módulo `auto_fix.py`:
1. Identifica o arquivo do projeto que causou o erro
2. Envia o traceback + código à IA configurada (usando **sua** chave)
3. Valida a sintaxe do código corrigido (`compile`, sem executar)
4. Faz **backup** do arquivo original em `.auto_fix_backups/`
5. Aplica a correção e reinicia o Jarvis (máximo de 2 tentativas)

**Proteções de segurança:**
- ❌ Nunca edita `.env`, `providers.json`, `credentials.json`, `token.json`, `config.py`, `orquestrador.py`, `auto_fix.py` nem `.gitignore`
- ❌ Nunca edita arquivos fora da pasta do Jarvis
- ❌ Não dispara para erros de API (esses já são tratados pela rotação de provedores)
- ✅ Todo backup e alteração fica registrado em `auto_fix.log`

**Se a cota da API acabar:**
- O Jarvis **não quebra**: o `brain.py` troca automaticamente para o modelo local Ollama (sem cota paga)
- O `auto_fix.py` tenta os provedores em ordem e, se todos estiverem sem cota, **não fica em loop**: registra o aviso em `auto_fix.log` e o orquestrador aguarda **120 segundos** antes de tentar de novo
- Ao renovar a cota (ou configurar Ollama local), tudo volta ao normal automaticamente

Para desativar: `JARVIS_AUTO_FIX=0`

---

## 🔧 Verificar instalação

```bash
python check_env.py
```

Este comando mostra quais módulos e binários estão instalados.

---

## 📁 Arquivos importantes

| Arquivo | O que é |
|--------|---------|
| `.env` | **Suas** chaves de API (NÃO commitar!) |
| `.env.example` | Modelo com todos os campos |
| `providers.json` | Configuração dos provedores de IA (gerado localmente) |
| `providers.json.example` | Modelo de provedores |
| `credentials.json` | **Seu** OAuth do Google (substituir) |
| `token.json` | Gerado após primeiro login (NÃO compartilhar) |
| `memory.json` | Sua memória persistente (começa vazia) |
| `voiceprints/` | Sua biometria de voz (começa vazia) |

---

## 🆘 Solução de problemas

| Problema | Solução |
|---------|---------|
| "Gemini API error" | Verifique se a chave está correta no `.env` |
| "Web search isn't configured" | Chaves de busca Google são opcionais — pode ignorar |
| "Ollama not running" | Rode `ollama serve` antes de iniciar |
| "Model not found" | Rode `ollama pull hermes3` |
| Microfone não detectado | Verifique permissões do microfone no Windows |
| Erro ao instalar | Tente `python -m pip install --upgrade pip` |

---

## ✅ Pronto!

Após configurar as chaves, o Jarvis está pronto para uso. A memória começa **vazia** e a biometria de voz será cadastrada na primeira execução (modo voz).

**Divirta-se com seu assistente pessoal! 🎤**
