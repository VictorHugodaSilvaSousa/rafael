# Comandos do Rafael v60 — Evolução Segura

A evolução do Rafael é local, limitada e supervisionada. Ela não executa código criado pelo próprio Rafael e não modifica o áudio.

## Consultar o estado

Diga:

```text
Rafael, mostre o status da evolução
```

A resposta informa o modo supervisionado, os limites de memória, o número de propostas e os contratos protegidos.

## Registrar uma preferência

Exemplo:

```text
Rafael, registre que prefiro fala lenta
```

O registro usa somente uma chave e um valor curtos. Tokens, chaves, senhas e credenciais são rejeitados. O conteúdo fica local e possui limite de retenção.

## Consultar observações

```text
Rafael, mostre minhas observações de evolução
```

## Criar uma proposta de skill

```text
Rafael, proponha uma skill para abrir o Google quando eu disser entrar no Google
```

A proposta é declarativa. Ela pode usar somente ações já aprovadas pelo `skill_registry`, como abrir URL segura, pesquisar, notificar e criar timer.

## Testar sem ativar

```text
Rafael, teste a proposta abrir-google
```

O teste apenas simula e valida a proposta. Ele não abre programas, não acessa sites, não instala nada e não executa código.

## Aprovar uma proposta

Depois de revisar o nome, a descrição e as etapas:

```text
Rafael, ativar a proposta abrir-google
```

A ativação somente ocorre após confirmação explícita. Se o Rafael pedir confirmação, responda afirmativamente apenas quando tiver revisado a proposta.

## Reverter

```text
Rafael, reverter a proposta abrir-google
```

A reversão também exige confirmação explícita.

## Listar e resetar

```text
Rafael, listar propostas de evolução
Rafael, resetar a evolução
```

O reset remove o estado local de observações e propostas. Ele é uma ação destrutiva e exige confirmação.

## Proteção do áudio

A Evolução Segura não altera callback PCM, fila, buffer, prefill, latência, microfone ou reprodução. Se alguma proposta mencionar áudio, execução arbitrária, shell, downloads, drivers, chaves ou alteração do núcleo, ela deve ser recusada.
