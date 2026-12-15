"""Сборка тренажёра КТ М094.

Что делает:
  1. Читает темы из topics/ (_catalog.json + <id>.json) и проверяет их.
  2. Кладёт их в questions.json под ключом "_topics". Вопросы пробников и ТГО не трогает.
  3. Собирает офлайн-файл dist/Тренажёр КТ М094.html с встроенными данными
     (открывается двойным щелчком, без сервера).

Запуск:  python build.py          — проверить и собрать
         python build.py --check  — только проверить
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOPICS = ROOT / "topics"
QUESTIONS = ROOT / "questions.json"
INDEX = ROOT / "index.html"
OFFLINE = ROOT / "dist" / "Тренажёр КТ М094.html"
MAIN_OFFLINE = ROOT.parent / "Тренажёр КТ М094.html"

FETCH_CALL = 'fetch("questions.json").then(r => { if(!r.ok) throw new Error(r.status); return r.json(); })'
THEORY_TYPES = {"text", "code", "table", "trap", "todo", "demo"}
PRACTICE_TYPES = {"mcq", "ref", "trace", "num"}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def generators_in_index(html):
    """Имена генераторов из `const GEN = { ... };` в index.html."""
    m = re.search(r"const GEN = \{(.*?)\n\};", html, re.S)
    if not m:
        return set()
    return set(re.findall(r'^\s*"([\w-]+)"\s*:', m.group(1), re.M))


def validate(catalog, topics, data, gens):
    errors = []
    catalog_ids = {t["id"] for b in catalog["blocks"] for s in b["sections"] for t in s["topics"]}
    for tid, t in topics.items():
        where = f"topics/{tid}.json"
        if t.get("id") != tid:
            errors.append(f"{where}: id «{t.get('id')}» не совпадает с именем файла")
        if tid not in catalog_ids:
            errors.append(f"{where}: темы нет в _catalog.json")
        if not 0 < t.get("pass", 0.9) <= 1:
            errors.append(f"{where}: pass должен быть в (0, 1]")
        for i, b in enumerate(t.get("theory", [])):
            if b.get("t") not in THEORY_TYPES:
                errors.append(f"{where}: theory[{i}] — неизвестный тип {b.get('t')!r}")
        seen = set()
        for i, ex in enumerate(t.get("practice", [])):
            p = f"{where}: practice[{i}]"
            kind = ex.get("t")
            if kind not in PRACTICE_TYPES:
                errors.append(f"{p} — неизвестный тип {kind!r}")
                continue
            ex_id = ex.get("id")
            if not ex_id:
                errors.append(f"{p} — нет id")
            elif ex_id in seen:
                errors.append(f"{p} — повтор id {ex_id!r}")
            seen.add(ex_id)
            if kind == "mcq":
                n = len(ex.get("o", []))
                if not ex.get("a") or any(not 0 <= a < n for a in ex["a"]):
                    errors.append(f"{p} — индексы ответа вне вариантов")
                if "oe" in ex and len(ex["oe"]) != n:
                    errors.append(f"{p} — oe должен объяснять каждый из {n} вариантов")
            elif kind == "ref":
                m = re.fullmatch(r"([a-z]+\d+):(\d+)", ex.get("ref", ""))
                if not m or m.group(1) not in data or not 1 <= int(m.group(2)) <= len(data[m.group(1)]):
                    errors.append(f"{p} — ссылка {ex.get('ref')!r} не найдена в questions.json")
            elif kind in ("trace", "num"):
                if kind == "num" and ex.get("gen") not in gens:
                    errors.append(f"{p} — генератор {ex.get('gen')!r} не найден в GEN (index.html)")
    return errors


def main():
    check_only = "--check" in sys.argv
    html = INDEX.read_text(encoding="utf-8")
    data = load_json(QUESTIONS)
    catalog = load_json(TOPICS / "_catalog.json")
    catalog.pop("_comment", None)
    topics = {p.stem: load_json(p) for p in sorted(TOPICS.glob("*.json")) if not p.stem.startswith("_")}

    errors = validate(catalog, topics, data, generators_in_index(html))
    if FETCH_CALL not in html:
        errors.append("index.html: не найден вызов fetch(\"questions.json\")… — офлайн-сборка невозможна")
    if errors:
        print("Ошибки:")
        for e in errors:
            print("  -", e)
        sys.exit(1)
    n_ex = sum(len(t.get("practice", [])) for t in topics.values())
    print(f"OK: тем с материалами {len(topics)}, упражнений {n_ex}")
    if check_only:
        return

    data.pop("_topics", None)
    data["_topics"] = {"catalog": catalog, "items": topics}
    payload = json.dumps(data, ensure_ascii=False)
    QUESTIONS.write_text(payload, encoding="utf-8", newline="\n")
    print(f"questions.json обновлён ({len(payload) // 1024} КБ)")

    head, sep, body = html.partition("</style>\n")
    if not sep:
        sys.exit("index.html: не найден конец <style>")
    embedded = payload.replace("</", "<\\/")
    offline = (
        '<!doctype html>\n<html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        + head + "</style>\n</head><body>\n"
        + "<script>window.__QDATA = " + embedded + ";</script>\n"
        + body.replace(FETCH_CALL, "Promise.resolve(window.__QDATA)")
        + "\n</body></html>\n"
    )
    OFFLINE.parent.mkdir(exist_ok=True)
    OFFLINE.write_text(offline, encoding="utf-8", newline="\n")
    print(f"Офлайн-версия: {OFFLINE.relative_to(ROOT)}")
    if MAIN_OFFLINE.parent.exists():
        MAIN_OFFLINE.write_text(offline, encoding="utf-8", newline="\n")
        print(f"Основная офлайн-версия: {MAIN_OFFLINE}")


if __name__ == "__main__":
    main()
