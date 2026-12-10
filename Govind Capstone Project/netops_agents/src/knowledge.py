"""Search the local troubleshooting documents (data/knowledge_base/*.md).

We use TF-IDF, a classic keyword-scoring method:
- TF (term frequency): a word that appears often in a section matters more.
- IDF (inverse document frequency): a word that appears in every section
  ("the", "and") matters less than a rare word ("trunk", "dot1q").

Analogy: a school librarian who finds the pages where your keywords
appear most, and tells you which book each page came from.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

_WORD = re.compile(r"[a-z0-9]+(?:[./][a-z0-9]+)*")
_STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "is", "are", "be",
    "it", "this", "that", "with", "as", "by", "at", "from", "can", "not", "do", "does",
}


def _tokens(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in _STOPWORDS]


@dataclass
class Chunk:
    source: str
    heading: str
    text: str


class KnowledgeBase:
    def __init__(self, folder: Path):
        self.chunks: list[Chunk] = []
        for path in sorted(Path(folder).glob("*.md")):
            self.chunks.extend(self._split(path))
        self._tf = [Counter(_tokens(c.heading + " " + c.text)) for c in self.chunks]
        doc_freq: Counter[str] = Counter()
        for tf in self._tf:
            doc_freq.update(tf.keys())
        n = max(len(self.chunks), 1)
        self._idf = {word: math.log((1 + n) / (1 + df)) + 1 for word, df in doc_freq.items()}

    @staticmethod
    def _split(path: Path) -> list[Chunk]:
        """Split a markdown file into sections at each '## ' heading."""
        chunks: list[Chunk] = []
        title, heading, lines = path.stem, path.stem, []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
                heading = title
            elif line.startswith("## "):
                if lines:
                    chunks.append(Chunk(path.name, heading, "\n".join(lines).strip()))
                heading, lines = f"{title} > {line[3:].strip()}", []
            else:
                lines.append(line)
        if lines:
            chunks.append(Chunk(path.name, heading, "\n".join(lines).strip()))
        return [c for c in chunks if c.text]

    def search(self, query: str, top_k: int = 3) -> list[dict]:
        query_words = _tokens(query)
        scored = []
        for chunk, tf in zip(self.chunks, self._tf):
            length = sum(tf.values()) or 1
            score = sum((tf[w] / length) * self._idf.get(w, 0.0) for w in query_words)
            if score > 0:
                scored.append((score, chunk))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {"source": c.source, "section": c.heading, "score": round(s, 4), "snippet": c.text[:900]}
            for s, c in scored[:top_k]
        ]
