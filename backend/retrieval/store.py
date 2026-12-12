"""Macedonian legal text tokenization and hybrid BM25 + optional vector retrieval."""

from __future__ import annotations

import gzip
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.http_client import post_json

_TOKEN_RE = re.compile(r"[0-9a-zA-Zа-яА-ЯѓѕјљњќџЃЅЈЉЊЌЏ]+")

# Common Macedonian stopwords and legal/conversational boilerplate to prevent noise from dominating lexical scores
_MK_STOPWORDS = {
    "и", "во", "на", "за", "од", "со", "се", "да", "не", "е", "или", "ако",
    "кои", "кој", "која", "кое", "што", "го", "ја", "ги", "му", "им", "по",
    "до", "при", "под", "над", "врз", "кон", "меѓу", "ова", "тоа", "тие",
    "како", "но", "освен", "според", "пред", "после", "биде", "може", "можат",
    "колку", "каде", "кога", "дали", "има", "нема", "даде", "било", "сите",
    "закон", "законот", "закони", "законик", "законикот", "член", "членот",
    "став", "ставот", "овој", "оваа", "република", "северна", "македонија",
    "предвидува", "регулира", "изнесува", "трае", "долго", "повеќе", "прашање",
    # Conversational story fillers
    "мојот", "мојата", "мое", "мене", "ми", "ме", "сум", "бев", "денес", "вчера",
    "утре", "таму", "рече", "кажа", "сакам", "знам", "треба", "помош", "ситуација",
    "правам", "направам", "добив", "зедов", "имам", "можам", "сега", "уште",
    # Common people/role words that appear in situation descriptions
    "мама", "татко", "тато", "родител", "родители", "баба", "дедо", "брат", "сестра",
    "сопруг", "сопруга", "дете", "деца", "син", "ќерка", "маж", "жена", "човек", "лице",
    "комшија", "шеф", "газда", "другар", "другарка", "момче", "девојка",
}

# Lightweight Macedonian legal root aliases for everyday-to-statutory vocabulary gaps
_MK_LEGAL_SYNONYMS: dict[str, tuple[str, ...]] = {
    "тепа": ("телесна", "повреда", "насилство", "закана"),
    "тепаше": ("телесна", "повреда", "насилство"),
    "претепа": ("телесна", "повреда", "насилство"),
    "претепал": ("телесна", "повреда", "насилство"),
    "претепана": ("телесна", "повреда", "насилство"),
    "удри": ("телесна", "повреда", "насилство"),
    "удрил": ("телесна", "повреда", "насилство"),
    "удрена": ("телесна", "повреда", "насилство"),
    "насилство": ("телесна", "повреда", "закана", "семејно"),
    "малтретира": ("насилство", "телесна", "повреда"),
    "закана": ("закан", "опасност"),
    "закани": ("закан", "опасност"),
    "камшик": ("телесна", "повреда", "насилство"),
    "нож": ("опасно", "орудие", "телесна", "повреда"),
    "крв": ("телесна", "повреда"),
    "повред": ("повреда", "телесна"),
    "украл": ("кражба", "присвојување"),
    "украде": ("кражба", "присвојување"),
    "краде": ("кражба", "присвојување"),
    "дропира": ("дрога", "опојна", "психотроп"),
    "дрога": ("опојна", "психотроп", "супстанц"),
    "измама": ("измама", "придобивка", "имотна"),
    "измамил": ("измама", "придобивка", "имотна"),
    "возење": ("управува", "возач", "возило"),
    "вози": ("управува", "возач", "возило"),
    "возев": ("управува", "возач", "возило"),
    "пијан": ("алкохол", "алкохолна"),
    "пијанство": ("алкохол", "алкохолна"),
    "промили": ("алкохол", "алкохолна"),
    "полиција": ("полициски", "службеник"),
    "сопре": ("исклучи", "возило", "контрола"),
    "откажува": ("отказ", "отказен"),
    "отказ": ("откажува", "отказен"),
    "отпушти": ("отказ", "откажува", "работодавач"),
    "избрка": ("отказ", "откажува", "работодавач"),
    "шеф": ("работодавач", "работен"),
    "шефот": ("работодавач", "работен"),
    "газда": ("работодавач", "работен"),
    "работа": ("работник", "работен"),
    "работам": ("работник", "работен", "договор"),
    "плата": ("платата", "заработка"),
    "купив": ("потрошувач", "трговец", "стока"),
    "продавница": ("трговец", "потрошувач", "стока"),
    "продавач": ("трговец", "потрошувач"),
    "продавачот": ("трговец", "потрошувач"),
    "расипан": ("недостаток", "несообразност", "гаранција"),
    "неисправен": ("недостаток", "несообразност", "поправка"),
    "украде": ("кражба", "одземе"),
    "украдоа": ("кражба", "одземе"),
    "казна": ("глоба", "казни", "затвор"),
}


