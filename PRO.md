# CENA Studio AI PRO — 0.7.0-pro-alpha

Integração inicial com o editor licenciado instalado separadamente. A aplicação web não distribui ou executa o pacote comercial. A versão anterior continua funcional. O Editor PRO é uma via independente: não substitui automaticamente o render publicado.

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

O runner cria pasta exclusiva em ~/CENA-PRO-projects, confere skill e ferramentas e inicia Claude Code interativo com permissões normais. Requer CLI autenticada, skill instalada e PATH correto. Não é sandbox por si só: use configuração de sandbox do runtime e um usuário dedicado para jobs não confiáveis. Não monte segredos ou outros projetos. O modo opcional --headless usa Claude Code print com permissões normais; configure as ferramentas no runtime antes, ele pode parar se uma permissão for negada. Não é um daemon remoto nem faz upload automático. Não publique sem revisão.

## OmniRoute e Linux

O gateway do Studio continua configurado como antes. O runner ainda não traduz a API OpenAI para Anthropic. Para Claude Code via OmniRoute, confirme endpoint e compatibilidade Anthropic (messages, ferramentas, streaming e visão) no ambiente do worker; não reaproveite a chave de API do Studio sem verificar. Nenhuma chave é incluída no ZIP.

O instalador EDIT IA PRO não suporta Linux. O Xeon sem AVX precisa de teste isolado de cada biblioteca, renderização e transcrição antes de executar o pacote no servidor. Não altere artificialmente a detecção de plataforma. A recomendação inicial é o Mac. Observe os termos da licença; não copie o pacote ao GitHub. Dados enviados ao provedor de IA precisam de autorização adequada.

## Validação

    docker compose exec -T studio python -m py_compile /app/pro_editor.py /app/app.py
    docker compose ps
    curl -fsS http://127.0.0.1:13100/health

Abra um projeto real, baixe um ZIP pequeno, confirme os arquivos originais, importe uma amostra de proporção correta e confira que ela é reproduzida sem alterar os renders existentes. Importação verifica estrutura de vídeo, duração e proporção, mas não certifica qualidade editorial, codecs, áudio ou resolução final. Um vídeo que passa na importação é uma versão para revisão, não um aprovado automático.

## Pendências

Fila de jobs com worker autenticado, transferência automática, ponte OmniRoute validada para tool calling, adaptação Linux, composição/motion via pacote original, revisão automatizada e benchmark com Reel CENA de referência. A entrega atual não promete equivalência criativa com o Claude Desktop sem homologação.
