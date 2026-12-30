"""O validador recusa conteúdo com erro, e um idioma novo entra só com arquivos novos."""
import hashlib, json, re, shutil, subprocess, sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
DATA = Path(__file__).parent / "data"
TRAIN = "content/lessons/the-last-train"
CAFE = "content/lessons/at-the-cafe/en-US"


def run(root, tool, *args):
    return subprocess.run([sys.executable, root / "tools" / tool, *args], capture_output=True, text=True, encoding="utf-8")


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")


def add_audio(folder, lesson):
    """Um áudio fictício por voz, com 200 ms por palavra e, em conversas, 1 s de pausa entre as falas."""
    texts = json.loads((folder / "text.json").read_text("utf-8"))["segments"]
    now, segments, pauses = 0, {}, []
    for number, block in enumerate(lesson["blocks"]):
        if number and lesson["type"] == "conversation":
            pauses.append([now, now + 1000])
            now += 1000
        for sid in block["segments"]:
            words = []
            for m in re.finditer(r"(?:\S|[\u00a0\u202f])+", texts[sid]):
                words.append([m.start(), m.end(), now, now + 200])
                now += 200
            segments[sid] = {"start": words[0][2], "end": words[-1][3], "words": words}
    for voice in ("clara", "daniel"):
        save(folder / f"{voice}.timing.json", {
            "schemaVersion": 1, "locale": folder.name, "voice": voice, "durationMs": now,
            "textSha256": hashlib.sha256("\n".join(texts.values()).encode()).hexdigest(),
            **({"pauses": pauses} if pauses else {}), "segments": segments})
        (folder / f"{voice}.ogg").write_bytes(b"audio")


@pytest.fixture
def repo(tmp_path):
    """As lições de teste com áudios fictícios e com francês, escrito com os espaços que não quebram linha."""
    shutil.copytree(DATA / "content", tmp_path / "content")
    shutil.copytree(ROOT / "schemas", tmp_path / "schemas")
    shutil.copytree(ROOT / "tools", tmp_path / "tools", ignore=lambda folder, names: [n for n in names if not n.endswith(".py")])
    sentences = ["Marta arrive à la gare à dix heures.", "Le quai est vide et silencieux.",
                 "Seul un vieil homme attend avec une valise bleue.", "«\u00a0C'est le dernier train\u202f?\u00a0» demande-t-elle.",
                 "L'homme sourit et regarde l'horloge.", "«\u00a0Le dernier train est parti il y a une heure.\u00a0»"]
    segments = {f"s{i}": s for i, s in enumerate(sentences, 1)}

    def word(sid, term):
        at = segments[sid].index(term)
        return {"segment": sid, "start": at, "end": at + len(term), "term": term}

    save(tmp_path / "content/languages/fr-FR.json", {"schemaVersion": 1, "code": "fr-FR", "flag": "fr", "fallback": None})
    save(tmp_path / TRAIN / "fr-FR/text.json", {
        "schemaVersion": 1, "locale": "fr-FR", "title": "Le Dernier Train", "segments": segments,
        "vocab": {"suitcase": word("s3", "valise"), "platform": word("s2", "quai"), "clock": word("s5", "horloge")}})
    for text in tmp_path.glob("content/lessons/*/*/text.json"):
        add_audio(text.parent, json.loads((text.parent.parent / "lesson.json").read_text("utf-8")))
    return tmp_path


def test_repository_content_is_valid():
    result = run(ROOT, "validate.py")
    assert result.returncode == 0, result.stdout


def test_new_language_only_adds_files(repo):
    assert run(repo, "validate.py").returncode == 0
    for old in (DATA / "content").rglob("*"):
        if old.is_file():
            assert (repo / old.relative_to(DATA)).read_bytes() == old.read_bytes()


def test_a_word_split_at_the_french_space_is_rejected(repo):
    path = repo / TRAIN / "fr-FR/clara.timing.json"
    data = json.loads(path.read_text("utf-8"))
    words = data["segments"]["s4"]["words"]
    start, end, *times = words[0]
    words[0:1] = [[start, start + 1, times[0], times[0]], [start + 2, end, *times]]
    save(path, data)
    result = run(repo, "validate.py")
    assert result.returncode == 1 and "palavras não batem" in result.stdout


def test_repository_without_lessons_is_valid_and_has_an_index(repo, tmp_path):
    shutil.rmtree(repo / "content/lessons")
    result = run(repo, "validate.py")
    assert result.returncode == 0 and "0 lições" in result.stdout, result.stdout + result.stderr
    assert run(repo, "build_index.py", "a", str(tmp_path / "out")).returncode == 0
    assert json.loads((tmp_path / "out/manifest.json").read_text("utf-8"))["lessons"] == []


