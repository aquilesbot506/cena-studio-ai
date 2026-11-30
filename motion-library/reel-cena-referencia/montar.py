"""Gera o Reel CENA (1080x1920, 37 s): index.html (cortes, câmera, transições, áudio) + 6 cenas de motion.
Rodar com o Python da skill (numpy): uv run --directory ~/.claude/skills/editor-video python ferramentas/montar.py"""
import json, os, sys
P = "/Users/apple/EDIT-IA-PRO/bastidores-camara-2/reel-cena/"
sys.path.insert(0, P + "ferramentas")
from matriz import homografia
W, H, TOTAL, FPS = 1080, 1920, 37.0, 30
r = lambda x: round(x, 3)
RED = "#E50914"

# ---------------------------------------------------------------- plano de cortes
# id, clip, inicio no reel, duração, media-start, entrada, zoom (de, para)
SHOTS = [
    ("s01", "a9490", 0.0, 1.0, 1.0, "none", (1.16, 1.05)),
    ("s02", "r9492", 1.0, 1.0, 0.0, "glitch", (1.05, 1.0)),
    ("s03", "a9487", 2.0, 2.0, 0.0, "flash", (1.0, 1.07)),
    ("s04", "b9487", 4.0, 2.0, 2.5, "whiph", (1.06, 1.0)),
    ("s05", "b9488", 6.0, 2.0, 2.0, "whipv", (1.0, 1.0)),
    ("s06", "a9488", 8.0, 1.5, 1.5, "zoom", (1.0, 1.08)),
    ("s07", "a9491", 9.5, 2.0, 2.5, "whiph", (1.0, 1.07)),
    ("s08", "s9493", 11.5, 2.0, 8.0, "zoom", (1.0, 1.0)),
    ("s09", "c9491", 13.5, 2.5, 5.0, "whipv", (1.0, 1.0)),
    ("s10", "b9495", 16.0, 1.0, 4.0, "cut", (1.0, 1.0)),
    ("s11", "b9491", 17.0, 0.5, 1.5, "cut", (1.12, 1.2)),
    ("s12", "a9495", 17.5, 0.5, 7.0, "cut", (1.1, 1.22)),
    ("s13", "h9492", 18.0, 1.9, 3.6, "slam", (1.0, 1.0)),
    ("s14", "a9490", 19.9, 2.1, 2.0, "diag", (1.0, 1.08)),
    ("s15", "a9504", 22.0, 2.0, 1.0, "whiph", (1.08, 1.0)),
    ("s16", "b9495", 24.0, 2.0, 11.5, "zoom", (1.0, 1.0)),
    ("s17", "w9502", 26.0, 2.0, 4.5, "diag", (1.0, 1.1)),
    ("s18", "a9504", 28.0, 2.0, 6.5, "whipv", (1.1, 1.0)),
    ("s19", "w9499", 30.0, 2.0, 0.5, "zoom", (1.0, 1.08)),
    ("s20", "w9502", 32.0, 5.0, 7.0, "flash", (1.12, 1.0)),
]

# ---------------------------------------------------------------- rastreio -> tl.set por quadro
def trk(name, alvo):
    return json.load(open(P + "rastreio/" + name + ".json"))[alvo]

def quad_at(tr, media_t):
    i = int(round((media_t - tr["de"]) * tr["fps"]))
    i = max(0, min(len(tr["q"]) - 1, i))
    return tr["q"][i]

def per_frame(local_t0, dur, media0, fn):
    out = []
    for k in range(int(round(dur * FPS)) + 1):
        tau = k / FPS
        out.append(fn(r(local_t0 + tau), media0 + tau))
    return out

def pin_sets(sel, tr, w, h, local_t0, dur, media0):
    return per_frame(local_t0, dur, media0,
                     lambda t, m: f'tl.set("{sel}",{{"--m":"{homografia(w, h, quad_at(tr, m))}"}},{t});')

# ---------------------------------------------------------------- estilos comuns das cenas
BASE_CSS = f"""
    #root {{ position:absolute; inset:0; overflow:hidden; color:#fff; font-family:"Montserrat",sans-serif; }}
    .full {{ position:absolute; left:0; top:0; width:{W}px; height:{H}px; }}
    .hero {{ position:absolute; left:0; width:{W}px; text-align:center; font-family:"League Gothic",sans-serif; text-transform:uppercase; line-height:.86; letter-spacing:.01em; }}
    .eyebrow {{ position:absolute; left:0; width:{W}px; text-align:center; font-weight:300; font-size:30px; letter-spacing:.5em; text-indent:.5em; text-transform:uppercase; }}
    .eyebrow b {{ color:#ff3b47; font-weight:600; }}
    .rule {{ position:absolute; height:6px; background:{RED}; box-shadow:0 0 18px rgba(229,9,20,.7); }}
    .mask {{ position:absolute; overflow:hidden; }}
    .scrim {{ position:absolute; left:0; width:{W}px; background:linear-gradient(180deg, rgba(8,8,8,0) 0%, rgba(8,8,8,.62) 45%, rgba(8,8,8,.62) 60%, rgba(8,8,8,0) 100%); }}
    .lt {{ position:absolute; left:120px; padding:20px 30px 22px 30px; border-left:8px solid {RED}; background:rgba(8,8,8,.78); }}
    .lt .n {{ font-family:"Space Mono",monospace; font-size:28px; color:{RED}; letter-spacing:.12em; }}
    .lt .t {{ font-family:"League Gothic",sans-serif; font-size:84px; line-height:.95; letter-spacing:.02em; text-transform:uppercase; }}
    .lt .s {{ font-weight:300; font-size:28px; letter-spacing:.32em; color:#d6d6da; text-transform:uppercase; }}
    .tag {{ position:absolute; padding:16px 24px; border-left:7px solid {RED}; background:rgba(8,8,8,.82); }}
    .tag .t {{ font-family:"League Gothic",sans-serif; font-size:64px; line-height:1; letter-spacing:.03em; text-transform:uppercase; }}
    .tag .s {{ font-weight:300; font-size:28px; letter-spacing:.3em; color:#d6d6da; text-transform:uppercase; }}
    .pin {{ position:absolute; left:0; top:0; transform-origin:0 0; transform:var(--m); }}
    .corner {{ position:absolute; width:22%; height:28%; border-color:{RED}; border-style:solid; border-width:0; filter:drop-shadow(0 0 8px rgba(229,9,20,.9)); }}
    .mono {{ font-family:"Space Mono",monospace; }}
"""

