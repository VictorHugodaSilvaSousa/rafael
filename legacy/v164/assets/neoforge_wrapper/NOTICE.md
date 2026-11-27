# Gradle Wrapper (copiado do MDK oficial do NeoForge 26.3)

Origem: https://github.com/NeoForgeMDKs/MDK-26.3-ModDevGradle (gradlew, gradlew.bat,
gradle/wrapper/gradle-wrapper.jar). Licença: Apache-2.0 (Gradle).

- `gradle-wrapper.jar`: wrapper oficial do Gradle 8.14.5, SHA-256
  `7d3a4ac4de1c32b59bc6a4eb8ecb8e612ccd0cf1ae1e99f66902da64df296172`
  (confere com https://services.gradle.org/distributions/gradle-8.14.5-wrapper.jar.sha256).
  O jar só baixa a distribuição indicada em `gradle-wrapper.properties` (9.2.1).
- `gradlew.bat` em CRLF (o cmd.exe erra rótulos com fim de linha LF).

`actions/minecraft_neoforge.py` confere o SHA-256 do jar antes de copiá-lo.
