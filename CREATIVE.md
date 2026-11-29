# Creative Director

A página /creative é um fluxo original do CENA Studio AI inspirado em práticas de edição por blocos, revisão visual e preservação dos originais. Não contém código, textos de documentação, fontes, efeitos sonoros ou exemplos comerciais do EDIT IA PRO.

1. Gere o roteiro no estúdio principal.
2. Abra Creative Director, selecione o projeto e clique em Gerar storyboard. O FFmpeg extrai quadros do centro dos cortes. Não há reconhecimento semântico nesta versão.
3. Ajuste a ordem dos clipes, os tempos de origem e a duração. Adicione intenção e sugestão de texto por bloco. Salve. O plano anterior fica no histórico; a prévia e a exportação devem ser geradas novamente. Os textos de bloco são notas de direção, não gráficos renderizados.
4. Gere uma nova prévia no estúdio principal. Use Motion & Brand Studio para a abertura animada.
5. Baixe o briefing ZIP para trabalhar num editor externo. Contém plano de cortes, metadados e instruções, sem vídeos.

## EDIT IA PRO (licenciado, instalação separada)

O ZIP original pode ser importado em Motion & Brand Studio > Biblioteca de kits (limite de 100 MB). É armazenado somente no volume local e identificado como referência privada; não é extraído nem executado pelo aplicativo. Use-o somente conforme a licença. Não faça upload ao GitHub nem redistribua.

O pacote enviado utiliza HyperFrames 0.8.231 e declara dependências Python de transcrição e visão. A documentação descreve suporte Mac/Windows; a execução de suas ferramentas no Ubuntu Xeon sem AVX/AVX2 não está validada. Não execute install.py automaticamente no servidor. Para uso com Claude/Codex em estação compatível, siga a documentação da cópia licenciada e forneça o briefing exportado mais as filmagens originais.

O formato plano-cena.json é nosso formato, não o formato projeto.json do EDIT IA PRO. O handoff é manual e não promete importação automática.

## Limites

O storyboard é uma amostra de quadros reais, não um relatório IA de qualidade visual. A configuração OmniRoute continua via .env; o painel mostra se URL/modelo foram preenchidos, não confirma que o endpoint responde. Legendas, tracking, corte de silêncio, reconhecimento visual, efeitos 2D/3D do pacote e integração automática de seu motor permanecem pendentes.
