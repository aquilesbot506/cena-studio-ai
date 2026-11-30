# DEVELOPMENT_STATUS — CENA Studio AI

Atualizado: 2026-11-30 · Responsável nesta sessão: Claude (agente de desenvolvimento)

## v0.6.1 Creative Engine Optimization — dev/v0.6.1 (2026-11-30)
Commit `12ecca1`: auditoria da 0.6.0 aplicada (P0-01 montagem em blocos de até 6 entradas; P0-02 1 thread por decodificador; P0-03 publicação manual dentro de `executor.promoting()` com teste; P0-04 `render_manifest.json` em quadros inteiros, usado pela UI). Direção por papel narrativo, análise de planos (movimento original preservado), equalização de exposição por plano, câmera lenta pela taxa de quadros com áudio ambiente em velocidade normal, BPM com confiança e loop real, tipografia branca por largura real.
Testes na imagem de produção (2 CPU / 3 GB): engine_test 26/26, smoke 120/120. Benchmark 1080x1920: 30 cortes 160 s / pico 976 MB; 60 cortes 339 s / pico 1088 MB; quadros = manifesto nos dois. Renders reais de homologação da 0.6.0 (Test 01 Cinematic com abertura, Teste 02 Social) concluídos; avaliação humana pendente. Detalhes e próxima ação em SESSION_HANDOFF.md.
Pós-auditoria (tarde): A01–A05 aplicados, bug de buracos no áudio ambiente a cada corte corrigido, testes de fronteira de bloco; engine 39/39, boundary 5/5, smoke 120/120. Aguardando auditoria final do arquiteto e avaliação humana.

## Versão
- **main publicada:** 0.5.1 (tag `v0.5.1`), integrada por fast-forward após parecer favorável do arquiteto e testes na imagem de produção. **Rollback:** `git checkout 92375ac` (0.4.0) + `docker compose up -d --build`; backup pré-merge em `/mnt/cena-arquivos/backups/cena-studio-ai/studio_data-pre-merge-v0.5.1-20261130-0236.tar.gz` (645 MB, gzip verificado).
- **Servidor (produção):** 0.5.1 rodando a partir da branch `dev/v0.5.1` (contém 0.4.1 e 0.5.0). Dados em /mnt/cena-arquivos/cena-studio-ai/data. Backup antes da troca: `/mnt/cena-arquivos/backups/cena-studio-ai/studio_data-v0.4.0-20261129-2347.tar.gz` (+ `.env` 600).
- Para voltar à 0.4.0: `git checkout main && docker compose up -d --build` (o volume é compatível; projetos novos ignoram campos extras).

## Concluído (validado localmente com tests/smoke_test.py e navegador headless)
- 0.4.0 revalidada: auth, CSRF, plano local, plano IA, visão com consentimento, storyboard, prévia 540x960, exportação 1080x1920 com áudio, handoff ZIP, teste de modelos.
- 0.4.1: /system e /api/system/diagnostics; compose.omniroute.yaml (rede permanente); unidade systemd do worker; heartbeat; histórico de planos; testes automatizados.
- 0.5.0: Automatic Creative Editing (auto.py, AUTO.md), modos Cinematic/Commercial/Social, 10 etapas com estado real, Reviewer de QC, UI com botão central e progresso por agente, link Revisar.

## Testes realizados
- `python3 tests/smoke_test.py`: 43 verificações, todas OK (FFmpeg 7 no container de desenvolvimento, Python 3.13, gateway falso).
- Playwright + Chrome: criação via botão "Criar vídeo automaticamente" com 2 clipes, modo Social, CTA → prévia pronta, 10 etapas exibidas, sem erros de JS; quadros conferidos (título de abertura e CTA na cor da marca).
- `docker compose config` com o override do OmniRoute: válido.

## Erros encontrados e correções
- Plano da IA abaixo da duração pedida → Editor completa com trechos não usados (`fill_gaps`).
- Plano local curto em clipes poucos → mesmo preenchimento.
- Abertura HyperFrames rejeitada por "Aguarde o FFmpeg" durante a criação automática → flag interna `_after_render`.
- Colisão de argumento `progress` no rastreador de etapas.

