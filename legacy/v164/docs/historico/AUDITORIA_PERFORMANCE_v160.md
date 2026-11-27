# Rafael v160 — Auditoria de desempenho e arquitetura

## Comparação com MARK LIII

A análise do MARK LIII foi usada como referência arquitetural, não como cópia.
O MARK tem uma superfície menor de ferramentas e um dispatcher/loader mais
compacto. O Rafael possui muito mais capacidades, portanto simplesmente reduzir
recursos quebraria funcionalidades. A estratégia adotada foi reduzir custo
somente onde não altera a capacidade disponível.

### Principais achados

1. **Catálogo Live carregava mais do que precisava**
   - Rafael: 109 schemas em 6 módulos, cerca de 200 KB de código de catálogo.
   - O modo Fast Voice já enviava uma lista reduzida, mas primeiro carregava o
     catálogo completo para filtrá-lo.
   - Correção v160: catálogo por domínio realmente lazy + catálogo fixo de 16
     ferramentas para voz rápida.
   - Resultado: o caminho Fast Voice não importa os seis módulos do catálogo.

2. **Instalação "Lite" não era Lite**
   - `requirements-lite.txt` continha pandas, pdfplumber, python-docx,
     openpyxl, paho-mqtt, FastAPI, Playwright etc.
   - Correção: Lite agora instala somente PyQt6, áudio, numpy, pillow, psutil,
     requests e google-genai.
   - Capacidades adicionais foram separadas em arquivos de requirements.
   - `setup.py` deixou de baixar navegadores automaticamente.

3. **Pin de Gemini inconsistente**
   - `requirements.txt` estava em google-genai 2.22.x, mas o instalador ainda
     podia pedir 2.18.1.
   - Isso poderia reintroduzir uma versão antiga justamente no reparo do Live.
   - Correção: todos os caminhos usam 2.22.x.

4. **Monitor NEAD tinha um erro conceitual**
   - A versão anterior consultava `core_completion_get_activities_completion_status`
     usando o userid do próprio usuário e poderia interpretar o resultado como
     sendo da turma.
   - Correção: em contexto de mediador, o monitor filtra alunos e consulta a
     conclusão individual de cada aluno, com limite e concorrência controlados.
   - Uma conta que também é aluno passa a priorizar automaticamente disciplinas
     nas quais possui papel de mediador/tutor/professor/coordenador quando o
     Moodle informa esses papéis.

5. **Acesso ao NEAD não deve ser inventado**
   - Logs de acesso não são tratados como garantidos pela API padrão.
   - Quando não há fonte de logs, o relatório informa "não disponível" em vez
     de transformar ausência de dados em "aluno sem acesso".
   - O fallback Playwright continua opcional.

## O que NÃO foi removido

- voz/microfone;
- Gemini Live;
- fallback local;
- HUD;
- análise de arquivos;
- automações;
- jogos/Minecraft;
- monitoramento local;
- mobile;
- skills;
- NEAD.

O objetivo foi **menos trabalho no caminho comum**, não menos capacidades.

## Verificações

- `compileall`: OK.
- testes NEAD + instalador: **10 passed**.
- teste do catálogo: **1 passed, 2 skipped** (os dois skips dependem de PyQt6
  no ambiente de teste).
- verificação direta do catálogo: Fast Voice = 16 schemas; catálogo completo =
  109 schemas.
