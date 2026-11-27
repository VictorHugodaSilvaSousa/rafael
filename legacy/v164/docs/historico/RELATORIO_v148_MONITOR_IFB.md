# v148 — Monitor de novidades do IFB

Foi adicionada a skill `ifb_site_change_monitor` para verificar a página pública do IFB Campus Brasília:
`https://www.ifb.edu.br/brasilia`.

A skill mantém apenas um snapshot compacto dos títulos, URLs, datas e pequenos resumos das publicações. A comparação usa SHA-256 do snapshot. O monitor contínuo usa um único worker daemon e não interfere no pipeline de áudio/microfone.

Ações: `status`, `check`, `configure`, `start`, `stop`.
A ativação contínua exige confirmação explícita.