def test_title_change_keeps_audio_valid(repo):
    path = repo / TRAIN / "fr-FR/text.json"
    data = json.loads(path.read_text("utf-8"))
    data["title"] = "Autre titre"
    save(path, data)
    assert run(repo, "validate.py").returncode == 0


@pytest.mark.parametrize("file, change, message", [
    (f"{TRAIN}/es-MX/text.json", lambda d: d["segments"].pop("s4"), "frases faltando"),
    (f"{TRAIN}/es-MX/text.json", lambda d: d.update(extra=1), "Additional properties"),
    (f"{TRAIN}/es-MX/text.json", lambda d: d["vocab"]["clock"].update(start=0), "trecho errado"),
    (f"{TRAIN}/fr-FR/text.json", lambda d: d["segments"].update(s2="Le quai est vide et calme."), "texto mudou"),
    (f"{TRAIN}/fr-FR/clara.timing.json", lambda d: d["segments"]["s1"]["words"].pop(), "palavras não batem"),
    (f"{TRAIN}/fr-FR/clara.timing.json", lambda d: d["segments"]["s2"]["words"][0].__setitem__(2, 5), "fora de ordem"),
    ("content/lessons/at-the-cafe/lesson.json", lambda d: d["blocks"][0].pop("speaker"), "speaker inválido"),
    (f"{CAFE}/clara.timing.json", lambda d: d.pop("pauses"), "pauses só existe"),
    (f"{TRAIN}/fr-FR/clara.timing.json", lambda d: d.update(pauses=[[0, 600]]), "pauses só existe"),
    (f"{CAFE}/clara.timing.json", lambda d: d["pauses"].pop(), "uma pausa por troca"),
    (f"{CAFE}/clara.timing.json", lambda d: d["pauses"].reverse(), "pauses fora de ordem"),
    (f"{CAFE}/clara.timing.json", lambda d: d["pauses"].__setitem__(0, [0, 600]), "longe da troca"),
    (f"{CAFE}/clara.timing.json", lambda d: d["pauses"][0].__setitem__(1, d["pauses"][0][0] + 100), "curta demais"),
    ("content/lessons/at-the-cafe/lesson.json", lambda d: d.update(cover="nada.webp"), "falta a capa"),
])
def test_validator_rejects(repo, file, change, message):
    data = json.loads((repo / file).read_text("utf-8"))
    change(data)
    save(repo / file, data)
    result = run(repo, "validate.py")
    assert result.returncode == 1 and message in result.stdout


def test_index_points_to_real_files(repo, tmp_path):
    out = tmp_path / "publicado"
    result = run(repo, "build_index.py", "abc123", str(out))
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out / "manifest.json").read_text("utf-8"))
    assert manifest["commit"] == "abc123"
    for locale in manifest["locales"]:
        assert hashlib.sha256((out / locale["index"]["path"]).read_bytes()).hexdigest() == locale["index"]["sha256"]
    french = json.loads((out / "index/fr-FR.json").read_text("utf-8"))["lessons"]
    audio = french[0]["audio"]["clara"]["file"]
    assert (repo / audio["path"]).stat().st_size == audio["bytes"]


def test_index_can_leave_the_audio_out(repo, tmp_path):
    def voices(*options):
        assert run(repo, "build_index.py", "a", str(tmp_path / "out"), *options).returncode == 0
        return [set(l["audio"]) for l in json.loads((tmp_path / "out/index/fr-FR.json").read_text("utf-8"))["lessons"]]

    assert voices() == [{"clara", "daniel"}]
    assert voices("--without-audio") == [set()]


def without_one_sound(folder):
    (folder / "daniel.ogg").unlink()


def without_one_timing(folder):
    (folder / "daniel.timing.json").unlink()


def with_a_new_sentence(folder):
    data = json.loads((folder / "text.json").read_text("utf-8"))
    data["segments"]["s2"] = "Le quai est vide et calme."
    save(folder / "text.json", data)


@pytest.mark.parametrize("options", [[], ["--without-audio"]])
@pytest.mark.parametrize("spoil", [without_one_sound, without_one_timing, with_a_new_sentence])
def test_only_lessons_with_every_audio_are_published(repo, tmp_path, spoil, options):
    def published():
        assert run(repo, "build_index.py", "a", str(tmp_path / "out"), *options).returncode == 0
        index = {p.stem: [l["id"] for l in json.loads(p.read_text("utf-8"))["lessons"]] for p in (tmp_path / "out/index").iterdir()}
        return [l["id"] for l in json.loads((tmp_path / "out/manifest.json").read_text("utf-8"))["lessons"]], index["en-US"], index["fr-FR"]

    assert published() == (["at-the-cafe", "the-last-train"], ["at-the-cafe", "the-last-train"], ["the-last-train"])
    spoil(repo / TRAIN / "fr-FR")
    assert published() == (["at-the-cafe"], ["at-the-cafe"], [])
