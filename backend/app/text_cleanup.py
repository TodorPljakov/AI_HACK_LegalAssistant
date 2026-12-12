"""Language hygiene for generated Macedonian answers.

The VEZILKA ``qwen4-12`` model occasionally slips into Latin-script
transliterations (``najmalku`` instead of ``најмалку``), leaks short English
fragments (``alternatively``, ``Ministry of Interior``) or emits a garbled
word.  This module provides deterministic repairs plus the noise detection
used to decide when to ask the model for a language-only cleanup pass.
"""

from __future__ import annotations

import re

ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad]")
SPACE_RE = re.compile(r"[ \t]+")
BLANK_LINES_RE = re.compile(r"\n{3,}")
LATIN_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z'\u2019\-]*")
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")
CITATION_RE = re.compile(r"\[(\d+)\]")
CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")

# Tokens/acronyms that are legitimate in an otherwise Macedonian answer.
ALLOWED_LATIN = {
    "eu",
    "eу",
    "celex",
    "eur-lex",
    "eurlex",
    "gdpr",
    "http",
    "https",
    "www",
    "url",
    "pdf",
    "ai",
    "it",
    "id",
    "ec",
    "echr",
    "nato",
    "un",
    "unhcr",
    "who",
    "ilo",
    "unesco",
    "eur",
    "usd",
    "mkd",
    "sms",
    "mms",
    "tv",
    "gps",
    "iban",
    "pin",
    "pib",
    "embg",
}

# Common English words that must never appear untranslated in an MK answer.
ENGLISH_STOPWORDS = {
    "the",
    "and",
    "of",
    "to",
    "in",
    "for",
    "is",
    "are",
    "be",
    "with",
    "on",
    "by",
    "as",
    "at",
    "or",
    "from",
    "this",
    "that",
    "these",
    "those",
    "which",
    "who",
    "whom",
    "whose",
    "not",
    "no",
    "article",
    "articles",
    "paragraph",
    "regulation",
    "regulations",
    "directive",
    "directives",
    "decision",
    "decisions",
    "commission",
    "council",
    "parliament",
    "member",
    "state",
    "states",
    "union",
    "european",
    "court",
    "justice",
    "law",
    "laws",
    "legal",
    "right",
    "rights",
    "person",
    "persons",
    "ministry",
    "interior",
    "concept",
    "alternatively",
    "however",
    "therefore",
    "provided",
    "pursuant",
    "shall",
    "may",
    "must",
    "can",
    "will",
    "would",
    "should",
    "has",
    "have",
    "had",
    "was",
    "were",
    "been",
    "being",
    "its",
    "we",
    "you",
    "they",
    "he",
    "she",
    "his",
    "her",
    "their",
    "our",
    "your",
    "my",
    "me",
    "us",
    "them",
    "him",
    "also",
    "more",
    "most",
    "less",
    "least",
    "such",
    "other",
    "any",
    "all",
    "each",
    "every",
    "both",
    "either",
    "neither",
    "between",
    "under",
    "over",
    "after",
    "before",
    "during",
    "without",
    "within",
    "against",
    "about",
    "into",
    "through",
    "because",
    "if",
    "when",
    "where",
    "why",
    "how",
    "what",
    "than",
    "then",
    "there",
    "here",
    "only",
    "just",
    "even",
    "still",
    "already",
    "yet",
    "again",
    "ever",
    "never",
    "always",
    "often",
    "sometimes",
    "usually",
    "general",
    "specific",
    "information",
    "informat",
    "general",
    "data",
    "office",
    "service",
    "services",
    "national",
    "public",
    "private",
    "local",
    "central",
    "government",
    "authority",
    "authorities",
    "procedure",
    "procedures",
    "application",
    "applications",
    "document",
    "documents",
    "request",
    "requests",
    "deadline",
    "period",
    "contract",
    "contracts",
    "employer",
    "employee",
    "consumer",
    "property",
    "rent",
    "tenant",
    "landlord",
    "salary",
    "wage",
    "holiday",
    "leave",
    "fine",
    "penalty",
    "police",
    "prosecutor",
    "judge",
    "judgment",
    "case",
    "cases",
    "evidence",
    "witness",
    "damage",
    "compensation",
    "marriage",
    "divorce",
    "child",
    "children",
    "inheritance",
    "tax",
    "taxes",
}

