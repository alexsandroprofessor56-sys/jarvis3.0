import pytest
import config
from jarvis.gui import _wake_split, _is_pause, _is_activate
from jarvis import safety
from jarvis.tools import fs


def test_is_exit():
    assert config.is_exit("sair") is True
    assert config.is_exit("tchau") is True
    assert config.is_exit("que horas sao") is False
    assert config.is_exit("pode parar") is False  # Agora é pausa, não encerramento


def test_wake_split():
    # Forte
    w, rest = _wake_split("Jarvis, que horas são?")
    assert w is True
    assert rest == "que horas são?"

    w, rest = _wake_split("Jervis abre o navegador")
    assert w is True
    assert rest == "abre o navegador"

    # Fraco (ambíguo): só no início ou após saudação
    w, rest = _wake_split("Jardim")
    assert w is True

    w, rest = _wake_split("Ei Jarvis, oi")
    assert w is True

    # Falsos positivos rejeitados
    w, rest = _wake_split("O jardim está muito bonito")
    assert w is False

    w, rest = _wake_split("Jornais de hoje")
    assert w is False

    w, rest = _wake_split("Jarbas")
    assert w is False


def test_is_pause_and_activate():
    assert _is_pause("pausa") is True
    assert _is_pause("pode parar") is True
    assert _is_pause("desliga") is True
    assert _is_pause("que horas são") is False

    assert _is_activate("ativa") is True
    assert _is_activate("acorda") is True
    assert _is_activate("olá") is False


def test_safety_needs_confirmation():
    # Modo autônomo desligado por padrão nos testes
    config.AUTONOMOUS = False
    
    # Normal action
    req, _ = safety.needs_confirmation("system_control", {"action": "info"})
    assert req is False

    # Destructive power action
    req, desc = safety.needs_confirmation("power_control", {"action": "shutdown"})
    assert req is True
    assert "desligar" in desc


def test_fs_resolve():
    # Dentro da home
    resolved = fs._resolve("~/documentos")
    assert resolved.is_relative_to(config.HOME)

    # Fora da home deve lançar ValueError
    import pytest
    with pytest.raises(ValueError):
        fs._resolve("/etc/passwd")

def test_safety_google_workspace():
    config.AUTONOMOUS = False
    req, desc = safety.needs_confirmation("google_workspace", {"action": "gmail_send"})
    assert req is True
    assert "gmail_send" in desc
    req, _ = safety.needs_confirmation("google_workspace", {"action": "gmail_search", "query": "test"})
    assert req is False


def test_memory_store(tmp_path, monkeypatch):
    import jarvis.memory as mem
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    assert "vazia" in mem.list_memory().lower()
    msg = mem.add_fact("Usuario se chama Alexsandro")
    assert "Salvo" in msg
    assert "Alexsandro" in mem.list_memory()
    assert "Alexsandro" in mem.context_block()
    assert "Removi" in mem.forget("Alexsandro")
    assert "vazia" in mem.list_memory().lower()


def test_tools_registry_has_new_tools():
    from jarvis.tools import EXECUTORS
    for name in ["memory_store", "read_web_page", "google_workspace", "vision_control"]:
        assert name in EXECUTORS


def test_speaker_stop_flag():
    from jarvis.voice import Speaker
    s = Speaker()
    s.stop()
    assert s._stop.is_set()


def test_wakeword_detector_config():
    from jarvis.wakeword import WakeWordDetector
    d = WakeWordDetector(threshold=0.7, cooldown=1.0, model_name="hey_jarvis")
    assert d.threshold == 0.7
    assert d.cooldown == 1.0
    assert d.model_name == "hey_jarvis"
    assert isinstance(d.available(), bool)


def test_reminders(tmp_path, monkeypatch):
    from jarvis import reminders
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    assert "Nenhum" in reminders.list_items().lower() or "nenhum" in reminders.list_items().lower()
    msg = reminders.add("Comprar leite", "amanha")
    assert "salvo" in msg.lower()
    assert "Comprar leite" in reminders.list_items()
    assert "concluido" in reminders.done(1).lower()
    assert "removido" in reminders.remove(1).lower()


