"""Central leve e somente leitura das habilidades do Rafael.

Agrupa as capacidades já existentes em protocolos compreensíveis para o usuário.
Não inicia monitores, não envia dados, não abre aplicações e não altera áudio,
microfone, energia, arquivos ou a configuração do computador.
"""
from __future__ import annotations

import re
from typing import Any


MAX_GOAL_LENGTH = 240

_PACKS: tuple[dict[str, Any], ...] = (
    {
        "id": "central_pc",
        "name": "Central do PC",
        "description": "Diagnóstico, modos de uso, organização da tela e notas rápidas.",
        "tools": ("capability_status", "system_status", "work_mode", "context_layout", "quick_notepad"),
        "examples": (
            "Rafael, mostre seus poderes.",
            "Rafael, como está meu computador?",
            "Rafael, me dê um resumo do dia.",
            "Rafael, prepare um modo de foco.",
            "Rafael, abra uma nota rápida.",
        ),
        "confirmation": "Somente para alterar modo, notificações ou plano de energia.",
    },
    {
        "id": "protecao",
        "name": "Proteção pessoal",
        "description": "Auditorias locais, saída segura, checagem de inicialização e sentinelas opcionais.",
        "tools": ("security_guardian", "security_sentinel", "startup_monitor", "secure_leave", "system_maintenance"),
        "examples": (
            "Rafael, faça uma auditoria de segurança.",
            "Rafael, verifique a inicialização do Windows.",
            "Rafael, avalie se instalar uma engine precisa de confirmação.",
            "Rafael, vou sair; prepare a saída segura.",
        ),
        "confirmation": "Obrigatória antes de iniciar vigilância, bloquear a sessão ou modificar o PC.",
    },
    {
        "id": "produtividade",
        "name": "Produtividade",
        "description": "Planejamento, projetos, notas e planilhas locais de forma organizada.",
        "tools": ("daily_planner", "project_organizer", "quick_notepad", "student_spreadsheet", "student_import", "spreadsheet_pipeline"),
        "examples": (
            "Rafael, organize minhas tarefas de hoje.",
            "Rafael, crie uma planilha de alunos.",
            "Rafael, importe os nomes e me mostre uma prévia.",
        ),
        "confirmation": "Obrigatória antes de gravar, importar, substituir ou remover dados.",
    },
    {
        "id": "estudo_criacao",
        "name": "Estudo e criação",
        "description": "Tutoria, programação, pesquisa, jogos, cenários, mídia, sites e aplicativos.",
        "tools": ("study_coach", "programming_mentor", "technology_mentor", "research_dossier", "game_studio", "game_development", "game_environment", "game_media", "app_builder", "content_creator"),
        "examples": (
            "Rafael, me ensine lógica de programação.",
            "Rafael, monte um roteiro para criar um jogo leve.",
            "Rafael, planeje um jogo leve.",
            "Rafael, crie o plano de um aplicativo.",
        ),
        "confirmation": "Obrigatória antes de instalar, gerar arquivos, compilar, baixar ou alterar projetos.",
    },
    {
        "id": "celular_casa",
        "name": "Celular e casa",
        "description": "Continuidade de sessão, dispositivos Bluetooth, automação residencial e Rafael Wake opcional.",
        "tools": ("session_continuity", "bluetooth_control", "home_assistant", "home_assistant_http", "rafael_wake"),
        "examples": (
            "Rafael, prepare a continuidade para meu celular.",
            "Rafael, veja o status da casa inteligente.",
            "Rafael, mostre o plano para acordar meu PC pelo celular.",
            "Rafael, mostre como acordar meu PC pelo celular.",
        ),
        "confirmation": "Obrigatória antes de conexão, monitoramento contínuo ou comando a dispositivos.",
    },
    {
        "id": "evolucao",
        "name": "Evolução supervisionada",
        "description": "Preferências locais e propostas de novas skills declarativas, testáveis e reversíveis.",
        "tools": ("evolution_manager", "skill_manager"),
        "examples": (
            "Rafael, proponha uma habilidade para abrir o Google.",
            "Rafael, teste a habilidade antes de ativar.",
            "Rafael, liste minhas habilidades locais.",
        ),
        "confirmation": "Obrigatória antes de ativar, desativar ou remover uma habilidade local.",
    },
)

