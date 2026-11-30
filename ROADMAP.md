# Roadmap CENA Studio AI

Ordem atual (a partir de 0.4.x; revisada com o arquiteto):
- 0.4.1 — Estabilidade, diagnóstico e infraestrutura (implementado; validação no servidor pendente).
- 0.5.0 — Automatic Creative Editing (implementado; validação no servidor pendente). Próximos incrementos: CENA VFX, Reviewer por IA, legendas sincronizadas por transcrição, trilha automática, workers externos.
- 0.5.1 — Production Stability (implementado).
- 0.6.0 — Creative Engine + nova interface (implementado; antecipado a pedido do usuário: análise de batidas da 0.5.2 incluída).
- 0.6.1 — Direção audiovisual: funções narrativas, análise de movimento de câmera por plano, equalização de exposição, câmera lenta por fps, confiança do BPM, manifesto de renderização em quadros, montagem em blocos (implementado).
- 0.6.2 — Music Intelligence completa: frases musicais, drops e pausas; escolha do trecho da trilha; ducking sob falas.
- 0.6.3 — Reference Studio (antecipado pelo arquiteto): vídeo de referência → perfil de edição reutilizável (duração de planos, ritmo, enquadramentos, paleta, transições, densidade de texto), sem copiar o conteúdo da referência.
- 0.6.4 — Color matching entre câmeras e sound design avançado.
- 0.5.3 — Speech Intelligence & Captions (whisper.cpp sem AVX ou Faster-Whisper existente; benchmark antes).
- 0.7.0 — Professional Timeline.
- 0.8.0 — VFX Studio (máscaras, tracking).
- 0.9.0 — Redesign profissional e otimização.
- 1.0.0 — Primeira versão estável completa.

Histórico do planejamento anterior:

## 0.1 — Core
- Dashboard, autenticação de administrador, uploads, armazenamento persistente.
- Planejamento local ou por API compatível OpenAI.
- Cortes, presets de cor, título básico, trilha opcional, prévia e MP4.

## 0.2 — Motion & Brand Studio (implementado, teste no servidor pendente)
- Biblioteca de marcas e kits ZIP, composição de abertura, fila e worker CLI.

## 0.3 — Creative AI
- Metadados e thumbnails, detecção de cenas, visão multimodal opcional com consentimento.
- Roteiros, storyboard e revisão do plano antes da renderização.
- Edição de propriedades do projeto e histórico de versões.

## 0.4 — HyperFrames avançado
- Validar CLI e versão instalada; criar adaptador de renderização isolado.
- Importação validada de kits, logos, fontes e LUTs.
- Composições parametrizadas, motion graphics e transições.
- Não executar código arbitrário de IA no host.

## 0.5 — Editor
- Timeline multitrack, áudio, recorte, revisão por prompt, templates de campanha.
- Exportações múltiplas para redes sociais e posts estáticos.

## 0.6 — Advanced
- Workers Windows/macOS/Linux, capacidade GPU/CPU, autenticação de workers.
- VFX, máscaras, tracking, filas duráveis, cancelamento e monitoramento.

## 0.3.0 — Creative Director
- Storyboard com frames dos cortes e revisão manual com histórico.
- Handoff de briefing para edição externa (EDIT IA PRO local/licenciado ou outro editor).
- Próximo: análise multimodal real, transcrição e sincronização por palavra; ainda não implementadas.
