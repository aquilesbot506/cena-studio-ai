# Changelog

## 0.5.0
- Automatic Creative Editing: botão "Criar vídeo automaticamente" e "Criar automaticamente" por projeto.
- Pipeline de agentes CENA Director, Vision, Script, Editor, Colorist, Branding, Motion, Sound, Render e Reviewer, com estado, resumo e saída estruturada por etapa, persistidos no projeto.
- Modos CENA Cinematic, Commercial e Social com ritmo, cor, estilo de texto, densidade de efeitos e motion próprios.
- Vision mede brilho e contraste reais de cada quadro; descrição por IA apenas com consentimento.
- Editor local por ranking técnico e preenchimento de duração com trechos não usados; complementa planos curtos da IA.
- Colorist escolhe look a partir das métricas medidas; Sound escolhe efeitos de transição dos kits licenciados; Branding aplica cor da marca; abertura HyperFrames enfileirada automaticamente quando há marca.
- Reviewer: controle de qualidade do arquivo renderizado (duração, resolução, áudio, trechos pretos, nível e pico).
- Título de abertura e chamada final opcionais. Link Revisar abre o projeto no Creative Director.
- Revisão do arquiteto (ChatGPT) aplicada: trava de renderização compartilhada entre FFmpeg e worker HyperFrames (gate.py); cache das observações do Vision por mídia, tempo e modelo; Colorist considera saturação e variação de exposição entre cenas; teste multimodal real com imagem sintética de conteúdo conhecido (/api/intelligence/test-vision); estado "aguardando abertura HyperFrames" até o worker entregar.

## 0.4.1
- Diagnóstico do sistema em /system e /api/system/diagnostics: FFmpeg, CPU/AVX, memória e limites do container, disco, fila, projetos, OmniRoute (teste opcional de alcance e latência) e presença do worker HyperFrames. Sem exposição de credenciais.
- Conexão permanente com o OmniRoute via override opcional compose.omniroute.yaml (rede Docker externa), sem alterar o serviço OmniRoute.
- Unidade systemd de usuário para o worker HyperFrames (deploy/cena-motion-worker.service) com limites de CPU e memória.
- Heartbeat do worker; versão centralizada em version.py.
- Histórico de planos preservado também ao regenerar roteiro pelo painel principal.
- Teste automatizado ponta a ponta (tests/smoke_test.py) com mídia sintética e gateway falso.

## 0.4.0
- Creative Intelligence: seleção persistente dos modelos Director e Vision, listagem e teste de conexão.
- Análise multimodal de até 24 quadros com consentimento, relatório visual e roteiro baseado nas observações.
- Fallback explícito para análise por metadados ou plano local, sem fingir análise visual.
- Compatibilidade com projetos existentes e revisão pelo Creative Director.

## 0.3.1
- Sound & Text Studio: biblioteca WAV dos ZIPs locais, audição, eventos temporizados e volume.
- Renderização real de textos por cena com fade, lower thirds e escolha de cor.
- Compatibilidade com pacotes de edição de estrutura plana ou aninhada.
- Nenhum script, fonte ou modelo comercial redistribuído ou executado.

## 0.3.0
- Creative Director: storyboard com quadros reais extraídos dos cortes, ajuste manual de ordem e tempo, intenção e texto sugerido por cena.
- Exportação de briefing e plano para edição externa; revisões preservadas no volume.
- Identificação e arquivamento privado de EDIT IA PRO sem executar ou redistribuir seu código.
- Diagnóstico de configuração de IA sem exibir credenciais.

## 0.2.0
- Motion & Brand Studio: marcas, logotipo PNG, cor e subtítulo.
- Arquivo de kits ZIP e presets declarativos seguros.
- Geração de composições HyperFrames com abertura GSAP, fila e worker CLI separado.
- Download do projeto e retorno do MP4 renderizado.
- Renderização HyperFrames ainda requer validação no servidor.

## 0.1.0
- Primeira implementação do fluxo de criação, roteiro, prévia e exportação com FFmpeg.
- Instalação Docker Compose e dashboard CENA em português.
