# Metodologia — Ativação por voz do J.A.R.V.I.S

Documento de decisões e método para a escuta contínua, o modo **liga/desliga por voz**
("Jarvis" para ativar/pausar) e a resposta com a tela apagada/bloqueada.

## 1. Objetivo

- O Jarvis **não fica ativo o tempo todo**: ao abrir/logar ele fica **em espera e oculto**
  na bandeja (`JARVIS_START_ACTIVE=0`).
- Dizer **"Jarvis"** **ativa**: a janela aparece na frente e ele passa a ouvir.
- **Ativo**, falar de forma natural (sem repetir "Jarvis") — ele responde tudo.
- Dizer **"Jarvis"** de novo, ou **"pausa"/"para"/"desliga"/"silencio"** sozinho, **pausa**:
  ele para de ouvir, esconde na bandeja e **não responde** a conversas com outras pessoas.
- Continuar respondendo com a **tela apagada/bloqueada** (processo, microfone e áudio vivos).

## 2. Princípios (o "porquê")

1. **Liga/desliga explícito.** O estado ativo/inativo é do usuário, não do acaso. Em espera,
   nada é processado além da palavra-chave.
2. **Falar natural enquanto ativo.** Ativo = pode falar à vontade, sem pedágio de palavra.
3. **Pausa tem de ser real.** Palavras de pausa ditas sozinhas mudam de fato o estado (não
   bastam respostas do tipo "Pausando" sem efeito).
4. **Não invadir conversas alheias.** Pausado/em espera, ele ignora tudo exceto "Jarvis".
5. **Não reagir à própria voz.** Filtro de eco evita que ele responda a si mesmo.
6. **Tolerância a erro de transcrição.** O Whisper confunde nomes próprios; aceitamos
   variações fonéticas em vez de exigir a grafia perfeita.
7. **Ativação de janela à prova de WM.** Usar EWMH nativo (`wmctrl`/`xdotool`), não só a
   API do Qt, para vencer o bloqueio de roubo de foco do XFCE.

## 3. Máquina de estados (toggle)

```
EM ESPERA (oculto)  --"Jarvis"-->  ATIVO (janela à frente, ouve tudo)
       ^                                   |
       |                                   |-- "Jarvis" --------> (pausa)
       |                                   |-- "pausa/para/
       |                                   |    desliga/..." --> (pausa)
       +----------- pausa/desativa --------+
```

- `_active` começa em `JARVIS_START_ACTIVE` (padrão `0`).
- `_activate()`: ativa, emite `activated` (janela aparece) e diz "Sim, Alex? Pode falar."
- `_pause()`: desativa, diz "Pausado. Diga Jarvis quando precisar." e emite `deactivated`
  (a janela esconde na bandeja).
- "Jarvis, <comando>": se estiver em espera, ativa sem falar e já executa o comando.

## 4. Fluxo de uma fala

```
microfone -> VAD (energia) -> Whisper (small, pt) -> texto
   -> filtro de eco (ignora se ~igual à última fala do Jarvis)
   -> _wake_split(texto): achou a palavra-chave? (fonético por token)
        sim -> resto vazio?           -> alterna (ativo: pausa / espera: ativa)
               resto = pausa/desliga? -> pausa de verdade
               resto = ativa/volta?   -> ativa
               resto = comando        -> garante ativo e executa o comando
        não -> está ativo?
               sim -> fala curta de pausa? ("pausa", "para"...) -> pausa de verdade
                      senão -> executa normalmente (fala de boa)
               não -> ignora (imprime "em espera: diga 'Jarvis'")
```

## 5. Decisões técnicas

### 5.1 VAD por energia (turn-taking)
- Quadros de 30 ms; calibração pela mediana dos 8 primeiros quadros.
- Inicia após 2 quadros acima do limiar; encerra após `SILENCE_SECONDS` de silêncio.
- Pré-buffer para não cortar a primeira sílaba; teto `MAX_RECORD_SECONDS`; timeout
  `WAIT_SPEECH_SECONDS` devolve o controle ao loop; `abort()` permite interromper.

### 5.2 STT: faster-whisper `small` (CPU, int8)
- O modelo `base` errava "Ei Jarvis" ("e já avise..."). O `small` acertou "Ei, Jarvis,
  que horas são?" de forma consistente, ~1,9 s por fala.
- **Sem `initial_prompt`.** Enviesar o Whisper com "Jarvis" fazia ele *alucinar* "Jarvis"
  em falas alheias (risco de auto-ativação). Removido.
- `vad_filter=False`: o VAD interno do Whisper descartava palavras curtas ("Jarvis"
  isolado). Nosso VAD por energia já recorta o áudio.

### 5.3 Tolerância da palavra-chave (fonética por token)
- Cada palavra é comparada com "jarvis" via `difflib.SequenceMatcher.ratio()`:
  - **≥ 0,75 (forte):** aceita em qualquer posição — `jarvis`, `jervis`, `jorvis`, `charvis`,
    `javis`, `jarvi`.
  - **0,65–0,75 (ambígua):** aceita só no início da fala ou após saudação
    (ei/oi/olá/hey/ok) — `jardim`, `jardiz`, `jornis`, `jarvez`.
  - **< 0,65:** rejeitada. O corte em 0,65 separa as variações reais de palavras comuns
    como "jornais" (0,615), "jornada" e "jarda".