# English phrases first (longest match wins because they are applied in order).
ENGLISH_PHRASES: list[tuple[str, str]] = [
    ("ministry of interior", "Министерството за внатрешни работи"),
    ("ministry of justice", "Министерството за правда"),
    ("ministry of labour", "Министерството за труд"),
    ("european union", "Европската унија"),
    ("member states", "земји членки"),
    ("member state", "земја членка"),
    ("in accordance with", "во согласност со"),
    ("with regard to", "во однос на"),
    ("in order to", "со цел да"),
    ("on the one hand", "од една страна"),
    ("on the other hand", "од друга страна"),
    ("as well as", "како и"),
    ("for example", "на пример"),
    ("pursuant to", "согласно"),
    ("provided that", "доколку"),
    ("in writing", "во писмена форма"),
    ("shall be", "треба да биде"),
    ("shall not", "не смее да"),
    ("does not", "не"),
    ("do not", "не"),
    ("cannot", "не може да"),
    ("must be", "мора да биде"),
    ("may be", "може да биде"),
]

# Single English words with a natural Macedonian equivalent.
ENGLISH_WORDS: dict[str, str] = {
    "alternatively": "алтернативно",
    "however": "меѓутоа",
    "therefore": "затоа",
    "concept": "концептот",
    "information": "информација",
    "informat": "информација",
    "article": "член",
    "articles": "членови",
    "paragraph": "став",
    "regulation": "регулатива",
    "regulations": "регулативи",
    "directive": "директива",
    "directives": "директиви",
    "decision": "одлука",
    "decisions": "одлуки",
    "commission": "комисија",
    "council": "совет",
    "parliament": "парламент",
    "member": "членка",
    "states": "држави",
    "state": "држава",
    "union": "унија",
    "european": "европска",
    "court": "суд",
    "justice": "правда",
    "law": "закон",
    "laws": "закони",
    "legal": "правен",
    "right": "право",
    "rights": "права",
    "person": "лице",
    "persons": "лица",
    "ministry": "министерство",
    "interior": "внатрешни работи",
    "office": "канцеларија",
    "service": "служба",
    "services": "служби",
    "national": "национален",
    "public": "јавен",
    "private": "приватен",
    "local": "локален",
    "government": "влада",
    "authority": "орган",
    "authorities": "органи",
    "procedure": "постапка",
    "procedures": "постапки",
    "application": "барање",
    "applications": "барања",
    "document": "документ",
    "documents": "документи",
    "request": "барање",
    "deadline": "рок",
    "period": "период",
    "contract": "договор",
    "employer": "работодавач",
    "employee": "работник",
    "consumer": "потрошувач",
    "property": "имот",
    "rent": "кирија",
    "tenant": "закупец",
    "landlord": "сопственик",
    "salary": "плата",
    "wage": "плата",
    "holiday": "одмор",
    "leave": "одмор",
    "fine": "глоба",
    "penalty": "казна",
    "police": "полиција",
    "prosecutor": "обвинител",
    "judge": "судија",
    "judgment": "пресуда",
    "case": "случај",
    "evidence": "доказ",
    "witness": "сведок",
    "damage": "штета",
    "compensation": "надомест",
    "marriage": "брак",
    "divorce": "развод",
    "child": "дете",
    "children": "деца",
    "inheritance": "наследство",
    "tax": "данок",
    "taxes": "даноци",
    "no": "бр.",
}