def test_clean_and_summarize_text():
    from jarvis.web_utils import clean_page_text, summarize_text
    raw = "© 2026 Example Corp. \n\nEste e um texto de teste muito importante para verificar a limpeza e o resumo de paginas web."
    cleaned = clean_page_text(raw)
    assert "Este e um texto de teste" in cleaned

    summed = summarize_text("Este e um teste curto.", max_tokens=10)
    assert "Este e um teste curto." in summed

    long_text = "Palavra " * 500
    summed_long = summarize_text(long_text, max_tokens=20)
    assert len(summed_long) <= 150


@pytest.mark.anyio
async def test_navigator_close_tab_not_exists():
    from jarvis.vision.navigator import Navigator
    nav = Navigator(headless=True)
    res = await nav.close_tab("aba_que_nao_existe")
    assert res.ok is False
    assert res.ok == False


def test_memory_forget_and_clear(tmp_path, monkeypatch):
    import jarvis.memory as mem
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    mem.add_fact("Python e incrivel")
    assert "Python e incrivel" in mem.list_memory()
    res = mem.forget("Python")
    assert "Removi" in res
    assert "Memoria vazia" in mem.list_memory()


def test_plugins_loading(tmp_path, monkeypatch):
    from jarvis import plugins
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    p_dir = plugins.get_plugins_dir()
    assert p_dir.exists()
    loaded = plugins.load_dynamic_plugins()
    assert isinstance(loaded, list)


def test_background_scheduler():
    from jarvis.scheduler import BackgroundScheduler
    scheduler = BackgroundScheduler(check_interval_sec=1)
    scheduler.start()
    assert scheduler._thread is not None
    scheduler.stop()
    assert not scheduler._thread.is_alive()


def test_memory_summary(tmp_path, monkeypatch):
    import jarvis.memory as mem
    from jarvis.memory_summary import auto_summarize_interaction
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    auto_summarize_interaction("Ola, gosto de programar em Python", "Entendido!")
    # Nao deve travar e pode adicionar fato se bater com heuristica
    assert True


def test_all_tool_executors(tmp_path, monkeypatch):
    import config
    from jarvis.tools import EXECUTORS
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)

    # 1. memory_store
    if "memory_store" in EXECUTORS:
        res = EXECUTORS["memory_store"]({"action": "save", "text": "Teste memory"})
        assert "Salvo" in res
        res_list = EXECUTORS["memory_store"]({"action": "list"})
        assert isinstance(res_list, str)

    # 2. reminders
    if "reminders" in EXECUTORS:
        res = EXECUTORS["reminders"]({"action": "add", "text": "Teste reminders"})
        assert "salvo" in res.lower()
        res_list = EXECUTORS["reminders"]({"action": "list"})
        assert isinstance(res_list, str)

    # 3. system
    if "system" in EXECUTORS:
        res = EXECUTORS["system"]({"action": "info"})
        assert isinstance(res, str)

    # 4. fs
    if "fs" in EXECUTORS:
        res = EXECUTORS["fs"]({"action": "list", "path": "."})
        assert isinstance(res, str)

    # 5. shell
    if "shell" in EXECUTORS:
        res = EXECUTORS["shell"]({"command": "echo 'hello test'"})
        assert isinstance(res, str)

    # 6. power
    if "power" in EXECUTORS:
        res = EXECUTORS["power"]({"action": "info"})
        assert isinstance(res, str)

    # 7. appbuilder
    if "appbuilder" in EXECUTORS:
        assert EXECUTORS["appbuilder"] is not None

    # 8. google_workspace
    if "google_workspace" in EXECUTORS:
        res = EXECUTORS["google_workspace"]({"action": "gmail_search", "query": "test"})
        assert isinstance(res, str)

    # 9. control_browser
    if "control_browser" in EXECUTORS:
        monkeypatch.setattr("webbrowser.open", lambda u: True)
        res = EXECUTORS["control_browser"]({"action": "search", "query": "jarvis"})
        assert "Abrindo" in res

    # 10. read_web_page
    if "read_web_page" in EXECUTORS:
        res = EXECUTORS["read_web_page"]({"url": ""})
        assert "Informe" in res


def test_voice_auth_config(tmp_path, monkeypatch):
    import config
    from jarvis import voice_auth
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    assert isinstance(voice_auth.is_enrolled(), bool)
    assert isinstance(voice_auth.sample_count(), int)


def test_telegram_bot_module():
    import telegram_bot
    telegram_bot.send_message(12345, "teste")
    assert True




