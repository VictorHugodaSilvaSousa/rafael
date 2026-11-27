# Rafael v112 — Mapa de trajetos

- Adicionada a ferramenta `route_planner`.
- Aceita origem, destino, modo de transporte e waypoints.
- Gera URL oficial de Google Maps Directions sob demanda.
- A HUD expõe uma janela flutuante “Rafael — TRAJETO” para mostrar o mapa quando QtWebEngine já estiver instalado.
- Sem QtWebEngine, a janela mostra o resumo e um link para abrir o mapa no navegador padrão.
- Nenhuma dependência pesada foi adicionada ao perfil padrão.
- Testados `py_compile`, `compileall` e geração da URL.
