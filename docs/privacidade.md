# Privacidade: o que o Rafael pode e não pode compartilhar

O Rafael roda no seu PC e enxerga o que o seu usuário do Windows enxerga: arquivos, tela, microfone, conversas abertas. Este documento diz **o que sai do computador**, **o que é barrado por código** (não por boa vontade do modelo de IA) e **o que nenhum software consegue garantir**.

## Os três modos

Configure em `legacy/v164/config/api_keys.json` (`"privacy": {"mode": "..."}`) ou digite "modo privacidade somente local", "modo privacidade protegido" ou "modo privacidade aberto". O modelo de IA **não tem ferramenta para mudar o modo**: só uma frase digitada ou falada por você muda.

| Modo | O que acontece |
|---|---|
| **`local_only`** (somente local) | **Nada vai para a nuvem.** O Gemini fica bloqueado no código (voz, texto, tela, arquivos, câmera). O Rafael usa só o Ollama (IA no PC), o Vosk (reconhecimento de voz no PC) e a voz do Windows. Para a voz também valer, reinicie o Rafael depois de trocar. |
| **`protected`** (padrão) | A nuvem (Gemini) só recebe o que passou pelas barreiras abaixo. A **voz vai para o Google** (veja "Limites"). |
| **`open`** | Sem proteção. Só por escolha explícita sua. |

Recomendação para quem divide o PC com a família ou quer a maior garantia: **`local_only`**, ou uma conta do Windows separada para cada pessoa.

## O que o Rafael nunca faz

- **Telemetria.** Não há envio de estatísticas, erros ou uso para o autor nem para terceiros. O código não tem nenhum serviço de análise.
- **Ler as pastas de outro usuário do Windows**, perfis de navegador (senhas, cookies, histórico), credenciais do Windows, dados do WhatsApp, Telegram, Signal e Discord, e-mail local (Outlook), chaves SSH, `.env`, cofres de senha, arquivos chamados `senhas`, `passwords`, `credentials`, `.pem`, `.key`, `.kdbx`. Isso vale para **todas** as ferramentas, pois a checagem acontece antes de qualquer uma rodar.
- **Olhar a tela** quando a janela da frente é banco, mensageiro, e-mail, gerenciador de senhas ou página de login e pagamento.
- **Abrir endereços que levam dados**: com usuário e senha, com texto longo ou codificado na URL, com CPF ou e-mail dentro, ou da rede local (casa).
- **Enviar arquivo ou foto da câmera para o Google sem perguntar.** Sempre aparece um diálogo dizendo qual arquivo vai.
- **Digitar em formulários de sites, enviar mensagem em seu nome ou ligar o modo que responde sozinho** sem a sua aprovação.

## Barreiras do modo protegido (como funciona)

1. **Máscara dos dados do PC.** Tudo que vem do computador a caminho do Gemini (resultado de ferramentas, memória, contexto, conteúdo de arquivos) tem CPF, CNPJ, cartão, e-mail, telefone, endereço, CEP, IP, data de nascimento, senhas, chaves e o seu nome de usuário do Windows trocados por marcadores como `[CPF]` e `[e-mail]`. O que **você** digita só perde segredos e documentos (CPF, CNPJ, cartão), porque o resto foi você quem escolheu dizer.
2. **Guarda único no SDK do Gemini.** Toda chamada à nuvem, de qualquer ferramenta, passa por um único ponto no código que bloqueia (modo local), mascara e registra. Nenhuma ferramenta nova consegue "esquecer" a proteção.
3. **Pastas protegidas pelo usuário.** "Proteja a pasta X" impede qualquer leitura ali. "Desproteja a pasta X" desfaz.
4. **Aprovação humana.** Ações que agem no mundo (enviar mensagem, digitar e clicar, apagar, desligar, criar tarefa agendada) sempre perguntam. O diálogo avisa quando uma mensagem carrega dado pessoal.
5. **Defesa contra injeção de comando.** Texto de páginas, arquivos e e-mails entra no modelo marcado como informação, e o prompt manda ignorar ordens escritas ali. Além disso, o bloqueio das barreiras 1 a 4 é código: não depende de o modelo obedecer.
6. **Travas protegidas.** Nenhuma ferramenta de arquivo lê ou reescreve `config/`, os arquivos de privacidade nem os módulos de segurança (`privacy.py`, `human_approval.py`, `tool_router.py`): o modelo não consegue afrouxar as próprias regras.
7. **Log local.** O registro das chamadas de ferramenta no terminal mascara argumentos e resultados. Outros avisos de módulos ainda podem citar nomes de arquivos; esse log fica só no seu PC e é apagado ao passar de 2 MB.

## Como conferir o que saiu

- Digite **"o que saiu do PC hoje?"**: o Rafael diz quantas vezes algo foi para a nuvem, por tipo.
- O arquivo `legacy/v164/memory/egress_audit.jsonl` guarda, para cada envio, só o **tipo, o tamanho, o modo e a hora**. Nunca o conteúdo.
- Quer ver o tráfego de rede de verdade? Use o Monitor de Recursos do Windows (aba Rede) ou um firewall: no modo `local_only` o único tráfego do Rafael é local (`127.0.0.1`) e o que **você** pedir (por exemplo, uma pesquisa na web).

## Limites (leia)

- **A voz vai para o Google no modo protegido.** Áudio não dá para mascarar. Se alguém fala o CPF em voz alta durante a conversa, ele vai junto. Para voz 100% no PC use `local_only`.
- **A tela e a câmera são imagens.** Pixels não são mascarados. Por isso a tela só é lida quando a janela da frente não é sensível, e a câmera e os arquivos sempre pedem aprovação.
- **Pesquisas na web** vão para o buscador e para os sites que você abrir, como em qualquer navegador. O texto da pesquisa passa pela máscara de segredos e documentos.
- **Os dados ficam em texto no disco.** A memória (`memory/`), as notas e o histórico estão no seu usuário do Windows, sem criptografia própria. Proteja o PC com senha e BitLocker. Eles nunca são versionados no Git (`.gitignore`).
- **O Rafael tem as permissões do usuário do Windows que o abriu.** Se outra pessoa usa o mesmo usuário, ela vê o mesmo que você. Use contas separadas do Windows.
- **Máscara é heurística.** Ela acerta CPF, CNPJ e cartão por dígito verificador, mas pode deixar passar um endereço escrito de forma incomum ou mascarar um número parecido. Por isso o modo `local_only` existe.
- **Ninguém substitui bom senso:** não peça ao Rafael para ler conversas ou documentos de outra pessoa sem que ela saiba.

## Configuração útil

```json
"privacy": {
    "mode": "protected",
    "protected_paths": ["C:\\Users\\voce\\Documents\\Familia"]
}
```

Variável de ambiente `RAFAEL_PRIVACY_MODE=local_only` vale mais que o arquivo (útil para forçar o modo em um atalho).

## Código

- Núcleo: [`legacy/v164/core/privacy.py`](../legacy/v164/core/privacy.py).
- Pontos de aplicação: `core/tool_router.py` (antes e depois de toda ferramenta), `core/human_approval.py`, `core/gemini_text.py`, `main.py`.
- Testes: [`legacy/v164/tests/test_privacy.py`](../legacy/v164/tests/test_privacy.py) e [`test_privacy_wiring.py`](../legacy/v164/tests/test_privacy_wiring.py).
