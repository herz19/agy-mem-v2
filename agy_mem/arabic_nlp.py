"""Zero-dependency Arabic and English normalization, tokenization, trigrams, and entity extraction."""
from __future__ import annotations

import re

_TASHKEEL_RE = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED]")
_TATWEEL_RE = re.compile(r"\u0640+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_WORD_RE = re.compile(r"[\w\u0600-\u06FF]+", re.UNICODE)

_FILE_ENTITY_RE = re.compile(
    r"(?:[\w.\-/\\]+[/\\])?[\w.\-]+\.(?:py|ts|tsx|js|jsx|mjs|cjs|css|scss|html|htm|sql|json|md|txt|png|jpg|jpeg|webp|svg|pdf|docx|xlsx|yaml|yml)\b",
    re.IGNORECASE,
)
_SYMBOL_ENTITY_RE = re.compile(r"\b(?:[a-z]+_[a-z0-9_]+|[a-z]+[A-Z][A-Za-z0-9]*)\b")
_SLASH_ENTITY_RE = re.compile(r"(?:^|\s)(/[a-z0-9][a-z0-9_-]{1,32})\b", re.IGNORECASE)

_ARABIC_TRANS = str.maketrans(
    {
        "\u0623": "\u0627",  # أ -> ا
        "\u0625": "\u0627",  # إ -> ا
        "\u0622": "\u0627",  # آ -> ا
        "\u0671": "\u0627",  # ٱ -> ا
        "\u0629": "\u0647",  # ة -> ه
        "\u0649": "\u064a",  # ى -> ي
        "\u0624": "\u0648",  # ؤ -> و
        "\u0626": "\u064a",  # ئ -> ي
        "\u0660": "0",
        "\u0661": "1",
        "\u0662": "2",
        "\u0663": "3",
        "\u0664": "4",
        "\u0665": "5",
        "\u0666": "6",
        "\u0667": "7",
        "\u0668": "8",
        "\u0669": "9",
        "\u06f0": "0",
        "\u06f1": "1",
        "\u06f2": "2",
        "\u06f3": "3",
        "\u06f4": "4",
        "\u06f5": "5",
        "\u06f6": "6",
        "\u06f7": "7",
        "\u06f8": "8",
        "\u06f9": "9",
    }
)

_STOPWORDS: frozenset[str] = frozenset(
    {
        # English
        "the",
        "and",
        "for",
        "with",
        "this",
        "that",
        "from",
        "are",
        "was",
        "were",
        "been",
        "have",
        "has",
        "had",
        "not",
        "but",
        "you",
        "your",
        "can",
        "will",
        "all",
        "any",
        "how",
        "what",
        "when",
        "where",
        "why",
        "into",
        "about",
        "just",
        "more",
        "also",
        "use",
        "using",
        # Arabic (post-normalization forms: ه / ي / ا)
        "في",
        "من",
        "علي",
        "الي",
        "عن",
        "مع",
        "هذا",
        "هذه",
        "ذلك",
        "تلك",
        "التي",
        "الذي",
        "تم",
        "كان",
        "كانت",
        "يكون",
        "ان",
        "او",
        "ثم",
        "كما",
        "كل",
        "بين",
        "حتي",
        "بعد",
        "قبل",
        "بدي",
        "عشان",
        "انو",
        "اشي",
        "بس",
        "هيك",
        "شو",
        "كيف",
        "ليش",
        "وين",
    }
)


def normalize_arabic(text: str | None) -> str:
    """Normalize Arabic letters, diacritics, digits, and lowercase Latin text."""
    if not text:
        return ""
    cleaned = _TASHKEEL_RE.sub("", text)
    cleaned = _TATWEEL_RE.sub("", cleaned)
    cleaned = cleaned.translate(_ARABIC_TRANS)
    cleaned = cleaned.lower()
    return _MULTI_SPACE_RE.sub(" ", cleaned).strip()


def normalize_text(text: str | None) -> str:
    """Alias for normalized FTS5-friendly bilingual plain text."""
    return normalize_arabic(text)


def _arabic_stem(token: str) -> str | None:
    if len(token) > 4 and token.startswith(("وال", "بال", "كال", "فال")):
        return token[3:]
    if len(token) > 3 and token.startswith(("ال", "لل")):
        return token[2:]
    return None


def tokenize(text: str | None) -> list[str]:
    """Extract normalized Arabic/English tokens with light Arabic prefix stemming."""
    norm = normalize_arabic(text)
    if not norm:
        return []
    tokens: list[str] = []
    seen: set[str] = set()
    for raw in _WORD_RE.findall(norm):
        if len(raw) < 2 or raw in _STOPWORDS:
            continue
        if raw not in seen:
            seen.add(raw)
            tokens.append(raw)
        stem = _arabic_stem(raw)
        if stem and len(stem) >= 2 and stem not in _STOPWORDS and stem not in seen:
            seen.add(stem)
            tokens.append(stem)
    return tokens


def char_trigrams(text: str | None) -> set[str]:
    """Return padded character 3-grams over normalized text for typo tolerance."""
    norm = normalize_arabic(text)
    if not norm:
        return set()
    padded = f" {norm} "
    return {padded[i : i + 3] for i in range(max(0, len(padded) - 2))}


def trigram_similarity(a: str | None, b: str | None) -> float:
    """Compute Jaccard character trigram similarity in [0.0, 1.0]."""
    ta = char_trigrams(a)
    tb = char_trigrams(b)
    if not ta or not tb:
        return 0.0
    union = len(ta | tb)
    if union == 0:
        return 0.0
    return len(ta & tb) / union


def best_token_trigram_similarity(query: str | None, candidate: str | None) -> float:
    """Average best trigram match of each query token against candidate tokens."""
    q_tokens = tokenize(query)
    c_tokens = tokenize(candidate)
    if not q_tokens or not c_tokens:
        return 0.0
    c_grams = [(tok, char_trigrams(tok)) for tok in c_tokens]
    scores: list[float] = []
    for q_tok in q_tokens[:16]:
        q_set = char_trigrams(q_tok)
        if not q_set:
            continue
        best = 0.0
        for c_tok, c_set in c_grams:
            if q_tok == c_tok:
                best = 1.0
                break
            union = len(q_set | c_set)
            if union > 0:
                sim = len(q_set & c_set) / union
                if sim > best:
                    best = sim
        scores.append(best)
    if not scores:
        return 0.0
    return sum(scores) / len(scores)


def extract_entities(text: str | None) -> set[str]:
    """Extract technical filenames, paths, snake/camel symbols, and slash commands."""
    if not text:
        return set()
    entities: set[str] = set()
    for match in _FILE_ENTITY_RE.findall(text):
        cleaned = match.strip().replace("\\", "/").lower()
        entities.add(cleaned)
        base = cleaned.rsplit("/", 1)[-1]
        if base:
            entities.add(base)
    for match in _SYMBOL_ENTITY_RE.findall(text):
        entities.add(match.lower())
    for match in _SLASH_ENTITY_RE.findall(text):
        entities.add(match.lower())
    return entities
