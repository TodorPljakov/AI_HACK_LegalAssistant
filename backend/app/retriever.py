import hashlib
import json
import math
import re
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from openai import OpenAI

from .config import Settings
from .models import LegalChunk


# Include the full Cyrillic block: Macedonian letters ј, ќ, ѓ, љ, њ, џ and ѕ fall
# outside the а–ш range and would otherwise split words like "онлајн"/"враќање".
TOKEN_RE = re.compile(
    r"[0-9a-zA-Z\u0400-\u04FF]+(?:-[0-9a-zA-Z\u0400-\u04FF]+)?"
)
ARTICLE_QUERY_RE = re.compile(r"(?:член|чл\.?|article)\s*(\d+[а-шa-z-]*)", re.IGNORECASE)

MK_STOPWORDS = {
    "и", "во", "на", "да", "се", "со", "за", "од", "до", "по", "не", "ги", "го",
    "ја", "му", "им", "ќе", "е", "се", "беше", "би", "ли", "или", "ако", "но",
    "што", "кој", "која", "кое", "кои", "како", "кога", "каде", "ова", "тоа",
    "тие", "ние", "вие", "овој", "оваа", "тој", "таа", "при", "под", "над",
    "меѓу", "пред", "без", "дека", "затоа", "исто", "само", "уште", "веќе",
    "може", "можат", "треба", "има", "нема", "биде", "су", "сте", "сме",
}

# Everyday citizen terms mapped to Macedonian legal terminology
CITIZEN_SYNONYMS: dict[str, list[str]] = {
    "газда": ["закуподавач", "сопственик", "работодавач"],
    "шеф": ["работодавач"],
    "фирма": ["работодавач", "трговец", "контролор"],
    "кирија": ["закупнина", "закуп"],
    "стан": ["станбен", "домување", "закуп"],
    "брка": ["иселување", "раскинување", "отказ"],
    "исели": ["иселување", "отказен", "рок"],
    "плата": ["плата", "исплата", "надоместок", "минимална"],
    "доцни": ["исплата", "рок", "задоцнување"],
    "одмор": ["годишен", "одмор", "отсуство"],
    "отказ": ["отказ", "престанок", "отказен", "отпремнина"],
    "избрка": ["отказ", "престанок", "незаконски"],
    "расипан": ["несообразност", "дефект", "недостаток", "рекламација", "сервис"],
    "недостаток": ["несообразност", "стока", "рекламација", "поправка"],
    "дозвола": ["важечка", "управување", "моторно"],
    "вратам": ["враќање", "повлекување", "замена", "поврат"],
    "врати": ["враќање", "повлекување", "замена", "поврат"],
    "пари": ["средства", "износ", "враќање", "плата"],
    "онлајн": ["далечина", "интернет", "повлекување"],
    "интернет": ["далечина", "повлекување", "електронски"],
    "лична": ["лична", "карта", "податоци", "копирање"],
    "копира": ["копирање", "фотокопирање", "согласност"],
    "податоци": ["лични", "податоци", "согласност", "контролор", "бришење"],
    "пријава": ["инспекторат", "претставка", "агенција", "полиција"],
    "казна": ["прекршок", "глоба", "санкција", "платен", "налог"],
    "полиција": ["приведено", "адвокат", "налог", "слобода", "устав"],
    "уапсат": ["приведено", "адвокат", "слобода", "судска"],
    "долг": ["побарување", "застареност", "извршител", "сметки"],
    "сметка": ["комунални", "струја", "вода", "застаруваат", "година"],
    "струја": ["електрична", "комунални", "застаруваат"],
    "вода": ["комунални", "застаруваат"],
    "развод": ["брак", "спогодбен", "старателство", "алиментација"],
    "алиментација": ["издршка", "деца", "судот"],
    "насилство": ["семејно", "мерки", "забрана", "отстранување"],
    "превара": ["измама", "кривично", "мвр"],
    "измамен": ["измама", "кривично", "мвр"],
    "самоодбрана": ["нужна", "одбрана", "напад"],
    "корупција": ["укажувач", "пријавување", "заштита"],
}

