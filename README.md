# Dev Hub v1.0.0

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/giulianochiochetta)

Painel central, **local-first** e **somente leitura por padrão**, para acompanhar em um só
lugar:

- repositórios Git locais;
- releases do GitHub;
- documentos de contexto de IA;
- telemetria consolidada de desenvolvimento;
- modelos do Ollama local.

A interface é em Português do Brasil e roda no seu computador, em
`http://127.0.0.1:3333`.

## Sumário

- [Arquitetura](#arquitetura)
- [Pré-requisitos](#pré-requisitos)
- [Uso no dia a dia (Windows)](#uso-no-dia-a-dia-windows)
- [Modo desenvolvimento](#modo-desenvolvimento)
- [Configuração](#configuração)
- [Funcionalidades](#funcionalidades)
- [Segurança local](#segurança-local)
- [Validação e testes](#validação-e-testes)

## Arquitetura

```
                 Navegador → http://127.0.0.1:3333
                                  │
               ┌──────────────────┴──────────────────┐
               │       backend/  (FastAPI, Python)   │
               │  /api/*  → API                      │
               │  demais  → frontend/dist (SPA)      │
               └──┬─────────────┬─────────────┬──────┘
                  │             │             │
              git (local)    gh (GitHub)   Ollama (HTTP)
```

```
devhub/
├── backend/                     # API FastAPI
│   ├── app/                     # main.py, config.py, routers/ e services/
│   └── tests/                   # pytest
├── frontend/                    # React + TypeScript + Vite + Tailwind CSS
│   └── src/                     # Componentes e testes (Vitest)
├── devhub.config.example.json   # Modelo de configuração
├── start-devhub.ps1             # Launcher Windows
└── start-devhub.bat             # Atalho de duplo clique
```

Em uso normal há um único processo: o backend entrega a API e também o build do frontend.

## Pré-requisitos

| Item | Obrigatório | Observação |
| --- | --- | --- |
| Windows | Sim | Os launchers e as ações "Abrir pasta/terminal" são para Windows. |
| Python 3.11+ | Sim | Precisa estar no `PATH` como `python`. |
| Node.js com npm | Sim | Para compilar o frontend. |
| Git | Sim | Para ler os repositórios. |
| GitHub CLI (`gh`) | Não | Autentique com `gh auth login` para ver dados do GitHub e releases. |
| Ollama | Não | Em `http://127.0.0.1:11434` por padrão, para as tarefas de IA local. |

Sem `gh` ou Ollama, o restante do Dev Hub continua funcionando.

## Uso no dia a dia (Windows)

Dê **duplo clique em `start-devhub.bat`** ou, no PowerShell, a partir da raiz do
repositório:

```powershell
.\start-devhub.ps1              # Sobe o servidor e abre o navegador
.\start-devhub.ps1 -Rebuild     # Refaz o build do frontend antes de subir
.\start-devhub.ps1 -NoBrowser   # Não abre o navegador
```

- Na primeira execução, o launcher cria a `.venv`, instala o backend, instala as
  dependências do frontend e gera o build.
- Nas seguintes, o build só é refeito se faltar `frontend\dist\index.html`. Depois de
  atualizar o código, use `-Rebuild`.
- Se o Dev Hub já estiver no ar, o launcher apenas abre o navegador. Para usar `-Rebuild`,
  encerre antes o servidor.
- Para encerrar, pressione `Ctrl+C` na janela do servidor.
- Se a política de execução do PowerShell bloquear o `.ps1`, use o `.bat`, que já a
  contorna apenas para essa execução.

## Modo desenvolvimento

Prepare o ambiente uma vez, incluindo as ferramentas de teste e lint:

```powershell
python -m venv .venv
.venv\Scripts\pip install -e "backend[dev]"
cd frontend; npm install; cd ..
```

Encerre o servidor do uso diário (ele ocupa a porta 3333) e abra dois terminais, ambos na
raiz do repositório:

```powershell
# Terminal 1: backend com recarga automática
.venv\Scripts\uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 3333 --reload
```

```powershell
# Terminal 2: frontend com Vite
cd frontend; npm run dev
```

Acesse `http://127.0.0.1:5173`. O Vite encaminha `/api` para o backend.

## Configuração

A configuração fica em `devhub.config.json`, na raiz. O arquivo é **local e fica fora do
Git**. Use `devhub.config.example.json` como referência:

```powershell
# Só na primeira vez: não sobrescreve um arquivo existente
if (-not (Test-Path devhub.config.json)) { Copy-Item devhub.config.example.json devhub.config.json }
```

Sem o arquivo, valem os valores padrão. Também é possível editar tudo pela aba
**Configurações**, que cria o arquivo ao salvar e permite testar as conexões com `gh` e
Ollama.

| Chave | Significado |
| --- | --- |
| `workspaceRoot` | Pasta que contém os repositórios. Caminhos relativos partem da raiz do Dev Hub (`".."` é a pasta acima). |
| `ignoreDirs` | Nomes de pastas ignoradas. |
| `releaseRepoMap` | De qual repositório vêm as releases de cada projeto local. |
| `remoteOnlyRepos` | Repositórios acompanhados apenas no GitHub. |
| `ollamaUrl` | Endereço do Ollama. |
| `defaultOllamaModel` | Modelo pré-selecionado (padrão: `gemma4:12b`). |
| `githubCacheTtlSeconds` | Duração do cache das consultas ao GitHub (10 a 86400; padrão: 300). |

São listados os repositórios que estão em **subpastas diretas** do workspace e contêm
`.git`.

A variável de ambiente `DEVHUB_WORKSPACE` sobrescreve o `workspaceRoot` sem alterar o
arquivo:

```powershell
$env:DEVHUB_WORKSPACE = 'D:\projetos'
.\start-devhub.ps1
```

### `releaseRepoMap`

Use quando o código fica em um repositório e as releases são publicadas em outro:

```json
"releaseRepoMap": {
  "charruamotors-pro": "charruamotors-releases",
  "Concord": "owner/Concord-Releases"
}
```

A chave é o nome da pasta local. O destino pode ser `repo` ou `owner/repo`. Sem `owner`,
vale o dono do `origin` local e, na falta dele, o usuário autenticado no `gh`.

### `remoteOnlyRepos`

Lista exibida na aba **Só-Remotos**, para repositórios que não precisam estar clonados:

```json
"remoteOnlyRepos": ["charruamotors-releases", "owner/Concord-Releases"]
```

Também aceita `repo` ou `owner/repo`. Sem `owner`, vale o dono do projeto local mapeado
para esse repositório e, na falta dele, o usuário autenticado no `gh`.

## Funcionalidades

### Radar Git local

- Lista em cards ou tabela com branch, alterações, commits à frente/atrás e último commit.
- Busca e filtros por estado, stack e documentos de IA desatualizados.
- Painel de detalhe (*drawer*) com status e diff (staged e unstaged; diffs grandes são
  truncados).
- Ações seguras: **Fetch**, **Abrir pasta**, **Abrir terminal**, **Copiar caminho** e
  **Rodar no Ollama**.

A situação à frente/atrás reflete o último fetch.

### GitHub e releases

- Visibilidade, issues e PRs abertos.
- Última release e seus arquivos, inclusive de repositórios mapeados.
- Aba **Só-Remotos** com releases e tags recentes.

### Sinais de stack e documentos de IA

- Detecta Android/Gradle (módulos), Supabase (migrations e Edge Functions), Docker, Node e
  Python, na raiz e nas subpastas diretas.
- Mostra `CLAUDE.md`, `GEMINI.md` e `AGENTS.md` da raiz de cada repositório, em modo de
  leitura. Um documento é marcado como possivelmente desatualizado após 5 ou mais commits
  sem edição, exceto se tiver alterações locais ainda não commitadas.

### Telemetria consolidada

Lê as tabelas dos arquivos `TELEMETRIA*.md` na raiz de cada repositório e soma custo e
turnos por projeto e por modelo.

### Ollama local

- Modelos recomendados em destaque: **`gemma4:12b`** e **`qwen3.5:9b`**.
- Presets de 1 clique:
  - Resumir alterações atuais;
  - Sugerir mensagem de commit;
  - Auditar docs de IA;
  - Revisar README.
- **Prompt livre**, escolhendo o contexto: `git status`, `git diff`, últimos commits e
  `CLAUDE.md`.
- Resposta em **streaming (SSE)**, com botão para interromper.
- O modelo só recebe e devolve texto: **nenhum arquivo é alterado**.

Para instalar os modelos recomendados:

```powershell
ollama pull gemma4:12b
ollama pull qwen3.5:9b
```

> Se `ollamaUrl` apontar para outra máquina, diffs e documentos serão enviados para ela. A
> interface avisa quando o endereço não é local.

## Segurança local

**Somente leitura nos repositórios escaneados**

- Nunca executa `git push`, `reset`, `checkout` ou `clean`. O git passa por uma lista fixa
  de subcomandos permitidos.
- `GIT_OPTIONAL_LOCKS=0` e `diff.autoRefreshIndex=false` evitam que as leituras reescrevam
  o índice do git.
- A única operação que grava algo é o **Fetch** (`git fetch --prune`), acionado por você.
  Ele atualiza referências remotas dentro de `.git`, sem tocar nos seus arquivos.

**Subprocessos**

- Nenhum subprocesso usa shell: `git`, `explorer.exe` e `wt.exe`/`powershell.exe` são
  chamados com `shell=False`, e o `gh` com `asyncio.create_subprocess_exec`. Os argumentos
  vão sempre em lista, sem concatenação em string de comando.
- O `gh` é usado apenas para consultas.

**Caminhos**

- O nome de repositório recebido pela API precisa estar entre os repositórios descobertos
  no workspace (proteção contra *path traversal*).
- Links simbólicos e junções que apontem para fora são ignorados.

**Rede e HTTP**

- O launcher e o comando de desenvolvimento fazem o bind exclusivo em `127.0.0.1:3333`.
  Não use `0.0.0.0`.
- `TrustedHostMiddleware` aceita apenas hosts locais (proteção contra *DNS rebinding*).
- CORS restrito às origens `localhost` e `127.0.0.1` nas portas 3333 e 5173.
- Proteção CSRF (`OriginGuardMiddleware`): requisições `POST`, `PUT`, `PATCH` e `DELETE`
  de origem não permitida recebem 403. Clientes locais sem cabeçalho `Origin` são aceitos.
- Cabeçalhos em todas as respostas: `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY` e `Referrer-Policy: no-referrer`.

O Dev Hub não tem autenticação: ele foi feito para uso apenas na própria máquina.

## Validação e testes

Instale antes as dependências de desenvolvimento (veja
[Modo desenvolvimento](#modo-desenvolvimento)); o launcher não instala `pytest` nem `ruff`.
A partir da raiz do repositório:

```powershell
# Backend
.venv\Scripts\ruff check backend
.venv\Scripts\pytest backend/tests

# Frontend
cd frontend
npx tsc --noEmit
npm test            # Vitest
npm run build
cd ..
```

Os testes não chamam `gh` nem Ollama reais.

As mesmas verificações rodam no GitHub Actions (`.github/workflows/ci.yml`) a cada push na
`main` e em pull requests. O histórico de versões está no [CHANGELOG.md](CHANGELOG.md).
