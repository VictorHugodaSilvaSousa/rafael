# Referências do pipeline de jogos

## Fontes oficiais

1. Godot Engine — Introduction: https://docs.godotengine.org/en/stable/about/introduction.html
2. Unity Manual: https://docs.unity3d.com/Manual/index.html
3. Blender Manual — Animation: https://docs.blender.org/manual/en/latest/animation/index.html

## Regras de pipeline aplicadas ao Rafael

O modo especializado deve separar planejamento, decomposição de riscos, arquitetura, assets, implementação e verificação. Para Babylon.js em projetos web, o canvas deve ser inicializado uma única vez, descartado no unmount, redimensionado no resize e mantido separado da camada React. Assets grandes não devem ser incorporados diretamente ao projeto web; a arte deve ser planejada e registrada em ASSETS.md. A verificação visual deve usar uma cena demo determinística e o projeto deve ser validado com checagem de tipos.

No assistente local, essas regras são adaptadas para scaffolds leves: a ferramenta cria arquivos revisáveis, mas não executa código, não instala engines e não baixa executáveis. A execução, o build, a instalação de dependências e a abertura do editor continuam exigindo confirmação explícita. Mods devem respeitar APIs, formatos, licenças, autenticação e sistemas anti-cheat permitidos pelo jogo.
