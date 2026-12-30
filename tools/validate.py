"""Valida content/: esquema de cada JSON e coerência entre idiomas, textos e tempos.
Uso: python tools/validate.py [pasta_raiz]   (requer: pip install jsonschema)"""
import hashlib, json, re, sys
from pathlib import Path
from jsonschema import Draft202012Validator

root = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent.parent)
content, errors = root / "content", []
schemas = {p.name.split(".")[0]: Draft202012Validator(json.loads(p.read_text("utf-8")))
           for p in (root / "schemas").glob("*.schema.json")}


def load(path, kind):
    data = json.loads(path.read_text("utf-8"))
    problems = [f"{path.relative_to(root)}: {e.json_path} {e.message}" for e in schemas[kind].iter_errors(data)]
    errors.extend(problems)
    return None if problems else data


def cut(text, start, end):
    """Recorta por posição UTF-16, a mesma contagem que o Kotlin usa."""
    return text.encode("utf-16-le")[start * 2:end * 2].decode("utf-16-le", "replace")


def tokens(sentence):
    """As palavras. Os espaços que não quebram linha, como o de `Salut !`, fazem parte delas."""
    return re.findall(r"(?:\S|[\u00a0\u202f])+", sentence)


def spoken_sha(text):
    """Só as frases faladas contam: mudar título ou vocabulário não invalida o áudio."""
    return hashlib.sha256("\n".join(text["segments"].values()).encode("utf-8")).hexdigest()


def check_timing(path, lesson, text, locale, voices):
    t = load(path, "timing")
    if not t:
        return
    bad = lambda m: errors.append(f"{path.relative_to(root)}: {m}")
    if t["locale"] != locale: bad("locale diferente da pasta")
    if t["voice"] != path.name.split(".")[0] or t["voice"] not in voices: bad("voz desconhecida")
    if not path.with_name(t["voice"] + ".ogg").exists(): bad("falta o arquivo de áudio")
    if t["textSha256"] != spoken_sha(text): bad("texto mudou depois do áudio; gere de novo")
    if t["segments"].keys() != text["segments"].keys(): bad("frases diferentes das do texto")
    last = 0
    for sid, seg in t["segments"].items():
        words = [cut(text["segments"].get(sid, ""), a, b) for a, b, *_ in seg["words"]]
        if words != tokens(text["segments"].get(sid, "")): bad(f"{sid}: palavras não batem com o texto")
        times = [last, seg["start"], *[x for w in seg["words"] for x in w[2:]], seg["end"], t["durationMs"]]
        if times != sorted(times): bad(f"{sid}: tempos fora de ordem")
        last = seg["end"]
    check_pauses(t, lesson, text, bad)


MINIMUM_PAUSE_MS = 500  # o app mantém até 250 ms de silêncio de cada lado da troca de voz


def check_pauses(timing, lesson, text, bad):
    """Os tempos das palavras atrasam um pouco: a pausa pode começar antes do fim da última palavra da fala."""
    pauses, blocks = timing.get("pauses"), lesson["blocks"]
    if (pauses is not None) != (lesson["type"] == "conversation"): return bad("pauses só existe, e é obrigatório, em conversation")
    if pauses is None: return
    if len(pauses) != len(blocks) - 1: return bad("pauses precisa de uma pausa por troca de fala")
    edges = [ms for pause in pauses for ms in pause]
    if edges != sorted(edges) or edges[-1] > timing["durationMs"]: return bad("pauses fora de ordem ou do áudio")

    def spoken(block):
        return [w for s in block["segments"] for w in timing["segments"].get(s, {"words": []})["words"]
                if any(c.isalnum() for c in cut(text["segments"].get(s, ""), w[0], w[1]))]
    for (start, end), before, after in zip(pauses, map(spoken, blocks), map(spoken, blocks[1:])):
        if end - start < MINIMUM_PAUSE_MS: bad(f"pausa {start}-{end} curta demais; gere de novo")
        if before and after and not (end > before[-1][2] and start < after[0][3]): bad(f"pausa {start}-{end} longe da troca de fala")


locales = {p.stem: load(p, "language") for p in sorted((content / "languages").glob("*.json"))}
voices = {p.stem: load(p, "voice") for p in sorted((content / "voices").glob("*.json"))}
for code, lang in locales.items():
    if lang and lang["code"] != code: errors.append(f"languages/{code}.json: code diferente do nome")
    if lang and lang["fallback"] and lang["fallback"] not in locales: errors.append(f"languages/{code}.json: fallback não existe")
count = 0
for folder in sorted((content / "lessons").glob("*/")):
    lesson = load(folder / "lesson.json", "lesson")
    if not lesson: continue
    count += 1
    order = [s for b in lesson["blocks"] for s in b["segments"]]
    speakers = {s["id"] for s in lesson.get("speakers", [])}
    bad = lambda m: errors.append(f"{folder.name}: {m}")
    if lesson["id"] != folder.name: bad("id diferente da pasta")
    if not (folder / lesson["cover"]).exists(): bad("falta a capa")
    if len(order) != len(set(order)): bad("frase repetida em blocks")
    if (lesson["type"] == "conversation") != bool(speakers): bad("speakers só existe, e é obrigatório, em conversation")
    if any((b.get("speaker") in speakers) != bool(speakers) for b in lesson["blocks"]): bad("bloco com speaker inválido")
    for s in lesson.get("speakers", []):
        if s["voice"] not in voices: bad(f"voz {s['voice']} não existe")
    for sub in sorted(p for p in folder.iterdir() if p.is_dir()):
        text = load(sub / "text.json", "text")
        if not text: continue
        if sub.name not in locales or text["locale"] != sub.name: bad(f"{sub.name}: idioma sem arquivo em languages/")
        if list(text["segments"]) != order: bad(f"{sub.name}: frases faltando, sobrando ou fora de ordem")
        if set(text["vocab"]) != set(lesson["vocab"]): bad(f"{sub.name}: vocabulário incompleto")
        for vid, v in text["vocab"].items():
            if cut(text["segments"].get(v["segment"], ""), v["start"], v["end"]) != v["term"]: bad(f"{sub.name}: {vid} aponta para o trecho errado")
        for timing in sorted(sub.glob("*.timing.json")):
            check_timing(timing, lesson, text, sub.name, voices)
print("\n".join(errors) or f"OK: {count} lições, {len(locales)} idiomas, {len(voices)} vozes")
sys.exit(bool(errors))
