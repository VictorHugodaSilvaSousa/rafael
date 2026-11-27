# Rafael v115 — Controle, dados e eventos

- Novo monitor de inserção USB no plugin_loader, disparando `usbInserted` sem criar novo worker de IA.
- Nova skill `usb_event_guard` com checagem defensiva e allowlist para scripts.
- `resource_telemetry`: CPU, RAM, disco, temperaturas disponíveis, latência e throughput observado do adaptador.
- `academic_workspace`: PDF/DOCX/CSV/XLSX para conteúdos acadêmicos e indicadores.
- `database_expert`: suporte de orientação em SQL/PostgreSQL/pgAdmin/Power BI, geração e revisão de SQL.
- `windows_autopilot`: automação por controles Windows com pywinauto; alterações exigem confirmação.
- Todas as capacidades novas permanecem lazy-loaded para manter o núcleo Lite leve.
- Nenhuma mudança no pipeline de áudio/microfone.
