# Referências do modo de desenvolvimento de jogos

Estas referências oficiais foram consultadas em 17 de agosto de 2026 para orientar o suporte de engines, programação e animação do Rafael.

## Godot

A documentação oficial descreve o Godot como uma engine livre e open source para jogos 2D e 3D, com exportação para desktop, mobile e web. O modo de desenvolvimento do Rafael deve priorizar Godot para projetos leves e locais, mantendo GDScript como primeira opção para protótipos rápidos e oferecendo C# quando o projeto exigir.

Fonte: [Godot Engine — Introduction](https://docs.godotengine.org/en/stable/about/introduction.html)

## Unity

A documentação oficial do Unity 6.5 descreve scripting por meio das APIs públicas da engine e destaca controle, customização e padrões de arquitetura. O Rafael deve tratar Unity como fluxo C# orientado a componentes, cenas, prefabs, ScriptableObjects, testes e profiler, sem instalar o editor automaticamente.

Fonte: [Unity 6.5 — Programming in Unity](https://docs.unity3d.com/6000.5/Documentation/Manual/scripting.html)

## Blender

A documentação oficial do Blender 5.2 disponibiliza uma API Python para integração, automação, criação de assets e animação. O Rafael pode gerar scripts `.py` para Blender, mas a execução deve ser feita somente por solicitação explícita e dentro do projeto indicado pelo usuário.

Fonte: [Blender 5.2 — Python API Documentation](https://docs.blender.org/api/current/)

## Decisões de implementação

O modo especializado separará planejamento, escrita de arquivos, revisão estática, execução de testes e build. A geração de código não autoriza download ou execução silenciosa. Mods serão tratados conforme o formato e as ferramentas documentadas pelo jogo, sem burlar anti-cheat, DRM, autenticação ou sistemas de proteção.
