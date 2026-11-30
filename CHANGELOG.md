# Changelog

## 0.6.0 — Creative Engine e nova interface
- CENA Creative Engine: cada corte recebe tratamento — movimento de câmera (aproximação, afastamento, panorâmicas, impacto), transição para o próximo (dissolve, fusão no preto, flash branco, íris, zoom, deslizes…), câmera lenta real quando a filmagem tem 48 fps ou mais, e texto cinético (sobe, desliza, pop) em Inter. Acabamento por modo (letterbox, vinheta, grão) e cartela final com logo/nome da marca e chamada.
- CENA Music: análise de andamento e batidas da trilha (Python puro, sem AVX); o Editor corta na batida e as transições grandes caem nos pontos fortes. Trilha com fade e limitador.
- O Director propõe conceito, gancho e tratamento por corte (vocabulário validado); sem IA, cada modo tem sua própria gramática visual, sem repetir movimentos em sequência.
- Novos looks: Neon Night (palco/LED à noite) e Teal & Orange.
- Interface redesenhada: design system único (grafite, vermelho CENA como luz de "ao vivo", Inter servida pelo próprio servidor), navegação lateral, status vivo da fila/worker/IA, compositor "Novo vídeo" em etapas com modos e formatos visuais, galeria com pôsteres, página do projeto com player, tira de montagem (miniatura por corte, transições, batidas, cursor sincronizado) e o relatório de cada agente. Demais estúdios migrados para o mesmo shell.

## 0.5.1 — Production Stability
- Fila persistente em SQLite (WAL): tarefas enfileiradas sobrevivem a reinícios; a que estava em execução é retomada uma vez e só então marcada como falha. Testado com SIGKILL no meio de uma exportação (tests/restart_test.py).
- Reserva do worker com token de fencing (lease_token, lease_until): heartbeat, resultado e erro exigem a reserva vigente; reservas vencidas são encerradas e liberam o processador.
- HyperFrames renderiza só a janela da abertura (4 s) em vez do vídeo inteiro; o FFmpeg junta a abertura ao restante na fila de renderização. Na prática: de ~8 min para segundos de HyperFrames + uma passada FFmpeg.
- Cortes finais nunca mais curtos que o mínimo do modo (CTA legível); sem texto de cena sob a abertura HyperFrames.
- Manifesto de entrega: o botão principal baixa/exibe o vídeo final aprovado (com abertura); a versão FFmpeg segue disponível em ?raw=1. Reviewer roda sobre o arquivo final. Nova versão FFmpeg aposenta a entrega anterior; abertura feita sobre versão desatualizada não é publicada.
- Título duplicado eliminado: se a base tem o título básico, o Studio re-renderiza sem ele e enfileira a abertura em seguida.
- Credencial exclusiva do worker (token gerado dentro do container, guardado só como hash, válido apenas nos endpoints do worker); o instalador a configura sem exibi-la e a senha administrativa deixa de ficar no servidor.
- Cancelamento seguro: botão Cancelar nos projetos em processamento (fila e FFmpeg em execução, descartando só temporários) e nas aberturas em execução (reserva revogada; o worker encerra o HyperFrames e o Chrome no próximo heartbeat).
- Terceira auditoria do arquiteto (5 P0) aplicada antes do merge: worker da fila só inicia depois de todas as extensões e contextos (um auto recuperado falhava com AUTO_CTX indefinido); reconciliação no início entre fila SQLite e project.json (finalização órfã é reenfileirada, projeto sem tarefa recebe erro explícito); o próprio Studio encerra FFmpeg órfãos ao iniciar; cancelar abertura em execução passa por "cancelling" e mantém a CPU reservada até o worker confirmar a parada; todo subprocesso de processamento (inclusive Reviewer e junção) passa pelo executor cancelável, com verificação entre etapas, na espera do gate e antes de publicar; limpeza só com reserva exclusiva de manutenção; abertura manual é preparada na fila FFmpeg (não no request); bundle exige a reserva para a credencial do worker; falha na junção encerra o job; manifesto com run_id e plan_sha; CTA legível mesmo sem espaço no corte anterior; limpeza atualiza indicadores de candidato.
- Ajustes finais do parecer de merge: reconciliação e cancelamento também do estado "preparing" da abertura (A01); executor fecha a janela entre check() e registro do processo e ordena cancelamento × publicação numa seção crítica única (A02).
- Limpeza segura em /system: prévia do que será removido e botão; só arquivos gerados sem referência (aberturas antigas, storyboards anteriores, temporários, candidatos reprovados após 7 dias).
- Reviewer separa Falha (bloqueia) de Alerta (informativo); tolerância de duração configurável (QC_MIN_DURATION_RATIO); relatório Vision identificado por execução e limpo quando não há análise; contagem real de quadros amostrados; edição manual também substitui uma execução automática pendente.

