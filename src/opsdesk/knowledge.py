import re
from dataclasses import dataclass
from pathlib import Path

STOPWORDS = {
    "a", "an", "the", "is", "are", "for", "of", "to", "and", "what",
    "in", "on", "with", "our", "do", "does", "how", "we", "i", "my",
}

ALIASES = {"complaint": "complain", "complaints": "complain"}


def _stem(word: str) -> str:
    word = ALIASES.get(word, word)
    for suffix in ("able", "ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {_stem(w) for w in words if w not in STOPWORDS}


@dataclass
class KbHit:
    source: str
    text: str
    score: float


def load_policy_chunks(folder: str | Path) -> list[tuple[str, str]]:
    chunks = []
    for path in sorted(Path(folder).glob("*.txt")):
        content = path.read_text(encoding="utf-8-sig")
        for para in re.split(r"\n\s*\n", content):
            para = para.strip()
            if para:
                chunks.append((path.name, para))
    return chunks


class KnowledgeBase:
    """Read-only search over approved policy files. Chunks = paragraphs."""

    def __init__(self, folder: str | Path):
        self.chunks = load_policy_chunks(folder)

    def search(self, query: str, top_k: int = 3) -> list[KbHit]:
        q_tokens = tokenize(query)
        hits = []
        for source, text in self.chunks:
            label = source.removesuffix(".txt").replace("_", " ")
            score = len(q_tokens & tokenize(f"{label} {text}"))
            if score > 0:
                hits.append(KbHit(source, text, score))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]