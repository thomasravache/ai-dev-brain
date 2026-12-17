# Cursos de plataformas de membros

Como guardar no segundo cérebro um curso que a pessoa comprou numa plataforma de membros (Hotmart Club, Cademi e parecidas): uma nota por aula com o vídeo e a transcrição, uma visão geral, um guia prático e, se ela quiser, um baralho do Anki. O `brain.py` não muda: o fluxo usa `ingest`, `new-note`, `relate`, `index` e `lint`, como em `references/store-flow.md`. Este guia traz orientações e modelos de comando; adapte nomes de pasta e títulos a cada curso.

Conferido em 2026-12-17 com dois cursos reais: um na Cademi com o player ScaleUp (114 aulas e 8 PDFs) e um no Hotmart Club com o player da Hotmart (48 aulas).

## Quando usar e limites

- Só cursos que a pessoa comprou, para o estudo dela. Nada é redistribuído: os vídeos e as notas ficam no vault e na pasta de arquivos dela, no provedor dela.
- Curso aberto no YouTube segue o processador `youtube` (`references/processors.md`), não este guia.
- Cada plataforma muda o player de tempos em tempos. Se o caminho abaixo não achar o vídeo, pare e conte à pessoa o que mudou; não tente contornar proteção de cópia (DRM) nem limite de acesso.

## Regras de segurança

