# legacy/

Código importado de outros projetos, mantido funcionando enquanto é migrado para o núcleo
(`src/rafael`). **Nada aqui segue ainda as regras do núcleo**: não há aprovação humana,
auditoria nem os testes de segurança. Por isso esta pasta fica fora do lint, do mypy e do
bandit do projeto (ver `pyproject.toml`).

## v164 (`legacy/v164/`)

Assistente "MARK L / Rafael v164" (voz ao vivo, HUD, 105 módulos de ação), copiado em
2026-10-23 de `Downloads\Rafael_v164_CORRECAO_TRANSPARENT_LIVE\rafael`, com a correção de
recuo em `core/tool_router.py` aplicada.

- **Licença:** Creative Commons BY-NC 4.0, de FatihMakes (uso pessoal, não comercial, com
  atribuição). Ver [v164/NOTICE.md](v164/NOTICE.md). Esse código **não** fica sob a
  licença proprietária do restante do repositório.
- **Fora do git (contém segredos/dados pessoais):** `config/api_keys.json`, os dados em
  `memory/` (só os `.py` são versionados), gravações e `.venv`.
- **Não copiados:** `.venv`, caches, arquivos `.bak` e a cópia antiga em `rafael/rafael/`
  (continuam no original em `Downloads`).

### Rodar o v164 como antes

```bat
cd legacy\v164
start_mark.bat
```

Na primeira execução o `start_mark.bat` cria o `.venv` e instala as dependências. A chave
do Gemini continua em `legacy\v164\config\api_keys.json`. **Atenção:** o v164 usa o Gemini
(nuvem); o núcleo novo usa só modelos locais. A voz ao vivo do v164 será substituída na
migração, não reaproveitada.

## Plano de migração

Ver [docs/roadmap.md](../docs/roadmap.md), seção "Migração do v164". Cada função migrada
passa a existir no núcleo como ferramenta declarada (`define_tool`), com schema, política,
aprovação quando tiver efeito, auditoria e testes. Depois disso, ela é removida daqui.
