# Operação e infraestrutura — v0.5.1

## Diagnóstico
Abra **/system** (ou `GET /api/system/diagnostics`, `?probe=1` testa o OmniRoute). Mostra versão, FFmpeg, CPU (AVX/AVX2, limite do container, load), memória, disco do volume, projetos por estado, fila de renderização, modelos configurados, alcance do OmniRoute e último contato do worker HyperFrames. Nenhuma senha ou chave é retornada.

## Rede permanente com o OmniRoute
O arquivo `compose.omniroute.yaml` conecta o container `studio` à rede Docker do OmniRoute a cada `docker compose up`, sem alterar o OmniRoute.

1. Descubra a rede do OmniRoute: `docker inspect omniroute --format '{{json .NetworkSettings.Networks}}'`
2. No `.env`:
   ```
   COMPOSE_FILE=compose.yaml:compose.omniroute.yaml
   OMNIROUTE_NETWORK=<nome da rede>
   AI_BASE_URL=http://omniroute:20128/v1
   ```
3. `docker compose up -d` e confira em /system → Testar OmniRoute.
4. Remova a conexão manual antiga (`docker network connect`) apenas depois de validar; ela é redundante.

Se a rede do OmniRoute for a rede padrão do compose dele (ex.: `omniroute_default`), ela só existe enquanto o projeto OmniRoute existir — o Studio falha ao subir com mensagem clara se ela sumir.

## Dados no disco de 1 TB
`compose.storage.yaml` troca o volume Docker por `/mnt/cena-arquivos/cena-studio-ai/data` (bind, sem criar o diretório se o disco não estiver montado). Ativo no servidor desde 2026-11-29; o volume antigo `cena-studio-ai_studio_data` foi mantido como cópia até confirmação do usuário. Backups em `/mnt/cena-arquivos/cena-studio-ai/backups/`.

## Worker HyperFrames permanente (systemd de usuário)
No servidor, como usuário `cena`: `bash deploy/install-worker.sh`. O script verifica CLI, Node (inclusive via nvm) e GSAP e, com o Studio em execução, gera a **credencial exclusiva do worker** dentro do container e grava direto em `~/.config/cena-studio/worker.env` (600), sem exibi-la; ela só vale para os endpoints do worker. Só se o Studio estiver parado o script pede a senha administrativa. Rodar de novo gera uma credencial nova e revoga a anterior. Detalhes no cabeçalho de `deploy/cena-motion-worker.service`. Roda como usuário `cena`, com `Nice=10`, `CPUQuota=150%` e `MemoryMax=4G` para não disputar com os outros serviços da CENA. A senha fica em `~/.config/cena-studio/worker.env` (chmod 600), nunca no repositório. O worker reporta presença a cada consulta (~5 s); /system mostra Online/Offline.

## Resultados no servidor (Xeon W3530, sem AVX) — 2026-11-29
- (registro histórico da homologação da 0.4.1) v0.4.1 em produção: saudável; /system com OmniRoute conectado (834 ms, 500 modelos), FFmpeg 5.1 Debian, limite 2 CPUs/3 GB.
- Smoke test dentro da imagem de produção: 24/24 OK.
- HyperFrames 0.9.107 + Node 22 (nvm) + Chrome headless: `hyperframes doctor` OK (opcionais ausentes: whisper-cpp, Kokoro, MusicGen). Composição gerada pelo app, 540x960, 6 s: renderizada em 18,2 s, 110% CPU, 188 MB RAM.
- OmniRoute roda com `docker run` (sem compose) e publica 20128 só em 127.0.0.1. A ligação atual (OmniRoute conectado à rede `cena-studio-ai_default`) sobrevive a rebuilds do Studio e a reinícios do OmniRoute; só se perde se o container do OmniRoute for recriado. Solução definitiva exige incluir a rede no comando de criação do OmniRoute (fora do escopo sem autorização).
- Dados migrados para /mnt/cena-arquivos/cena-studio-ai/data em 2026-11-30 (ver seção "Dados no disco de 1 TB"). O caminho fica dois níveis abaixo do ponto de montagem: com o disco desmontado ele não existe e, com `create_host_path: false`, o Studio não sobe em vez de gravar no disco raiz.

## Testes
`python3 tests/smoke_test.py` — gera vídeos sintéticos com FFmpeg e usa um gateway falso compatível com OpenAI; valida autenticação, CSRF, plano local e IA, visão, storyboard, prévia, exportação, diagnóstico e (a partir da v0.5.0) a edição automática. Não usa mídias reais nem rede.

## Fila, recuperação e cancelamento
- Fila FFmpeg persistente em `/data/_studio/queue.db` (SQLite WAL). No início, o Studio encerra FFmpeg órfãos, recupera a fila, reconcilia com os projetos e só então começa a processar.
- Botão Cancelar no painel (fila e FFmpeg em execução) e no Motion Studio (abertura na fila ou renderizando; a CPU fica reservada até o worker confirmar a parada).
- Limpeza em /system: prévia e botão; só executa com o Studio ocioso.

## Testes no servidor (imagem de produção)
    docker run --rm --cpus 2 --memory 3g -v $HOME/cena-studio-ai:/src:ro -w /tmp cena-studio-ai-studio python /src/tests/smoke_test.py
    docker run --rm --cpus 2 --memory 3g -v $HOME/cena-studio-ai:/src:ro -w /tmp cena-studio-ai-studio python /src/tests/restart_test.py

## Recursos
Limites padrão: 2 CPUs e 3 GB para o container; um job FFmpeg por vez; prévias em meia resolução com preset ultrafast. Compatível com CPUs sem AVX (FFmpeg do Debian, sem dependências AVX).