## 0.5.0
- Automatic Creative Editing: botão "Criar vídeo automaticamente" e "Criar automaticamente" por projeto.
- Pipeline de agentes CENA Director, Vision, Script, Editor, Colorist, Branding, Motion, Sound, Render e Reviewer, com estado, resumo e saída estruturada por etapa, persistidos no projeto.
- Modos CENA Cinematic, Commercial e Social com ritmo, cor, estilo de texto, densidade de efeitos e motion próprios.
- Vision mede brilho e contraste reais de cada quadro; descrição por IA apenas com consentimento.
- Editor local por ranking técnico e preenchimento de duração com trechos não usados; complementa planos curtos da IA.
- Colorist escolhe look a partir das métricas medidas; Sound escolhe efeitos de transição dos kits licenciados; Branding aplica cor da marca; abertura HyperFrames enfileirada automaticamente quando há marca.
- Reviewer: controle de qualidade do arquivo renderizado (duração, resolução, áudio, trechos pretos, nível e pico).
- Título de abertura e chamada final opcionais. Link Revisar abre o projeto no Creative Director.
- Segunda revisão do arquiteto: execução substituída cancela a abertura enfileirada antiga e a nova entra na fila (ou termina como partial); worker renova o CSRF e repete uma vez após 403 (reinício do Studio durante o job), reenviando o arquivo; heartbeat durante todo o job; lease único compartilhado; instalador grava a senha em base64 (qualquer caractere). Teste ponta a ponta do worker real por HTTP com troca de CSRF no meio do job.
- Auditoria de código do arquiteto (ChatGPT) aplicada antes da homologação:
  - Reserva exclusiva de renderização (gate.py) com verificação e reserva sob o mesmo lock: FFmpeg e HyperFrames nunca simultâneos, um único worker Motion por vez, lease de 65 min (> timeout de 60 min do subprocesso) renovado por heartbeat.
  - Consentimento explícito separado para IA textual (roteiro/cortes) e para envio de quadros; sem consentimento, nenhuma chamada ao gateway.
  - Renderização em arquivo candidato: só substitui a prévia/exportação após aprovação do Reviewer; reprovado fica disponível para diagnóstico e a versão anterior é mantida.
  - Reviewer: verifica decodificação completa (returncode), codec, congelamentos e duração contra o pedido.
  - Estados finais da criação automática: awaiting_motion, done, partial, motion_failed, rejected, superseded.
  - `_after_render` deixou de ser aceito pela API pública; worker com allowlist de ambiente e heartbeat durante a renderização; resultado Motion exige áudio e decodificação íntegra; host do gateway via urlsplit; Vision deduplica IDs; cache com versão do prompt; validação de tipos no modo; versão do worker centralizada.
  - Preset Low Light Recovery para material escuro (em validação com filmagens reais); abertura com um único responsável (HyperFrames, título ou sobreposição FFmpeg).
  - Teste multimodal com cores e posições aleatórias e correspondência exata.
  - Unidade systemd com UMask, KillMode, TimeoutStopSec e NoNewPrivileges.
  - 20+ novos testes (concorrência com dois jobs e quatro workers, consentimento, Reviewer reprovando, Motion sem áudio, duração insuficiente).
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
