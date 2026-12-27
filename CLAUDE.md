# CLAUDE.md — Dev Hub

## Visão geral

O **Dev Hub** é um painel central, local-first, para acompanhar repositórios Git, releases
e o Ollama. A interface é em Português do Brasil (PT-BR) e o sistema é **somente leitura
por padrão**.

## Arquitetura

```
devhub/
├── backend/                 # API FastAPI (Python 3.11+)
│   ├── app/main.py          # App, TrustedHost, CORS, CSRF, cabeçalhos, erros e SPA
│   ├── app/config.py        # DevHubConfig (devhub.config.json)
│   ├── app/routers/         # repos, telemetry, github, ollama e config_router
│   ├── app/services/        # Scanner, git, gh, Ollama, stacks, contexto de IA e telemetria
│   ├── tests/               # pytest (Git temporário; gh e Ollama simulados)
│   └── pyproject.toml       # Dependências, Ruff e pytest
├── devhub.config.example.json  # Modelo do devhub.config.json (não versionado)
├── frontend/                # React + TypeScript + Vite + Tailwind CSS
│   ├── src/                 # Componentes e testes (Vitest)
│   └── vite.config.ts       # Proxy de /api e configuração do Vitest
├── start-devhub.ps1         # Launcher Windows (build, servidor e navegador)
├── start-devhub.bat         # Atalho de duplo clique para o .ps1
├── README.md                # Documentação de uso (instalação, configuração e segurança)
├── TELEMETRIA_DEV.md        # Telemetria das fases de desenvolvimento
├── CHANGELOG.md             # Histórico de versões
├── .github/workflows/ci.yml # CI: Ruff, pytest, tipos, Vitest e build
└── .venv/                   # Ambiente virtual (na raiz, não versionado)
```

- O Dev Hub é servido em `127.0.0.1:3333`: o backend entrega a API em `/api` e o build do
  frontend (`frontend/dist`) nos demais caminhos, com fallback SPA. Sem build, esses
  caminhos respondem 503.
- Em desenvolvimento, o Vite roda em `127.0.0.1:5173` e encaminha `/api` para o backend em
  `127.0.0.1:3333`.
- Estado atual (**v1.0.0**): backend com descoberta de repos, radar Git, stacks, contexto de
  IA, telemetria, GitHub/releases, Ollama e API de configurações. O frontend tem as abas
  Repositórios (com painel de detalhe), Só-Remotos, Telemetria, Ollama e Configurações.
- A versão é declarada em `backend/app/main.py` (`APP_VERSION`), `backend/pyproject.toml` e
  `frontend/package.json`. Mudanças de uso ou configuração também atualizam o `README.md`.
- Hardening HTTP (`main.py`): `TrustedHostMiddleware` (anti DNS rebinding), CORS restrito,
  `OriginGuardMiddleware` (CSRF) e `SecurityHeadersMiddleware` (`X-Content-Type-Options`,
  `X-Frame-Options` e `Referrer-Policy`). Este é adicionado por último para ser o mais
  externo; os middlewares próprios são ASGI puro, para não reter o streaming SSE.
- Tipos e chamadas da API ficam em `frontend/src/api/`; ao mudar um modelo do backend,
  atualize `types.ts`. Os testes simulam o `fetch` (`src/test/mockApi.ts`).
- Todo git passa por `git_service.run_git`, que só aceita os subcomandos de uma lista fixa.
- `workspaceRoot` relativo parte da raiz do repositório; `DEVHUB_WORKSPACE` o sobrescreve.
- Todo `gh` passa por `github_service._exec_gh`, apenas com consultas (`gh api user` e uma
  query GraphQL constante). No `uvicorn --reload` do Windows o event loop não cria
  subprocessos; por isso há um fallback para `ProactorEventLoop` em uma thread.
- `GET /api/repos` só consulta o GitHub com `includeGithub=true`; `GET /api/github/repos`
  devolve os mesmos dados por nome de repositório.
- Requisições mutáveis com `Origin` fora de `ALLOWED_ORIGINS` recebem 403.
- Os testes nunca chamam `gh` ou Ollama reais (fixtures em `tests/conftest.py`).

## Regras absolutas de segurança local

Estas regras não têm exceção. Qualquer código que as viole deve ser rejeitado.

1. **Somente leitura por padrão** nos repositórios escaneados. Nunca executar `git push`,
   `git reset`, `git checkout`, `git clean` ou qualquer comando destrutivo nesses repos.
2. **Subprocessos sem shell.** Todas as chamadas (`git`, `gh`, `explorer`,
   `wt`/`powershell`) usam lista de argumentos com `shell=False`. Zero concatenação em
   string de shell.
3. **Anti path-traversal estrito.** Qualquer `repo_name` vindo da API deve existir na lista
   de repositórios descobertos dentro de `workspaceRoot`. Nunca montar um caminho a partir
   da entrada do usuário sem essa checagem.
4. **Bind exclusivo em `127.0.0.1:3333`** (nunca `0.0.0.0`) e **CORS restrito** a
   `localhost` / `127.0.0.1`.
5. **O Ollama nunca edita arquivos** do repositório automaticamente.

## Convenções de código

### Python

- Python 3.11+, com tipagem forte em todas as funções (parâmetros e retorno).
- Pydantic v2 para modelos de entrada e saída.
- Ruff para lint (`line-length = 100`, `target-version = "py311"`).

### React / TypeScript

- TypeScript em modo `strict`.
- Todo texto da interface em PT-BR.
- Tema escuro limpo, voltado para desenvolvedor (base `bg-zinc-950 text-zinc-100`).
- Ícones com `lucide-react`.
- Tailwind CSS v4: configuração via plugin `@tailwindcss/vite` e `@import "tailwindcss"`
  (não há `tailwind.config.js` nem PostCSS).

## Ambiente (Windows PowerShell)

Todos os comandos partem da raiz do repositório.

```powershell
python -m venv .venv
.venv\Scripts\pip install -e "backend[dev]"
cd frontend; npm install; cd ..
```

## Execução (uso diário)

Duplo clique em `start-devhub.bat` ou, no PowerShell:

```powershell
.\start-devhub.ps1              # Prepara o que faltar, sobe o servidor e abre o navegador
.\start-devhub.ps1 -Rebuild     # Refaz o build do frontend antes de subir
.\start-devhub.ps1 -NoBrowser   # Não abre o navegador
```

O launcher só recompila o frontend quando falta `frontend\dist\index.html`; depois de mudar
o código, use `-Rebuild`. Se o Dev Hub já estiver no ar, ele apenas abre o navegador (um
`-Rebuild` exige encerrar o servidor antes). O `.ps1` precisa continuar em UTF-8 **com BOM**,
senão o Windows PowerShell 5.1 corrompe os acentos.

## Execução em desenvolvimento

Em dois terminais:

```powershell
.venv\Scripts\uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 3333 --reload
```

```powershell
cd frontend; npm run dev
```

## Validação

Comandos exatos, executados a partir da raiz do repositório. Os três do frontend entram em
`frontend/`; volte com `cd ..` antes de rodar o próximo.

- Backend lint: `.venv\Scripts\ruff check backend`
- Backend testes: `.venv\Scripts\pytest backend/tests`
- Frontend tipos: `cd frontend; npx tsc --noEmit`
- Frontend testes: `cd frontend; npm test`
- Frontend build: `cd frontend; npm run build`
