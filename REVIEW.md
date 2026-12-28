# Revisão de PRs

- **Grave** é o que grava em repositório escaneado, passa entrada externa por shell, acessa
  caminho fora do `workspaceRoot`, usa `gh` para escrever, expõe a API além de `127.0.0.1`,
  afrouxa CORS/Host/CSRF, vaza credencial ou perde o `devhub.config.json`.
- Também é grave remover ou enfraquecer um teste que cobre esses casos.
- Todo achado traz arquivo, linha e o cenário concreto de falha. Sem isso, não reporte.
- Se o bug for um padrão, procure as outras ocorrências e reporte todas em um só achado.
- Confira se mudança em modelo do backend chegou ao `frontend/src/api/types.ts`: o CI não pega.
- Ignore `package-lock.json`, `frontend/dist` e o que Ruff, `tsc` e os testes já cobrem.
- Style and naming are a Nit. Report five of those at most.
