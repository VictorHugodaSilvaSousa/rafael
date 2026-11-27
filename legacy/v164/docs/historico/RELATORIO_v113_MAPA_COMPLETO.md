# Rafael v113 — Mapa de trajeto completo

- A janela de trajeto agora exibe mapa + painel de detalhes na própria HUD.
- Com `GOOGLE_MAPS_API_KEY`, o `route_planner` chama a Google Routes API sob demanda.
- Exibe distância, tempo com trânsito, duração sem trânsito, atraso de trânsito e instruções passo a passo.
- Sem chave, mantém fallback leve para Google Maps URL.
- O WebEngine continua opcional; sem ele, o painel de instruções continua disponível e o mapa abre no navegador.
- A integração usa field mask apenas para os campos necessários para reduzir resposta e latência.