def corners(prefix, bw=7):
    return (f'<div class="corner {prefix}" style="left:0;top:0;border-left-width:{bw}px;border-top-width:{bw}px"></div>'
            f'<div class="corner {prefix}" style="right:0;top:0;border-right-width:{bw}px;border-top-width:{bw}px"></div>'
            f'<div class="corner {prefix}" style="right:0;bottom:0;border-right-width:{bw}px;border-bottom-width:{bw}px"></div>'
            f'<div class="corner {prefix}" style="left:0;bottom:0;border-left-width:{bw}px;border-bottom-width:{bw}px"></div>')

def scene(cid, dur, css, body, js):
    return f"""<template>
  <style>{BASE_CSS}{css}
  </style>
  <div id="root" data-composition-id="{cid}" data-width="{W}" data-height="{H}" data-duration="{dur}">
{body}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    {chr(10) + '    '.join(js)}
    window.__timelines["{cid}"] = tl;
  </script>
</template>
"""

def beat_bars(prefix, n, t0, t1, local0, top=1700):
    """barras rítmicas presas às batidas da trilha (120 BPM): sobem em cada tempo, maior no 1 do compasso"""
    body = f'<div id="{prefix}bars" class="clip" data-start="{r(t0 - local0)}" data-duration="{r(t1 - t0)}" data-layout-ignore>'
    for i in range(n):
        x = 120 + i * (768 / n)
        body += f'<div class="{prefix}b" id="{prefix}b{i}" style="position:absolute;left:{r(x)}px;top:{top}px;width:{r(768 / n - 8)}px;height:120px;background:{RED};transform-origin:50% 100%;opacity:.85"></div>'
    body += "</div>"
    js = []
    k = 0
    t = t0
    while t < t1 - 1e-6:
        for i in range(n):
            h = 0.25 + 0.75 * abs(((i * 37 + k * 53) % 17) / 17 - 0.3)
            if k % 4 == 0: h = min(1.0, h + 0.35)
            js.append(f'tl.fromTo("#{prefix}b{i}",{{scaleY:{r(h)}}},{{scaleY:0.08,duration:0.44,ease:"power2.out",immediateRender:false}},{r(t - local0)});')
        k += 1; t += 0.5
    js.insert(0, f'tl.set(".{prefix}b",{{scaleY:0.08}},0);')
    return body, js

# ================================================================= CENA 1: GANCHO 0-2
def c_gancho():
    css = """
    #g-hero { top:470px; font-size:250px; }
    #g-hero span { display:inline-block; }
    #g-r, #g-c { top:470px; font-size:250px; mix-blend-mode:screen; opacity:0; }
    #g-r { color:#ff1a2a; } #g-c { color:#18e0ff; }
    #g-eye { top:420px; }
    #g-rule { left:440px; top:720px; width:200px; }
    #g-sub { top:760px; font-size:30px; }
    #g-rew { position:absolute; left:120px; top:300px; font-size:34px; letter-spacing:.1em; }
    #g-tc { position:absolute; right:192px; top:300px; font-size:34px; letter-spacing:.06em; }
    .g-line { position:absolute; left:0; width:1080px; height:3px; background:rgba(255,255,255,.55); mix-blend-mode:screen; }
    #g-tint { background:rgba(10,40,80,.28); mix-blend-mode:multiply; }
    """
    body = """    <div id="g-title" class="clip" data-start="0" data-duration="1.0">
      <div class="scrim" style="top:330px;height:560px"></div>
      <div id="g-eye" class="eyebrow">CENA <b>·</b> PRODUÇÕES</div>
      <div id="g-r" class="hero" data-layout-ignore>BASTIDORES</div>
      <div id="g-c" class="hero" data-layout-ignore>BASTIDORES</div>
      <div id="g-hero" class="hero">BASTIDORES</div>
      <div id="g-rule" class="rule"></div>
      <div id="g-sub" class="eyebrow">LED <b>·</b> SOM <b>·</b> LUZ</div>
    </div>
    <div id="g-rewind" class="clip" data-start="1.0" data-duration="1.0">
      <div id="g-tint" class="full" data-layout-ignore></div>
      <div id="g-l1" class="g-line" style="top:520px" data-layout-ignore></div>
      <div id="g-l2" class="g-line" style="top:1180px" data-layout-ignore></div>
      <div id="g-rew" class="mono">&#9664;&#9664; REBOBINANDO</div>
      <div id="g-tc" class="mono">00:00</div>
    </div>"""
    js = [
        'tl.fromTo("#g-hero",{scale:1.12},{scale:1,duration:0.9,ease:"expo.out",immediateRender:true},0);',
        'tl.fromTo("#g-rule",{scaleX:0},{scaleX:1,duration:0.45,ease:"expo.out",immediateRender:true},0.1);',
        'tl.fromTo("#g-sub",{opacity:0,y:16},{opacity:1,y:0,duration:0.3,ease:"power2.out",immediateRender:true},0.05);',
        # glitch RGB no fim do gancho
        'tl.set("#g-r",{opacity:0.9,x:-22},0.82);tl.set("#g-c",{opacity:0.9,x:22},0.82);tl.set("#g-hero",{x:10,skewX:-8},0.82);',
        'tl.set("#g-r",{x:30},0.88);tl.set("#g-c",{x:-30},0.88);tl.set("#g-hero",{x:-14,skewX:6,opacity:0.6},0.88);',
        'tl.set("#g-r",{x:-12,opacity:0.7},0.94);tl.set("#g-c",{x:12,opacity:0.7},0.94);tl.set("#g-hero",{x:0,skewX:0,opacity:0.3},0.94);',
        # rebobinada
        'tl.fromTo("#g-l1",{y:-300},{y:900,duration:1.0,ease:"none",immediateRender:false},1.0);',
        'tl.fromTo("#g-l2",{y:200},{y:-1000,duration:1.0,ease:"none",immediateRender:false},1.0);',
    ]
    for i, tc in enumerate(["00:00", "-02:14", "-05:38", "-08:51", "-11:07", "ANTES"]):
        js.append(f'tl.set("#g-tc",{{textContent:"{tc}"}},{r(1.0 + i * 0.17)});')
    for k in range(10):
        js.append(f'tl.set("#g-rew",{{opacity:{1 if k % 2 == 0 else 0.6}}},{r(1.0 + k * 0.1)});')
    return scene("gancho", 2, css, body, js)

