# CENA Reel — especificação (v0.6.2)

Modo novo, independente de Cinematic / Social / Commercial, pedido pelo usuário em 2026-11-30 a partir de uma
referência própria ("CENA REEL bastidores", 37 s, 1080x1920). Arquitetura aprovada pelo ChatGPT (arquiteto).

## O que a referência faz (análise quadro a quadro)
- ~18 cortes em 37 s (≈2 s por plano, rajada rápida na contagem), -14,7 LUFS (Reels).
- Roteiro em atos (estrutura `backstage_rewind`):
  1. Gancho com o resultado: **BASTIDORES** (sobretítulo "CENA · PRODUÇÕES", fio vermelho, "LED · SOM · LUZ").
  2. **◀◀ REBOBINANDO -02:14** (HUD de rebobinar, linhas finas) → **ANTES do SHOW** (palavra de destaque em vermelho).
  3. Capítulos numerados em lower third: `01 / ESTRUTURA` **PAINEL SUSPENSO** "treliça e içamento";
     `02 / PAINEL DE LED` **MÓDULO A MÓDULO** "encaixe e conexão"; `03 / CONTROLE` **OPERAÇÃO TÉCNICA** "imagem · som · luz".
     Palavra gigante (ex.: **LED**) entra no plano (na referência, atrás da pessoa — segmentação fica para a v0.8).
  4. **TUDO PRONTO?** → contagem rápida → **SHOW ON** com HUD "SINAL OK ▮▮▮▮ 100%".
  5. Recapitulação **LED / LUZ / SOM** com subtítulos ("iluminação cenográfica", "sonorização ao vivo").
  6. **TUDO PRONTO.** "o show começa nos bastidores" → revelação da logo em anel vermelho com linha de varredura →
     CENA + "LED · SOM · LUZ" + "CENA PRODUÇÕES".
- Tipografia: palavras gigantes condensadas pesadas (Anton), capítulos (Bebas Neue), informativos (Inter) com
  espaçamento largo; vermelho CENA só em detalhes (fio, palavra de destaque, número do capítulo).
- HUD: barras vermelhas em blocos reagindo à música (rodapé), fios finos.
- Cor por ato: vermelho/magenta na montagem; azul/ciano quando a luz entra; pretos profundos, vinheta.

## Arquitetura aprovada
- **Story Planner**: estruturas `backstage_rewind` (primeira), `equipment_showcase`, `aftermovie`, `corporate_reel`,
  `before_after`, `technical_story`. A IA escolhe pela filmagem (Vision) e **não inventa capítulo sem filmagem**.
- **Story Studio** (revisão pelo usuário antes do render): estados
  `story_draft → awaiting_approval → story_approved → render_queued → rendering → reviewing → done`;
  aprovação ligada ao hash da revisão do roteiro; não ocupa o gate de render.
- **Render Manifest v2**: `schema: 2`, camadas gráficas (`layers`: type, template, texto, fonte, start_frame,
  end_frame, z_index) além da timeline; registra a revisão aprovada do Story.
- **Render híbrido**: FFmpeg compõe tudo (cortes, cor, tipografia animada, barras de áudio, mix, loudness).
  Texto rasterizado uma vez (Pillow/FreeType: tracking, alinhamento) em PNG com alfa e animado no FFmpeg.
  HyperFrames vira "fábrica" de assets reutilizáveis (brand_ring, HUD complexo), pré-renderizados — nunca o vídeo inteiro
  (1,9 quadro/s ≈ 10 min por 37 s). Testar alfa real (PNG seq / ProRes 4444) antes de decidir o formato.
- **CENA Motion Library** (`motion-library/manifest.json`): impact_title, chapter_lower_third, rewind_hud, countdown,
  show_on, signal_hud, audio_bars, scanline, brand_ring, equipment_label — cada um com duração, âncoras,
  resolução, fps, parâmetros e versão.
- Fontes OFL (Anton, Bebas Neue) com os avisos de licença preservados.
- Loudness final -14 LUFS no modo Reel.

## Ordem de implementação
1. Fontes + rasterizador tipográfico + `impact_title` e `chapter_lower_third` (FFmpeg).
2. Protótipo de render Reel com roteiro escrito à mão sobre filmagem real (projeto "Bastidores Evento") → mostrar ao usuário.
3. audio_bars, rewind_hud, countdown/show_on, cor por ato, end card com brand_ring.
4. Story Planner (IA + Vision) e Manifest v2.
5. Story Studio (revisão/aprovação) e integração no fluxo automático.
