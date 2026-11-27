# CHANGELOG v62 — Sites e aplicativos leves

## Novidade principal

O Rafael agora consegue planejar, validar e criar esqueletos locais de **sites e aplicativos** sem token, sem instalar dependências automaticamente, sem iniciar servidores e sem executar código gerado.

| Template | Resultado | Peso e comportamento |
|---|---|---|
| `web_static` | Site estático com HTML, CSS e JavaScript | Abre diretamente no navegador; sem servidor obrigatório. |
| `web_app` | Aplicativo web local com formulário e armazenamento no navegador | Usa apenas APIs do navegador; não possui backend automático. |
| `web_pwa` | Aplicativo web instalável, responsivo e preparado para PWA | Inclui manifest e service worker; exige localhost/HTTPS para recursos completos. |
| `python_tkinter` | Aplicativo desktop simples | Usa Tkinter e a biblioteca padrão; não instala dependências. |
| `python_cli` | Aplicativo de terminal | Usa Python local; não é executado pelo Rafael. |
| `node_cli` | Aplicativo de terminal em Node.js | Usa Node local; não instala pacotes automaticamente. |

## Segurança e desempenho

- O planejamento (`plan` ou `preview`) não cria arquivos.
- A criação exige `confirmed=true`.
- Uma pasta existente nunca é sobrescrita.
- O Rafael não instala dependências, não abre editores, não inicia servidores e não executa o projeto automaticamente.
- A saída fica dentro de `Desktop/RafaelProjects`, salvo subpastas internas para testes.
- Imports pesados não foram adicionados ao caminho de inicialização.
- O pipeline de áudio PCM e os workers opcionais permanecem inalterados.

## Catálogo e aliases

A ferramenta `app_builder` agora aceita `site`, `web`, `website`, `landing`, `webapp`, `spa`, `pwa`, `mobile_web`, `aplicativo_web`, `python`, `desktop`, `node` e outros aliases seguros. O catálogo diferencia explicitamente site estático de aplicativo web e PWA.

## Validação v62

- Compilação: aprovada.
- Suíte completa: **316 testes aprovados**.
- Auditoria estática: aprovada, 127 arquivos.
- Auditoria do catálogo: aprovada, 63 ferramentas declaradas e 64 tratadas.
