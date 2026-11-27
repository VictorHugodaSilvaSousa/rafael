"""Skills (procedimentos prontos) dos agentes e do Rafael.

Skill aqui é só instrução em texto: nunca código. Quando um agente assume uma tarefa, a skill que combina com o
pedido entra no começo do objetivo como PROCEDIMENTO, para ele seguir o caminho certo (e curto) sem reinventar.
As skills do Rafael são gravadas, se faltarem, em ``memory/agent/skills`` (mesmo formato agentskills das que ele
aprende sozinho) e o Rafael as lê com ``agent_skills action=read``.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

# (nome, palavras-gatilho, passos curtos)  --  até ~250 caracteres de passos, porque o objetivo é pequeno
CREW_SKILLS: dict[str, list[tuple[str, str, str]]] = {
    "JARVIS": [
        ("planejar-pedido", "planej|organiz.*dia|projeto|etapas", "1) liste as etapas; 2) ordene por dependência; 3) faça a mais curta primeiro; 4) confira o resultado de cada uma; 5) resuma em 2 frases."),
        ("resumo-do-dia", "resumo|briefing|bom dia|hoje", "1) prazos de hoje; 2) lembretes; 3) alertas da Sala; 4) diga só o que exige ação."),
    ],
    "EDITH": [
        ("avaliar-risco", "risc|posso|seguro|apagar|enviar", "1) o que muda no mundo real? 2) dá para desfazer? 3) envolve senha, dinheiro ou mensagem? Se sim, exija aprovação. Responda: liberar, perguntar ou bloquear + motivo."),
    ],
    "SEXTA-FEIRA": [
        ("agenda-da-semana", "agenda|semana|compromiss|prazo", "1) leia prazos e lembretes; 2) ordene por data; 3) marque o que vence em até 2 dias; 4) sugira o que fazer primeiro."),
        ("criar-lembrete", "lembr|avis", "1) pegue o quê e quando; 2) se faltar a hora, pergunte; 3) use reminder; 4) confirme dizendo a hora."),
    ],
    "VISAO": [
        ("ler-tela", "tela|olh|ver|le o que|leia", "1) chame screen_vision UMA vez; 2) descreva só o que importa para o pedido; 3) se pedir um texto, copie-o exatamente."),
    ],
    "PULSO": [
        ("diagnosticar-lentidao", "lent|travando|demor|pesado|velocid", "1) system_status; 2) ache o processo que mais usa CPU/RAM; 3) diga o que fechar; 4) nunca feche nada sem pedir."),
    ],
    "FAXINA": [
        ("limpeza-segura", "limp|lixo|espaco|temporar", "1) clean_scan; 2) liste candidatos com tamanho; 3) NUNCA apague: só quarentena, com aprovação; 4) diga quanto liberou."),
        ("organizar-downloads", "organiz|download|pasta|desktop|area de trabalho", "1) desktop_control stats; 2) proponha organizar por tipo; 3) só execute com aprovação; 4) relate o que moveu."),
    ],
    "OFICINA": [
        ("revisar-codigo", "codigo|bug|revis|melhor|teste", "1) leia o trecho; 2) aponte o bug ou risco real; 3) proponha mudança mínima; 4) diga como testar. Sem mexer em arquivo sem aprovação."),
    ],
    "ESCUDO": [
        ("checar-privacidade", "privacidade|seguranc|chave|senha|vaz|permiss", "1) scan de segurança; 2) chaves em texto puro? 3) recusas de aprovação suspeitas? 4) diga o risco e o conserto, sem mostrar valores de segredos."),
    ],
    "GRANDE SABIO": [
        ("investigar-erro", "erro|bug|falh|consert|corrig", "1) leia a falha registrada; 2) ache arquivo e linha; 3) proponha remendo mínimo; 4) só aplique com aprovação e testes verdes."),
    ],
}

# skills do Rafael (gravadas em memory/agent/skills se ainda não existirem)
RAFAEL_SKILLS: list[tuple[str, str, str]] = [
    ("escrever-onde-estou", "Escrever o texto pedido no campo onde a pessoa está digitando (chat, e-mail, documento)",
     "1) Redija o texto pedido no tom certo. 2) Chame escrever com destino=aqui e text=o texto. 3) A pessoa aprova na tela. "
     "4) Diga em qual janela colou. Se falhar, diga o erro real; nunca finja que escreveu."),
    ("pesquisar-e-resumir", "Pesquisar um assunto de verdade e entregar um resumo curto com fontes",
     "1) web_search mode=research. 2) Cite 2 ou 3 fontes. 3) Diga o que é certo e o que é incerto. 4) Resumo de até 5 linhas."),
    ("diagnosticar-pc-lento", "Descobrir por que o PC está lento e sugerir o que fazer",
     "1) system_status. 2) Veja CPU, RAM, disco. 3) Liste os 3 maiores consumidores. 4) Sugira fechar ou reiniciar; não feche sem pedir."),
    ("organizar-pasta", "Organizar uma pasta bagunçada sem apagar nada",
     "1) desktop_control stats ou list. 2) Proponha organizar por tipo. 3) Só execute com aprovação. 4) Diga quantos arquivos moveu."),
    ("revisar-texto", "Revisar um texto: ortografia, clareza e tom",
     "1) Leia o texto. 2) Corrija erros sem mudar o sentido. 3) Mostre a versão final e liste as mudanças principais."),
    ("abrir-app-confiavel", "Abrir um aplicativo e confirmar de verdade que abriu",
     "1) open_app. 2) Leia a resposta: só diga que abriu se ela disser 'aberto'. 3) Se disser NÃO consegui, diga isso e sugira instalar ou o nome exato."),
]


def _plain(text: Any) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(text or "").lower()) if unicodedata.category(c) != "Mn")


def skills_of(agent: str) -> list[dict[str, str]]:
    return [{"name": n, "when": w, "steps": s} for n, w, s in CREW_SKILLS.get(agent, [])]


def skill_for(agent: str, task: str) -> dict[str, str] | None:
    """A skill do agente que combina com o pedido; sem combinação, a primeira dele (todo agente tem procedimento)."""
    text = _plain(task)
    options = skills_of(agent)
    for option in options:
        if re.search(option["when"], text):
            return option
    return options[0] if options else None


def with_skill(agent: str, task: str, limit: int = 760) -> str:
    """Pedido + PROCEDIMENTO da skill, já cortado para caber no objetivo."""
    skill = skill_for(agent, task)
    if skill is None:
        return task
    return f"{task[:limit - len(skill['steps']) - 40]}\nPROCEDIMENTO ({skill['name']}): {skill['steps']}"[:limit]


def seed_rafael_skills(skills: Any = None) -> int:
    """Grava as skills do Rafael que ainda não existem. Retorna quantas criou."""
    if skills is None:
        from core.autonomy import Skills

        skills = Skills()
    have = {item["name"] for item in skills.list()}
    created = 0
    for name, description, steps in RAFAEL_SKILLS:
        if name not in have and skills.save(name, description, steps).get("ok"):
            created += 1
    return created
