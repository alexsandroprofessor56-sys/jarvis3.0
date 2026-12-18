#!/usr/bin/env python3
"""Sistema de organização de tarefas para o Jarvis evitar sobrecarga."""

import time
import threading
from collections import deque


class OrganizadorTarefas:
    def __init__(self, max_concurrent=3):
        self.max_concurrent = max_concurrent
        self.fila = deque()
        self.executando = []
        self.trava = threading.Lock()
        self.ativo = True

    def adicionar(self, descricao, funcao, args=None):
        """Adiciona uma tarefa na fila."""
        with self.trava:
            tarefa = {
                "descricao": descricao,
                "funcao": funcao,
                "args": args or [],
                "timestamp": time.time(),
            }
            self.fila.append(tarefa)
        print(f"[Organizador] Tarefa adicionada: {descricao}")

    def processar(self):
        """Processa tarefas da fila respeitando limite concorrente."""
        while self.ativo:
            with self.trava:
                while len(self.executando) >= self.max_concurrent and self.ativo:
                    self.trava.release()
                    time.sleep(0.5)

                if not self.fila:
                    self.trava.acquire()
                    continue

                tarefa = self.fila.popleft()
                self.executando.append(tarefa["descricao"])

            try:
                print(f"[Organizador] Executando: {tarefa['descricao']}")
                if tarefa["funcao"]:
                    if tarefa["args"]:
                        tarefa["funcao"](*tarefa["args"])
                    else:
                        tarefa["funcao"]()
                print(f"[Organizador] Concluído: {tarefa['descricao']}")
            except Exception as e:
                print(f"[Organizador] Erro em {tarefa['descricao']}: {e}")
            finally:
                with self.trava:
                    if tarefa["descricao"] in self.executando:
                        self.executando.remove(tarefa["descricao"])
                self.trava.acquire()

    def parar(self):
        self.ativo = False


# Instância global
organizador = OrganizadorTarefas(max_concurrent=3)


def executar_com_organizacao(descricao, funcao, args=None):
    """Adiciona e executa tarefa com controle de sobrecarga."""
    organizador.adicionar(descricao, funcao, args)
    # Processa em thread separada
    t = threading.Thread(target=organizador.processar, daemon=True)
    t.start()