- O login é sempre feito pela própria pessoa, no navegador dela. O agente nunca digita senha nem código de verificação, e não lê senha de gerenciador de senhas.
- Senha padrão que a plataforma mandou por e-mail não é repetida no chat; sugira à pessoa trocá-la.
- Pegar os links do player (embed, `.m3u8`) só com autorização explícita da pessoa no chat. Peça antes do Passo 1 e diga o que vai ser feito.
- Link assinado e token nunca aparecem no chat, em nota ou em log: imprima só contagens, ids e hosts. Eles ficam num arquivo de trabalho com permissão 600, fora do vault, apagado no fim do trabalho (Passo 7).
- CPF, e-mail e outros dados pessoais que a plataforma imprime nos PDFs (marca d'água) são removidos do texto extraído antes de entrar no vault. Modelo: `sed -E -e 's/[0-9]{3}\.?[0-9]{3}\.?[0-9]{3}-?[0-9]{2}/[CPF removido]/g' -e 's/[[:alnum:]._%+-]+@[[:alnum:].-]+\.[[:alpha:]]{2,}/[e-mail removido]/g'`. O padrão de CPF sem máscara pega qualquer sequência de 11 dígitos (telefone, código): confira o que foi trocado antes de seguir. Depois do `ingest`, confira com `brain.py lint --only personal-data` (valida os dígitos do CPF) e com um `grep` pelo e-mail da pessoa.
- Abas abertas pelo agente são fechadas no fim; as da pessoa ficam.

## Passo 1 — Mapear as aulas

1. Peça à pessoa para entrar na plataforma no navegador dela (Claude in Chrome ou o navegador do app) e avisar quando estiver na área do curso.
2. Leia a lista de módulos e aulas da página: título, ordem, módulo e o endereço da página de cada aula. Agrupe pelo módulo que a página da aula mostra, não pela ordem da barra lateral, que às vezes engana.
3. Em cada página de aula, pegue o endereço do iframe do player e os anexos.
4. Grave um `manifest.json` (id, n, módulo, título, página) e, à parte, o arquivo com os embeds assinados (`chmod 600`).

A ferramenta do navegador bloqueia saída com token ou query string, e é bom que bloqueie: o link assinado não deve passar pelo chat. Para tirá-lo do navegador sem passar pela conversa, faça a página gerar o JSON e baixá-lo como arquivo (Blob com `<a download>`) e mova o arquivo para a pasta de trabalho com `chmod 600`. O Chrome deixa só um download automático por site; para os seguintes, peça à pessoa para clicar no link de download ou para permitir vários downloads do site.

## Passo 2 — Baixar os vídeos

Os vídeos vão para uma pasta temporária fora de `/tmp`, que costuma ser pequena (ex.: `~/.cache/<curso>-staging`), com nome `<id>-<slug>.mp4`. Rode em segundo plano, um vídeo por vez, gravando um log de `ok`/`falhou` por id. Aula sem vídeo ("sem conteúdo" na plataforma) é registrada como vazia e não ganha nota.

### Player ScaleUp (Cademi)

A página da aula embute `player.scaleup.com.br/embed/<id>`. Pedida com o Referer do site do curso, a página do embed traz o HLS na meta `hls-prefetch-url`:

```bash
# embed.cfg (chmod 600): url = "<embed>"
curl -s -K embed.cfg -H "Referer: https://<site-do-curso>/" | grep -o 'id="hls-prefetch-url" content="[^"]*"'
```

A URL assinada vai por arquivo de configuração (`-K`), não na linha de comando, onde apareceria no `ps` e no histórico do shell.

### Player Hotmart (Hotmart Club)

A página da aula embute `cf-embed.play.hotmart.com/embed/<código>?jwtToken=...`. Pedida com Referer `https://hotmart.com/`, a página do embed traz um JSON `__NEXT_DATA__`; o HLS está em `mediaAssets[0].url` (`vod-akm.play.hotmart.com/.../master-...m3u8`, com token).

### Download com yt-dlp

Versão: yt-dlp 2026.12.06 — conferido em 2026-12-17.

O `yt-dlp` baixa o `.m3u8` com `--referer` apontando para o host do player (`https://player.scaleup.com.br/` ou `https://cf-embed.play.hotmart.com/`), até 1080p: `yt-dlp --referer <host-do-player> -f 'bv*[height<=1080]+ba/b[height<=1080]/b' --merge-output-format mp4 -o <pasta>/<id>-<slug>.mp4 -a <arquivo-com-a-url>`. A URL assinada vai num arquivo com `chmod 600` (`-a`, uma URL por linha), nunca na linha de comando nem no texto da resposta.

### PDFs e anexos

Anexos costumam exigir um clique real (gesto do usuário): clique no link, ou peça à pessoa para clicar. Extraia o texto com `pdftotext` e remova os dados pessoais antes do `ingest`.

## Passo 3 — Transcrever (faster-whisper na GPU)

Versão: faster-whisper 1.2.1 (ctranslate2 4.9.3) — conferido em 2026-12-17 numa RTX 3060 de 6 GB.

- Rode sem instalar nada no sistema, com `uv` e as bibliotecas CUDA: `uv run --no-project --with faster-whisper --with nvidia-cublas-cu12 --with "nvidia-cudnn-cu12==9.*" python ...`, com `LD_LIBRARY_PATH` apontando para as pastas `lib` desses pacotes. Como o carregador lê essa variável só na partida do processo, um script pequeno calcula os caminhos e reexecuta o Python com ela já definida:
  ```python
  import os, sys, nvidia.cublas, nvidia.cudnn
  libs = [os.path.join(list(p.__path__)[0], "lib") for p in (nvidia.cublas, nvidia.cudnn)]
  os.environ["LD_LIBRARY_PATH"] = ":".join(libs)
  os.execvp(sys.executable, [sys.executable, "-I"] + sys.argv[1:])
  ```
- Modelo `large-v3`, `device="cuda"`, `compute_type="int8_float16"` (cabe em 6 GB), `language` do curso, `vad_filter=True`, `beam_size=5`.
- Converta o áudio antes com `ffmpeg -i video.mp4 -ac 1 -ar 16000 cur.wav` e passe ao modelo o array numpy (lido do wav), não o arquivo: algumas versões do PyAV quebram a leitura direta.
- Saída: uma linha `[mm:ss] texto` por segmento, em `transcripts/<id>-<slug>.txt`. Um vídeo por vez, em segundo plano; o trabalho retoma do que falta.
- Sem GPU, use `compute_type="int8"` na CPU (bem mais lento) ou o processador `video` de `references/processors.md`.

## Passo 4 — Notas por aula

1. Escreva um `BRIEF.md` com o formato do corpo: `## Summary`, pontos-chave com `[mm:ss]`, `## Na prática` e `## Questions` (2 a 5 linhas `- Pergunta? → Resposta.`). Corpo sem título, sem frontmatter e sem `## Relations`. Trecho mal transcrito é marcado como duvidoso; o que não vem da aula fica marcado "(fora da aula)".
2. Subagentes escrevem os corpos (`bodies/<id>.md` e as tags em `<id>.tags`) em lotes, lendo as transcrições. Eles não rodam o `brain.py`.
3. O agente principal guarda, em série, cada aula:
   - `brain.py ingest <video.mp4> --context C --kind video --no-process --title "<Curso> NN — <Título>" --text-file <cabeçalho + transcrição> --json` (guarda o vídeo e a nota de fonte com a transcrição; devolve `raw`);
   - `brain.py new-note --type lecture --title "<Curso> NN — <Título>" --context C --source <raw> --tags <tags> --body-file bodies/<id>.md --json`.
   Registre cada id concluído num `ingested.json`, para retomar sem duplicar.
4. Wikilink para título com `:` ou `?`: o nome do arquivo perde esses caracteres, então use `[[título sem eles|título original]]`.

## Passo 5 — Síntese

- Nota de visão geral do curso (`new-note --type note`): o método, a estrutura por módulo com as aulas em wikilink, os conceitos-chave, os pontos a conferir no vídeo e `## Questions`.
- Um guia prático em passo a passo, para usar na hora (ex.: "Guia da Semana na Cozinha", "Guia de Treino de Pilotagem").
- `brain.py relate` entre a visão geral, o guia e as notas que já existiam no contexto.
- `brain.py index --context C` e `brain.py lint --only broken-link`.

## Passo 6 — Anki (opcional)

Versão: genanki 0.13.1 — conferido em 2026-12-17.

- Gere o baralho com `genanki` a partir das linhas `Pergunta? → Resposta.` das seções `## Questions`, um subbaralho por módulo, guid estável por curso, aula e pergunta (`genanki.guid_for(curso, id + ':' + pergunta)`), para que gerar de novo atualize em vez de duplicar.
- Importe com o Anki fechado, usando o Python do próprio Anki (conferido no Anki 26.11): `col.import_anki_package(ImportAnkiPackageRequest(package_path=..., options=ImportAnkiPackageOptions(with_scheduling=False)))`, de `anki.collection`. Reabra o Anki para sincronizar e confira no AnkiWeb.
- Guarde o `.apkg` com `brain.py ingest <arquivo.apkg> --context C --title "..." --text-file <cartões em Markdown> --json` e relacione com a visão geral.

## Passo 7 — Conferir e limpar

- Confira os arquivos e o vault no provedor (ex.: `rclone check <files/C> <remoto>:files/C` e o mesmo para as notas do vault).
- Apague a pasta temporária dos vídeos e os arquivos com embeds e links assinados.
- Feche as abas que o agente abriu.
- Conte à pessoa o que entrou (aulas, PDFs, cartões), o que ficou de fora (aulas vazias) e os pontos a conferir no vídeo.