_ALIASES = {
    "pc": "central_pc",
    "computador": "central_pc",
    "controle": "central_pc",
    "seguranca": "protecao",
    "segurança": "protecao",
    "defesa": "protecao",
    "produtividade": "produtividade",
    "planilhas": "produtividade",
    "estudo": "estudo_criacao",
    "criação": "estudo_criacao",
    "criacao": "estudo_criacao",
    "jogos": "estudo_criacao",
    "programacao": "estudo_criacao",
    "programação": "estudo_criacao",
    "celular": "celular_casa",
    "casa": "celular_casa",
    "evolucao": "evolucao",
    "evolução": "evolucao",
    "skill": "evolucao",
    "habilidade": "evolucao",
}

_CREATION_ROUTES = {
    "estudo": {
        "name": "Roteiro de estudo",
        "tools": ("study_coach", "file_processor", "research_dossier", "debate_simulator"),
        "steps": (
            "Definir matéria, nível, objetivo e tempo disponível.",
            "Selecionar um material local ou uma fonte de pesquisa confiável.",
            "Gerar explicação, exercícios e uma revisão curta.",
        ),
    },
    "programacao": {
        "name": "Roteiro de programação",
        "tools": ("programming_mentor", "code_helper", "dev_agent", "project_organizer"),
        "steps": (
            "Definir linguagem, nível e resultado esperado.",
            "Analisar a lógica e produzir um exemplo mínimo comentado.",
            "Revisar o código e planejar testes antes de alterar arquivos.",
        ),
    },
    "jogo": {
        "name": "Roteiro de jogo",
        "tools": ("game_studio", "game_development", "game_environment", "game_media"),
        "steps": (
            "Definir engine, gênero, plataforma e orçamento para PC fraco.",
            "Criar uma vertical slice com mecânica, personagem e cenário lógico.",
            "Validar desempenho e só então ampliar mapas, efeitos e conteúdo.",
        ),
    },
    "aplicativo": {
        "name": "Roteiro de aplicativo",
        "tools": ("app_builder", "dev_agent", "project_organizer", "programming_mentor"),
        "steps": (
            "Definir problema, público, telas e fluxo principal.",
            "Construir uma primeira versão pequena e testável.",
            "Revisar acessibilidade, desempenho e permissões antes de publicar.",
        ),
    },
    "conteudo": {
        "name": "Roteiro de conteúdo",
        "tools": ("content_creator", "media_tools", "research_dossier"),
        "steps": (
            "Definir plataforma, público, tema e formato.",
            "Criar uma pauta com gancho, roteiro, título e descrição para revisão.",
            "Gerar ou analisar mídia local somente com aprovação antes de publicar.",
        ),
    },
}

_PREFLIGHT_RULES = (
    ("alto", ("instalar", "desinstalar", "apagar", "excluir", "remover", "formatar", "limpar", "desligar", "reiniciar", "bloquear"), "Alteração no computador, em arquivos ou na energia."),
    ("alto", ("enviar", "publicar", "postar", "transferir", "comprar", "vender", "pagar", "conectar"), "Envio, transação ou conexão externa."),
    ("médio", ("monitorar", "vigiar", "câmera", "camera", "microfone", "rede", "bluetooth", "notificação"), "Acesso a recursos sensíveis ou monitoramento contínuo."),
)

_CONNECTION_PLANS = {
    "rafael_wake": {
        "name": "Rafael Wake",
        "tools": ("rafael_wake",),
        "scope": "Somente Android na rede Wi-Fi local; a interface web serve para configuração e diagnóstico.",
        "steps": (
            "Cadastrar o computador pelo nome, MAC e broadcast no Rafael Wake.",
            "Testar primeiro com o PC em suspensão na rede doméstica.",
            "Confirmar visualmente o despertar antes de considerar o recurso pronto.",
        ),
    },
    "casa": {
        "name": "Casa inteligente",
        "tools": ("home_assistant", "home_assistant_http"),
        "scope": "Integração opcional com serviços configurados localmente ou pelo proprietário.",
        "steps": (
            "Consultar primeiro o status e as capacidades disponíveis.",
            "Configurar credenciais somente por canal seguro quando for necessário.",
            "Solicitar confirmação para cada comando que altere dispositivos da casa.",
        ),
    },
    "continuidade": {
        "name": "Continuidade de sessão",
        "tools": ("session_continuity", "bluetooth_control"),
        "scope": "Preparação de dados locais para transferência autorizada entre dispositivos.",
        "steps": (
            "Escolher explicitamente quais abas, arquivos recentes ou notas serão preparados.",
            "Revisar a prévia local e remover itens sensíveis antes de enviar.",
            "Conectar ou transferir somente após confirmação explícita.",
        ),
    },
}


