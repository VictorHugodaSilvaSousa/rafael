# Comandos do Rafael v59 — CPU e áudio

## Diagnóstico visual

A barra de CPU da interface mostra a carga total do sistema e a carga aproximada do processo do Rafael no formato:

```text
CPU total / R:CPU do Rafael
```

Se a CPU total estiver em 99% e o valor `R` estiver baixo, outro processo do Windows está consumindo a CPU. Se os dois valores estiverem altos, os recursos visuais ou algum módulo do Rafael podem estar contribuindo para a carga.

## Modo mais leve

Para iniciar o Rafael sem workers opcionais:

```bat
Rafael_Manager.bat disable proactive
Rafael_Manager.bat disable topic_monitor
Rafael_Manager.bat disable dashboard
Rafael_Manager.bat disable light_automations
Rafael_Manager.bat disable resource_monitor
Rafael_Manager.bat restart
```

Para consultar o estado:

```bat
Rafael_Manager.bat status
Rafael_Manager.bat modules
```

Para restaurar as configurações de sessão:

```bat
Rafael_Manager.bat reset
Rafael_Manager.bat restart
```

## O que a v59 reduz automaticamente

Em carga visual alta, o Rafael pode diminuir a frequência da HUD, dos indicadores, das métricas, da câmera e do reconhecimento facial. Em carga crítica, a HUD pode ser pausada temporariamente. Quando a carga volta ao normal, os efeitos visuais são restaurados.

## O que a v59 não altera

A otimização não altera o callback PCM, a fila de áudio, o buffer, o prefill, a latência, o microfone ou a reprodução da voz. Não há ajuste automático de volume, dispositivo, taxa de amostragem ou tamanho de bloco.

## Verificação local

Na pasta `Mark-L-main`, execute:

```bat
python -m compileall -q .
set QT_QPA_PLATFORM=offscreen
set PYTHONPATH=.
python -m pytest -q
```

A v59 foi validada com 302 testes aprovados, além das auditorias estática e do catálogo.
