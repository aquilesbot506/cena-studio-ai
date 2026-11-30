# Motion Studio

## Fluxo atual (0.5.1)
1. Ao enfileirar, o Studio guarda um snapshot do vídeo completo e envia ao HyperFrames só a janela da abertura (4 s).
2. O worker reserva a tarefa com um token (lease), mantém heartbeat a cada 15 s e devolve a abertura renderizada.
3. O Studio valida o arquivo (resolução, duração, áudio, decodificação completa) e coloca na fila FFmpeg a junção da abertura com o restante do vídeo.
4. O Reviewer avalia o vídeo final. Aprovado, ele passa a ser o download principal do projeto.
5. FFmpeg e HyperFrames nunca renderizam ao mesmo tempo, e só um worker renderiza por vez.
Instalação do worker como serviço: `bash deploy/install-worker.sh` (ver OPERATIONS.md).

## Histórico (0.2.0)

O aplicativo gera uma composição HTML HyperFrames com animações GSAP e usa um worker separado para renderizar. O worker pode rodar no servidor ou numa estação mais rápida; não requer acesso ao Docker socket. O container principal continua usando FFmpeg.

## Preparar o worker (uma vez)

No servidor, como usuário normal, confirme que a CLI instalada funciona:

    hyperframes --version
    hyperframes doctor

Se estiver instalada apenas via npx, instale a CLI em um prefixo do usuário ou passe seu caminho executável com --cli. Não execute o worker como root. Instale GSAP localmente, sem alterar os outros projetos:

    npm install --prefix "$HOME/.local/share/cena-studio-motion" --no-save --no-audit --no-fund gsap@3.14.2

A partir do repositório:

    python3 scripts/motion_worker.py

Informe a senha do Studio quando solicitada; ela não aparece no terminal. O worker permanece aguardando tarefas. Para processar só uma tarefa já enfileirada, acrescente --once. Em uma estação remota, use --url com HTTPS do Tailscale (ou túnel SSH local). O worker precisa de Python 3, Node 22+, FFmpeg, Chrome e HyperFrames operacionais. Valide a CLI com doctor; a compatibilidade do Xeon antigo não foi confirmada.

## Usar

1. No painel original, gere uma prévia FFmpeg ou uma exportação. Desmarque o título básico se preferir apenas a abertura Motion.
2. Abra Motion & Brand Studio na barra lateral.
3. Cadastre sua identidade visual (PNG até 5 MB, nome, cor, subtítulo).
4. Selecione o projeto e a fonte, título, estilo e marca. Enfileire a tarefa.
5. Com o worker em execução, aguarde o resultado. O vídeo aparece no painel. Também pode baixar o projeto HyperFrames em ZIP para editar externamente. Para renderizar o ZIP manualmente, copie o arquivo local gsap.min.js ao lado de index.html.

A fonte preview usa resolução reduzida; a fonte export usa a resolução final. O motion é uma abertura sobre o vídeo já montado; ainda não existe edição individual dos clipes no HyperFrames. O áudio original da montagem é referenciado como faixa separada. A validação audiovisual completa depende de teste real.

## Kits

ZIPs de até 100 MB são arquivados, não extraídos nem executados. É possível baixar novamente os kits. Kits legados podem ser adaptados depois; não são automaticamente aplicados. Um manifesto declarativo manifest.json permite aplicar cor, subtítulo e preset de motion sem executar código arbitrário:

    {"schema":"cena-motion-v1","name":"CENA Premium","accent":"#e53945","motion":"minimal","subtitle":"Produção audiovisual"}

Valores de motion: minimal, impact, tech. O kit selecionado tem prioridade sobre cor e estilo; logo vem da marca. O arquivo ZIP original e mídias ficam no volume privado. Não envie mídias ou segredos ao GitHub.

## Operação

Uma tarefa Motion por projeto; um worker por vez é recomendado no Xeon. Tarefas enfileiradas permanecem no volume; tarefas interrompidas após claim podem ser refeitas após duas horas. A saída e a composição anterior não são removidas automaticamente. Monitore espaço em disco. O worker utiliza a senha de administrador; execute somente em máquina confiável. Não renderiza JavaScript de kits importados. A integração foi implementada com base na documentação oficial de CLI e HTML, mas precisa de teste com a versão instalada.
