"""``get_system_status``: estado do Rafael e do ambiente, sem dados pessoais.

Não retorna nome do usuário, hostname, caminhos do perfil nem variáveis de ambiente.
"""

from __future__ import annotations

import asyncio
import os
import platform
import shutil

from rafael.tools.registry import ToolContext, ToolInput, ToolResult, define_tool


class GetSystemStatusInput(ToolInput):
    pass


@define_tool(
    name="get_system_status",
    description="Mostra versão do Rafael, sistema operacional, tempo ativo e espaço em disco "
    "disponível para os dados do Rafael.",
    input_model=GetSystemStatusInput,
    effect_class="read_only",
    permissions={"system:read"},
    data_access=("runtime",),
    timeout_seconds=5,
    max_concurrency=4,
)
async def get_system_status(args: GetSystemStatusInput, ctx: ToolContext) -> ToolResult:
    usage = await asyncio.to_thread(shutil.disk_usage, ctx.runtime.data_dir)
    now = ctx.clock.now()
    uptime = max(0.0, (now - ctx.runtime.started_at).total_seconds())
    data = {
        "rafael_version": ctx.runtime.version,
        "python_version": platform.python_version(),
        "os": f"{platform.system()} {platform.release()}",
        "cpu_count": os.cpu_count(),
        "uptime_seconds": round(uptime, 1),
        "data_disk_free_gb": round(usage.free / 1024**3, 2),
        "data_disk_total_gb": round(usage.total / 1024**3, 2),
        "time_utc": now.isoformat(),
    }
    return ToolResult(data=data, summary=f"Rafael {ctx.runtime.version} ativo há "
                                         f"{int(uptime)}s.")