## Homologação no servidor — 2026-11-29
- SSH: chave `id_ed25519_cena` do Mac autorizada para `cena`.
- v0.4.1 e v0.5.0 implantadas; smoke test dentro da imagem de produção: 24/24 (0.4.1) e 43/43 (0.5.0).
- /system: OmniRoute conectado (834 ms), CPU sem AVX detectada, limites 2 CPU / 3 GB.
- Teste multimodal real: combo `cena-studio-ai` identificou corretamente a imagem sintética (vermelho/azul). Funciona como Vision.
- HyperFrames 0.9.107: `doctor` OK; composição do app 540x960 6 s renderizada em 18,2 s (110% CPU, 188 MB). Worker systemd ainda não ativado (precisa de `bash deploy/install-worker.sh`, que pede a senha ao usuário).
- Criação automática real em "Teste 02" (2 clipes reais, Cinematic, Vision com consentimento, prévia): concluída em ~2 min; Vision descreveu 6 quadros (estruturas metálicas, treliças, painel LED, instrumentos); 12 cortes por IA, 30 s; 2 SFX do kit licenciado; Reviewer aprovado (média −17,3 dB, pico −1,7 dB). Container no teto de 200% CPU, ≤124 MB RAM; load do host até 3,7/8.
- Bug encontrado só no servidor e corrigido: script quebrado em /intelligence (c071904); teste agora valida scripts de todas as páginas.
- Plano anterior agora é preservado no histórico antes de cada criação automática (39c30f3).
- Auditoria de código do ChatGPT (4 P0, 10 achados de segurança/regressão) aplicada em 76b05c3 e implantada; smoke test na imagem de produção OK; teste Vision aleatório 6/6 corretos no combo `cena-studio-ai`.
- Segunda revisão aplicada em f0d6efc (CSRF/retry do worker, heartbeat do job inteiro, cancelamento de abertura substituída, senha base64, lease único); smoke test 69/69 na imagem de produção no servidor.
- Worker HyperFrames ativado via systemd pelo usuário (install-worker.sh): conectado, senha em arquivo 600 (base64). Chrome headless funciona com NoNewPrivileges.
- Abertura HyperFrames real sobre a prévia de "Teste 02" (30 s, 540x960): 7 min 52 s, pico de 2,5 GB no worker (limite 4 GB), load do host < 2,2; resultado aceito pela validação (áudio + decodificação completa). Visual conferido: linha vermelha, título e subtítulo animados.
- Achado de desempenho: o HyperFrames processa o vídeo inteiro em modo "layered composite" (~1,9 quadro/s) embora a animação dure 3,5 s. Proposta 0.5.1: renderizar no HyperFrames só a janela da abertura e concatenar o restante com FFmpeg (estimativa: ~8x mais rápido, memória menor).
- Achado visual: no fluxo manual do Motion Studio, a prévia FFmpeg com título básico + abertura HyperFrames gera título duplicado. No modo automático com marca já é evitado. Corrigir no 0.5.1 (Motion Studio deve usar base sem sobreposição).
- Migração de armazenamento (autorizada pelo usuário) em 2026-11-30 00:38 UTC: Studio e worker parados, backup `studio_data-pre-migracao-20261130-0037.tar.gz` (557 MB) e `.env` copiados; cópia para /mnt/cena-arquivos/cena-studio-ai/data verificada por SHA-256 (48 arquivos, 600 MB, idênticos, UID 10001); `.env` recebeu COMPOSE_FILE e STUDIO_DATA_DIR. Validado pela interface: 2 projetos, prévias e aberturas Motion acessíveis, 1 marca, 3 kits, 65 SFX, OmniRoute 794 ms, worker online, 923 GB livres. Volume antigo `cena-studio-ai_studio_data` mantido até confirmação do usuário (não excluir sem autorização).
- Divergência registrada: o projeto não é bloqueado em `awaiting_motion` (worker offline travaria o projeto); nova execução marca a anterior como `superseded`.

