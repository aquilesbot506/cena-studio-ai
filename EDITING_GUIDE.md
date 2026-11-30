# Diretrizes de edição CENA

Fonte: skill **editor-video (EDIT IA PRO)** instalada no Mac do usuário (`~/EDIT-IA-PRO/editor-video`) e o projeto que
gerou a referência aprovada (`~/EDIT-IA-PRO/bastidores-camara-2/reel-cena`, cópia parcial em
`motion-library/reel-cena-referencia/`). A skill foi escrita para vídeos falados; aqui ficam as regras que valem para
filmagens de evento (sem fala) e onde cada uma vive no app. As regras compactas entram no prompt do Director por
`guide.prompt_rules()`.

## Regras

| # | Regra (da skill) | Como vale para a CENA | Onde no app | Situação |
|---|---|---|---|---|
| 1 | Direção por blocos: conclusão, olho, mudança, o que continua | blocos por ideia: gancho, antes, montagem, valorização técnica, virada, drop, assinatura | prompt do Director (`guide.py`) | feito |
| 2 | Algo muda na tela a cada 2–4 s; 3 primeiros segundos com imagem forte e texto | cortes na batida; gancho com o resultado | prompt + beat sync (`music.py`) | feito (prompt); checagem automática de "trecho parado > 4 s" pendente |
| 3 | Uma ideia por vez; transição decorativa não entra | corte seco por padrão; transição só com motivo | gramática (`creative_engine.py`) + prompt | feito |
| 4 | Fidelidade: nada inventado | capítulos e textos só com o que o Vision viu | prompt + Story Planner | feito (prompt); validação no Story Studio pendente |
| 5 | Texto por papéis, entra no tempo, 2–3 letterings/min, nunca sobre rosto | principal/apoio/chamada; Anton/Bebas/Inter | prompt; tipografia CENA Reel | prompt feito; tipografia em construção (REEL.md) |
| 6 | Zona segura Reels x 140–940, y 230–1530 | todo texto essencial dentro | `guide.SAFE_ZONE` | layout pendente de aplicar no CENA Reel |
| 7 | Resultado parado ≥ 1,5 s | painel aceso / palco pronto | prompt | feito (prompt) |
| 8 | Continuidade de fonte, cor e lado | idem | prompt + design system | feito (prompt) |
| 9 | Cor: preservar pele, LED e luz real; não uma estética só | LUT CENA (curva fílmica, magenta→carmim) + ajuste por grupo de take | look **CENA Filme** (`static/luts/cena.cube`) | LUT feita; ajuste por grupo de take pendente |
| 10 | Som casado com o movimento; trilha abaixo; som real vale | SFX no pico do movimento; som real do take | `sound.py` (SFX ligados às fronteiras) | parcial |
| 11 | Portão de qualidade: preto ≥ 0,1 s, -14 LUFS ±1,5 e pico < -1 dBTP, texto na zona segura | Reviewer | `sound.master_loudness` (todo render final em -14 LUFS) + `auto.qc` | loudness feito; preto: alerta existente; zona segura pendente |
| 12 | Amostra antes do todo (8–15 s) | prévia curta antes do vídeo inteiro | — | pendente (CENA Reel) |

## Estrutura de referência aprovada (Reel Bastidores, 37 s, 120 BPM)
gancho 0–2 s (resultado + BASTIDORES) · antes do show 2–8 s · montagem 8–16 s · contagem 16–18 s ·
drop 18–32 s (painel acende, LED · SOM · LUZ nos tempos, controle, tudo pronto) · assinatura 32–37 s.

## Kit de motion da referência
`motion-library/cena-kit/` (HyperFrames): impact-title, kinetic-type, mask-reveal, equipment-callout, outline-trace,
diagonal-wipe, scan-hud, countdown, beat-bars, lower-third, depth-type, end-signature; estilo `styles/cena.css`
(preto #080808, vermelho #E50914, branco, cinza #909090; textos entre x 90–930 e y 240–1560).
Rastreio (callout preso ao equipamento), homografia (moldura presa ao telão) e rotoscopia (texto atrás da equipe)
foram feitos à mão na referência; no app ficam para a v0.8 (VFX).
