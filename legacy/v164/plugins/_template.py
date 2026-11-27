"""Copie este arquivo, renomeie e mantenha somente dados literais no PLUGIN.

O Rafael descobre o manifesto sem executar este arquivo. O código Python de
um plugin é tratado como confiado pelo usuário; nesta versão, habilitar apenas
registra autorização persistente. A função run() não é executada pelo núcleo
até existir uma arquitetura isolada com permissões por capacidade.
"""
PLUGIN = {
    "id": "calorie_counter",
    "name": "Contador de calorias",
    "description": "Exemplo de plugin declarativo local.",
    "enabled": False,
    "tools": [{
        "name": "calorie_counter_lookup",
        "description": "Calcula uma estimativa local a partir de dados fornecidos pelo usuário.",
        "parameters": {"type": "OBJECT", "properties": {"food": {"type": "STRING"}}, "required": ["food"]},
    }],
}


def run(tool_name: str, args: dict) -> dict:
    """Reserve a lógica para uma futura execução isolada; não execute comandos do sistema."""
    return {"ok": False, "error": "Exemplo: implemente este plugin antes de usá-lo."}
