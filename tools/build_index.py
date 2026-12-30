"""Gera os índices que o app baixa. Roda no CI depois de validate.py; ninguém edita a saída.
Uso: python tools/build_index.py <commit> <pasta_de_saida> [--without-audio] [--root PASTA]
Só entram as lições com todos os áudios no disco. Com --without-audio, a escolha é a mesma, mas o índice não lista os
áudios: é o que vai dentro do APK."""
import argparse, hashlib, json
from pathlib import Path

options = argparse.ArgumentParser(description="Gera os índices que o app baixa")
options.add_argument("commit")
options.add_argument("out", type=Path)
options.add_argument("--without-audio", action="store_true")
options.add_argument("--root", type=Path, default=Path(__file__).parent.parent)
options = options.parse_args()
root, commit, out, with_audio = options.root, options.commit, options.out, not options.without_audio
content = root / "content"


def entry(path):
    data = path.read_bytes()
    return {"path": path.relative_to(root).as_posix(), "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def read(path):
    return json.loads(path.read_text("utf-8"))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
    raw = path.read_bytes()
    return {"path": path.relative_to(out).as_posix(), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


voices = [read(p) for p in sorted((content / "voices").glob("*.json"))]


def has_audio(folder, voice):
    timing = folder / f"{voice}.timing.json"
    if not timing.exists() or not (folder / f"{voice}.ogg").exists():
        return False
    spoken = "\n".join(read(folder / "text.json")["segments"].values())
    return read(timing)["textSha256"] == hashlib.sha256(spoken.encode("utf-8")).hexdigest()


def is_available(lesson):
    """A única regra de disponibilidade: cada idioma da lição tem o áudio em dia de todas as vozes."""
    folders = [p.parent for p in (content / "lessons" / lesson["id"]).glob("*/text.json")]
    return bool(folders) and all(has_audio(folder, voice["id"]) for folder in folders for voice in voices)


lessons = [lesson for p in sorted(content.glob("lessons/*/lesson.json")) if is_available(lesson := read(p))]
locales = []
for lang in sorted((content / "languages").glob("*.json")):
    items = []
    for lesson in lessons:
        folder = content / "lessons" / lesson["id"] / lang.stem
        if not (folder / "text.json").exists():
            continue
        audio = {v: {"durationMs": read(folder / f"{v}.timing.json")["durationMs"], "timing": entry(folder / f"{v}.timing.json"),
                     "file": entry(folder / f"{v}.ogg")}
                 for v in (voice["id"] for voice in voices) if with_audio}
        items.append({"id": lesson["id"], "title": read(folder / "text.json")["title"],
                      "text": entry(folder / "text.json"), "audio": audio})
    locales.append({**{k: v for k, v in read(lang).items() if k != "schemaVersion"},
                    "index": write(out / "index" / lang.name, {"schemaVersion": 1, "locale": lang.stem, "lessons": items})})
write(out / "manifest.json", {
    "schemaVersion": 1, "commit": commit, "locales": locales,
    "voices": [{k: v for k, v in voice.items() if k != "schemaVersion"} for voice in voices],
    "lessons": [{"id": l["id"], "type": l["type"], "level": l["level"],
                 "structure": entry(content / "lessons" / l["id"] / "lesson.json"),
                 "cover": entry(content / "lessons" / l["id"] / l["cover"])} for l in lessons]})
