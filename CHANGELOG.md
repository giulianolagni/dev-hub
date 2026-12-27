# Changelog

Todas as mudanças relevantes do Dev Hub são registradas aqui. O formato segue o
[Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto usa
[Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado]

### Adicionado

- Integração contínua no GitHub Actions: Ruff e pytest no backend; checagem de tipos,
  Vitest e build no frontend.
- Este `CHANGELOG.md`.

## [1.0.0] - 2026-12-26

Primeira versão.

### Adicionado

- Backend FastAPI com descoberta de repositórios, radar Git, detecção de stacks,
  documentos de contexto de IA e telemetria consolidada.
- Integração com o GitHub CLI (`gh`), com releases mapeadas entre repositórios.
- Integração com o Ollama local.
- API de configurações (`devhub.config.json`).
- Frontend React com as abas Repositórios (com painel de detalhe), Só-Remotos, Telemetria,
  Ollama e Configurações.
- Build do frontend servido pelo próprio FastAPI e launchers para Windows
  (`start-devhub.ps1` e `start-devhub.bat`).
- README completo em PT-BR.

### Segurança

- Proteção CSRF para requisições mutáveis.
- Hardening HTTP: `TrustedHostMiddleware` (anti DNS rebinding), CORS restrito e cabeçalhos
  de segurança.

[Não lançado]: https://github.com/giulianolagni/dev-hub/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/giulianolagni/dev-hub/releases/tag/v1.0.0
