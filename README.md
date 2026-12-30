# Herbl: conteúdo

As lições do Herbl, um app para aprender dois idiomas ao mesmo tempo. São textos, histórias e conversas com a mesma estrutura em
todos os idiomas, frase a frase.

| Pasta | O que tem |
| --- | --- |
| `content/languages/` | Um arquivo por idioma, com a bandeira e o dialeto que o substitui |
| `content/voices/` | As vozes |
| `content/lessons/` | As lições |
| `schemas/` | O formato de cada tipo de JSON |
| `tools/` | O validador e o gerador dos índices que o app lê |
| `tests/` | Os testes dessas ferramentas, com lições próprias |

## Uma lição

```text
content/lessons/the-lost-key/
  lesson.json        tipo, nível, parágrafos ou falas e vocabulário
  cover.webp         capa, 720 x 1080
  en-US/text.json    título, frases e onde cada palavra do vocabulário aparece
  pt-BR/text.json
```

As frases têm os mesmos ids (`s1`, `s2`...) em todos os idiomas. As posições contam como UTF-16.

Os áudios (`<voz>.ogg`) e os tempos das palavras (`<voz>.timing.json`) vão ao lado de `text.json` e entram por lição, quando
todos os dela estão prontos. Só troque um áudio se o texto dele mudar: o histórico guarda todas as versões.

## Publicar

O app lê a branch `publicado`, com `manifest.json` e `index/`. Depois do push da `main`, rode `tools/publish_index.sh`. O índice só
lista as lições com o áudio de todas as vozes em todos os idiomas delas.

## Conferir

```bash
pip install -r tools/requirements.txt
python tools/validate.py
pytest
```

## Incluir um idioma

1. Crie `content/languages/de-DE.json`. Em `fallback`, indique outro dialeto do mesmo idioma ou `null`.
2. Em cada lição que terá o idioma, crie `de-DE/text.json` com as mesmas frases e o mesmo vocabulário.
3. Rode `python tools/validate.py`.

Nenhum arquivo existente muda.
