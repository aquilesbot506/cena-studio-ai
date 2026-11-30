# REVIEW — Reel CENA Bastidores (Câmara Santa Bárbara)

Saída: `renders/CENA-REEL-bastidores.mp4` — 1080×1920, 30 fps, 37 s, H.264/AAC, SDR Rec.709.
Projeto gerado por `ferramentas/montar.py` (cortes, cenas, áudio) e `ferramentas/sons.py` (desenho de som). Para mudar algo, edite os scripts e rode de novo; não edite `index.html` à mão.

## Estrutura (120 BPM, cada corte num tempo da trilha)
| Tempo | Bloco | Motions do kit usados/adaptados |
|---|---|---|
| 0–2 | Gancho: painel aceso + "BASTIDORES", glitch RGB, rebobinada (clipe invertido) | impact-title, scan-hud (variação) |
| 2–8 | Antes do show: galpão vazio, içamento, cases CENA | kinetic-type + mask-reveal, lower-third, equipment-callout **rastreado no logo do case** |
| 8–16 | Montagem: equipe, módulos em câmera lenta (120 fps), fileira de painéis | kinetic-type, lower-third, outline-trace **rastreado no módulo**, depth-type **com oclusão real (rotoscopia da equipe)** |
| 16–18 | Contagem 3·2·1 nos tons da trilha, "3" atrás do operador (oclusão) | countdown, beat-bars |
| 18–32 | Drop: telão acende com moldura/grade/varredura **presas ao telão por homografia**, LED·SOM·LUZ nos tempos, controle, callout **rastreado no notebook** (Art-Net · Lumikit, dito na fala da equipe), LUZ, SOM, "Tudo pronto" | scan-hud, diagonal-wipe (2x sobre a troca de take), impact-title, equipment-callout, beat-bars |
| 32–37 | Assinatura com a **logomarca oficial** (Marketing/Logo/PNG/Logomarca-Cena_BR.png), anel no ponto vermelho, reflexo, LED·SOM·LUZ | end-signature |

## Cor
Conversão HLG/BT.2020 → Rec.709 e LUT própria (`assets/luts/cena.cube`: curva fílmica, preto levantado sem esmagar, magenta → carmim), com ajustes por grupo de take em `ferramentas/fazer_clips.py`: galpão de dia (frio neutro), LED rosa (segura magenta, halation no painel), salão azul (profundidade), operador (pele preservada). Grão, vinheta leve e halation no ffmpeg.

## Som
Trilha original sintetizada (`ferramentas/trilha_reel.py`, Ré menor, 120 BPM): impacto no frame 0, drone na intro, build com bumbo a partir de 8 s, tons da contagem em 16,5/17/17,5, drop em 18 s, impacto da logo em 32 s. 56 eventos de som: som real de cada take (montagem, correntes, ambiente) + whooshes nos chicotes, glitch, rebobinada, impactos e estalos nas palavras.

## O que foi medido x só olhado
- `hyperframes check`: sem erros. Avisos mantidos: mídia aninhada com tempo local (intencional), "LED · SOM · LUZ" do gancho fica 0,86 s (é texto de apoio; o título é BASTIDORES), contêineres de zoom que passam da borda (é o push-in).
- Quadros revistos em 26 pontos + reconferência das correções. O som foi medido pelo check, **não ouvido**.
- Rastreios conferidos em quadros de depuração (`rastreio/dbg`, `analise/old_tracks.jpg`).

## Ponto mais fraco / com mais tempo
- O "LED" atrás da equipe (13,5–16 s) fica bem coberto pelas pessoas; leitura parcial é proposital, mas um enquadramento com mais céu deixaria mais legível.
- Referência do YouTube (NJMmqCbkMcI) não foi baixada aqui: a linguagem veio da análise feita no filme anterior (mesma referência, vista por quadros) — cortes no tempo, preto profundo, vermelho como única cor de acento, tipografia condensada.
- Fonte: League Gothic / Montserrat / Space Mono (embutidas). Trocar pela fonte licenciada da marca se houver.
