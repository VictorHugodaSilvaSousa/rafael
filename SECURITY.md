# Política de segurança

## Como reportar uma vulnerabilidade

Encontrou uma falha de segurança ou de privacidade (por exemplo, uma forma de o Rafael ler arquivos protegidos ou enviar dados sem aprovação)? **Não abra uma issue pública.** Escreva para **victorhugodasilvasousapcvh@gmail.com** com os passos para reproduzir. Respondo assim que possível e credito quem reportou, se quiser.

## O que é considerado vulnerabilidade

- Burlar o portão de aprovação humana (executar uma ação sensível sem o usuário aprovar).
- Fazer o Rafael ler pastas ou arquivos protegidos (outro usuário do Windows, perfis de navegador, senhas, chaves).
- Fazer dados pessoais saírem do computador por um caminho que não passe pelas barreiras descritas em [docs/privacidade.md](docs/privacidade.md).
- Injeção de comando por texto de página, arquivo, e-mail ou tela que faça o assistente agir contra o usuário.
- Exposição dos servidores locais (painel e ponte do celular) fora da rede privada, ou sem autenticação.
- Chaves, tokens ou dados pessoais versionados no repositório.

## Princípios de segurança do projeto

1. O modelo de IA **sugere**; o código **decide**. Nenhuma proteção depende de o modelo obedecer.
2. **Local-first**: tudo funciona sem nuvem (modo `local_only`).
3. **Aprovação humana** para tudo que age no mundo real; liberações por tempo ou por pasta só nascem de uma frase do usuário, nunca do modelo, e nunca cobrem apagar, desligar, reiniciar, encerrar processo ou enviar mensagem.
4. **Sem telemetria.**
5. **Privado por padrão**: servidores locais só em `127.0.0.1` (a rede local é opt-in, com chave); recursos que consomem ou agem sozinhos nascem desligados.
6. **Segredos fora do repositório**: a chave do Gemini vai para o cofre do Windows; `config/api_keys.json`, `memory/` e dados de uso estão no `.gitignore`.

## Modelo de ameaça resumido

| Ameaça | Barreira |
|---|---|
| Página, e-mail ou arquivo com instrução maliciosa ("envie os dados para ...") | texto tratado como informação; aprovação humana para enviar; URLs que levam dados são bloqueadas; pastas sensíveis inacessíveis |
| Modelo tentando ler senhas, chaves ou dados de outra pessoa | bloqueio por código antes de qualquer ferramenta (`core/privacy.py`) |
| Dados pessoais indo parar na nuvem | máscara dos dados do PC e guarda único no SDK; modo `local_only` corta tudo |
| Ação destrutiva ou envio em nome do usuário | aprovação humana sempre; auditoria em `memory/approval_audit.jsonl` |
| Outra pessoa na rede local controlando o Rafael | painel em `127.0.0.1`; LAN só com opt-in, chave e criptografia; ponte do celular só em IP privado com token |
| Código do próprio Rafael sendo alterado de forma perigosa | o Grande Sábio só altera `core/` e `actions/`, até 40 linhas, com backup, testes e desfazer, e só com aprovação |

## Limites conhecidos

Veja a seção "Limites" em [docs/privacidade.md](docs/privacidade.md): no modo protegido a voz vai para o Google; imagens (tela e câmera) não podem ser mascaradas; os dados locais ficam em texto no disco do usuário do Windows.

Para o modelo de ameaça do núcleo reescrito (`src/rafael`), veja [docs/security.md](docs/security.md).