# Exact Latin transliterations seen in practice / likely to appear.
LATIN_WORD_FIXES: dict[str, str] = {
    "najmalku": "најмалку",
    "najmanku": "најмалку",
    "najmalce": "најмалку",
    "najmalku": "најмалку",
    "rabotni": "работни",
    "raboten": "работен",
    "rabota": "работа",
    "raboti": "работи",
    "dena": "дена",
    "den": "ден",
    "godina": "година",
    "godini": "години",
    "godisen": "годишен",
    "godishen": "годишен",
    "odmor": "одмор",
    "zakon": "закон",
    "zakonot": "законот",
    "clen": "член",
    "pravata": "правата",
    "pravo": "право",
    "obvrska": "обврска",
    "obvrski": "обврски",
    "rokovi": "рокови",
    "rok": "рок",
    "dogovor": "договор",
    "dogovorot": "договорот",
    "plata": "плата",
    "plakjanje": "плаќање",
    "rabotodavac": "работодавач",
    "rabotnik": "работник",
    "vraboten": "вработен",
    "prekrsok": "прекршок",
    "kazna": "казна",
    "sud": "суд",
    "sudski": "судски",
    "postapka": "постапка",
    "dokaz": "доказ",
    "dokument": "документ",
    "baranje": "барање",
    "potrosuvac": "потрошувач",
    "prodavac": "продавач",
    "proizvod": "производ",
    "garancija": "гаранција",
    "reklamacija": "рекламација",
    "vrakjanje": "враќање",
    "naracka": "нарачка",
    "stan": "стан",
    "gazda": "газда",
    "kirija": "кирија",
    "iseluvanje": "иселување",
    "otkaz": "отказ",
    "otkazen": "отказен",
    "licna": "лична",
    "karta": "карта",
    "podatoci": "податоци",
    "zastita": "заштита",
    "ministerstvo": "министерство",
    "vnatresni": "внатрешни",
    "policija": "полиција",
    "ustav": "устав",
    "gragjanin": "граѓанин",
    "gragjanite": "граѓаните",
    "semejstvo": "семејство",
    "nasledstvo": "наследство",
    "alimentacija": "алиментација",
    "razvod": "развод",
    "brak": "брак",
    "dete": "дете",
    "deca": "деца",
    "imot": "имот",
    "sopstvenost": "сопственост",
    "soglasnost": "согласност",
    "dozvola": "дозвола",
    "vozacka": "возачка",
    "soobrakjaj": "сообраќај",
    "vozilo": "возило",
    "pari": "пари",
    "vreme": "време",
    "period": "период",
    "mesec": "месец",
    "meseci": "месеци",
    "nedela": "недела",
    "mesto": "место",
    "uslovi": "услови",
    "prava": "права",
    "pravno": "правно",
    "lice": "лице",
    "lica": "лица",
    "firma": "фирма",
    "kompanija": "компанија",
    "banka": "банка",
    "opstina": "општина",
    "drzava": "држава",
    "republika": "република",
    "vlada": "влада",
    "sobranie": "собрание",
    "inspektorat": "инспекторат",
    "advokat": "адвокат",
    "pismeno": "писмено",
    "pismen": "писмен",
    "usno": "усно",
    "zalba": "жалба",
    "predlog": "предлог",
    "reshenie": "решение",
    "odluka": "одлука",
    "presuda": "пресуда",
    "tuzba": "тужба",
    "svedok": "сведок",
    "pritvor": "притвор",
    "policiski": "полициски",
    "sluzbenik": "службеник",
    "ministar": "министер",
    "direktor": "директор",
    "agencija": "агенција",
    "komisija": "комисија",
    "evropska": "европска",
    "evropski": "европски",
    "unija": "унија",
    "regulativa": "регулатива",
    "direktiva": "директива",
    "stav": "став",
    "tocka": "точка",
    "alineja": "алинеја",
    "glava": "глава",
    "prilog": "прилог",
    "datum": "датум",
    "potpis": "потпис",
    "kopija": "копија",
    "original": "оригинал",
    "fotokopija": "фотокопија",
    "skeniranje": "скенирање",
    "cel": "цел",
    "istekuvanje": "истекување",
    "prestanok": "престанок",
    "raskid": "раскид",
    "izmena": "измена",
    "izmeni": "измени",
    "primena": "примена",
    "izvrsuvanje": "извршување",
    "nadlezen": "надлежен",
    "nadleznost": "надлежност",
    "obvrzan": "обврзан",
    "dozvoleno": "дозволено",
    "zabraneto": "забрането",
    "smee": "смее",
    "mora": "мора",
    "mozhe": "може",
    "treba": "треба",
    "nema": "нема",
    "ima": "има",
    "samo": "само",
    "poveke": "повеќе",
    "pomalku": "помалку",
    "primer": "пример",
    "znaci": "значи",
    "vkupno": "вкупно",
}

