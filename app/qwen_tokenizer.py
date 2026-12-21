import gzip
import json
import re
import unicodedata


def _byte_to_char():
    printable = list(range(ord("!"), ord("~") + 1)) + list(range(ord("¡"), ord("¬") + 1)) + list(range(ord("®"), ord("ÿ") + 1))
    chars = printable[:]
    extra = 0
    for byte in range(256):
        if byte not in printable:
            printable.append(byte)
            chars.append(256 + extra)
            extra += 1
    return {byte: chr(char) for byte, char in zip(printable, chars)}


LETTER = r"[^\W\d_]"
SPLIT = re.compile(
    r"(?i:'s|'t|'re|'ve|'m|'ll|'d)"
    r"|(?:[^\r\n\w]|_)?" + LETTER + r"+"
    r"|\d"
    r"| ?(?:[^\s\w]|_)+[\r\n]*"
    r"|\s*[\r\n]+"
    r"|\s+(?!\S)"
    r"|\s+"
)


class Tokenizer:
    def __init__(self, path):
        with gzip.open(path, "rt", encoding="utf8") as f:
            data = json.load(f)
        self.vocab = data["vocab"]
        self.ranks = {tuple(pair.split(" ", 1)): rank for rank, pair in enumerate(data["merges"])}
        self.special = {token: number for token, number in data["special"].items()}
        self.id_to_token = {number: token for token, number in self.vocab.items()}
        self.id_to_token.update({number: token for token, number in self.special.items()})
        self.byte_char = _byte_to_char()
        self.char_byte = {char: byte for byte, char in self.byte_char.items()}
        self.special_split = re.compile("(" + "|".join(re.escape(token) for token in sorted(self.special, key=len, reverse=True)) + ")")
        self.cache = {}

    def _bpe(self, word):
        if word in self.cache:
            return self.cache[word]
        parts = list(word)
        while len(parts) > 1:
            best = None
            for i in range(len(parts) - 1):
                rank = self.ranks.get((parts[i], parts[i + 1]))
                if rank is not None and (best is None or rank < best[0]):
                    best = (rank, i)
            if best is None:
                break
            i = best[1]
            parts[i:i + 2] = [parts[i] + parts[i + 1]]
        ids = [self.vocab[part] for part in parts]
        if len(self.cache) < 50000:
            self.cache[word] = ids
        return ids

    def encode(self, text):
        ids = []
        for piece in self.special_split.split(text):
            if not piece:
                continue
            if piece in self.special:
                ids.append(self.special[piece])
                continue
            piece = unicodedata.normalize("NFC", piece)
            for word in SPLIT.findall(piece):
                mapped = "".join(self.byte_char[byte] for byte in word.encode("utf8"))
                ids.extend(self._bpe(mapped))
        return ids

    def token_bytes(self, number):
        token = self.id_to_token.get(number, "")
        if number in self.special.values():
            return token.encode("utf8")
        return bytes(self.char_byte[char] for char in token if char in self.char_byte)