## Revisão do ChatGPT (arquiteto) — 2026-11-29
Aprovou conceitualmente 0.4.1 e 0.5.0 condicionado a testes reais. Aplicado: trava FFmpeg/HyperFrames, cache Vision, saturação no Colorist, teste multimodal real, estado awaiting_motion. Planejado para 0.5.1: fila persistente em SQLite (WAL) com checkpoints e retomada, cancelamento de subprocessos, credencial própria do worker, Reviewer sobre o arquivo final com motion, QC de congelamento e sincronismo A/V. Recomendação: combo dedicado `cena-studio-vision` só com modelos multimodais. Prioridades 0.5.2 sincronização com batidas, 0.5.3 legendas (whisper.cpp sem AVX ou Faster-Whisper existente, benchmark antes).

## Pendências (bloqueios)
2. Checklist do arquiteto ainda aberto: render Commercial e Social reais, exportação final, abertura HyperFrames automática com marca, teste de recuperação após interrupção, validar NoNewPrivileges com o Chrome do HyperFrames, validar Low Light Recovery com filmagens reais escuras.
3. Após o usuário confirmar que tudo abre normalmente, o volume antigo pode ser removido (requer autorização explícita).
4. Rede do OmniRoute: ligação atual sobrevive a rebuilds/reinícios, não a recriação do container OmniRoute (criado por `docker run`). Definitivo exige alterar o comando de criação do OmniRoute — pedir autorização.
5. Localizar EDIT-IA-PRO.zip / Archive(1).zip / Archive 2.zip e checar licenças antes de importar SFX/fontes (pasta ~/EDIT-IA-PRO existe no Mac).

## v0.5.1 Production Stability — implementada (dev/v0.5.1)
Fila SQLite WAL com retomada; reconciliação fila×projetos no início; encerramento de FFmpeg órfãos; fencing token (lease) e estado cancelling; credencial exclusiva do worker; executor cancelável para todo subprocesso; cancelamento no painel e no Motion Studio; HyperFrames só na janela de 4 s + junção FFmpeg na fila; manifesto de entrega (run_id, plan_sha) e Reviewer no MP4 final; proteção contra abertura sobre versão desatualizada; base sem título duplicado; limpeza com reserva de manutenção.
Testes reais: Social com marca (Test 01, 8 clipes) 7 min do início ao fim, final com abertura publicado; Commercial com exportação 1080x1920 (Teste 02) 2 min 54 s; abertura de 4 s em 1 min 41 s (antes 7 min 52 s para 30 s), pico 1,3 GB.
Pendente fora do código: usuário rodar `bash deploy/install-worker.sh` para trocar a senha do worker pela credencial exclusiva (a política da ferramenta de automação impede o agente de executar comandos que tocam credenciais).
Próximo: medir sincronismo A/V no Reviewer (P1-09); migrar execuções/artefatos para o SQLite com checkpoints por etapa (P1-03); depois 0.5.2 Music Intelligence.

## Escopo acordado da v0.5.1 (Production Stability)
Migrar armazenamento para /mnt/cena-arquivos/cena-studio-ai/{data,worker-tmp,backups}; worker systemd homologado; fencing token por lease (job_id, worker_id, lease_token, expires); fila SQLite WAL com checkpoints e retomada; manifesto de entrega (artefato final aprovado, inclusive MP4 com Motion) e Reviewer sobre ele; credencial exclusiva do worker; cancelamento de processos; retenção e limpeza de snapshots/candidatos; relatório Vision por run_id; alertas x falhas no Reviewer; tolerância de duração configurável; estado superseded também nos fluxos manuais.

## Próximas etapas
1. Worker ativo → teste de abertura HyperFrames automática com marca; Reviewer sobre o arquivo final.
2. Renders reais Commercial e Social + exportação 1080p; medir tempo e recursos.
3. Merge de dev/v0.5.0 em main após o checklist.
4. 0.5.1: fila SQLite WAL com checkpoints/retomada, cancelamento, credencial própria do worker.

## Como testar
`python3 tests/smoke_test.py` (local) ou, no servidor, dentro da imagem de produção:
`docker run --rm --cpus 2 --memory 3g -v $HOME/cena-studio-ai:/src:ro -w /tmp cena-studio-ai-studio python /src/tests/smoke_test.py`

## Commits desta sessão
- d349aad feat: v0.4.1 diagnostics, permanent OmniRoute network, systemd worker and smoke tests (dev/v0.4.1)
- adc54d4 feat: v0.5.0 automatic creative editing (dev/v0.5.0)