# ================================================================= CENA 2: ANTES DO SHOW 2-8 (local 0-6)
def c_antes():
    tr = trk("b9488", "case")
    CW, CH = 400, 200
    css = """
    #a-big { top:880px; font-size:330px; }
    #a-sub { top:1180px; font-size:42px; font-weight:400; }
    #a-box { width:400px; height:200px; }
    #a-tag { left:560px; top:820px; }
    #a-lead { position:absolute; left:0; top:0; width:1080px; height:1920px; overflow:visible; }
    #a-lt { top:1040px; }
    """
    body = f"""    <div id="a-title" class="clip" data-start="0.05" data-duration="1.95">
      <div class="scrim" style="top:820px;height:480px"></div>
      <div class="mask" style="left:0;top:880px;width:1080px;height:290px"><div id="a-big" class="hero" style="top:0">ANTES</div></div>
      <div id="a-sub" class="eyebrow">DO <b>SHOW</b></div>
    </div>
    <div id="a-lower" class="clip" data-start="2.2" data-duration="1.75">
      <div id="a-lt" class="lt"><div class="n">01 / ESTRUTURA</div><div class="t">Painel suspenso</div><div class="s">Treliça e içamento</div></div>
    </div>
    <div id="a-call" class="clip" data-start="4.3" data-duration="1.7" data-layout-ignore>
      <svg id="a-lead"><polyline id="a-pl" points="0,0 0,0 0,0" fill="none" stroke="{RED}" stroke-width="4"/><circle id="a-dot" r="9" fill="{RED}"/></svg>
      <div id="a-box" class="pin">{corners("a-cn")}</div>
      <div id="a-tag" class="tag"><div class="t">Cases CENA</div><div class="s">Logística</div></div>
    </div>"""
    js = [
        'tl.fromTo("#a-big",{yPercent:100},{yPercent:0,duration:0.55,ease:"expo.out",immediateRender:true},0.05);',
        'tl.fromTo("#a-big",{scale:1},{scale:1.07,duration:1.9,ease:"none",immediateRender:true},0.05);',
        'tl.fromTo("#a-sub",{opacity:0,scale:0.92},{opacity:1,scale:1,duration:0.6,ease:"power2.out",immediateRender:true},0.35);',
        'tl.to("#a-big",{yPercent:-100,duration:0.3,ease:"power3.in"},1.68);',
        'tl.to("#a-sub",{opacity:0,duration:0.2},1.75);',
        'tl.fromTo("#a-lt",{x:-80,opacity:0},{x:0,opacity:1,duration:0.45,ease:"expo.out",immediateRender:true},2.2);',
        'tl.fromTo("#a-lt .t",{clipPath:"inset(0% 100% 0% 0%)"},{clipPath:"inset(0% 0% 0% 0%)",duration:0.5,ease:"expo.inOut",immediateRender:true},2.3);',
        'tl.to("#a-lt",{x:-60,opacity:0,duration:0.25,ease:"power2.in"},3.65);',
        'tl.fromTo(".a-cn",{scale:1.8,opacity:0},{scale:1,opacity:1,duration:0.35,ease:"expo.out",immediateRender:true,stagger:0.04},4.3);',
        'tl.fromTo("#a-tag",{x:60,opacity:0},{x:0,opacity:1,duration:0.4,ease:"expo.out",immediateRender:true},4.6);',
    ]
    # caixa presa ao logo do case (clip b9488, media 2.0 no início do plano em local 4.0)
    js += pin_sets("#a-box", tr, CW, CH, 4.3, 1.68, 2.3)
    def lead(t, m):
        q = quad_at(tr, m)
        x, y = q[2], q[3]  # canto sup. direito
        return (f'tl.set("#a-pl",{{attr:{{points:"{r(x)},{r(y)} {r((x + 560) / 2 + 40)},{r(min(y, 860))} 560,860"}}}},{t});'
                f'tl.set("#a-dot",{{attr:{{cx:{r(x)},cy:{r(y)}}}}},{t});')
    js += per_frame(4.3, 1.68, 2.3, lead)
    js.append('tl.fromTo("#a-pl",{strokeDasharray:1400,strokeDashoffset:1400},{strokeDashoffset:0,duration:0.5,ease:"power2.out",immediateRender:true},4.4);')
    return scene("antes", 6, css, body, js)

