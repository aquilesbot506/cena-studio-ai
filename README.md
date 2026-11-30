# CENA Studio AI — v0.5.1

Estúdio audiovisual self-hosted. Primeira versão funcional do fluxo de montagem automática, com dashboard em português, persistência em volume Docker e renderização local com FFmpeg.

## Instalação

Requisitos: Docker Engine e Docker Compose v2, Git, arquitetura x86-64 e espaço em disco para vídeos. Clone o repositório, copie .env.example para .env e defina uma senha forte de pelo menos 12 caracteres.

    git clone https://github.com/aquilesbot506/cena-studio-ai.git
    cd cena-studio-ai
    cp .env.example .env
    chmod 600 .env
    nano .env
    docker compose up -d --build
    docker compose logs -f studio

A porta padrão 13100 é vinculada ao localhost. Acesse com um túnel SSH:

    ssh -L 13100:127.0.0.1:13100 usuario@servidor

Abra http://localhost:13100 no navegador. Para acesso via Tailscale HTTPS, consulte a configuração existente de Tailscale Serve e utilize uma rota/porta livre; não sobrescreva as rotas existentes. Não exponha Basic Auth por HTTP público.

## Fluxo

1. Crie um projeto e envie os vídeos, e opcionalmente uma música de que tenha direitos de uso.
2. Escolha estilo, tema, formato, duração e tratamento de cor.
3. Gere o roteiro/plano de edição.
4. Gere a prévia e assista no navegador.
5. Exporte o MP4 em 1080p (lado curto de 1080, salvo 4:5 e 1:1), H.264/AAC, 30 FPS.

O modo local alterna trechos dos clipes conforme o ritmo do preset; não reconhece conteúdo visual. A IA opcional utiliza uma API compatível com OpenAI para produzir roteiro e plano de cortes a partir do briefing e metadados; não analisa imagens. Se a IA falhar, o painel informa o fallback local. Duração final pode ser menor se os clipes forem insuficientes. Estilos mudam o ritmo no modo local; não são todos efeitos completos.

## OmniRoute / IA

No .env, configure AI_BASE_URL (URL base real incluindo /v1 se aplicável), AI_API_KEY e AI_MODEL (identificador válido). Se o OmniRoute estiver no host e escutar numa interface acessível ao container, use host.docker.internal com a porta real. Não use localhost para acessar outro serviço de dentro do container. Reinicie com docker compose up -d. Marque o uso de IA no formulário somente se desejar enviar briefing e metadados ao provedor. Nenhum frame ou vídeo é enviado pelo aplicativo nesta versão.

## Atualização

    git pull --ff-only
    docker compose up -d --build
    docker compose ps

O volume studio_data preserva os projetos. Faça backup do volume antes de atualizações. Nunca execute docker compose down -v se quiser preservar os dados. O limite inicial é de 2 CPUs e 3 GB de RAM para reduzir impacto em outros serviços; ajuste após testes. Renderiza um projeto por vez. O progresso reflete etapas e segmentos concluídos, não frames. Tarefas interrompidas podem ser executadas novamente.

## Escopo e limites

Esta versão é um MVP, não substitui um editor profissional. Motion & Brand Studio oferece marcas com PNG, biblioteca ZIP e composições HyperFrames de abertura sobre a montagem FFmpeg. O worker externo é opcional; siga MOTION.md. Kits legados são arquivados, não executados. Análise visual, VFX, tracking e timeline editável continuam no roadmap. Não inclui o logotipo original da CENA. A instalação Docker e a renderização precisam ser validadas no servidor real antes de uso em produção. Use em ambiente privado e com acesso HTTPS ou túnel SSH.

Nenhuma credencial, arquivo de cliente ou kit privado deve ser enviado ao GitHub.

## Motion Studio

Veja [MOTION.md](MOTION.md) para configurar o worker, cadastrar marcas e importar kits declarativos. A interface está em /studio. O worker não é iniciado automaticamente pelo Docker.

## Creative Director

Veja [CREATIVE.md](CREATIVE.md). A página /creative permite revisar cortes, gerar quadros do storyboard, editar a montagem e exportar um briefing para edição externa. EDIT IA PRO é um pacote licenciado separado, não incluído no repositório.

## Sound & Text Studio

Importe seus ZIPs licenciados em Motion & Brand Studio. Abra /sound para ouvir efeitos WAV, selecionar até 12 eventos com tempo e volume e ativar textos por cena. O FFmpeg mistura os efeitos sobre a trilha e renderiza os textos do Creative Director. Veja SOUND.md. Nenhum recurso do pacote é publicado no GitHub.

## Creative Intelligence

Abra /intelligence para configurar modelos de direção e visão, testar o OmniRoute e gerar um plano a partir de quadros reais. A URL e a chave continuam no .env. O envio de imagens é opcional e exige autorização por tarefa. Veja INTELLIGENCE.md.

## Criação automática

O botão **Criar vídeo automaticamente** executa os agentes CENA (Director, Vision, Script, Editor, Colorist, Branding, Motion, Sound, Reviewer) nos modos Cinematic, Commercial e Social. Veja [AUTO.md](AUTO.md).

## Sistema e operação

A página /system mostra o diagnóstico do servidor. Para tornar permanente a conexão com o OmniRoute, ativar o worker HyperFrames via systemd e rodar os testes automatizados, veja [OPERATIONS.md](OPERATIONS.md).
