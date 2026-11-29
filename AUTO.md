# Automatic Creative Editing — v0.5.0

No painel principal, envie as filmagens, escreva a direção criativa, escolha formato, duração, **modo de produção** e **identidade visual**, e clique em **▶ Criar vídeo automaticamente**. Projetos existentes têm o botão **Criar automaticamente**. Cada agente aparece no cartão do projeto com estado real: ✓ concluído, ≈ alternativa local, – não aplicável, ✕ falha.

## Modos
| Modo | Uso | Ritmo de corte | Cor padrão | Textos |
|---|---|---|---|---|
| CENA Cinematic | aftermovies, shows, festivais, estruturas, equipamentos, bastidores, corporativo | 1,6–3,2 s | Cinematic Contrast | mínimos |
| CENA Commercial | anúncios, vídeos falados, institucional, campanhas | 2,5–4,5 s | Natural | lower third |
| CENA Social | reels, stories, posts, teasers | 0,9–2,0 s | Cinematic Contrast | impacto, centrais |

## Agentes (implementados)
| Agente | Entradas | Saída | Sem IA |
|---|---|---|---|
| Director | modo, briefing, formato, duração, título/CTA | brief de produção | — |
| Vision | até 24 quadros | brilho/contraste medidos; descrição, nota, luz, enquadramento e uso (IA, com consentimento) | só métricas técnicas; não reconhece objetos |
| Script | brief + observações | título e roteiro | roteiro-modelo local |
| Editor | brief, observações, métricas | cortes (arquivo, início, duração, intenção, texto) | ranking por exposição/contraste; completa a duração com trechos não usados |
| Colorist | métricas medidas, modo | look FFmpeg | sempre local |
| Branding | marca cadastrada | cor de destaque, logo | identidade CENA padrão |
| Motion | textos dos cortes, título, CTA | textos animados com fade; abertura HyperFrames na fila quando há marca | — |
| Sound | kits ZIP importados | até 12 efeitos de transição (WAVs em `assets/sfx/` com nomes como whoosh, hit, impact, riser) | — |
| Render | plano final | prévia 50% ou exportação 1080p | — |
| Reviewer | arquivo renderizado | duração, resolução, áudio, trechos pretos (blackdetect), nível e pico de áudio | — |

Modelos: Director/Script/Editor usam o modelo **Director**; Vision usa o modelo **Vision** (configuráveis em /intelligence, via OmniRoute).

## Revisão
Depois da prévia, use **Revisar** (Creative Director) para mudar cortes, tempos e textos; Sound & Text para ajustar efeitos; depois **Exportar MP4**. O plano anterior fica no histórico.

## Limites honestos
- A análise visual é amostral (quadros estáticos). Sem IA Vision não há reconhecimento de equipamentos.
- Não há ainda VFX, máscaras, tracking, legendas por palavra nem timeline multicamadas (roadmap 0.7–0.8).
- A abertura HyperFrames depende do worker (veja OPERATIONS.md).