# ================================================================= CENA 3: MONTAGEM 8-16 (local 0-8)
def c_montagem():
    tr = trk("s9493", "painel")
    css = """
    #m-word { top:560px; font-size:210px; }
    #m-word span { display:inline-block; }
    #m-num { position:absolute; left:120px; top:470px; font-size:30px; color:#E50914; letter-spacing:.2em; }
    #m-lt { top:1040px; }
    #m-svg { position:absolute; left:0; top:0; width:1080px; height:1920px; overflow:visible; }
    #m-ptag { left:120px; top:340px; }
    #m-scan { position:absolute; left:0; top:0; width:400px; height:1400px; }
    #m-led-back { top:470px; font-size:760px; color:#fff; letter-spacing:.02em; text-shadow:0 0 60px rgba(229,9,20,.55); }
    #m-led-sub { top:1150px; font-size:32px; }
    #m-cut { position:absolute; left:0; top:0; width:1080px; height:1920px; object-fit:cover; }
    """
    word = "".join(f"<span>{c}</span>" for c in "MONTAGEM")
    body = f"""    <div id="m-a" class="clip" data-start="0" data-duration="1.5">
      <div class="scrim" style="top:460px;height:420px"></div>
      <div id="m-num" class="mono">02 — EQUIPE CENA</div>
      <div class="mask" style="left:0;top:560px;width:1080px;height:190px"><div id="m-word" class="hero" style="top:0">{word}</div></div>
    </div>
    <div id="m-b" class="clip" data-start="1.6" data-duration="1.8">
      <div id="m-lt" class="lt"><div class="n">02 / PAINEL DE LED</div><div class="t">Módulo a módulo</div><div class="s">Encaixe e conexão</div></div>
    </div>
    <div id="m-c" class="clip" data-start="3.6" data-duration="1.9" data-layout-ignore>
      <svg id="m-svg"><polygon id="m-poly" points="0,0 0,0 0,0 0,0" fill="rgba(229,9,20,.10)" stroke="{RED}" stroke-width="5" stroke-linejoin="round" pathLength="1"/></svg>
      <div id="m-ptag" class="tag"><div class="t">Cada módulo</div><div class="s">No lugar certo</div></div>
    </div>
    <div id="m-d" class="clip" data-start="5.8" data-duration="2.2" style="z-index:1"><div id="m-led-back" class="hero">LED</div></div>
    <video id="m-cut" class="clip" src="assets/recortes/r9491.webm" data-start="5.85" data-duration="2.15" data-media-start="0.35" data-track-index="1" muted playsinline data-layout-allow-occlusion style="z-index:2"></video>
    <div id="m-d2" class="clip" data-start="6.2" data-duration="1.8" style="z-index:3"><div id="m-led-sub" class="eyebrow">PAINEL <b>·</b> DE <b>·</b> LED</div></div>"""
    js = [
        'tl.fromTo("#m-word span",{yPercent:110},{yPercent:0,duration:0.42,ease:"expo.out",stagger:0.045,immediateRender:true},0.05);',
        'tl.fromTo("#m-num",{opacity:0,x:-30},{opacity:1,x:0,duration:0.35,immediateRender:true},0.15);',
        'tl.to("#m-word span",{yPercent:-110,duration:0.25,ease:"power3.in",stagger:0.02},1.2);',
        'tl.fromTo("#m-lt",{x:-80,opacity:0},{x:0,opacity:1,duration:0.45,ease:"expo.out",immediateRender:true},1.65);',
        'tl.fromTo("#m-lt .t",{clipPath:"inset(0% 100% 0% 0%)"},{clipPath:"inset(0% 0% 0% 0%)",duration:0.5,ease:"expo.inOut",immediateRender:true},1.75);',
        'tl.to("#m-lt",{x:-60,opacity:0,duration:0.25,ease:"power2.in"},3.15);',
        'tl.fromTo("#m-poly",{strokeDasharray:"1 1",strokeDashoffset:1},{strokeDashoffset:0,duration:0.8,ease:"power2.inOut",immediateRender:true},3.65);',
        'tl.fromTo("#m-ptag",{y:-30,opacity:0},{y:0,opacity:1,duration:0.4,ease:"expo.out",immediateRender:true},4.1);',
        'tl.to("#m-poly",{opacity:0,duration:0.2},5.25);tl.to("#m-ptag",{opacity:0,duration:0.2},5.25);',
        # texto em profundidade: LED atrás da equipe (recorte por quadro)
        'tl.fromTo("#m-led-back",{scale:0.82,opacity:0},{scale:1,opacity:0.96,duration:0.7,ease:"expo.out",immediateRender:true},5.85);',
        'tl.fromTo("#m-led-back",{yPercent:0},{yPercent:-4,duration:2.1,ease:"none",immediateRender:true},5.85);',
        'tl.fromTo("#m-led-sub",{opacity:0,scale:0.92},{opacity:1,scale:1,duration:0.6,immediateRender:true},6.3);',
    ]
    def poly(t, m):
        q = quad_at(tr, m)
        return f'tl.set("#m-poly",{{attr:{{points:"{r(q[0])},{r(q[1])} {r(q[2])},{r(q[3])} {r(q[4])},{r(q[5])} {r(q[6])},{r(q[7])}"}}}},{t});'
    js += per_frame(3.6, 1.88, 8.1, poly)
    return scene("montagem", 8, css, body, js)

# ================================================================= CENA 4: CONTAGEM 16-18 (local 0-2)
def c_contagem():
    css = """
    .c-n { top:420px; font-size:860px; line-height:1; }
    #c-3 { color:#fff; text-shadow:0 0 70px rgba(229,9,20,.6); }
    #c-2, #c-1 { color:transparent; -webkit-text-stroke:8px #fff; }
    #c-cut { position:absolute; left:0; top:0; width:1080px; height:1920px; object-fit:cover; }
    #c-red { background:#E50914; mix-blend-mode:multiply; opacity:0; }
    #c-blk { background:#000; opacity:0; }
    #c-eye { top:330px; font-size:30px; }
    """
    bars, bjs = beat_bars("c", 12, 16.0, 18.0, 16.0)
    body = f"""    <div id="c-red" class="full clip" data-start="0" data-duration="2" data-layout-ignore></div>
    <div id="c-w3" class="clip" data-start="0.5" data-duration="0.5"><div id="c-3" class="hero c-n">3</div></div>
    <video id="c-cut" class="clip" src="assets/recortes/r9495.webm" data-start="0.5" data-duration="0.5" data-media-start="0.5" data-track-index="1" muted playsinline data-layout-allow-occlusion></video>
    <div id="c-w2" class="clip" data-start="1.0" data-duration="0.5"><div id="c-2" class="hero c-n">2</div></div>
    <div id="c-w1" class="clip" data-start="1.5" data-duration="0.5"><div id="c-1" class="hero c-n">1</div></div>
    <div id="c-eye" class="eyebrow clip" data-start="0" data-duration="1.85">TUDO <b>·</b> PRONTO?</div>
    {bars}
    <div id="c-blk" class="full clip" data-start="1.8" data-duration="0.2" data-layout-ignore></div>"""
    js = bjs + [
        'tl.fromTo("#c-eye",{opacity:0},{opacity:1,duration:0.25,immediateRender:true},0.05);',
        'tl.fromTo("#c-3",{scale:1.25},{scale:1,duration:0.45,ease:"expo.out",immediateRender:true},0.5);',
        'tl.fromTo("#c-2",{scale:1.3},{scale:1,duration:0.45,ease:"expo.out",immediateRender:true},1.0);',
        'tl.fromTo("#c-1",{scale:1.35},{scale:1,duration:0.45,ease:"expo.out",immediateRender:true},1.5);',
        'tl.fromTo("#c-red",{opacity:0},{opacity:0.5,duration:0.06,immediateRender:false},1.0);tl.to("#c-red",{opacity:0,duration:0.3},1.06);',
        'tl.fromTo("#c-red",{opacity:0},{opacity:0.6,duration:0.06,immediateRender:false},1.5);tl.to("#c-red",{opacity:0,duration:0.25},1.56);',
        'tl.fromTo("#c-blk",{opacity:0},{opacity:1,duration:0.08,immediateRender:false},1.8);',
    ]
    return scene("contagem", 2, css, body, js)

