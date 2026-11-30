# SESSION_HANDOFF — CENA Studio AI

> Leia este arquivo e o DEVELOPMENT_STATUS.md antes de qualquer ação. Sem segredos aqui.

Atualizado: 2026-11-30 (sessão de retomada, Claude)

## Versão e branches
- **main (estável):** 0.5.1 — commit `7894f87`. Rollback de emergência: `git checkout main && docker compose up -d --build`.
- **dev/v0.6.0:** `4b94b3c` (Creative Engine) + `6e31575` (interface nova). Auditada pelo ChatGPT: 4 P0.
- **dev/v0.6.1 (atual):** `12ecca1` — aplica os 4 P0 e as melhorias da auditoria (gramática de direção, análise de planos, manifesto em quadros, montagem em blocos, tipografia por largura real). Publicada no GitHub (origin em dia).
- **Servidor:** 0.6.1 implantada em 2026-11-30 14:01 UTC (`docker compose up -d --build`), container healthy, worker HyperFrames (unidade systemd de usuário `cena-motion-worker`) ativo. Backup antes da troca: `/mnt/cena-arquivos/backups/cena-studio-ai/studio_data-pre-v0.6.1-20261130-1400.tar.gz` (1,07 GB, gzip ok, modo 600, feito com o Studio parado). Dois arquivos `*.incomplete` da mesma pasta são tentativas abortadas (ignorar).

## Objetivo da etapa atual
Homologar a v0.6.1 (Creative Engine Optimization): testes na imagem de produção, benchmark 30/60 cortes em 1080x1920, implantação, novo render real, auditoria do ChatGPT. Sem merge na main antes da aprovação.

## Concluído
- P0-01 montagem em blocos (BLOCK = 6 entradas por passada) — `creative_engine.py`.
- P0-02 `-threads 1` por decodificador de entrada.
- P0-03 publicação manual dentro de `executor.promoting()` + teste de regressão.
- P0-04 timeline resolvida em quadros inteiros → `render_manifest.json`; UI lê o manifesto.
- Câmera lenta por fps (48→62,5 %, 60→50 %), áudio ambiente sem desacelerar; recua o início quando falta material.
- Planos com movimento original não recebem zoom digital; sem zoom quando a resolução não basta.
- BPM com confiança, batidas pelo loop real, cache versionado, sincronização preserva duração.
- Papéis narrativos (gancho → contexto → … → clímax → respiro → encerramento); Cinematic com maioria de cortes secos; efeitos experimentais fora dos modos premium.
- Texto branco sem caixas, quebra pela largura real (`fontmetrics.py`).
- Miniaturas seguras (nomes exclusivos), player chaveado pela versão do vídeo.

## Renders reais de homologação (rodaram na 0.6.0, ~2026-11-30 03:30 UTC)
- **Test 01** (8d2a86ca) — Cinematic, 9:16, 30 s, marca, CTA: concluído em ~2 min 28 s; abertura HyperFrames aprovada e publicada.
- **Teste 02** (0ce99fce) — Social, 9:16, 30 s: concluído em ~1 min 43 s.
- **Bastidores Evento** (feb13245) — criado pelo usuário em 2026-11-30 ~11:50 UTC, Cinematic, concluído (0.6.0).
- Avaliação humana desses vídeos: pendente (usuário).

## Testes (2026-11-30, imagem de produção, --cpus 2 --memory 3g, código 0.6.1)
- `tests/engine_test.py`: 26/26 PASS (25,5 s).
- `tests/smoke_test.py`: 120/120 OK (7 min 13 s).
- `tests/bench_blocks.py` (novo): exportação 1080x1920, fontes 1080p30, 1080p60, vertical 30 e 4K30, modo Social, look Cinematic Contrast, um container por tamanho:
  - 30 cortes: 159,6 s; pico cgroup 976 MB (≈600 MB são cache das fontes sintéticas); 6 passadas, máx. 6 entradas; 900/900 quadros = manifesto; 14 MB intermediários.
  - 60 cortes: 339,0 s; pico cgroup 1088 MB; 13 passadas, máx. 6 entradas; 1800/1800 quadros = manifesto; 28 MB intermediários.
  - Conclusão: memória praticamente constante com o número de cortes (blocos), tempo linear (~5,6 s por corte em 1080x1920 no Xeon). Host com load ~4/8 durante o teste, demais serviços normais.

- Smoke pós-implantação na imagem 0.6.1: 120/120 OK (7 min 12 s).

## Render real 0.6.1 (comparação, fora do estado do app)
`tests/compare_render.py` remonta o plano persistido do Test 01 (11 cortes, IA+Vision da 0.6.0) com análise de planos, música e direção da 0.6.1, exportação 1080x1920:
- 900/900 quadros = manifesto, 30,000 s; render 212 s, análise de planos 54 s, música 1,7 s (170,3 BPM, confiança 0,85 → beat sync usado).
- Transições: 8 cortes secos, 2 dissolves, 1 fadeblack no respiro. 7 planos com movimento original ficaram sem movimento digital.
- **Achado artístico:** papéis = gancho, contexto, CLÍMAX (3º corte), 6× desenvolvimento, respiro, encerramento → clímax cedo demais, sem crescendo nem valorização técnica. Corrigir em `direction.assign_roles` (v0.6.2).
- Arquivos para avaliação humana no Mac: `~/Movies/CENA-Studio-Homologacao/` (0.6.1 1080x1920 e a prévia 0.6.0 540x960). No servidor: `~/cena-test-logs/compare-test01/`.

## Pendências
1. Avaliação humana do usuário (0.6.0 × 0.6.1).
2. Corrigir a curva narrativa (clímax no último terço, crescendo, valorização técnica) — início da v0.6.2.
3. Informar o ChatGPT (conversa "Criar app edição audiovisual") e pedir auditoria da 0.6.1.
4. Tag v0.5.1: publicação pelo usuário (proxy bloqueia push de tags).

## Processos ativos
- Nenhum render em andamento (14:15 UTC).
- Logs de teste: `~/cena-test-logs/` no servidor.

## Último parecer do ChatGPT
Auditoria estática da 0.6.0: manter em homologação, corrigir P0-01..04, avaliar os vídeos reais antes do merge; prioridade artística = direção audiovisual (função narrativa de cada plano), não mais efeitos. Ainda não viu a 0.6.1.

## Acesso
- SSH do Mac: `ssh -i ~/.ssh/cena_claude -o IdentitiesOnly=yes cena@100.76.172.81` (autorizado pelo usuário em 2026-11-30).

## Recuperação e rollback
- Voltar à 0.6.0: `git checkout dev/v0.6.0 && docker compose up -d --build`.
- Voltar à estável: `git checkout main && docker compose up -d --build`.
- Dados: /mnt/cena-arquivos/cena-studio-ai/data (backups em /mnt/cena-arquivos/backups/cena-studio-ai/). Nunca apagar originais, backups ou o volume antigo sem autorização.

## Próxima ação exata
Enviar ao ChatGPT o relatório da 0.6.1 (benchmark, implantação, render real, achado do clímax) e pedir auditoria; depois corrigir `assign_roles`.
