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

## Parecer do ChatGPT sobre a 0.6.1 (2026-11-30 ~14:30 UTC)
P0-01, P0-02, P0-03 aprovados; P0-04 parcial. BLOCK=6 adequado. Merge da 0.6.1 liberado só após (7 de 14 critérios ok):
- A01 (bloqueador): templates/project.html:218 — recriação automática deve enviar consent_text_ai/consent_vision apenas se === true (hoje !== false). Teste com projeto sem auto_request.
- A02: Sound Designer posiciona SFX antes de resolve(); ordem correta = plano → resolve em quadros → manifesto → SFX/textos/áudio → render → Reviewer. Manifesto deve conter eventos de áudio, batidas usadas e intervalos de texto.
- A03: Reviewer deve exigir actual_frames == manifest.frames no MP4 final (após mix e HyperFrames).
- A04: templates/project.html:141 — troca de versão chama renderStage() mas não renderStrip().
- A05: music.py soft snap — validar também o material do próximo corte antes de mover a fronteira.
- Testes: transição obrigatória nas fronteiras de bloco (6/7, 12/13, 36/37), continuidade de áudio nelas, conteúdo de quadros com segmentos coloridos.
- v0.6.2 aprovada: planejador narrativo global (gancho 0-8%, contexto 8-22%, valorização 22-45%, crescendo 45-65%, clímax 65-85%, respiro 85-92%, encerramento 92-100%); papel da IA é preferência; não usar só shot_score.
Já feito: clímax restrito à 2a metade (8319306), render real Test 01 com curva corrigida (~/cena-test-logs/compare-test01-b e ~/Movies/CENA-Studio-Homologacao no Mac).
Patch pronto para A01+A04 (e earliest=0.6) foi bloqueado pela política local do Mac (falso positivo de credenciais) — aplicar manualmente ou com aprovação do usuário.

## Rodada pós-auditoria (2026-11-30 tarde) — todos os itens pré-merge do arquiteto aplicados
- 84b95c8 A01 consentimento explícito (=== true) na recriação automática + A04 troca de versão redesenha a timeline + clímax a partir de 60%.
- 24cf115 A03 Reviewer exige quadros exatos (manifesto no auto; base congelada na junção HyperFrames), contagem na própria passada de decodificação.
- 4a35409 A05 soft snap confere o material do próximo corte.
- 4797178 A02 SFX ligados às fronteiras da timeline resolvida; mixagem reposiciona pelo manifesto renderizado e remove SFX de transições eliminadas; manifesto registra eventos de áudio.
- 5575554 BUG real: buraco de ~0,5 s no som ambiente a cada corte seco (-frames:v fechava o segmento e descartava áudio bufferizado). Agora trim=end_frame + -t. tests/boundary_test.py (fronteiras de bloco 6/7 e 12/13, conteúdo por corte, mistura só nas transições, áudio contínuo): 5/5.
- Commit desta atualização: snap rígido que falha cai para soft snap (antes desistia da música); soft snap tenta a 2a batida mais próxima quando a 1a não cabe no material. Regressão achada pelo smoke.
- Testes finais: engine 39/39, boundary 5/5, smoke 120/120 (imagem de produção). Benchmark 30 cortes após correção de áudio: 159,8 s, pico 1001 MB, 900/900.
- Render real Test 01 (0.6.1c): 900/900, 30,0 s, curva gancho→contexto→valorização→desenvolvimento→crescendo→clímax→respiro→encerramento. Mac: ~/Movies/CENA-Studio-Homologacao/Test_01-v0.6.1c-audio-corrigido-1080x1920.mp4.
- Pendente para o merge: nova auditoria do ChatGPT e avaliação humana dos vídeos pelo usuário.

## Auditoria final do ChatGPT (2026-11-30 ~16:00 UTC)
Parecer favorável ao merge da 0.6.1, condicionado a A06/A07 e à avaliação humana. A06 (exportação/prévia manual passa pelo Reviewer antes de publicar) e A07 (junção HyperFrames só publica com contagem esperada conhecida: gravada no snapshot, ffprobe como fallback, senão bloqueia; -vsync 0 na contagem) aplicados e testados (engine 39/39, smoke 120/120, boundary 5/5) e implantados. v0.6.2 aprovada: Shot Intelligence, Narrative Planner, Music Director, Smart Sequencing, Creative Director, Creative Reviewer; o Creative Engine continua determinístico.

## Merge e nova direção (2026-11-30 ~16:15 UTC)
- Usuário aprovou os cortes da 0.6.1 → merge fast-forward: **main = 6ff5ad1 (v0.6.1)**. Tag v0.6.1 a publicar pelo usuário.
- Usuário: "os vídeos ainda não estão bons" → enviou referência própria (CENA REEL bastidores). Decisões: **modo novo CENA Reel**
  (os outros continuam); textos de capítulo: **IA sugere, usuário revisa**. Especificação e arquitetura aprovada pelo ChatGPT: **REEL.md**.
- Branch de trabalho: **dev/v0.6.2** (a partir da main). A referência ficou só na sessão do Claude (não está no servidor);
  para o Reference Studio, pedir ao usuário que a envie pelo app.

## Skill editor-video como orientação do app (2026-11-30 ~16:40 UTC)
O usuário pediu que o app use a skill editor-video (EDIT IA PRO) como orientação de edição. A referência "CENA REEL
bastidores" foi feita por essa skill no Mac (~/EDIT-IA-PRO/bastidores-camara-2/reel-cena). Feito em dev/v0.6.2:
guide.py (regras no prompt do Director), EDITING_GUIDE.md (mapa regra → app → situação), look "CENA Filme" (LUT da
referência), masterização final em -14 LUFS (sound.master_loudness), kit de motion e partes do projeto de referência em
motion-library/. engine 42/42.

## Próxima ação exata
Smoke + implantação desta rodada; avisar o ChatGPT; depois REEL.md passo 2 (protótipo CENA Reel com o kit e a LUT sobre 'Bastidores Evento').

## PAUSADO pelo usuário em 2026-11-30 16:47 UTC
Estado limpo: dev/v0.6.2 = 66e9559 implantada e saudável; main = 6ff5ad1 (v0.6.1); nenhum render ou teste em andamento. Última mensagem ao ChatGPT (integração da skill editor-video) ficou sem leitura da resposta. Ao retomar: ler a resposta do ChatGPT e seguir REEL.md passo 2.
