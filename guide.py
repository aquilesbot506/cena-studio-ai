"""CENA editing guidelines (from the editor-video / EDIT IA PRO skill, adapted to event footage without speech).

`prompt_rules()` is appended to the Director instruction so every AI plan is written by these rules; the same
numbers drive the engine (safe zone, rhythm) and the Reviewer (loudness). Full text and status: EDITING_GUIDE.md."""

SAFE_ZONE = (140, 230, 940, 1530)   # x0, y0, x1, y1 on 1080x1920 (Reels): essential text stays inside
TARGET_LUFS, LUFS_MARGIN, TRUE_PEAK = -14.0, 1.5, -1.0
CHANGE_EVERY = (2.0, 4.0)           # something changes on screen every 2-4 s in Reels
HOLD_RESULT = 1.5                   # a revealed result stays still at least this long

RULES = [
    "DIREÇÃO POR BLOCOS: divida o filme por ideia (gancho, antes/contexto, montagem/processo, valorização técnica, virada, "
    "clímax/drop, assinatura). Em cada bloco decida a conclusão (o que o público entende), o olho (o que ele segue: pessoa, "
    "objeto, ação ou palavra), a mudança visível (só se a ideia pedir) e o fio que continua para o bloco seguinte.",
    "RITMO: alguma coisa muda na tela a cada 2 a 4 s; cortes no tempo da música; nos 3 primeiros segundos já existem a imagem "
    "mais forte e um texto.",
    "UMA IDEIA POR VEZ: inserção sem função não entra; transição decorativa não entra — corte seco quando a passagem não "
    "acrescenta sentido; se duas coisas disputam o olho, a mais fraca sai.",
    "FIDELIDADE: nenhum número, nome, equipamento, especificação ou resultado que não esteja nas observações das filmagens. "
    "Faltou material, não invente: use o que existe.",
    "TEXTO: frases curtas com papel claro (principal grande, apoio pequeno, chamada); a palavra forte em destaque; entra no tempo "
    "da batida e fica o tempo de ser lido; no máximo 2 ou 3 letterings de impacto por minuto; nunca sobre rostos.",
    "RESULTADO QUE DÁ PARA OLHAR: quando o filme revela o resultado (painel aceso, palco pronto, salão montado), o plano fica "
    "parado pelo menos 1,5 s.",
    "CONTINUIDADE: mesma fonte, mesmas cores e mesmos lados do começo ao fim; cada elemento sai antes do próximo bloco.",
    "COR: preserve pele, LEDs e luz real; preto profundo e o vermelho CENA como único acento; não aplique a mesma estética a "
    "todos os planos.",
    "SOM: cada animação tem seu som com o pico no quadro do movimento; sem animação, poucos efeitos; o som real do plano "
    "(montagem, correntes, ambiente) vale como efeito.",
]

REFERENCE_STRUCTURE = ("Estrutura aprovada pelo cliente (Reel Bastidores, 37 s, 120 BPM, um corte por tempo): gancho 0–2 s "
                       "(resultado + título BASTIDORES), antes do show 2–8 s (galpão vazio, içamento, cases), montagem 8–16 s "
                       "(equipe, módulos, detalhes), contagem 16–18 s, drop 18–32 s (painel acende, LED · SOM · LUZ nos tempos, "
                       "controle, tudo pronto), assinatura 32–37 s. Adapte as proporções à duração pedida.")


def prompt_rules(mode_key=None):
    """Compact rules for the Director system prompt (kept under ~2.5k characters)."""
    text = "DIRETRIZES DE EDIÇÃO CENA: " + " ".join(f"({i}) {r}" for i, r in enumerate(RULES, 1))
    if mode_key in (None, "cinematic", "social", "reel"):
        text += " " + REFERENCE_STRUCTURE
    return text
