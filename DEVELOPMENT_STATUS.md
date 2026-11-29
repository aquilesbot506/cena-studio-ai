# DEVELOPMENT_STATUS — CENA Studio AI

Atualizado: 2026-11-29 · Responsável nesta sessão: Claude (agente de desenvolvimento)

## Versão
- **main publicada:** 0.4.0 (commit 92375ac)
- **Em desenvolvimento:** 0.5.0 na branch `dev/v0.5.0` (contém 0.4.1 de `dev/v0.4.1`)
- Servidor: v0.4.0 instalada segundo o briefing; **não verificado nesta sessão** (SSH sem chave autorizada — ver Pendências).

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

## Revisão do ChatGPT (arquiteto) — 2026-11-29
Aprovou conceitualmente 0.4.1 e 0.5.0 condicionado a testes reais. Aplicado: trava FFmpeg/HyperFrames, cache Vision, saturação no Colorist, teste multimodal real, estado awaiting_motion. Planejado para 0.5.1: fila persistente em SQLite (WAL) com checkpoints e retomada, cancelamento de subprocessos, credencial própria do worker, Reviewer sobre o arquivo final com motion, QC de congelamento e sincronismo A/V. Recomendação: combo dedicado `cena-studio-vision` só com modelos multimodais. Prioridades 0.5.2 sincronização com batidas, 0.5.3 legendas (whisper.cpp sem AVX ou Faster-Whisper existente, benchmark antes).

## Pendências (bloqueios)
1. **SSH:** o servidor aceita só senha para `cena@100.76.172.81`. Usuário precisa rodar `ssh-copy-id` a partir do Mac (instrução enviada no chat).
2. **GitHub push:** a sessão do agente não tem credencial para o repositório; as branches estão locais. Publicar a partir do servidor ou com acesso GitHub vinculado.
3. **ChatGPT:** extensão Claude in Chrome não conectada; conversa "Criar app edição audiovisual" ainda não lida.
4. Validar no servidor real: build Docker, nome da rede do OmniRoute, combo `cena-studio-ai` como Director/Vision (suporte a image_url), worker HyperFrames + systemd, desempenho no Xeon W3530 sem AVX, uso de /mnt/cena-arquivos.
5. Localizar EDIT-IA-PRO.zip / Archive(1).zip / Archive 2.zip e checar licenças antes de importar SFX/fontes (pasta ~/EDIT-IA-PRO existe no Mac).

## Próximas etapas
1. Desbloquear SSH → `git fetch` das branches no servidor (bundle), backup do volume, `docker compose up -d --build`, testes reais com filmagens curtas.
2. Configurar rede do OmniRoute via override e testar /system → Testar OmniRoute.
3. Ativar worker HyperFrames via systemd e testar abertura automática.
4. Consultar o ChatGPT (arquiteto) sobre 0.6.0 Reference Studio com os resultados reais.
5. Merge em main após validação no servidor.

## Commits desta sessão
- d349aad feat: v0.4.1 diagnostics, permanent OmniRoute network, systemd worker and smoke tests (dev/v0.4.1)
- adc54d4 feat: v0.5.0 automatic creative editing (dev/v0.5.0)
