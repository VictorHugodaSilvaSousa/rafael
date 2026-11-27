# Rafael v116 — Correção de painéis que encerravam o aplicativo

## Problema
Os painéis Android Pairing QR, Evolution Lab, Plugin Manager e Local Sentinel podiam fechar/reabrir dialogs enquanto o `QDialog.exec()` ainda estava ativo. Isso criava reentrada do loop modal e podia derrubar a interface dependendo do estado do Qt.

## Correção
- Reabertura dos painéis agora é agendada com `QTimer.singleShot(0, ...)` depois de encerrar o dialog atual.
- O Plugin Manager só fecha/reabre quando a alteração realmente foi concluída.
- O Android Pairing passou a executar os callbacks dos botões por um wrapper de exceção para impedir que erros Python escapem do loop de eventos.
- `py_compile` e `compileall` passaram.
- Os quatro módulos de backend envolvidos importaram corretamente neste ambiente.

## Limitação de validação
A suíte completa de testes que importa `ui.py` não pode ser executada neste ambiente porque PyQt6 não está instalado. A compilação estática e os módulos de backend foram validados.
