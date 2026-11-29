# Operação e infraestrutura — v0.4.1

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

## Worker HyperFrames permanente (systemd de usuário)
Veja o cabeçalho de `deploy/cena-motion-worker.service`. Roda como usuário `cena`, com `Nice=10`, `CPUQuota=150%` e `MemoryMax=4G` para não disputar com os outros serviços da CENA. A senha fica em `~/.config/cena-studio/worker.env` (chmod 600), nunca no repositório. O worker reporta presença a cada consulta (~5 s); /system mostra Online/Offline.

## Testes
`python3 tests/smoke_test.py` — gera vídeos sintéticos com FFmpeg e usa um gateway falso compatível com OpenAI; valida autenticação, CSRF, plano local e IA, visão, storyboard, prévia, exportação, diagnóstico e (a partir da v0.5.0) a edição automática. Não usa mídias reais nem rede.

## Recursos
Limites padrão: 2 CPUs e 3 GB para o container; um job FFmpeg por vez; prévias em meia resolução com preset ultrafast. Compatível com CPUs sem AVX (FFmpeg do Debian, sem dependências AVX).
