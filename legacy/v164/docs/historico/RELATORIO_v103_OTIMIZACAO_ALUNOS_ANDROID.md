# Rafael v103 — otimização, auditoria de alunos e Android separado

## Auditoria de alunos

- O auditor agora mantém cada aluno separado por disciplina.
- A lista de estudantes ativos é a base do acompanhamento.
- Hits/acessos e dias de acesso ficam no registro do aluno.
- Atividades e tarefas enviadas são cruzadas por nome dentro da mesma disciplina.
- Se o curso possui arquivo de tarefas, a ausência de uma linha significa 0 envios para o aluno; isso permite identificar `NÃO RESPONDEU`.
- O relatório mostra nome, disciplina, acessos, dias, atividades, envios e status.
- Relatórios substituem o conteúdo do Bloco Rápido em vez de serem anexados repetidamente.
- O caminho do RAR extrai apenas CSV/XLS/XLSX relevantes, evitando carregar logs gigantes desnecessariamente.
- Leitura XLSX passou para `read_only=True` com iteração, reduzindo pico de memória.

## Android

- O projeto Android está separado em `android/RafaelMobile`.
- O celular funciona como cliente do Rafael do PC; a IA continua no PC.
- Chat e upload continuam no WebView do Rafael.
- Voz usa `AudioRecord`/`AudioTrack` fora do WebView para manter o caminho de áudio independente.
- O WebView foi mantido enxuto: sem zoom, múltiplas janelas ou popups de JavaScript.
- O APK não foi gerado aqui porque não há Android SDK/Gradle neste ambiente.

## Testes

- `test_student_activity_audit.py`: aprovado.
- `test_mobile_companion.py`: aprovado.
- `test_android_phone_audio.py`: validar quando as dependências de áudio/interface do ambiente estiverem disponíveis.
- Sintaxe Python dos módulos alterados: aprovada.