def _preflight(goal: str) -> dict[str, Any]:
    normalized = goal.lower()
    for risk, keywords, reason in _PREFLIGHT_RULES:
        if any(keyword in normalized for keyword in keywords):
            return {
                "risk": risk,
                "requires_confirmation": True,
                "reason": reason,
                "status": "waiting_for_explicit_confirmation",
            }
    return {
        "risk": "baixo",
        "requires_confirmation": False,
        "reason": "Consulta, planejamento ou diagnóstico pontual sem alteração solicitada.",
        "status": "read_only_allowed",
    }


def _compact(value: object, limit: int = MAX_GOAL_LENGTH) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _pack_view(pack: dict[str, Any], include_examples: bool = True) -> dict[str, Any]:
    view = {
        "id": pack["id"],
        "name": pack["name"],
        "description": pack["description"],
        "tools": list(pack["tools"]),
        "requires_confirmation": pack["confirmation"],
        "activation": "sob_demanda",
    }
    if include_examples:
        view["examples"] = list(pack["examples"])
    return view


def _get_pack(value: object) -> dict[str, Any] | None:
    wanted = _compact(value, 80).lower()
    wanted = _ALIASES.get(wanted, wanted)
    return next((pack for pack in _PACKS if pack["id"] == wanted), None)


def _matching_packs(goal: str) -> list[dict[str, Any]]:
    normalized = goal.lower()
    matches = []
    for alias, pack_id in _ALIASES.items():
        if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", normalized):
            pack = _get_pack(pack_id)
            if pack and pack not in matches:
                matches.append(pack)
    return matches[:3]