MK_SUFFIXES = (
    "ување", "ање", "ење", "ите", "ови", "еви", "иња",
    "от", "та", "то", "те", "ов", "ва", "во", "ве", "он", "на", "но", "не",
    "ата", "ија", "ски", "ска", "ско", "ни", "на", "но", "ат", "ам", "аш",
)


def stem_mk(token: str) -> str:
    low = token.lower()
    if len(low) <= 4:
        return low
    for suffix in MK_SUFFIXES:
        if low.endswith(suffix) and len(low) - len(suffix) >= 3:
            return low[: -len(suffix)]
    return low


def tokenize(text: str, expand_synonyms: bool = False) -> list[str]:
    tokens: list[str] = []
    for raw in TOKEN_RE.findall(text.lower()):
        if raw in MK_STOPWORDS or len(raw) < 2:
            continue
        stemmed = stem_mk(raw)
        tokens.append(raw)
        if stemmed != raw:
            tokens.append(stemmed)
        if expand_synonyms:
            for key in (raw, stemmed):
                if key in CITIZEN_SYNONYMS:
                    for syn in CITIZEN_SYNONYMS[key]:
                        tokens.append(syn)
                        tokens.append(stem_mk(syn))
    return tokens


def char_ngrams(text: str, min_n: int = 3, max_n: int = 5) -> Counter[str]:
    cleaned = re.sub(r"\s+", " ", text.lower()).strip()
    counts: Counter[str] = Counter()
    for word in cleaned.split(" "):
        if len(word) < 3:
            continue
        padded = f"<{word}>"
        for n in range(min_n, max_n + 1):
            if len(padded) < n:
                continue
            for i in range(len(padded) - n + 1):
                counts[padded[i : i + n]] += 1
    return counts


def cosine_sparse(a: dict[str, float], norm_a: float, b: dict[str, float], norm_b: float) -> float:
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    dot = sum(val * b[key] for key, val in a.items() if key in b)
    return dot / (norm_a * norm_b)


def cosine_dense(a: list[float], norm_a: float, b: list[float], norm_b: float) -> float:
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (norm_a * norm_b)


# Everyday Macedonian wording that signals the relevant legal domain. Used as a
# light ranking nudge so jargon-heavy full laws beat generic provisions.
DOMAIN_HINTS: dict[str, tuple[str, ...]] = {
    "Потрошувачки права": (
        "потрошувач",
        "онлајн",
        "интернет",
        "патик",
        "производ",
        "врат",
        "рекламац",
        "гаранц",
        "продавач",
        "нарач",
        "продавниц",
    ),
    "Работни односи": (
        "работодавец",
        "работник",
        "плата",
        "отказ",
        "одмор",
        "вработ",
        "пробн",
        "работни односи",
        "работно време",
    ),
    "Сообраќај и прекршоци": (
        "возач",
        "возачка",
        "сообраќа",
        "глоба",
        "алкохол",
        "возило",
        "патишта",
        "прекршок",
    ),
    "Кривично и јавен интерес": (
        "кражб",
        "кривич",
        "измам",
        "закан",
        "напад",
        "убиств",
        "укажувач",
    ),
    "Домување и закуп": (
        "газда",
        "станот",
        "стан ",
        "кирија",
        "закуп",
        "исели",
        "избрка",
    ),
    "Семејно и наследно право": (
        "брак",
        "развод",
        "дете",
        "деца",
        "алиментац",
        "наслед",
        "семејств",
    ),
    "Лични податоци": (
        "лични податоци",
        "лична карта",
        "приватност",
        "фотокопир",
    ),
    "Договори и долгови": (
        "застарува",
        "застареност",
        "долг",
        "сметк",
        "струја",
        "вода",
        "облигаци",
        "договор",
    ),
}


def domain_bonus(query_low: str, category: str) -> float:
    hints = DOMAIN_HINTS.get(category, ())
    hits = sum(1 for hint in hints if hint in query_low)
    return min(0.02, 0.008 * hits)


@dataclass
class ScoredChunk:
    chunk: LegalChunk
    score: float


