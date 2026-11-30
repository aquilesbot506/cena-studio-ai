# Color grading
Trabalhe em Rec.709 após converter corretamente material Log/HDR. Ajuste exposição e WB por take. Use o preset abaixo apenas como ponto de partida para SDR já normalizado. Examine scopes, tons de pele e LEDs.
Exemplo FFmpeg: `ffmpeg -i entrada.mp4 -vf "eq=contrast=1.06:saturation=0.94:brightness=-0.015" -c:v libx264 -crf 17 -c:a copy saida.mp4`
Não é um LUT calibrado nem reprodução da referência.
