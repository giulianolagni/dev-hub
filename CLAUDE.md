# CLAUDE.md — Dev Hub

Painel local em PT-BR para acompanhar repositórios Git, releases e o Ollama. Backend
FastAPI em `backend/`, frontend React em `frontend/`. Uso, configuração e launcher estão
no `README.md`.

## Validação

O trabalho está pronto quando `scripts/check.sh` passa e a mudança de comportamento tem
teste. Ele roda Ruff, pytest, tipos e Vitest, e prepara a `.venv` e o `node_modules` se
faltarem:

```bash
bash scripts/check.sh    # Linux ou Git Bash
```

Etapas avulsas, a partir da raiz (no Linux, troque `.venv\Scripts\` por `.venv/bin/`):

```powershell
.venv\Scripts\python -m ruff check backend
.venv\Scripts\python -m pytest backend/tests
npm --prefix frontend test
npm --prefix frontend run build    # tipos + build; sobrescreve o frontend/dist em uso
```

O CI roda em Windows porque os testes do launcher e do `ProactorEventLoop` são pulados no
Linux. Se mexer nessas partes na nuvem, diga no PR que só o CI as validou.

Para subir o app em desenvolvimento, em dois terminais (o Vite encaminha `/api`):

```powershell
.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 3333 --reload
npm --prefix frontend run dev
```

Ao testar o app à mão:

- Aponte `DEVHUB_WORKSPACE` para uma pasta temporária com repositórios de teste. O padrão é
  a pasta-pai, com os repositórios reais do usuário, e o botão Fetch roda
  `git fetch --prune` neles.
- Não salve configurações: `PUT /api/config` sobrescreve o `devhub.config.json`, que não é
  versionado e não tem como ser recuperado.

## Segurança

O app tem acesso aos repositórios pessoais do usuário, e qualquer página aberta no
navegador pode tentar chamar a API local. Por isso:

- **Somente leitura nos repositórios escaneados.** Eles podem ter trabalho não commitado.
  A única exceção é o `fetch`, que só atualiza referências remotas.
- **Todo git passa por `git_service.run_git`.** Ele valida só o subcomando, não os
  argumentos: `remote` e `symbolic-ref` também sabem gravar, então use-os apenas para ler.
- **Todo `gh` passa por `github_service._exec_gh`, só com consultas.** Ele aceita qualquer
  argumento e usa a conta autenticada do usuário, que tem permissão de escrita.
- **Subprocessos recebem lista de argumentos, sem shell** (`shell=False` ou
  `asyncio.create_subprocess_exec`), porque nomes de pastas e branches são entrada externa.
- **`repo_name` vindo da API precisa estar entre os repositórios descobertos** antes de
  virar caminho; do contrário, `..` ou um link daria acesso ao resto do disco.
- **Bind só em `127.0.0.1`.** A API não tem autenticação; em `0.0.0.0`, a rede inteira
  leria os repositórios.
- **O Ollama nunca edita arquivos.** A resposta do modelo é texto não confiável, só para
  exibição.

## O que o código não deixa óbvio

- `SecurityHeadersMiddleware` é adicionado por último para ser o mais externo e cobrir
  também as recusas dos outros. Os middlewares próprios são ASGI puro porque
  `BaseHTTPMiddleware` pode reter o streaming SSE.
- No Windows, `uvicorn --reload` usa um event loop que não cria subprocessos. Por isso o
  `gh` tem um fallback para `ProactorEventLoop` em uma thread; não o remova como código
  morto.
- `start-devhub.ps1` precisa continuar em UTF-8 **com BOM**: sem ele, o Windows
  PowerShell 5.1 corrompe os acentos.
- `frontend/src/api/types.ts` é sincronizado à mão com os modelos do backend. Os testes do
  frontend simulam o `fetch`, então uma divergência não quebra nada: atualize os dois lados.
- `GET /api/repos` só consulta o GitHub com `includeGithub=true`, para a lista abrir rápido.
- A versão fica em três lugares: `APP_VERSION` em `backend/app/main.py`,
  `backend/pyproject.toml` e `frontend/package.json`.
- O Tailwind é v4, configurado pelo plugin do Vite: não crie `tailwind.config.js`.

## Convenções

- Texto da interface em PT-BR, porque é o idioma do usuário.
- Funções Python com tipos nos parâmetros e no retorno: o Ruff daqui não verifica isso.
- Mudança de uso ou configuração também atualiza o `README.md`.