# ================================================================= CENA 5: DROP 18-32 (local 0-14)
def c_drop():
    tv = trk("h9492", "telao")
    lp = trk("b9495", "tela")
    TW, TH = 1000, 560
    LW, LH = 300, 220
    css = f"""
    #d-tv {{ width:{TW}px; height:{TH}px; mix-blend-mode:screen; }}
    #d-tvb {{ position:absolute; inset:0; border:9px solid rgba(255,80,80,.95); box-shadow:0 0 30px rgba(229,9,20,.9), inset 0 0 50px rgba(229,9,20,.45); }}
    #d-sweep {{ position:absolute; top:0; left:0; width:180px; height:100%; background:linear-gradient(90deg,rgba(255,255,255,0),rgba(255,230,220,.85),rgba(255,255,255,0)); }}
    #d-grid {{ position:absolute; inset:0; background:linear-gradient(rgba(255,255,255,.14) 2px,transparent 2px),linear-gradient(90deg,rgba(255,255,255,.14) 2px,transparent 2px); background-size:100px 70px; }}
    #d-on {{ top:300px; }}
    #d-led {{ top:340px; font-size:300px; }}
    #d-hud {{ position:absolute; left:120px; top:660px; font-size:28px; color:#fff; letter-spacing:.12em; }}
    .d-w {{ font-size:330px; top:420px; }}
    .d-o {{ color:transparent; -webkit-text-stroke:6px #fff; }}
    #d-lt1 {{ top:1040px; }}
    #d-lap {{ width:{LW}px; height:{LH}px; }}
    #d-ltag {{ left:520px; top:520px; }}
    #d-lead {{ position:absolute; left:0; top:0; width:1080px; height:1920px; overflow:visible; }}
    #d-luz {{ top:430px; font-size:420px; color:#fff; text-shadow:0 0 80px rgba(120,190,255,.7); }}
    #d-luzs {{ top:830px; }}
    #d-som {{ top:330px; font-size:420px; }}
    #d-soms {{ top:730px; }}
    #d-t1 {{ top:520px; font-size:180px; }}
    #d-t2 {{ top:740px; font-size:34px; }}
    #d-diag1, #d-diag2 {{ position:absolute; left:-260px; top:780px; width:1600px; height:380px; background:{RED}; }}
    #d-diag2 {{ height:26px; background:#fff; top:1000px; }}
    """
    bars, bjs = beat_bars("d", 14, 18.0, 31.9, 18.0, top=1690)
    body = f"""    <div id="d-a" class="clip" data-start="0.85" data-duration="1.05" data-layout-ignore>
      <div id="d-tv" class="pin"><div id="d-grid"></div><div id="d-sweep"></div><div id="d-tvb"></div></div>
    </div>
    <div id="d-a2" class="clip" data-start="0.05" data-duration="1.85">
      <div class="scrim" style="top:260px;height:520px"></div>
      <div id="d-on" class="eyebrow">PAINEL <b>·</b> ACESO</div>
      <div class="mask" style="left:0;top:340px;width:1080px;height:270px"><div id="d-led" class="hero" style="top:0">SHOW ON</div></div>
      <div id="d-hud" class="mono">SINAL OK ▮▮▮▮▮▮▮▮ 100%</div>
    </div>
    <div id="d-diagw1" class="clip" data-start="1.6" data-duration="0.65" data-layout-ignore><div id="d-diag1" style="transform:rotate(-32deg)"></div></div>
    <div id="d-b" class="clip" data-start="2.0" data-duration="1.95">
      <div class="scrim" style="top:380px;height:420px"></div>
      <div id="d-w1" class="hero d-w">LED</div>
      <div id="d-w2" class="hero d-w d-o">SOM</div>
      <div id="d-w3" class="hero d-w">LUZ</div>
    </div>
    <div id="d-c" class="clip" data-start="4.1" data-duration="1.8">
      <div id="d-lt1" class="lt"><div class="n">03 / CONTROLE</div><div class="t">Operação técnica</div><div class="s">Imagem · Som · Luz</div></div>
    </div>
    <div id="d-d" class="clip" data-start="6.3" data-duration="1.65" data-layout-ignore>
      <svg id="d-lead"><polyline id="d-pl" points="0,0 0,0 0,0" fill="none" stroke="{RED}" stroke-width="4"/><circle id="d-dot" r="9" fill="{RED}"/></svg>
      <div id="d-lap" class="pin">{corners("d-cn", 6)}</div>
      <div id="d-ltag" class="tag"><div class="t">Iluminação</div><div class="s">Art-Net · Lumikit</div></div>
    </div>
    <div id="d-diagw2" class="clip" data-start="7.6" data-duration="0.65" data-layout-ignore><div id="d-diag2" style="transform:rotate(-32deg)"></div></div>
    <div id="d-e" class="clip" data-start="8.05" data-duration="1.9">
      <div class="scrim" style="top:400px;height:560px"></div>
      <div id="d-luz" class="hero">LUZ</div>
      <div id="d-luzs" class="eyebrow">ILUMINAÇÃO <b>·</b> CENOGRÁFICA</div>
    </div>
    <div id="d-f" class="clip" data-start="10.05" data-duration="1.9">
      <div class="scrim" style="top:300px;height:560px"></div>
      <div class="mask" style="left:0;top:330px;width:1080px;height:370px"><div id="d-som" class="hero" style="top:0">SOM</div></div>
      <div id="d-soms" class="eyebrow">SONORIZAÇÃO <b>·</b> AO VIVO</div>
    </div>
    <div id="d-g" class="clip" data-start="12.05" data-duration="1.95">
      <div class="scrim" style="top:460px;height:420px"></div>
      <div class="mask" style="left:0;top:520px;width:1080px;height:170px"><div id="d-t1" class="hero" style="top:0">TUDO PRONTO.</div></div>
      <div id="d-t2" class="eyebrow">O SHOW COMEÇA <b>NOS BASTIDORES</b></div>
    </div>
    {bars}"""
    js = bjs + [
        'tl.fromTo("#d-on",{opacity:0,scale:0.92},{opacity:1,scale:1,duration:0.4,immediateRender:true},0.05);',
        'tl.fromTo("#d-led",{yPercent:105},{yPercent:0,duration:0.45,ease:"expo.out",immediateRender:true},0.08);',
        'tl.fromTo("#d-hud",{opacity:0},{opacity:1,duration:0.2,immediateRender:true},0.4);',
        'tl.to("#d-led",{yPercent:-105,duration:0.25,ease:"power3.in"},1.62);tl.to(["#d-on","#d-hud"],{opacity:0,duration:0.2},1.62);',
        'tl.fromTo("#d-tvb",{opacity:0},{opacity:1,duration:0.12,immediateRender:true},0.85);',
        'tl.fromTo("#d-grid",{opacity:0},{opacity:1,duration:0.3,immediateRender:true},0.9);',
        f'tl.fromTo("#d-sweep",{{x:-200}},{{x:{TW},duration:0.8,ease:"power1.inOut",immediateRender:true}},0.95);',
        'tl.to("#d-tv",{opacity:0,duration:0.2},1.7);',
        # transição diagonal do kit sobre a troca de take
        'tl.fromTo("#d-diag1",{x:-1900},{x:1900,duration:0.6,ease:"power3.inOut",immediateRender:true},1.62);',
        # LED · SOM · LUZ nas batidas
        'tl.set(".d-w",{opacity:0},0);',
        'tl.set("#d-w1",{opacity:1},2.0);tl.fromTo("#d-w1",{scale:1.3},{scale:1,duration:0.4,ease:"expo.out",immediateRender:false},2.0);tl.set("#d-w1",{opacity:0},2.5);',
        'tl.set("#d-w2",{opacity:1},2.5);tl.fromTo("#d-w2",{scale:1.3},{scale:1,duration:0.4,ease:"expo.out",immediateRender:false},2.5);tl.set("#d-w2",{opacity:0},3.0);',
        'tl.set("#d-w3",{opacity:1},3.0);tl.fromTo("#d-w3",{scale:1.3},{scale:1,duration:0.4,ease:"expo.out",immediateRender:false},3.0);',
        'tl.to("#d-w3",{scale:1.06,duration:0.4,ease:"power1.out"},3.4);tl.to("#d-w3",{opacity:0,duration:0.15},3.8);',
        'tl.fromTo("#d-lt1",{x:-80,opacity:0},{x:0,opacity:1,duration:0.45,ease:"expo.out",immediateRender:true},4.15);',
        'tl.fromTo("#d-lt1 .t",{clipPath:"inset(0% 100% 0% 0%)"},{clipPath:"inset(0% 0% 0% 0%)",duration:0.5,ease:"expo.inOut",immediateRender:true},4.25);',
        'tl.to("#d-lt1",{x:-60,opacity:0,duration:0.25,ease:"power2.in"},5.6);',
        'tl.fromTo(".d-cn",{scale:1.8,opacity:0},{scale:1,opacity:1,duration:0.35,ease:"expo.out",immediateRender:true,stagger:0.04},6.3);',
        'tl.fromTo("#d-ltag",{x:60,opacity:0},{x:0,opacity:1,duration:0.4,ease:"expo.out",immediateRender:true},6.6);',
        'tl.fromTo("#d-pl",{strokeDasharray:1400,strokeDashoffset:1400},{strokeDashoffset:0,duration:0.5,ease:"power2.out",immediateRender:true},6.4);',
        'tl.fromTo("#d-diag2",{x:-1900},{x:1900,duration:0.6,ease:"power3.inOut",immediateRender:true},7.65);',
        'tl.fromTo("#d-luz",{opacity:0,scale:0.9,filter:"blur(18px)"},{opacity:1,scale:1,filter:"blur(0px)",duration:0.6,ease:"expo.out",immediateRender:true},8.05);',
        'tl.to("#d-luz",{scale:1.05,duration:1.05,ease:"none"},8.65);',
        'tl.fromTo("#d-luzs",{opacity:0},{opacity:1,duration:0.4,immediateRender:true},8.4);',
        'tl.to(["#d-luz","#d-luzs"],{opacity:0,duration:0.2},9.7);',
        'tl.fromTo("#d-som",{yPercent:105},{yPercent:0,duration:0.45,ease:"expo.out",immediateRender:true},10.05);',
        'tl.fromTo("#d-soms",{opacity:0,scale:0.92},{opacity:1,scale:1,duration:0.5,immediateRender:true},10.3);',
        'tl.to("#d-som",{yPercent:-105,duration:0.25,ease:"power3.in"},11.68);tl.to("#d-soms",{opacity:0,duration:0.2},11.7);',
        'tl.fromTo("#d-t1",{yPercent:105},{yPercent:0,duration:0.5,ease:"expo.out",immediateRender:true},12.05);',
        'tl.fromTo("#d-t2",{opacity:0,y:14},{opacity:1,y:0,duration:0.45,ease:"power2.out",immediateRender:true},12.3);',
    ]
    js += pin_sets("#d-tv", tv, TW, TH, 0.85, 1.05, 3.6 + 0.85)
    js += pin_sets("#d-lap", lp, LW, LH, 6.3, 1.63, 11.5 + 0.3)
    def lead(t, m):
        q = quad_at(lp, m)
        x, y = q[2], q[3]
        return (f'tl.set("#d-pl",{{attr:{{points:"{r(x)},{r(y)} {r((x + 520) / 2)},{r(min(y, 560) - 40)} 520,560"}}}},{t});'
                f'tl.set("#d-dot",{{attr:{{cx:{r(x)},cy:{r(y)}}}}},{t});')
    js += per_frame(6.3, 1.63, 11.8, lead)
    return scene("drop", 14, css, body, js)