def command_center(action: str = "overview", parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    """Return a harmless map or a suggested next step for Rafael's packs."""
    del player
    parameters = dict(parameters or {})
    selected_action = _compact(action, 40).lower() or "overview"

    if selected_action in {"overview", "status", "powers", "habilidades"}:
        return {
            "ok": True,
            "mode": "local_read_only",
            "continuous_workers_started": False,
            "audio_changed": False,
            "microphone_changed": False,
            "packs": [_pack_view(pack) for pack in _PACKS],
            "message": "As habilidades ficam desativadas até um pedido direto. Ações que modificam o PC exigem confirmação.",
        }

    if selected_action in {"diagnostic", "diagnostico", "diagnóstico", "pc_status"}:
        from actions.capability_status import capability_status
        from core.auto_profile import get_profile_status

        return {
            "ok": True,
            "mode": "local_read_only",
            "profile": get_profile_status(),
            "capabilities": capability_status(),
            "continuous_workers_started": False,
            "audio_changed": False,
            "microphone_changed": False,
            "message": "Diagnóstico pontual concluído. Nenhum monitoramento contínuo foi iniciado.",
        }

    if selected_action in {"brief", "briefing", "resumo", "daily_brief"}:
        from actions.daily_planner import daily_planner
        from actions.work_modes import work_mode

        planner = daily_planner({"action": "status"})
        mode = work_mode("status")
        return {
            "ok": True,
            "mode": "local_read_only",
            "productivity": {
                "tasks": planner.get("summary", {}),
                "active_session": planner.get("active_session"),
                "active_mode": mode.get("active_mode"),
            },
            "recommended_next_actions": [
                "Peça um plano do dia para ordenar suas tarefas pendentes.",
                "Peça uma nota rápida para registrar uma ideia localmente.",
                "Peça um modo de trabalho somente se quiser alterar notificações ou energia.",
            ],
            "continuous_workers_started": False,
            "audio_changed": False,
            "microphone_changed": False,
            "message": "Resumo local concluído. Nenhuma tarefa, sessão ou modo foi alterado.",
        }

    if selected_action in {"creation_path", "study_path", "criar", "criação", "criacao"}:
        route_key = _compact(parameters.get("route") or parameters.get("goal"), 80).lower()
        aliases = {
            "estudar": "estudo", "programação": "programacao", "programar": "programacao",
            "game": "jogo", "jogos": "jogo", "app": "aplicativo", "aplicativos": "aplicativo",
            "site": "aplicativo", "sites": "aplicativo", "mídia": "conteudo", "midia": "conteudo",
            "vídeo": "conteudo", "video": "conteudo",
        }
        route_key = aliases.get(route_key, route_key)
        route = _CREATION_ROUTES.get(route_key)
        if not route:
            return {
                "ok": False,
                "error": "Roteiro não encontrado. Use estudo, programacao, jogo, aplicativo ou conteudo.",
            }
        return {
            "ok": True,
            "mode": "plan_only",
            "route": route_key,
            "name": route["name"],
            "tools": list(route["tools"]),
            "steps": list(route["steps"]),
            "requires_confirmation_before_changes": True,
            "continuous_workers_started": False,
            "audio_changed": False,
            "microphone_changed": False,
            "message": "Roteiro em prévia. Nenhum projeto, arquivo, instalação ou download foi iniciado.",
        }

    if selected_action in {"preflight", "preflight_check", "verificar_seguranca", "confirmacao"}:
        goal = _compact(parameters.get("goal"), MAX_GOAL_LENGTH)
        if not goal:
            return {"ok": False, "error": "Descreva a ação que deseja avaliar."}
        assessment = _preflight(goal)
        return {
            "ok": True,
            "mode": "safety_check_only",
            "goal": goal,
            **assessment,
            "executed": False,
            "continuous_workers_started": False,
            "network_started": False,
            "audio_changed": False,
            "microphone_changed": False,
        }

    if selected_action in {"connection_plan", "conexao", "conexão", "celular_casa"}:
        target = _compact(parameters.get("target") or parameters.get("goal"), 80).lower()
        target = re.sub(r"[\s-]+", "_", target)
        aliases = {
            "wake": "rafael_wake", "wol": "rafael_wake", "acordar_pc": "rafael_wake", "acordar_o_pc": "rafael_wake",
            "home_assistant": "casa", "casa_inteligente": "casa", "celular": "continuidade",
            "sessao": "continuidade", "sessão": "continuidade", "bluetooth": "continuidade",
        }
        target = aliases.get(target, target)
        plan = _CONNECTION_PLANS.get(target)
        if not plan:
            return {"ok": False, "error": "Conexão não encontrada. Use rafael_wake, casa ou continuidade."}
        return {
            "ok": True,
            "mode": "connection_plan_only",
            "target": target,
            "name": plan["name"],
            "tools": list(plan["tools"]),
            "scope": plan["scope"],
            "steps": list(plan["steps"]),
            "network_started": False,
            "continuous_workers_started": False,
            "requires_confirmation_before_connection": True,
            "audio_changed": False,
            "microphone_changed": False,
            "message": "Plano de conexão em prévia. Nenhum dispositivo, serviço ou rede foi conectado.",
        }

    if selected_action in {"pack", "details", "detalhes"}:
        pack = _get_pack(parameters.get("pack", ""))
        if not pack:
            return {"ok": False, "error": "Pacote não encontrado. Use central_pc, protecao, produtividade, estudo_criacao, celular_casa ou evolucao."}
        return {"ok": True, "mode": "local_read_only", "pack": _pack_view(pack)}

    if selected_action in {"recommend", "recomendar", "plan", "planejar"}:
        goal = _compact(parameters.get("goal", ""))
        if not goal:
            return {"ok": False, "error": "Diga qual objetivo você quer alcançar para eu indicar as habilidades certas."}
        packs = _matching_packs(goal)
        if not packs:
            packs = [_get_pack("central_pc"), _get_pack("produtividade")]
        return {
            "ok": True,
            "mode": "plan_only",
            "goal": goal,
            "recommended_packs": [_pack_view(pack, include_examples=False) for pack in packs if pack],
            "next_step": "Escolha uma habilidade ou descreva a ação. Nada foi ativado nem alterado.",
            "requires_confirmation_before_changes": True,
            "audio_changed": False,
            "microphone_changed": False,
        }

    if selected_action in {"commands", "comandos", "help", "ajuda"}:
        commands = []
        for pack in _PACKS:
            commands.extend(pack["examples"])
        return {"ok": True, "mode": "local_read_only", "commands": commands, "count": len(commands)}

    if selected_action in {"privacy", "privacidade", "safety", "seguranca", "segurança"}:
        return {
            "ok": True,
            "local_first": True,
            "continuous_workers_started": False,
            "network_started": False,
            "audio_changed": False,
            "microphone_changed": False,
            "confirmation_required_for": [
                "alterações no PC", "instalações", "remoções", "monitoramento contínuo",
                "conexões externas", "envio de dados", "ações de energia",
            ],
        }

    return {"ok": False, "error": "Ação inválida. Use overview, diagnostic, brief, creation_path, preflight, connection_plan, pack, recommend, commands ou privacy."}


__all__ = ["command_center"]