class HybridLegalRetriever:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.chunks: list[LegalChunk] = []
        self.doc_tokens: list[Counter[str]] = []
        self.doc_lengths: list[int] = []
        self.avg_doc_len: float = 1.0
        self.idf: dict[str, float] = {}

        # Fallback char n-gram TF-IDF index
        self.ngram_idf: dict[str, float] = {}
        self.doc_ngrams: list[dict[str, float]] = []
        self.doc_ngram_norms: list[float] = []

        # Optional dense embedding index
        self.embedding_mode: str = "local-char-tfidf"
        self.dense_vectors: list[list[float]] = []
        self.dense_norms: list[float] = []

        # Hybrid rank fusion weights: lexical matching stays dominant for exact
        # Macedonian legal terminology; embeddings add semantic recall.
        self.lexical_weight: float = 1.0
        self.semantic_weight: float = 1.0

    def _chunk_hash(self, chunk: LegalChunk) -> str:
        payload = f"{chunk.law_title}|{chunk.article}|{chunk.article_title}|{chunk.text}"
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()

    def _load_embedding_cache(self) -> dict[str, list[float]]:
        cache_path = Path(self.settings.resolved_index_cache_path)
        if not cache_path.exists():
            return {}
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            if data.get("model") == self.settings.embedding_model:
                return data.get("vectors", {})
        except Exception:
            return {}
        return {}

    def _save_embedding_cache(self, vectors_by_hash: dict[str, list[float]]) -> None:
        cache_path = Path(self.settings.resolved_index_cache_path)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps({"model": self.settings.embedding_model, "vectors": vectors_by_hash}),
            encoding="utf-8",
        )

    def _create_embeddings_with_retry(self, client: OpenAI, texts: list[str], attempts: int = 5):
        """Call the embedding endpoint, retrying transient gateway errors with backoff."""
        last_exc: Exception | None = None
        for attempt in range(attempts):
            try:
                return client.embeddings.create(
                    model=self.settings.embedding_model,
                    input=texts,
                )
            except Exception as exc:  # noqa: BLE001 - gateway errors vary
                last_exc = exc
                if attempt == attempts - 1:
                    raise
                time.sleep(min(2.0 * (attempt + 1), 10.0))
        assert last_exc is not None
        raise last_exc

    def _build_dense_embeddings(self, chunks: list[LegalChunk]) -> bool:
        if not self.settings.is_embedding_configured():
            return False

        cached = self._load_embedding_cache()
        hashes = [self._chunk_hash(c) for c in chunks]
        unique_missing: dict[str, int] = {}
        for idx, h in enumerate(hashes):
            if h not in cached and h not in unique_missing:
                unique_missing[h] = idx

        if unique_missing:
            try:
                client = OpenAI(
                    base_url=self.settings.effective_embedding_base_url(),
                    api_key=self.settings.effective_embedding_api_key(),
                    timeout=60.0,
                )
                pending = list(unique_missing.items())
                batch_size = 32
                # Several shrinking rounds: the gateway occasionally drops batches or
                # returns fewer vectors than requested, so retry only what is missing.
                for _round in range(4):
                    unretrieved: list[tuple[str, int]] = []
                    for batch_no, start in enumerate(range(0, len(pending), batch_size), 1):
                        batch_items = pending[start : start + batch_size]
                        texts = [
                            f"{chunks[idx].law_title} — {chunks[idx].article} {chunks[idx].article_title}\n{chunks[idx].text}"
                            for _, idx in batch_items
                        ]
                        try:
                            resp = self._create_embeddings_with_retry(client, texts)
                        except Exception:
                            # Do not lose the whole build for one failed batch.
                            unretrieved.extend(batch_items)
                            continue
                        returned: dict[int, list[float]] = {}
                        for pos, item in enumerate(list(getattr(resp, "data", []) or [])):
                            item_index = getattr(item, "index", None)
                            if not isinstance(item_index, int) or not (0 <= item_index < len(texts)):
                                item_index = pos
                            returned[item_index] = list(item.embedding)
                        for pos, (h, _) in enumerate(batch_items):
                            if pos in returned:
                                cached[h] = returned[pos]
                            else:
                                unretrieved.append((h, unique_missing[h]))
                        if batch_no % 50 == 0:
                            # Periodic checkpoint so a long build survives interruptions.
                            self._save_embedding_cache(cached)
                    self._save_embedding_cache(cached)
                    if not unretrieved:
                        break
                    pending = unretrieved
                    batch_size = max(1, batch_size // 2)
            except Exception:
                # Gateway unavailable: fall back to the local char n-gram index.
                return False

        if any(h not in cached for h in hashes):
            # Tolerate a few provisions the gateway cannot embed: they simply get a
            # zero vector (semantic score 0) while BM25 still indexes them. Only fall
            # back to the local n-gram index when coverage is poor.
            unique_hashes = set(hashes)
            dim = len(next(iter(cached.values()))) if cached else 0
            coverage = sum(1 for h in unique_hashes if h in cached) / max(1, len(unique_hashes))
            if not dim or coverage < 0.9:
                return False
            zero_vector = [0.0] * dim
            for h in unique_hashes:
                if h not in cached:
                    cached[h] = zero_vector

        self.dense_vectors = [cached[h] for h in hashes]
        self.dense_norms = [math.sqrt(sum(v * v for v in vec)) for vec in self.dense_vectors]
        self.embedding_mode = f"api:{self.settings.embedding_model}"
        return True

    def build_index(self, chunks: list[LegalChunk]) -> None:
        self.chunks = chunks
        self.doc_tokens = []
        self.doc_lengths = []
        self.idf = {}
        self.ngram_idf = {}
        self.doc_ngrams = []
        self.doc_ngram_norms = []
        self.dense_vectors = []
        self.dense_norms = []
        self.embedding_mode = "local-char-tfidf"

        if not chunks:
            return

        # Optional remote embedding index (VEZILKA / OpenAI-compatible). Build it
        # first: when it succeeds we can skip the memory-heavy local char n-gram
        # index, which matters for the full combined corpus (5k+ chunks).
        dense_ok = self._build_dense_embeddings(chunks)

        # 1. BM25 lexical index
        df: Counter[str] = Counter()
        ngram_df: Counter[str] = Counter()
        raw_ngrams: list[Counter[str]] = []

        for chunk in chunks:
            searchable = f"{chunk.law_title} {chunk.category} {chunk.section} {chunk.article} {chunk.article_title} {chunk.text}"
            tokens = tokenize(searchable, expand_synonyms=False)
            tf = Counter(tokens)
            self.doc_tokens.append(tf)
            self.doc_lengths.append(len(tokens))
            for term in tf:
                df[term] += 1

            if not dense_ok:
                ng = char_ngrams(searchable)
                raw_ngrams.append(ng)
                for gram in ng:
                    ngram_df[gram] += 1

        n_docs = len(chunks)
        self.avg_doc_len = sum(self.doc_lengths) / max(1, n_docs)
        self.idf = {
            term: math.log((n_docs - freq + 0.5) / (freq + 0.5) + 1.0)
            for term, freq in df.items()
        }

        # 2. Local char n-gram TF-IDF semantic index (only without API embeddings)
        if not dense_ok:
            self.ngram_idf = {
                gram: math.log((n_docs + 1.0) / (freq + 1.0)) + 1.0
                for gram, freq in ngram_df.items()
            }
            for ng in raw_ngrams:
                vec: dict[str, float] = {}
                sq_sum = 0.0
                for gram, count in ng.items():
                    weight = (1.0 + math.log(count)) * self.ngram_idf.get(gram, 1.0)
                    vec[gram] = weight
                    sq_sum += weight * weight
                self.doc_ngrams.append(vec)
                self.doc_ngram_norms.append(math.sqrt(sq_sum))

    def _embed_query(self, query: str) -> list[float] | None:
        if not self.embedding_mode.startswith("api:"):
            return None
        try:
            client = OpenAI(
                base_url=self.settings.effective_embedding_base_url(),
                api_key=self.settings.effective_embedding_api_key(),
                timeout=15.0,
            )
            resp = client.embeddings.create(
                model=self.settings.embedding_model,
                input=[query],
            )
            return list(resp.data[0].embedding)
        except Exception:
            return None

    def search(
        self,
        query: str,
        top_k: int = 6,
        category_filter: str | None = None,
    ) -> list[ScoredChunk]:
        if not self.chunks:
            return []

        candidate_indices = [
            idx
            for idx, chunk in enumerate(self.chunks)
            if not category_filter or category_filter == "Сите" or chunk.category == category_filter
        ]
        if not candidate_indices:
            candidate_indices = list(range(len(self.chunks)))

        query_tokens = tokenize(query, expand_synonyms=True)
        article_mentions = [m.lower() for m in ARTICLE_QUERY_RE.findall(query)]

        # BM25 scores
        k1 = 1.5
        b = 0.75
        bm25_scores: dict[int, float] = {}
        for idx in candidate_indices:
            tf_map = self.doc_tokens[idx]
            doc_len = self.doc_lengths[idx] or 1
            score = 0.0
            for qt in query_tokens:
                tf = tf_map.get(qt, 0)
                if tf == 0:
                    continue
                idf = self.idf.get(qt, 0.0)
                denom = tf + k1 * (1.0 - b + b * (doc_len / self.avg_doc_len))
                score += idf * (tf * (k1 + 1.0)) / max(denom, 1e-6)
            if article_mentions:
                chunk_art_low = self.chunks[idx].article.lower()
                for art_num in article_mentions:
                    if re.search(rf"\b{re.escape(art_num)}\b", chunk_art_low):
                        score += 6.0
            bm25_scores[idx] = score

        # Semantic scores (dense API vector if available, else char n-gram TF-IDF)
        sem_scores: dict[int, float] = {}
        has_semantic = False
        query_dense = self._embed_query(query)
        if query_dense is not None and self.dense_vectors:
            has_semantic = True
            q_norm = math.sqrt(sum(v * v for v in query_dense))
            for idx in candidate_indices:
                sem_scores[idx] = cosine_dense(
                    query_dense,
                    q_norm,
                    self.dense_vectors[idx],
                    self.dense_norms[idx],
                )
        elif self.doc_ngrams:
            has_semantic = True
            expanded_query = query + " " + " ".join(query_tokens)
            q_ng = char_ngrams(expanded_query)
            q_vec: dict[str, float] = {}
            q_sq = 0.0
            for gram, count in q_ng.items():
                if gram not in self.ngram_idf:
                    continue
                w = (1.0 + math.log(count)) * self.ngram_idf[gram]
                q_vec[gram] = w
                q_sq += w * w
            q_norm = math.sqrt(q_sq)
            for idx in candidate_indices:
                sem_scores[idx] = cosine_sparse(
                    q_vec,
                    q_norm,
                    self.doc_ngrams[idx],
                    self.doc_ngram_norms[idx],
                )
        else:
            for idx in candidate_indices:
                sem_scores[idx] = 0.0

        # Reciprocal Rank Fusion (RRF)
        bm25_ranked = sorted(candidate_indices, key=lambda i: bm25_scores[i], reverse=True)
        sem_ranked = sorted(candidate_indices, key=lambda i: sem_scores[i], reverse=True)

        bm25_rank = {idx: rank for rank, idx in enumerate(bm25_ranked, 1)}
        sem_rank = {idx: rank for rank, idx in enumerate(sem_ranked, 1)}

        rrf_k = 20.0
        query_low = query.lower()
        combined: list[tuple[int, float]] = []
        for idx in candidate_indices:
            # Lexical rank dominates; dense semantic rank refines ties and recall.
            lex_bonus = 0.015 if bm25_scores[idx] > 0 else 0.0
            rrf = (
                self.lexical_weight * (1.0 / (rrf_k + bm25_rank[idx]))
                + self.semantic_weight * (1.0 / (rrf_k + sem_rank[idx]))
                + lex_bonus
                + domain_bonus(query_low, self.chunks[idx].category)
            )
            if self.chunks[idx].is_sample:
                # Full imported laws should outrank short demo excerpts on the same
                # topic; excerpts still surface when they are the only coverage.
                rrf *= 0.8
            combined.append((idx, rrf))

        combined.sort(key=lambda item: item[1], reverse=True)
        top = combined[:top_k]

        # Normalize confidence score to 0..1 range for clear UI display
        max_rrf = top[0][1] if top else 1.0
        results: list[ScoredChunk] = []
        for idx, rrf in top:
            # Filter out completely irrelevant noise if there are zero lexical & negligible semantic matches
            if bm25_scores[idx] <= 0.0 and sem_scores[idx] < 0.03 and results:
                continue
            normalized = min(0.99, round((rrf / max(max_rrf, 1e-6)) * 0.95, 3))
            results.append(ScoredChunk(chunk=self.chunks[idx], score=normalized))

        return results