# Recurring Cyrillic slips produced by the generator.
CYRILLIC_FIXES: list[tuple[str, str]] = [
    ("заштита на домашниот претвор", "заштита на домот"),
    ("домашниот претвор", "домот"),
    ("подзаконска акта", "подзаконски акт"),
    ("подзаконска акт", "подзаконски акт"),
    ("немале примена плата", "не сте примиле плата"),
    ("не можам да ви дадат", "не можам да ви дадам"),
    ("не се стекнале", "не сте се стекнале"),
    ("не сте грубо ги кршеле", "не сте грубо кршеле"),
    ("не се содржи конкретниот", "не е наведен конкретниот"),
    ("не се содржат информации", "нема информации"),
    ("не се содржани информации", "нема информации"),
    ("гонење криминал", "гонење на криминал"),
    ("управлявате", "управувате"),
    ("управлява", "управува"),
    ("исключоците", "исклучоците"),
    ("исключоци", "исклучоци"),
    ("постројот побрзо", "побрзо"),
    ("регулава", "регулатива"),
    ("регулави", "регулативи"),
    ("вашниот", "вашиот"),
    ("вашнита", "вашата"),
    ("вработивте", "сте вработени"),
    ("немале", "немате"),
    ("исоките", "исклучоците"),
    ("работеве", "работевте"),
]

# Watermarks / source labels seen leaking from the corpus.
JUNK_TOKENS = {"jusinfo", "jus-info", "jus info"}

DIGRAPHS: list[tuple[str, str]] = [
    ("dzh", "џ"),
    ("sh", "ш"),
    ("ch", "ч"),
    ("zh", "ж"),
    ("dj", "џ"),
    ("gj", "ѓ"),
    ("kj", "ќ"),
    ("lj", "љ"),
    ("nj", "њ"),
    ("dz", "ѕ"),
]

SINGLE_LETTERS = {
    "a": "а",
    "b": "б",
    "c": "ц",
    "d": "д",
    "e": "е",
    "f": "ф",
    "g": "г",
    "h": "х",
    "i": "и",
    "j": "ј",
    "k": "к",
    "l": "л",
    "m": "м",
    "n": "н",
    "o": "о",
    "p": "п",
    "r": "р",
    "s": "с",
    "t": "т",
    "u": "у",
    "v": "в",
    "z": "з",
}