def tokenize_mk_words(text: str, expand_synonyms: bool = False) -> list[tuple[str, ...]]:
    """Tokenize Macedonian text into per-word (exact, optional_stem, ...) tuples."""
    words: list[tuple[str, ...]] = []
    for raw in _TOKEN_RE.findall(text.lower()):
        if raw in _MK_STOPWORDS or len(raw) < 2:
            continue
        forms: list[str] = [raw]
        if len(raw) >= 6 and not raw.isdigit():
            forms.append(raw[:5])
        if expand_synonyms:
            for syn in _MK_LEGAL_SYNONYMS.get(raw, ()):
                forms.append(syn)
                if len(syn) >= 6:
                    forms.append(syn[:5])
        words.append(tuple(dict.fromkeys(forms)))
    return words


def tokenize_mk(text: str) -> list[str]:
    """Flatten Macedonian tokens and stems for BM25 indexing."""
    return [tok for group in tokenize_mk_words(text) for tok in group]


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


@dataclass
class RetrievedChunk:
    """A retrieved legal chunk paired with its normalized relevance score."""

    chunk: dict[str, Any]
    score: float


class LegalRetriever:
    """Hybrid retriever over processed JSONL legal chunks (BM25 + optional embeddings)."""

    def __init__(
        self,
        chunks: list[dict[str, Any]],
        embedding_base_url: str = "",
        embedding_api_key: str = "",
        embedding_model: str = "",
        cache_path: Path | None = None,
    ) -> None:
        self.chunks = chunks
        self.embedding_base_url = embedding_base_url.rstrip("/")
        self.embedding_api_key = embedding_api_key
        self.embedding_model = embedding_model.strip()
        self.cache_path = cache_path

        # Precompute BM25 structures
        self._doc_tokens: list[Counter[str]] = []
        self._doc_lengths: list[int] = []
        self._df: Counter[str] = Counter()
        for ch in self.chunks:
            searchable = f"{ch.get('law_title', '')} Член {ch.get('article', '')} {ch.get('text', '')}"
            toks = tokenize_mk(searchable)
            counts = Counter(toks)
            self._doc_tokens.append(counts)
            self._doc_lengths.append(len(toks))
            for term in counts:
                self._df[term] += 1

        self._avg_dl = (
            sum(self._doc_lengths) / len(self._doc_lengths)
            if self._doc_lengths
            else 1.0
        )
        self._vectors: list[list[float]] | None = None

    @classmethod
    def from_jsonl(
        cls,
        jsonl_path: Path,
        embedding_base_url: str = "",
        embedding_api_key: str = "",
        embedding_model: str = "",
    ) -> "LegalRetriever":
        """Load chunks from a processed JSONL file or directory of JSONL files."""
        chunks: list[dict[str, Any]] = []

        def _load_file(path: Path) -> None:
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                # Default jurisdiction: Macedonian unless explicitly marked.
                obj.setdefault("jurisdiction", "MK")
                chunks.append(obj)

        if jsonl_path.is_dir():
            for p in sorted(jsonl_path.glob("*.jsonl")):
                _load_file(p)
        elif jsonl_path.is_file():
            _load_file(jsonl_path)
            # Also load sibling eurlex.jsonl if present (keeps MK laws as primary file).
            sibling = jsonl_path.with_name("eurlex.jsonl")
            if sibling.is_file() and sibling != jsonl_path:
                _load_file(sibling)
        cache_base = jsonl_path if jsonl_path.is_file() else (jsonl_path / "corpus.jsonl")
        return cls(
            chunks=chunks,
            embedding_base_url=embedding_base_url,
            embedding_api_key=embedding_api_key,
            embedding_model=embedding_model,
            cache_path=cache_base,
        )

    def _bm25_scores(self, query: str, k1: float = 1.5, b: float = 0.75) -> list[float]:
        n_docs = len(self.chunks)
        if n_docs == 0:
            return []

        q_word_groups = tokenize_mk_words(query, expand_synonyms=True)
        if not q_word_groups:
            return [0.0] * n_docs

        # Compute IDF per query word group (take best/max IDF among exact/stem/synonym variants,
        # and assign max_idf for out-of-vocabulary words so unknown topics don't false-match).
        max_idf = math.log(1.0 + (n_docs + 0.5) / 0.5)
        group_idfs: list[float] = []
        raw_scores = [0.0] * n_docs

        for group in q_word_groups:
            best_group_idf = max_idf
            matched_any_term = False
            for term in group:
                df = self._df.get(term, 0)
                if df == 0:
                    continue
                matched_any_term = True
                idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
                if idf < best_group_idf:
                    best_group_idf = idf
                for idx, counts in enumerate(self._doc_tokens):
                    tf = counts.get(term, 0)
                    if tf == 0:
                        continue
                    dl = self._doc_lengths[idx]
                    denom = tf + k1 * (1.0 - b + b * (dl / max(self._avg_dl, 1.0)))
                    raw_scores[idx] += idf * (tf * (k1 + 1.0)) / denom
            group_idfs.append(best_group_idf if matched_any_term else max_idf)

        max_score = max(raw_scores) if raw_scores else 0.0
        if max_score <= 0.0:
            return [0.0] * n_docs

        total_q_idf = sum(group_idfs) or 1.0
        # For longer conversational situation descriptions (>= 5 content terms) that match
        # at least 2 terms, normalize coverage against matched terms + up to 2 unmatched terms
        # so everyday narrative words do not drown out genuine legal hits.
        scale = max(max_score, total_q_idf * 1.8 if len(q_word_groups) < 5 else 6.0, 4.0)
        normalized: list[float] = []
        for idx, raw in enumerate(raw_scores):
            if raw <= 0.0:
                normalized.append(0.0)
                continue
            doc_vocab = self._doc_tokens[idx]
            matched_idf = 0.0
            matched_words = 0
            unmatched_idfs: list[float] = []
            for group, g_idf in zip(q_word_groups, group_idfs):
                if any(tok in doc_vocab for tok in group):
                    matched_idf += g_idf
                    matched_words += 1
                else:
                    unmatched_idfs.append(g_idf)
            if len(q_word_groups) >= 5 and matched_words >= 2:
                denom_idf = matched_idf + sum(sorted(unmatched_idfs, reverse=True)[:2])
            else:
                denom_idf = total_q_idf
            idf_coverage = matched_idf / (denom_idf or 1.0)
            if matched_words == 1 and len(q_word_groups) >= 2:
                idf_coverage *= 0.25
            norm = (raw / scale) * idf_coverage
            normalized.append(round(min(norm, 1.0), 4))
        return normalized

    def _embed_texts(self, texts: list[str]) -> list[list[float]]:
        import time

        url = f"{self.embedding_base_url}/embeddings"
        # Batch conservatively to stay under model context limits and gateway rate limits.
        batch_size = 4
        max_chars = 1000
        vectors: list[list[float]] = []

        def _post_with_retry(payload: dict[str, Any], attempts: int = 5) -> dict[str, Any]:
            last_err: Exception | None = None
            for attempt in range(attempts):
                try:
                    return post_json(url, payload, self.embedding_api_key)
                except Exception as exc:
                    last_err = exc
                    msg = str(exc)
                    if "429" in msg or "Too Many Requests" in msg or "rate_limit" in msg.lower() or " 5" in msg:
                        time.sleep(min(2 * (attempt + 1), 8))
                        continue
                    raise
            assert last_err is not None
            raise last_err

        def _embed_batch(batch: list[str]) -> list[list[float]]:
            payload = {"model": self.embedding_model, "input": batch}
            data = _post_with_retry(payload)
            items = sorted(data["data"], key=lambda item: item["index"])
            return [item["embedding"] for item in items]

        for start in range(0, len(texts), batch_size):
            batch = [(t or "")[:max_chars] for t in texts[start:start + batch_size]]
            try:
                vectors.extend(_embed_batch(batch))
            except Exception:
                # Fallback: try one by one (and truncate more) so one long item doesn't fail the whole build.
                for t in batch:
                    single = (t or "")[:800]
                    data = _post_with_retry({"model": self.embedding_model, "input": [single]})
                    items = sorted(data["data"], key=lambda item: item["index"])
                    vectors.extend([item["embedding"] for item in items])
            time.sleep(0.2)
        return vectors

    def _cache_file(self) -> Path | None:
        if not self.cache_path or not self.embedding_model:
            return None
        safe_model = re.sub(r"[^a-zA-Z0-9._-]+", "_", self.embedding_model)
        return self.cache_path.with_name(f"{self.cache_path.stem}.{safe_model}.embeddings.json.gz")

    def _try_load_vectors_cache(self) -> bool:
        cache = self._cache_file()
        if not cache or not cache.is_file():
            return False
        try:
            with gzip.open(cache, "rt", encoding="utf-8") as f:
                payload = json.load(f)
            if payload.get("model") != self.embedding_model:
                return False
            ids = [ch.get("chunk_id") for ch in self.chunks]
            if payload.get("chunk_ids") != ids:
                return False
            vectors = payload.get("vectors")
            if not isinstance(vectors, list) or len(vectors) != len(self.chunks):
                return False
            self._vectors = vectors
            return True
        except Exception:
            return False

    def _save_vectors_cache(self) -> None:
        cache = self._cache_file()
        if not cache or self._vectors is None:
            return
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "model": self.embedding_model,
                "chunk_ids": [ch.get("chunk_id") for ch in self.chunks],
                "vectors": self._vectors,
            }
            with gzip.open(cache, "wt", encoding="utf-8") as f:
                json.dump(payload, f)
        except Exception:
            # Cache is best-effort.
            pass

    def _ensure_vectors(self, allow_build: bool = False) -> bool:
        if not self.embedding_model or not self.chunks:
            return False
        if self._vectors is not None:
            return True
        if self._try_load_vectors_cache():
            return True
        if not allow_build:
            # Avoid blocking live requests with long embedding jobs.
            # Precompute via: python -m backend.retrieval.store
            return False
        texts = [
            f"{ch.get('law_title', '')} Член {ch.get('article', '')}: {ch.get('text', '')}"
            for ch in self.chunks
        ]
        self._vectors = self._embed_texts(texts)
        self._save_vectors_cache()
        return True

    def precompute_embeddings(self) -> int:
        """Build and cache embedding vectors. Returns vector count."""
        ok = self._ensure_vectors(allow_build=True)
        return len(self._vectors) if ok and self._vectors else 0

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        active_only: bool = True,
    ) -> list[RetrievedChunk]:
        """Retrieve top_k relevant chunks sorted by descending hybrid score."""
        if not self.chunks:
            return []

        bm25 = self._bm25_scores(query)
        vec_scores: list[float] | None = None

        if self.embedding_model:
            try:
                if self._ensure_vectors() and self._vectors is not None:
                    q_vec = self._embed_texts([query])[0]
                    vec_scores = [max(0.0, _cosine_similarity(q_vec, dv)) for dv in self._vectors]
            except Exception:
                # Fall back cleanly to BM25 if embedding endpoint is unavailable
                vec_scores = None

        results: list[RetrievedChunk] = []
        for idx, chunk in enumerate(self.chunks):
            if active_only and chunk.get("valid_until") is not None:
                continue
            score = (
                0.45 * bm25[idx] + 0.55 * vec_scores[idx]
                if vec_scores is not None
                else bm25[idx]
            )
            if score > 0.0:
                # Priority rule: when relevant to both, Macedonian law should win over EU law.
                jurisdiction = str(chunk.get("jurisdiction") or "MK").upper()
                if jurisdiction == "MK":
                    score *= 1.10
                elif jurisdiction == "EU":
                    score *= 0.95
                results.append(RetrievedChunk(chunk=chunk, score=round(min(score, 1.0), 4)))

        results.sort(key=lambda item: (item.score, 1 if str(item.chunk.get("jurisdiction") or "MK").upper() == "MK" else 0), reverse=True)
        return results[:top_k]

if __name__ == "__main__":
    from backend.config import get_settings
    s = get_settings()
    r = LegalRetriever.from_jsonl(
        s.data_processed_path,
        s.embedding_base_url,
        s.embedding_api_key,
        s.embedding_model,
    )
    n = r.precompute_embeddings()
    print(f"Precomputed embeddings: {n} vectors (model={s.embedding_model})")
