# CENA CINEMATIC MOTION KIT v1
Biblioteca HTML/GSAP para HyperFrames. Abra a pasta no Claude Code/Studio. `index.html` é um showcase de 36 segundos, sem footage real, sem música. Cada pasta em motions contém um projeto independente de 3 segundos.

## Usar
1. Extraia o ZIP. Copie vídeos para assets/raw e logo para assets/logo.
2. Abra a pasta do kit no Claude. Peça para ler CLAUDE.md e catalog.json e integrar os motions aos takes.
3. Consulte `npx hyperframes --help` e execute os comandos de preview, lint/validate e render suportados pela versão instalada, na pasta do projeto escolhido.
4. Os exemplos carregam GSAP 3.12.5 via CDN. Para uso offline, substitua o script por uma cópia local licenciada do GSAP.

## Limitações
Não é plugin de instalação automática nem pacote de presets nativo do Studio; são composições HTML editáveis. O kit não contém a logo original, footage, trilha ou máscaras reais. Callout, contorno e oclusão são protótipos visuais que precisam ser adaptados a cada take. O scanner e as barras não analisam áudio. O vídeo de referência não foi inspecionado nesta criação.
Validação realizada: estrutura dos arquivos e sintaxe JS; renderização no HyperFrames não realizada neste ambiente.

Documentação: https://hyperframes.heygen.com/concepts/compositions e https://hyperframes.heygen.com/guides/gsap-animation
