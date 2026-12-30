import argparse
import gzip
import json
import os
import re

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "data")


def read_field_notes(path):
    with open(path, encoding="utf8") as f:
        text = f.read()

    notes = []
    for block in text.split("\n## "):
        block = block.strip().lstrip("# ").strip()
        if not block:
            continue

        title, _, body = block.partition("\n")
        keywords = ""
        if body.startswith("keywords:"):
            keyword_line, _, body = body.partition("\n")
            keywords = keyword_line[len("keywords:"):].strip()
        questions = []
        if body.startswith("questions:"):
            question_line, _, body = body.partition("\n")
            questions = [q.strip() for q in question_line[len("questions:"):].split("|") if q.strip()]

        note = {"t": title.strip(), "s": "note", "k": keywords, "x": body.strip()}
        if questions:
            note["q"] = questions
        notes.append(note)

    return notes


SOURCES = {
    "medical": "American Red Cross, American Heart Association, CDC and Stop the Bleed first aid guidance.",
    "threat": "Ready.gov and the National Domestic Violence Hotline.",
    "mind": "988 Suicide and Crisis Lifeline.",
    "weather": "Ready.gov, FEMA and the National Weather Service.",
    "know": "CDC and Poison Control.",
}


def read_emergency_cards(path):
    with open(path, encoding="utf8") as f:
        text = f.read()

    pages = []
    for block in text.split("\n## ")[1:]:
        title, _, body = block.partition("\n")
        title = title.strip()
        if title.startswith(("+", "!")) or "(refuse)" in title or "\nredirect:" in "\n" + body:
            continue

        keywords, steps = "", []
        for line in body.splitlines():
            if line.startswith("when:"):
                keywords = line[5:].replace("*", "").strip()
            elif line.startswith(("kind:", "ask:", "for:", "source:", "maybe:", "check:")) or not line.strip():
                continue
            else:
                steps.append(re.sub(r"\s*\{[^}]*\}\s*$", "", line.strip()))

        kind = next((line[5:].strip() for line in body.splitlines() if line.startswith("kind:")), "medical")
        source = next((line[7:].strip() for line in body.splitlines() if line.startswith("source:")), SOURCES.get(kind))
        if source:
            steps.append("Source: " + source)
        pages.append({"t": title, "s": "note", "k": keywords, "x": "\n".join(steps)})
    return pages


def main():
    parser = argparse.ArgumentParser(description="Build data/pack.json.gz for Prepper's Buddy")
    parser.add_argument("--notes", default=os.path.join(DATA, "field_notes.md"))
    parser.add_argument("--cards", default=os.path.join(DATA, "emergency_cards.md"))
    parser.add_argument("--answers", default=os.path.join(DATA, "answer_pages.md"))
    parser.add_argument("--out", default=os.path.join(DATA, "pack.json.gz"))
    args = parser.parse_args()

    passages = read_field_notes(args.notes) + read_emergency_cards(args.cards)
    if args.answers and os.path.exists(args.answers):
        passages += read_field_notes(args.answers)

    with gzip.open(args.out, "wt", encoding="utf8") as f:
        json.dump(passages, f, ensure_ascii=False)

    print(f"{len(passages)} passages -> {args.out}")


if __name__ == "__main__":
    main()