def normalize_text(text: str) -> str:
    """Remove invisible characters and collapse runaway whitespace."""
    text = ZERO_WIDTH_RE.sub("", text or "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = SPACE_RE.sub(" ", text)
    text = BLANK_LINES_RE.sub("\n\n", text)
    return text.strip()


def _match_case(source: str, target: str) -> str:
    if not source or not target:
        return target
    if source.isupper() and len(source) > 1:
        return target.upper()
    if source[0].isupper():
        return target[0].upper() + target[1:]
    return target


def _transliterate_word(word: str) -> str:
    lowered = word.lower()
    result: list[str] = []
    i = 0
    while i < len(lowered):
        for digraph, cyrillic in DIGRAPHS:
            if lowered.startswith(digraph, i):
                result.append(cyrillic)
                i += len(digraph)
                break
        else:
            char = lowered[i]
            result.append(SINGLE_LETTERS.get(char, char))
            i += 1
    return _match_case(word, "".join(result))


def _looks_english(token: str) -> bool:
    low = token.lower()
    if low in ENGLISH_STOPWORDS or low in ENGLISH_WORDS:
        return True
    # Letters that do not occur in Macedonian Latin transliteration.
    if any(ch in low for ch in ("q", "w", "x", "y")):
        return True
    # Typical English morphology.
    if re.search(r"(ally|ively|ously|tion|sion|ment|ness|ity|ing|ed)$", low):
        return True
    return False


def _should_transliterate(token: str) -> bool:
    low = token.lower()
    if len(low) < 3:
        return False
    if low in ALLOWED_LATIN or low in LATIN_WORD_FIXES or low in JUNK_TOKENS:
        return False
    if token.isupper() and 2 <= len(token) <= 8:
        return False
    if _looks_english(token):
        return False
    return True


def _replace_phrase(text: str, phrase: str, replacement: str) -> str:
    pattern = re.compile(r"(?<![A-Za-z])" + re.escape(phrase) + r"(?![A-Za-z])", re.IGNORECASE)
    return pattern.sub(lambda m: _match_case(m.group(0), replacement), text)


def _replace_cyrillic_phrase(text: str, phrase: str, replacement: str) -> str:
    pattern = re.compile(
        r"(?<![\u0400-\u04FF])" + re.escape(phrase) + r"(?![\u0400-\u04FF])",
        re.IGNORECASE,
    )
    return pattern.sub(lambda m: _match_case(m.group(0), replacement), text)


def repair_text(text: str) -> str:
    """Apply deterministic language repairs to a generated answer."""
    text = normalize_text(text)

    # Drop known corpus watermarks.
    for junk in JUNK_TOKENS:
        text = _replace_phrase(text, junk, "")

    # Recurring Cyrillic slips (longest phrases first).
    for source, target in CYRILLIC_FIXES:
        text = _replace_cyrillic_phrase(text, source, target)

    # English phrases before single words.
    for phrase, replacement in ENGLISH_PHRASES:
        text = _replace_phrase(text, phrase, replacement)

    # Exact transliteration fixes (word boundaries).
    for latin, cyrillic in LATIN_WORD_FIXES.items():
        text = re.sub(
            r"(?<![A-Za-z])" + re.escape(latin) + r"(?![A-Za-z])",
            lambda m, c=cyrillic: _match_case(m.group(0), c),
            text,
            flags=re.IGNORECASE,
        )

    # Single English words.
    for english, macedonian in ENGLISH_WORDS.items():
        if english in {"no"}:
            # Only translate "No" when it precedes a number (e.g. "No 782/2012").
            text = re.sub(
                r"(?<![A-Za-z])No(?=\s*\d)",
                "бр.",
                text,
            )
            continue
        text = _replace_phrase(text, english, macedonian)

    # Remaining Latin tokens that are phonetically Macedonian.
    def _translit_match(match: re.Match[str]) -> str:
        token = match.group(0)
        if _should_transliterate(token):
            return _transliterate_word(token)
        return token

    text = LATIN_TOKEN_RE.sub(_translit_match, text)

    # Tidy punctuation/spacing created by removals.
    text = re.sub(r"[ \t]+([,.;:!?])", r"\1", text)
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"\s+\)", ")", text)
    text = re.sub(r" {2,}", " ", text)
    return text.strip()


def latin_noise_tokens(text: str) -> list[str]:
    """Return Latin-script tokens that are not acceptable in an MK answer."""
    noise: list[str] = []
    for token in LATIN_TOKEN_RE.findall(text or ""):
        low = token.lower()
        if low in ALLOWED_LATIN or low in JUNK_TOKENS:
            continue
        if token.isupper() and 2 <= len(token) <= 8:
            continue
        if low in LATIN_WORD_FIXES:
            noise.append(token)
            continue
        if _looks_english(token):
            noise.append(token)
            continue
        if _should_transliterate(token):
            noise.append(token)
    return noise


def has_language_noise(text: str) -> bool:
    return bool(latin_noise_tokens(text))


def citation_tags(text: str) -> set[int]:
    return {int(num) for num in CITATION_RE.findall(text or "")}


def numbers_in(text: str) -> set[str]:
    return set(NUMBER_RE.findall(text or ""))


def is_cleanup_safe(original: str, cleaned: str) -> bool:
    """Reject a cleanup rewrite that drops facts, citations or doubles noise."""
    if not cleaned or len(cleaned) < max(20, int(len(original) * 0.5)):
        return False
    if citation_tags(cleaned) != citation_tags(original):
        return False
    if not numbers_in(original).issubset(numbers_in(cleaned)):
        return False
    if len(latin_noise_tokens(cleaned)) > len(latin_noise_tokens(original)):
        return False
    return True


def looks_macedonian(text: str) -> bool:
    return bool(CYRILLIC_RE.search(text or ""))
