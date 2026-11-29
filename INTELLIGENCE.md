# Creative Intelligence v0.4.0

A central /intelligence permite escolher dois IDs de modelo (Director e Vision) usando o mesmo gateway e credencial do .env. Campos vazios usam AI_MODEL. Os IDs ficam no volume, nunca no GitHub. A lista /models é informativa; combos podem não aparecer. O teste de conexão verifica JSON textual, não capacidade visual.

Para analisar: selecione um projeto, autorize o envio de quadros ao provedor e clique em Analisar e gerar roteiro. O FFmpeg extrai até 24 JPEGs de até 512 px (1 a 3 por clipe, cobrindo no máximo 24 clipes), em lotes de seis. O Vision retorna observações estruturadas; o Director recebe as observações e metadados para propor cortes. Escolha um modelo/ combo explicitamente compatível com image_url multimodal para Vision. Se o gateway falhar ou o plano for inválido, há fallback explícito para metadados e, depois, montagem local.

Os frames não são armazenados pela análise; são enviados ao gateway e ao provedor escolhido. Não use material confidencial sem autorização. O relatório guarda descrições e timestamps no projeto. A análise não equivale a assistir ao vídeo inteiro, não mede movimento ou áudio e pode errar. Revise no Creative Director, gere nova prévia e exportação. Textos de cena continuam dependentes da opção Sound & Text Studio; não há aplicação automática de VFX ou HyperFrames nesta versão.

O relatório exibe cobertura e falhas. O processamento usa a fila existente. O servidor mantém o limite de 2 CPUs para renderização local. Não altera Docker, Tailscale ou rede do OmniRoute. A conexão manual do OmniRoute à rede ainda pode precisar ser refeita após recriação do container dele.

Teste: escolha um projeto de dois clipes, configure um modelo visual, execute o teste textual, autorize imagens, gere roteiro visual e confira a cobertura. Em seguida gere prévia. Teste também modelo visual incompatível para confirmar aviso e fallback.