# Áudio v144

Esta versão preserva o formato PCM usado pelo Rafael e reduz o trabalho executado dentro do callback do microfone.

Para diagnosticar o microfone:

1. Inicie o Rafael normalmente.
2. Procure a linha `SYS: microfone padrão:` ou `SYS: microfone configurado:`.
3. Fale frases curtas e verifique se não aparecem reinicializações do watchdog.
4. Se aparecer `Mic input overflows`, teste outro dispositivo ou taxa de ocupação do sistema.

Comandos úteis:

- `Rafael, volte a me ouvir.`
- `Rafael, fique em silêncio.`
- `Rafael, volte a falar comigo.`
