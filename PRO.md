# CENA Studio AI PRO — 0.7.0-pro-alpha

Integração inicial com o editor licenciado instalado separadamente. A aplicação web não distribui ou executa o pacote comercial. O fluxo anterior foi preservado no código. O Editor PRO é uma via independente: não substitui automaticamente o render publicado.

## Atualizar servidor

No diretório da instalação atual, com backup dos dados e sem renders em andamento:

    git status --short
    git fetch origin
    git switch --track origin/dev/v0.7.0-pro
    docker compose config -q
    docker compose up -d --build studio
    docker compose ps
    docker compose logs --tail=80 studio

Se a branch já existe, use git switch dev/v0.7.0-pro e git pull --ff-only.
Preserve .env, COMPOSE_FILE (rede OmniRoute e armazenamento) e o volume/bind. Não use down -v.
O build inclui pro_editor.py e templates/pro.html pelo Dockerfile existente.

## Uso

1. Crie/abra um projeto no painel e envie os originais.
2. Abra Editor PRO. Baixe o ZIP (originais, briefing e metadados; não precisa de plano prévio).
3. Em computador compatível com EDIT IA PRO instalado e licenciado, extraia e abra a pasta no Claude Code/Claude Desktop ou use o runner abaixo.
4. Revise a amostra e o MP4 final. Importe cada versão no Editor PRO. As versões ficam em /data/<id>/pro/ com nome único; os renders anteriores não mudam.

## Runner (Mac recomendado)

    git clone --branch dev/v0.7.0-pro https://github.com/aquilesbot506/cena-studio-ai.git
    cd cena-studio-ai
    python3 tools/pro-runner.py ~/Downloads/cena-pro-<id>.zip

O runner cria pasta exclusiva em ~/CENA-PRO-projects, confere skill e ferramentas e inicia Claude Code interativo com permissões normais. Requer CLI autenticada, skill instalada e PATH correto. Não é sandbox por si só: use configuração de sandbox do runtime e um usuário dedicado para jobs não confiáveis. Não monte segredos ou outros projetos. O modo opcional --headless usa Claude Code print com permissões normais; configure as ferramentas no runtime antes, ele pode parar se uma permissão for negada. O runner isoladamente não faz upload; o worker abaixo integra a fila. Não publique sem revisão.

## Worker remoto (fila automática experimental)

No servidor, após atualizar, gere uma credencial separada (revoga a anterior):

    mkdir -p ~/.config/cena-studio
    chmod 700 ~/.config/cena-studio
    (umask 077; docker compose exec -T studio python pro_worker_token.py > ~/.config/cena-studio/pro-worker.token)

Transfira o arquivo de token ao Mac por SCP/SSH ou outro canal privado; não cole no chat e não publique. O token só permite reclamar tarefas PRO e entregar resultados, nunca abrir o painel. Revogue gerando outro se for exposto. Use usuário dedicado e sandbox configurado no Claude Code, sem acesso a outros projetos ou credenciais. O worker não passa seu token no ambiente do agente, mas o isolamento de arquivos depende do sistema e runtime.

No Mac, clone a branch (ou atualize), configure o Claude Code e a skill licenciada, abra um túnel SSH para o Studio (porta local 13100, se livre) ou use a URL HTTPS privada do Studio:

    python3 tools/pro-worker.py --url http://127.0.0.1:13100 --token-file ~/.config/cena-studio/pro-worker.token

Em outro terminal, mantenha o túnel aberto. O worker consulta a fila, baixa o ZIP, executa o Claude em modo print (sem bypass de permissões), procura CENA-FINAL.mp4, envia o candidato ao Studio. Uma tarefa por vez, reserva de 2 horas e subprocesso de até 90 minutos. A execução headless depende das permissões e das ferramentas do Claude no worker. O modo é experimental; faça um teste pequeno com --once, depois habilite uso contínuo. Não agende publicações. Os originais e projetos intermediários ficam no worker; limpe-os manualmente após aprovação, respeitando retenção dos dados.

Na página Editor PRO, marque a autorização, clique em Enviar para edição PRO e atualize o estado. Resultados aparecem como versões externas para revisão. Se houver falha de ferramenta ou permissão, o job fica error, sem substituir a versão anterior. Se o worker cair, a reserva expira. A fila não compartilha o gate de CPU do servidor; use worker em outro computador, não execute o agente no Xeon em produção antes de homologar e integrar limites de recursos.

## OmniRoute e Linux

O gateway do Studio continua configurado como antes. O runner ainda não traduz a API OpenAI para Anthropic. Para Claude Code via OmniRoute, confirme endpoint e compatibilidade Anthropic (messages, ferramentas, streaming e visão) no ambiente do worker; não reaproveite a chave de API do Studio sem verificar. Nenhuma chave é incluída no ZIP.

O instalador EDIT IA PRO não suporta Linux. O Xeon sem AVX precisa de teste isolado de cada biblioteca, renderização e transcrição antes de executar o pacote no servidor. Não altere artificialmente a detecção de plataforma. A recomendação inicial é o Mac. Observe os termos da licença; não copie o pacote ao GitHub. Dados enviados ao provedor de IA precisam de autorização adequada.

## Validação

    docker compose exec -T studio python -m py_compile /app/pro_editor.py /app/app.py
    docker compose ps
    curl -fsS http://127.0.0.1:13100/health

Abra um projeto real, baixe um ZIP pequeno, confirme os arquivos originais, importe uma amostra de proporção correta e confira que ela é reproduzida sem alterar os renders existentes. Importação verifica estrutura de vídeo, duração e proporção, mas não certifica qualidade editorial, codecs, áudio ou resolução final. Um vídeo que passa na importação é uma versão para revisão, não um aprovado automático.

## Pendências

Homologação da fila e do worker headless em ambiente real, ponte OmniRoute validada para tool calling, adaptação Linux e gate de CPU, revisão audiovisual automatizada e benchmark com Reel CENA de referência. A entrega atual não promete equivalência criativa com o Claude Desktop sem homologação.


## Atualização consolidada 0.7.1 PRO Beta — servidor CENA

No servidor já configurado como usuário cena, execute uma única vez:

    cd ~/cena-studio-ai && git pull --ff-only && bash deploy/update-pro.sh

Não envie novas tarefas enquanto o atualizador roda. Ele aguarda as filas existentes, constrói um runtime privado derivado da imagem local (GSAP, OCR e Whisper tiny), valida FFmpeg, HyperFrames e uma chamada ao agente, testa os endpoints com mídia simulada, salva metadados e a imagem anterior do dashboard, atualiza a aplicação e reinicia o worker de sistema. Mantém a porta 13100 e o Tailscale existente. Requer rede durante o build e acesso ao Docker e sudo já configurados. Não publique as imagens privadas. O backup de metadados não substitui backup integral das filmagens.

O pipeline novo exige direction.json, uma composição HyperFrames renderizada com variação de quadros, amostra decodificável e candidato final H.264/AAC na resolução e duração do projeto, além de relatório técnico. Tracking, máscaras e sound design são decisões editoriais verificadas visualmente; o relatório de áudio e quadros escuros sinaliza problemas e não certifica estética. A amostra é enviada enquanto o agente finaliza. Revisões geram novas versões a partir dos originais. Eventos de ferramenta e marcos são exibidos no dashboard; não são logs completos nem previsão de tempo. O serviço roda no Ubuntu e não depende do Mac. Homologue uma edição real antes de uso comercial.
