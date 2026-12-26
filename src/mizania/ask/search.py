"""Find the pages that talk about a question. Used when the answer is not a figure of the statements: the pages are shown, not summarised."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

import numpy as np

TOKEN = re.compile(r"[a-zà-ÿ]+(?:'[a-z]+)?|\d+(?:[.,]\d+)*")
STOP = set(["a", "an", "the", "of", "in", "on", "at", "to", "for", "from", "by", "with", "and", "or", "is", "are", "was", "were", "be", "been", "has", "have", "had", "do", "does", "did", "what", "which", "who", "how", "when", "where", "why", "this", "that", "these", "those", "it", "its", "as", "than", "then", "there", "their", "they", "we", "our", "you", "your", "i", "if", "not", "no", "yes", "using", "use", "used", "based", "only", "information", "provided", "primarily", "please", "answer", "question", "following", "give", "response", "relying", "details", "shown", "le", "la", "les", "de", "des", "du", "un", "une", "et", "ou", "en", "dans", "par", "pour", "sur", "au", "aux", "est", "sont", "quel", "quelle", "quels", "quelles", "que", "qui"])  # noqa: E501
SAME = {"capex": "capital expenditures property plant equipment", "ppe": "property plant equipment", "ppne": "property plant equipment",
        "cogs": "cost of sales goods sold", "ar": "accounts receivable", "eps": "earnings per share", "fcf": "operating cash flow capital expenditures",
        "ebitda": "operating income depreciation amortization", "d&a": "depreciation amortization", "liquidity": "current assets current liabilities cash",
        "geographies": "region countries international", "acquisitions": "acquired business combination", "securities": "registered exchange notes trading"}


def words(text: str) -> list[str]:
    out = []
    for token in TOKEN.findall(text.lower()):
        if token in STOP or len(token) < 2:
            continue
        out.append(token[:-1] if len(token) > 4 and token.endswith("s") and not token.endswith("ss") else token)
    return out


@dataclass
class Hit:
    page: int
    score: float
    text: str


class Index:
    """BM25 on the pages of one report. Small, exact, and every score can be explained."""

    def __init__(self, pages: list[str], k1: float = 1.4, b: float = 0.6):
        self.pages = pages
        self.counts = [Counter(words(p)) for p in pages]
        self.length = np.array([sum(c.values()) for c in self.counts], dtype=float)
        self.mean = max(self.length.mean(), 1.0) if len(pages) else 1.0
        self.k1, self.b = k1, b
        self.frequency = Counter(w for c in self.counts for w in c)

    def search(self, question: str, top: int = 5) -> list[Hit]:
        query = Counter(words(question))
        for short, long in SAME.items():
            if re.search(rf"\b{re.escape(short)}\b", question.lower()):
                query.update({w: 0.6 for w in words(long)})
        total = len(self.pages)
        scores = np.zeros(total)
        for word, weight in query.items():
            n = self.frequency.get(word, 0)
            if not n:
                continue
            rare = np.log(1 + (total - n + 0.5) / (n + 0.5))
            tf = np.array([c.get(word, 0) for c in self.counts], dtype=float)
            scores += weight * rare * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * self.length / self.mean))
        order = np.argsort(-scores)[:top]
        return [Hit(int(k) + 1, float(scores[k]), self.pages[k]) for k in order if scores[k] > 0]


def passage(text: str, question: str, size: int = 420) -> str:
    """The part of a page that shares the most words with the question."""
    asked = set(words(question))
    lines = [" ".join(x.split()) for x in text.splitlines() if x.strip()]
    if not lines:
        return ""
    weight = [len(asked & set(words(line))) for line in lines]
    best, start = -1.0, 0
    for k in range(len(lines)):
        got, chars, j = 0.0, 0, k
        while j < len(lines) and chars < size:
            got += weight[j]
            chars += len(lines[j]) + 1
            j += 1
        if got > best:
            best, start = got, k
    return " ".join(lines[start:])[:size].strip()


EVOKES = {
    "balance": r"balance sheet|financial position|liquidity|quick ratio|current ratio|working capital|inventor|receivable|payable|asset|liabilit|debt|"
               r"equity|goodwill|bilan|actif|passif|dette|stocks?\b|cr[ée]ances|capitaux propres",
    "income": r"income statement|P&L|revenue|sales|margin|earnings|profit|expense|cost of|cogs|tax rate|EPS|EBIT|chiffre d'affaires|r[ée]sultat|marge|charges",
    "cash_flow": r"cash flow|capex|capital expenditure|dividend|repurchase|buyback|depreciation|operating activit|investing activit|financing activit|"
                 r"tr[ée]sorerie|investissement|dividende"}


SCAFFOLD = re.compile(r"(?i)\b(assume|answer|imagine|we (?:need|want) to|please|you are|respond|address|approach|give|base your|basing|"
                      r"calculate what)[^.?!]*[.!]")


def evoked(question: str, statements: dict[str, tuple[int, ...]]) -> list[int]:
    """Pages of the statements a question speaks about, the most cited first."""
    counts = {s: len(re.findall(p, question, re.I)) for s, p in EVOKES.items() if s in statements}
    return [page for s in sorted(counts, key=lambda s: -counts[s]) if counts[s] for page in statements[s]]


def find(question: str, index: Index, statements: dict[str, tuple[int, ...]], top: int = 5) -> list[Hit]:
    """Statements evoked by the question and best pages of the text search, one after the other."""
    asked = SCAFFOLD.sub(" ", question) or question
    text = index.search(asked, 2 * top) or index.search(question, 2 * top)
    first = evoked(question, statements)
    known = {h.page: h for h in text}
    order: list[int] = []
    for k in range(max(len(first), len(text))):
        for source in ([p for p in first[k:k + 1]], [h.page for h in text[k:k + 1]]):
            order += [p for p in source if p not in order]
    return [known.get(p) or Hit(p, 0.0, index.pages[p - 1]) for p in order[:top]]
