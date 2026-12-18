# Jarvis Vision (Visao Computacional + Navegacao Autonoma)

Modulo novo, isolado, que adiciona ao Jarvis:

- **Visao computacional**: captura de tela (`mss`), OCR (`pytesseract` + Tesseract), deteccao heuristica de elementos (`OpenCV`) como botoes, inputs, menus, janelas e anuncios.
- **Navegacao autonoma**: agente que decide proximo passo (LLM quando disponivel + heuristica), executa e conclui objetivos.
- **Inteligencia DOM**: controle via Playwright (seletores/texto/roles), sem depender so de coordenadas.
- **Multinavegacao**: abas nomeadas persistentes (`main`, etc.) via `Navigator` async.
- **Memoria operacional**: SQLite em `~/.local/share/jarvis/vision_memory.db` (procedimentos, erros, estrategias, runs).
- **Autocorrecao**: em falha, tenta recuperacao (scroll/retry/click parcial), registra erro e replaneja.
- **API FastAPI + WebSocket**: controle em tempo real.

## Instalacao

```bash
cd ~/jarvis
.venv/bin/pip install -r requirements-vision.txt
# Para navegacao DOM (Playwright):
.venv/bin/python -m playwright install chromium
# OCR no sistema (ja presente neste ambiente): tesseract-ocr
```

## Uso pelo Jarvis (tool `vision_control`)

Exemplos de acoes (o cerebro chama automaticamente):
- `screen_capture` — captura a tela
- `screen_analyze` — captura + OCR + elementos
- `ocr` — OCR em imagem (`target` = caminho)
- `web_open` / `web_click` / `web_type` / `web_extract` / `web_tabs` / `web_close`
- `agent_run` — objetivo autonomo (`goal`)
- `memory_recall` / `memory_runs`

## API em tempo real

```bash
cd ~/jarvis
.venv/bin/python -m jarvis.vision.api
# http://127.0.0.1:8765/health
# WS: ws://127.0.0.1:8765/ws
```

## Seguranca / isolamento

- Modulo opcional: se deps faltarem, o Jarvis continua funcionando (tool desabilitada com aviso).
- Nao altera ferramentas existentes.
- Memoria local em SQLite no home do usuario.
- Confirmacoes destrutivas continuam sob controle do `safety.py` do Jarvis.