- Lista curta de bloqueio (`jarbas`) para falsos positivos conhecidos.
- Motivo da troca: a transcrição real do usuário veio como **"Jornis"** (vogal 'o'), que o
  regex antigo não pegava; a similaridade pega.

### 5.4 Filtro de eco
- Guarda a última fala do Jarvis; se a transcrição for muito parecida
  (`difflib` ratio > 0,72), ignora. Evita loop "ele ouve a si mesmo".

### 5.5 Ativação de janela (trazer para frente)
- Como pode iniciar **oculta**, a janela ainda não existe para o WM na primeira ativação.
  Por isso buscamos o id com `xdotool search` em **retry** (até ~0,8 s, processando eventos)
  antes de `wmctrl -i -a` / `xdotool windowactivate`; depois `raise_()`/`setFocus()`.
- Chamar `activateWindow()` do Qt antes "envenenava" o timestamp de foco e o WM recusava.

### 5.6 Segundo plano e bandeja
- `app.setQuitOnLastWindowClosed(False)`; ao fechar a janela ela **esconde** (não encerra).
- Ícone na bandeja: "Ativar (ouvir)", "Pausar (parar de ouvir)" e "Sair de vez".
  Clique no ícone = ativar.
- Para encerrar de fato: bandeja -> "Sair de vez" ou dizer "Jarvis, sair".

### 5.7 Tela apagada/bloqueada/suspensa
- Tela bloqueada ou apagada (DPMS): processo, microfone e áudio seguem ativos -> responde.
- `JARVIS_KEEP_AWAKE=1` usa `systemd-inhibit --what=sleep` para **impedir a máquina de
  dormir** (a tela ainda pode apagar).
- Limite físico: suspensão real (S3/standby) desliga o hardware; nenhum software responde.

## 6. Configuração (`.env`)

| Chave | Papel |
|-------|-------|
| `JARVIS_START_ACTIVE=0` | começa em espera/oculto (`1` = já ativo) |
| `JARVIS_AUTO_LISTEN=1` | mantém o microfone ativo para ouvir a palavra-chave |
| `JARVIS_WAKE_WORD=jarvis` | palavra que ativa/pausa |
| `JARVIS_WAKE_WORD_ENABLED=1` | liga a detecção da palavra-chave |
| `JARVIS_WHISPER_MODEL=small` | modelo de transcrição |
| `JARVIS_WHISPER_COMPUTE=int8` | leve para CPU |
| `JARVIS_ENERGY_THRESHOLD=120` | limiar base do VAD |
| `JARVIS_SILENCE_SECONDS=0.9` | silêncio que encerra a fala |
| `JARVIS_MAX_RECORD_SECONDS=30` | teto de gravação |
| `JARVIS_KEEP_AWAKE=1` | impede suspensão (systemd-inhibit) |

## 7. Como testar

1. Rode `./run.sh` (ou o atalho/autostart). Deve subir **oculto**, e o log mostra
   `(ouvindo...)`.
2. Com foco em outra janela, diga "Jarvis" -> a janela aparece e ele diz "Sim, Alex?".
3. Ativo, fale algo natural ("que horas são?") -> responde.
4. Diga **"pausa"** (ou "Jarvis") -> ele diz "Pausado..." e **esconde**; confira que a
   janela volta a ficar oculta (`Map State: IsUnMapped`) e que falas comuns são ignoradas.
5. Diga "Jarvis" -> volta a ativar. "Sair de vez" encerra.

Diagnóstico: o log imprime `(whisper: '...')`, `(STT: ... | wake=... | ativo=...)`,
`(front: ...)`, `(eco ignorado r=...)` e `(em espera: ...)`.

## 8. Limitações conhecidas

- O Whisper às vezes ouve "Jarvis" isolado como "Jardim/Jardiz/Jornis"; por isso a tolerância
  fonética. Falar "Ei, Jarvis" ou "Jarvis, <comando>" é mais confiável.
- Ativo, ele responde a **toda** fala (inclusive conversa dirigida a outra pessoa) — por
  escolha do usuário. Para silenciar, diga "pausa" (agora com efeito real) ou "Jarvis".
- Latência de ~2 s por fala no modelo `small` em CPU.
- Testes de áudio por alto-falante->microfone são instáveis; a voz humana direta é mais
  bem captada.

## 9. Histórico de decisões

1. Escuta contínua com VAD (fim do "grave 4 s fixos").
2. Voz neural (edge-tts -> Piper -> espeak).
3. Modo autônomo + sudo/auditoria.
4. Palavra-chave "Jarvis" para trazer a interface à frente.
5. Ajuste: remover o bloqueio por palavra-chave — falar natural volta a ser o padrão;
   "Jarvis" passa a ser atalho de foco. Mensagem "fala ignorada" eliminada.
6. Ativação de janela corrigida (nativo antes do Qt, com retry para janela recém-criada) e
   filtro de eco adicionado.
7. **Modo liga/desliga por voz (toggle):** começa em espera/oculto; "Jarvis" ativa e pausa
   alternadamente; "Jarvis, <comando>" ativa e executa.
8. **Pausa confiável:** palavras de pausa ditas sozinhas ("pausa", "para", "desliga",
   "silencio") passam a mudar o estado de verdade; antes ele só dizia "Pausando" e
   continuava respondendo (queixa do usuário sobre responder no lugar de outra pessoa).
9. **Tolerância fonética por `difflib`** no lugar do regex (pega "Jornis"); janela escondida
   ao pausar; menu da bandeja com Ativar/Pausar.