# ================================================================= CENA 6: ASSINATURA 32-37 (local 0-5)
def c_assinatura():
    LW = 680; LH = round(LW * 808 / 2000, 1)
    LX = (W - LW) / 2; LY = 760
    DX, DY = LX + LW * 0.2335, LY + LH * 0.48
    css = f"""
    #s-dark {{ background:radial-gradient(ellipse 70% 45% at 50% 46%, rgba(8,8,8,.72) 0%, rgba(8,8,8,.93) 75%); }}
    #s-logo {{ position:absolute; left:{r(LX)}px; top:{LY}px; width:{LW}px; height:{LH}px; }}
    #s-glint {{ position:absolute; left:{r(LX)}px; top:{LY}px; width:{LW}px; height:{LH}px;
      -webkit-mask-image:url(assets/logo/cena_logomarca.png); mask-image:url(assets/logo/cena_logomarca.png); -webkit-mask-size:100% 100%; mask-size:100% 100%;
      background:linear-gradient(105deg, rgba(255,255,255,0) 42%, rgba(255,255,255,.95) 50%, rgba(255,255,255,0) 58%); background-size:300% 100%; mix-blend-mode:screen; }}
    .s-ring {{ position:absolute; border-radius:50%; border:4px solid {RED}; box-shadow:0 0 30px rgba(229,9,20,.9); }}
    #s-rule {{ left:390px; top:{LY + LH + 60}px; width:300px; }}
    #s-tag {{ top:{LY + LH + 100}px; font-size:32px; }}
    #s-tag span {{ display:inline-block; }}
    #s-co {{ top:{LY + LH + 170}px; font-size:28px; color:#a0a0a6; }}
    #s-flare {{ position:absolute; left:-260px; top:{r(DY - 3)}px; width:1600px; height:6px; border-radius:3px;
      background:linear-gradient(90deg, rgba(229,9,20,0) 0%, rgba(255,90,80,.9) 35%, #fff 50%, rgba(255,90,80,.9) 65%, rgba(229,9,20,0) 100%);
      box-shadow:0 0 24px 6px rgba(229,9,20,.6); mix-blend-mode:screen; }}
    #s-blk {{ background:#000; }}
    """
    body = f"""    <div id="s-dark" class="full clip" data-start="0" data-duration="5" data-layout-ignore></div>
    <div id="s-flw" class="clip" data-start="0" data-duration="0.9" data-layout-ignore><div id="s-flare"></div></div>
    <div id="s-main" class="clip" data-start="0" data-duration="5">
      <img id="s-logo" src="assets/logo/cena_logomarca.png" alt="CENA Produções">
      <div id="s-glint" data-layout-ignore></div>
      <div id="s-r1" class="s-ring" style="left:{r(DX - 100)}px;top:{r(DY - 100)}px;width:200px;height:200px" data-layout-ignore></div>
      <div id="s-r2" class="s-ring" style="left:{r(DX - 50)}px;top:{r(DY - 50)}px;width:100px;height:100px;border-color:#fff" data-layout-ignore></div>
      <div id="s-rule" class="rule"></div>
      <div id="s-tag" class="eyebrow"><span>LED</span> <b>·</b> <span>SOM</span> <b>·</b> <span>LUZ</span></div>
      <div id="s-co" class="eyebrow">CENA PRODUÇÕES</div>
    </div>
    <div id="s-blk" class="full clip" data-start="4.3" data-duration="0.7" data-layout-ignore></div>"""
    js = [
        'tl.fromTo("#s-dark",{opacity:0.4},{opacity:1,duration:0.5,ease:"power2.out",immediateRender:true},0);',
        'tl.fromTo("#s-flare",{x:-600,opacity:1},{x:600,duration:0.8,ease:"power2.inOut",immediateRender:true},0);',
        'tl.to("#s-flare",{opacity:0,duration:0.25},0.6);',
        'tl.fromTo("#s-logo",{clipPath:"inset(0% 100% 0% 0%)",scale:1.06},{clipPath:"inset(0% 0% 0% 0%)",scale:1,duration:0.75,ease:"expo.inOut",immediateRender:true},0.05);',
        'tl.fromTo("#s-r1",{scale:0.3,opacity:1},{scale:5,opacity:0,duration:0.9,ease:"expo.out",immediateRender:true},0.3);',
        'tl.fromTo("#s-r2",{scale:0.3,opacity:1},{scale:8,opacity:0,duration:0.7,ease:"expo.out",immediateRender:true},0.35);',
        'tl.fromTo("#s-glint",{backgroundPosition:"100% 0"},{backgroundPosition:"0% 0",duration:0.8,ease:"power2.inOut",immediateRender:true},0.9);',
        'tl.fromTo("#s-rule",{scaleX:0},{scaleX:1,duration:0.55,ease:"expo.out",immediateRender:true},0.7);',
        'tl.fromTo("#s-tag span",{opacity:0,filter:"blur(8px)"},{opacity:1,filter:"blur(0px)",duration:0.25,stagger:0.12,immediateRender:true},0.95);',
        'tl.fromTo("#s-tag b",{opacity:0},{opacity:1,duration:0.2,immediateRender:true},1.1);',
        'tl.fromTo("#s-co",{opacity:0,scale:0.92},{opacity:1,scale:1,duration:0.7,immediateRender:true},1.3);',
        'tl.fromTo("#s-main",{scale:1},{scale:1.035,duration:4.3,ease:"power1.out",immediateRender:true},0.3);',
        'tl.fromTo("#s-blk",{opacity:0},{opacity:1,duration:0.6,ease:"power1.in",immediateRender:true},4.3);',
    ]
    return scene("assinatura", 5, css, body, js)

