# Rafael v56 — Comandos e operação em português

## Iniciar

No Windows, execute `start_mark.bat`. O perfil automático detecta o hardware e escolhe os limites de `ultra_lite`, `lite` ou `balanced`; o perfil `full` continua sendo uma escolha explícita. A configuração deve ser feita no primeiro uso, sem colocar a chave da API no chat.

## Comandos de desempenho

Você pode dizer **“Rafael, qual é o perfil de desempenho?”** para consultar CPU, RAM, perfil selecionado e limites da sessão. Para acompanhar os componentes, use **“Rafael, como estão meus componentes?”**. Para alternar um modo de foco, use **“Rafael, ativar modo de trabalho”**, **“Rafael, ativar ultra foco”**, **“Rafael, ativar modo de estudo”** ou **“Rafael, ativar modo de jogo”**, quando essas ações estiverem disponíveis na configuração ativa.

A v56 também adapta automaticamente a parte visual. Se CPU ou RAM subirem, o Rafael reduz a frequência da HUD, das métricas, da câmera e do reconhecimento facial. A fala não é interrompida e o áudio não é reconfigurado. Durante uma resposta falada, os ajustes visuais ficam aguardando o fim da reprodução.

## Comandos de voz e texto já preservados

Para abrir uma busca, diga **“pesquise no Google por [termo]”** ou **“busque no YouTube [termo]”**. Para mídia, use **“pausar mídia”**, **“continuar mídia”**, **“próxima música”**, **“música anterior”** ou **“aumentar o volume”**. Para lembretes, diga **“me lembre de [tarefa] em [tempo]”**.

Para arquivos e estudos, use **“analise este arquivo”**, **“leia este PDF”**, **“explique este conteúdo”** ou **“crie uma planilha”**. Para o bloco de notas rápido, diga **“abrir bloco de notas rápido”**. Ações que alteram ou removem dados devem pedir confirmação antes da execução.

## Verificação técnica local

Para validar a base ativa sem iniciar o assistente, execute no terminal:

```bash
cd Mark-L-main
python -m compileall -q .
QT_QPA_PLATFORM=offscreen PYTHONPATH=. python -m pytest -q
python ../audit_rafael_static.py .
python ../audit_catalog.py main.py
```

Para executar somente os testes de áudio e do novo otimizador:

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=. python -m pytest -q \
  tests/test_runtime_optimizer.py \
  tests/test_vision_audio_regressions.py \
  tests/test_auto_profile.py
```

## Princípios de segurança da v56

O otimizador não instala pacotes, não libera memória à força, não mata processos, não altera clocks e não grava configurações automaticamente. Os workers contínuos continuam desligados por padrão. A câmera só é reduzida em frequência quando os recursos estão elevados; ela não é encerrada de maneira inesperada. O pipeline PCM é tratado como caminho crítico e permanece fora da política adaptativa.
