#!/usr/bin/env python3
"""Exemplo de uso do sistema organizador do Jarvis."""

from jarvis.sistema_organizador import executar_com_organizacao


def tarefa_1():
    print("Executando tarefa 1... (ex: verificar e-mail)")
    time.sleep(1)
    print("Tarefa 1 concluída!")


def tarefa_2():
    print("Executando tarefa 2... (ex: analisar arquivos)")
    time.sleep(1)
    print("Tarefa 2 concluída!")


def tarefa_3():
    print("Executando tarefa 3... (ex: responder perguntas)")
    time.sleep(1)
    print("Tarefa 3 concluída!")


if __name__ == "__main__":
    import time
    print("=== Exemplo: Organizando tarefas para não sobrecarregar ===\n")
    
    # Adiciona tarefas na fila - o sistema vai gerenciar a execução
    executar_com_organizacao("Verificar e-mail da Ifis", tarefa_1)
    time.sleep(0.5)
    executar_com_organizacao("Analisar documentos", tarefa_2)
    time.sleep(0.5)
    executar_com_organizacao("Responder perguntas do usuário", tarefa_3)
    
    # Aguarda um pouco para as tarefas terminarem
    time.sleep(3)
    print("\n=== Todas as tarefas foram agendadas e executadas com calma ===")