SCENES = [("gancho", 0, 2, c_gancho), ("antes", 2, 6, c_antes), ("montagem", 8, 8, c_montagem),
          ("contagem", 16, 2, c_contagem), ("drop", 18, 14, c_drop), ("assinatura", 32, 5, c_assinatura)]

# ================================================================= RAIZ
vids, js = [], []
for i, (sid, clip, t, d, m, kind, (z0, z1)) in enumerate(SHOTS):
    vids.append(f'''    <div class="cam" id="w-{sid}" style="z-index:{i + 1}"><div class="zz" id="z-{sid}">
      <video id="v-{sid}" class="clip" src="assets/clips/{clip}.mp4" data-start="{r(t)}" data-duration="{r(d)}" data-media-start="{r(m)}" data-track-index="0" muted playsinline></video>
    </div></div>''')
    if z0 != z1 or z0 != 1:
        js.append(f'tl.fromTo("#z-{sid}",{{scale:{z0}}},{{scale:{z1},duration:{r(d)},ease:"none",immediateRender:false}},{r(t)});')
    prev = SHOTS[i - 1][0] if i else None
    if kind in ("whiph", "whipv") and prev:
        ax, dist = ("x", 260) if kind == "whiph" else ("y", 420)
        js.append(f'tl.fromTo("#w-{prev}",{{{ax}:0,scale:1}},{{{ax}:{-dist},scale:1.35,duration:0.14,ease:"power3.in",immediateRender:false}},{r(t - 0.14)});')
        js.append(f'tl.fromTo("#w-{sid}",{{{ax}:{dist},scale:1.35}},{{{ax}:0,scale:1,duration:0.22,ease:"power3.out",immediateRender:false}},{r(t)});')
    elif kind == "zoom" and prev:
        js.append(f'tl.fromTo("#w-{prev}",{{scale:1}},{{scale:1.55,duration:0.18,ease:"power3.in",immediateRender:false}},{r(t - 0.18)});')
        js.append(f'tl.fromTo("#w-{sid}",{{scale:1.4}},{{scale:1,duration:0.3,ease:"power3.out",immediateRender:false}},{r(t)});')
    elif kind == "slam":
        js.append(f'tl.fromTo("#w-{sid}",{{scale:1.5}},{{scale:1,duration:0.45,ease:"expo.out",immediateRender:false}},{r(t)});')
    elif kind == "glitch":
        for k, (dx, o) in enumerate(((-40, 1), (30, 0.6), (-16, 1), (0, 1))):
            js.append(f'tl.set("#w-{sid}",{{x:{dx}}},{r(t + k * 0.04)});')
    if kind in ("flash",):
        js.append(f'tl.fromTo("#flash",{{opacity:0}},{{opacity:0.85,duration:0.06,ease:"power2.in",immediateRender:false}},{r(t - 0.06)});')
        js.append(f'tl.to("#flash",{{opacity:0,duration:0.35,ease:"power2.out"}},{r(t)});')
