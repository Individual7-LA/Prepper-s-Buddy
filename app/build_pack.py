"""
Builds Prepper's Buddy's knowledge pack: data/pack.json.gz

Where the text can come from:
    --wiki wiki.json         a JSON file of {article title: plain text}
    --zim  wikipedia.zim     your own offline Wikipedia (.zim), reading the
                             titles listed in --titles (needs: pip install libzim)
    --notes field_notes.md   the hand-written field guide (you always want this)

Example:
    python build_pack.py --wiki data/wiki.json
    python build_pack.py --zim wikipedia_en_all.zim --titles ../build/titles.txt
"""

import argparse
import gzip
import json
import re
from html.parser import HTMLParser


# Once one of these headings shows up, the rest of the article is just
# references and links, so we stop reading there.
END_OF_ARTICLE = re.compile(
    r"^(References|See also|External links|Further reading|Notes|Bibliography"
    r"|Sources|Citations|Footnotes|Gallery)\s*$",
    re.I,
)


def clean_article(text):
    """Return the article's non-empty lines, stopping at the References section."""
    lines = []
    for line in text.split("\n"):
        line = line.strip()
        if END_OF_ARTICLE.match(line):
            break
        if line:
            lines.append(line)
    return lines


def split_into_passages(title, lines, words_per_passage=110):
    """
    Cut an article into passages of about 110 words.
    Each passage is titled "Article - Section" so you can tell where it came from.
    """
    passages = []      # (section heading, text)
    current = []       # words in the passage we're building
    heading = ""

    for line in lines:
        # A short line with no full stop is almost always a section heading.
        if len(line) < 60 and not line.endswith("."):
            if current:
                passages.append((heading, " ".join(current)))
                current = []
            heading = line
            continue

        words = line.split()
        while words:
            room_left = words_per_passage - len(current)
            current.extend(words[:room_left])
            words = words[room_left:]

            if len(current) >= words_per_passage:
                passages.append((heading, " ".join(current)))
                current = []

    if current:
        passages.append((heading, " ".join(current)))

    result = []
    for heading, text in passages:
        if len(text.split()) <= 12:
            continue   # too short to be useful
        full_title = title + (" - " + heading if heading else "")
        result.append({"t": full_title, "s": "wiki", "x": text})
    return result


class HtmlToText(HTMLParser):
    """Pulls the readable paragraphs out of a Wikipedia page's HTML."""

    SKIP_TAGS = ("script", "style", "table", "sup", "figure")
    LINE_TAGS = ("p", "h2", "h3", "h4", "li")

    def __init__(self):
        super().__init__()
        self.lines = []
        self.skipping = 0
        self.current_line = []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP_TAGS:
            self.skipping += 1

    def handle_endtag(self, tag):
        if tag in self.SKIP_TAGS:
            self.skipping = max(0, self.skipping - 1)

        if tag in self.LINE_TAGS:
            line = " ".join("".join(self.current_line).split())
            if line:
                self.lines.append(line)
            self.current_line = []

    def handle_data(self, data):
        if not self.skipping:
            self.current_line.append(data)


def read_from_zim(zim_path, titles):
    from libzim.reader import Archive

    archive = Archive(zim_path)
    articles = {}

    for title in titles:
        # Newer .zim files use "Title_Here", older ones use "A/Title_Here".
        for path in (title.replace(" ", "_"), "A/" + title.replace(" ", "_")):
            try:
                entry = archive.get_entry_by_path(path)
                if entry.is_redirect:
                    entry = entry.get_redirect_entry()

                parser = HtmlToText()
                parser.feed(bytes(entry.get_item().content).decode("utf8", "ignore"))
                articles[title] = "\n".join(parser.lines)
                break
            except Exception:
                continue

    return articles


def read_field_notes(path):
    """
    The field notes file looks like this:

        ## Title of the guide
        keywords: extra words people might search for
        The guide text...
    """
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

        notes.append({"t": title.strip(), "s": "note", "k": keywords, "x": body.strip()})

    return notes


def main():
    parser = argparse.ArgumentParser(description="Build data/pack.json.gz for Prepper's Buddy")
    parser.add_argument("--wiki", nargs="*", default=[], help="JSON files of {title: text}")
    parser.add_argument("--zim", help="your own Wikipedia .zim file")
    parser.add_argument("--titles", help="list of article titles to read from the .zim")
    parser.add_argument("--notes", default="data/field_notes.md")
    parser.add_argument("--out", default="data/pack.json.gz")
    args = parser.parse_args()

    articles = {}
    for wiki_file in args.wiki:
        with open(wiki_file, encoding="utf8") as f:
            articles.update(json.load(f))

    if args.zim:
        with open(args.titles, encoding="utf8") as f:
            titles = [line.strip() for line in f if line.strip() and not line.startswith("#")]
        articles.update(read_from_zim(args.zim, titles))

    passages = read_field_notes(args.notes)
    for title, text in sorted(articles.items()):
        passages += split_into_passages(title, clean_article(text))

    with gzip.open(args.out, "wt", encoding="utf8") as f:
        json.dump(passages, f, ensure_ascii=False)

    print(f"{len(articles)} articles, {len(passages)} passages -> {args.out}")


if __name__ == "__main__":
    main()
