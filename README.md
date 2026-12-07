# Cortana-local
# C.O.R.T.A.N.A // HUD v3.0

Assistente pessoal com interface desktop futurista em **Python + CustomTkinter**, conectado a modelos locais via **Ollama**, com streaming de respostas, controle de geração, telemetria (`tok/s`) e memória persistente em JSON.

## Funcionalidades
- **Streaming em tempo real** com threads para manter a interface fluida e botão **Parar** geração.
- **Memória persistente (`memoria.json`)** com extração de informações básicas, notas e remoção direta pela interface lateral.
- **Modos de resposta** (`Preciso`, `Equilibrado`, `Criativo`) mapeados para diferentes temperaturas.
- **Seleção dinâmica de modelos** detectados no Ollama (`localhost:11434`) e medição de velocidade em `tok/s`.
- **Animação customizada em `CTkCanvas`** (`ArcReactorWidget`) indicando estado ocioso ou processamento.

## Como executar localmente

1. Instale e inicie o [Ollama](https://ollama.com/) e baixe um modelo (ex.: `llama3.2`):
   ```bash
   ollama pull llama3.2