# tremor nos impactos (determinístico)
for t0, amp in ((0.0, 14), (18.0, 26), (32.0, 14)):
    pts = [(0.03, 1, -0.6), (0.06, -0.8, 0.9), (0.09, 0.7, -0.5), (0.13, -0.5, 0.4), (0.18, 0.3, -0.25), (0.24, -0.15, 0.1), (0.3, 0, 0)]
    pv = 0
    for dt, ax, ay in pts:
        js.append(f'tl.to("#shake",{{x:{r(ax * amp)},y:{r(ay * amp)},duration:{r(dt - pv)},ease:"none"}},{r(t0 + pv)});')
        pv = dt

hosts = "\n".join(
    f'    <div id="h-{n}" data-composition-id="{n}" data-composition-src="compositions/{n}.html" data-start="{a}" data-duration="{d}" '
    f'data-track-index="2" data-track-kind="graphics" data-width="{W}" data-height="{H}" style="position:absolute;left:0;top:0;width:{W}px;height:{H}px;z-index:{60 + k}"></div>'
    for k, (n, a, d, _) in enumerate(SCENES))

sfx = json.load(open(P + "ferramentas/sons.json"))
audios = ['    <audio id="trilha" class="clip" src="assets/audio/trilha.wav" data-start="0" data-duration="37" data-track-index="5" data-volume="0.82"></audio>']
for k, s in enumerate(sfx):
    audios.append(f'    <audio id="sfx{k:02d}" class="clip" src="{s["src"]}" data-start="{r(s["t"])}" data-duration="{r(s["d"])}" data-media-start="{r(s.get("m", 0))}" data-track-index="{6 + s.get("lane", 0)}" data-volume="{s["v"]}"></audio>')

html = f'''<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width={W}, height={H}">
<script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>
<style>
  html,body{{margin:0;padding:0;background:#080808;}}
  #root{{position:relative;width:{W}px;height:{H}px;overflow:hidden;background:#080808;}}
  #shake{{position:absolute;inset:0;}}
  .cam{{position:absolute;left:0;top:0;width:{W}px;height:{H}px;overflow:hidden;}}
  .zz{{position:absolute;left:0;top:0;width:{W}px;height:{H}px;}}
  .cam video{{position:absolute;left:0;top:0;width:{W}px;height:{H}px;object-fit:cover;}}
  #flash{{position:absolute;inset:0;background:#fff;opacity:0;z-index:90;mix-blend-mode:screen;}}
</style>
</head>
<body>
  <div id="root" data-composition-id="main" data-start="0" data-duration="{TOTAL}" data-width="{W}" data-height="{H}" data-motion-blur="on">
   <div id="shake">
{chr(10).join(vids)}
{hosts}
   </div>
    <div id="flash"></div>
{chr(10).join(audios)}
  </div>
  <script>
    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});
    {chr(10) + "    ".join(js)}
    window.__timelines["main"] = tl;
  </script>
</body>
</html>
'''
open(P + "index.html", "w").write(html)
for n, a, d, fn in SCENES:
    open(P + f"compositions/{n}.html", "w").write(fn())
print("ok", len(SHOTS), "planos", len(sfx), "sons", len(SCENES), "cenas")
