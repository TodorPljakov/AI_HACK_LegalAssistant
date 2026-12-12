import re
from openai import OpenAI

from .config import Settings
from .models import (
    ChatMessageInput,
    ChatResponse,
    Citation,
    GroundingReport,
)
from .retriever import HybridLegalRetriever, ScoredChunk
from .text_cleanup import (
    is_cleanup_safe,
    repair_text,
)


CITATION_TAG_RE = re.compile(r"\[(\d+)\]")

SYSTEM_PROMPT_MK = """Ти си „Право на дофат“ — пријателски и прецизен правен асистент за граѓани на Северна Македонија.
Твојата цел е да им помогнеш на луѓе без правно знаење лесно да ги разберат своите права и обврски според законите.

ПРАВИЛА ЗА ОДГОВАРАЊЕ:
1. Пишувај на јасен, природен и разбирлив македонски јазик (кирилица). Објаснувај ги правните поими со секојдневни зборови.
2. Потпирај се ИСКЛУЧИВО на дадените законски извори подолу ([1], [2], ...). НИКОГАШ не измислувај броеви на членови, рокови или закони што не се во изворите.
3. Секоја конкретна правна информација, право, обврска или рок веднаш поткрепи ја со ознака на изворот во облик [1], [2] итн. (пример: „Имате право на најмалку 20 работни дена годишен одмор [1].“).
4. Структурирај го одговорот вака:
   - **Краток одговор:** Директен одговор во 1–2 реченици.
   - **Што значи законот за вас:** Јасно објаснување на правата, условите и роковите со [N] цитати.
   - **Што можете да направите следно:** Практични чекори за граѓанинот (на пр. писмено барање, пријава до инспекторат или надлежна институција ако е наведена во изворите).
5. Ако во дадените извори нема доволно информации за прашањето, искрено кажи го тоа и посочи што недостасува, без да нагаѓаш.
6. На крајот кратко потсети дека ова е информативно објаснување, а не формален правен совет од адвокат.

СТРОГО ЈАЗИЧНО ПРАВИЛО (најважно):
- Целиот одговор мора да биде на македонски јазик, ИСКЛУЧИВО со кирилски букви.
- НИКОГАШ не пишувај македонски збор со латиница. Погрешно: „najmalku“, „rabotni“, „dena“. Точно: „најмалку“, „работни“, „дена“.
- НИКОГАШ не вметнувај англиски зборови или фрази. Погрешно: „alternatively“, „concept“, „Ministry of Interior“. Точно: „алтернативно“, „концептот“, „Министерството за внатрешни работи“.
- Ако не знаеш соодветен македонски збор, употреби друг едноставен македонски збор. Не преминувај на друг јазик.
- Пред да одговориш, тивко провери дали секој збор е правилен македонски збор напишан со кирилица."""


CLEANUP_PROMPT_MK = """Ти си лектор за македонски правен текст. Добиваш одговор од правен асистент што содржи јазични грешки. Поправи го САМО јазикот:
- секој македонски збор напишан со латиница претвори го во кирилица („najmalku“ → „најмалку“);
- замени ги англиските зборови и фрази со соодветен македонски израз;
- поправи неразбирливи, расипани или погрешно напишани зборови и граматика;
- НЕ менувај ги фактите, бројките, роковите, броевите на членови, имињата на законите и ознаките за цитирање [1], [2]...
- Задржи ја истата структура и Markdown.
- Користи стандарден македонски јазик: отстрани руски, српски, украински или бугарски форми (на пр. „управлява“ → „управува“, „исключоци“ → „исклучоци“) и поправи ги падежите, предлозите и членовите.
Врати САМО поправениот текст, без никаков коментар или објаснување."""


def _make_excerpt(text: str, query: str, max_len: int = 240) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= max_len:
        return clean
    sentences = re.split(r"(?<=[.!?])\s+", clean)
    query_words = {w.lower() for w in re.findall(r"[\u0400-\u04FFa-zA-Z0-9]{3,}", query)}
    best_sentence = sentences[0]
    best_hits = -1
    for sent in sentences:
        hits = sum(1 for w in query_words if w in sent.lower())
        if hits > best_hits:
            best_hits = hits
            best_sentence = sent
    if len(best_sentence) <= max_len:
        return best_sentence
    return best_sentence[: max_len - 1].rstrip() + "…"


def _extract_plain_summary(answer: str) -> str:
    lines = [line.strip() for line in answer.splitlines() if line.strip()]
    for line in lines:
        cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
        cleaned = re.sub(r"^[-•*]\s*", "", cleaned)
        if cleaned.lower().startswith("краток одговор:"):
            rest = cleaned.split(":", 1)[1].strip()
            if rest:
                return rest
        if not cleaned.startswith("#") and len(cleaned) > 25:
            return cleaned[:220] + ("…" if len(cleaned) > 220 else "")
    return answer[:220]


def _suggest_follow_ups(citations: list[Citation]) -> list[str]:
    if not citations:
        return [
            "Кои закони се моментално вчитани во системот?",
            "Кои се моите основни права како потрошувач?",
        ]
    top_cat = citations[0].category
    suggestions_by_cat = {
        "Работни односи": [
            "Што да направам ако работодавачот не ми исплати плата навреме?",
            "Колку дена годишен одмор ми следуваат според законот?",
            "Кој е отказниот рок кога јас давам отказ?",
        ],
        "Потрошувачки права": [
            "Во кој рок можам да вратам производ купен преку интернет?",
            "Што ако производот се расипе повеќе пати во гаранција?",
            "Каде да пријавам ако продавницата одбива рекламација?",
        ],
        "Домување и закуп": [
            "Колкав отказен рок мора да ми даде газдата пред иселување?",
            "Дали договорот за закуп мора да биде писмен?",
            "Кој е рокот за иселување ако има судска пресуда?",
        ],
        "Лични податоци": [
            "Кога смее приватна компанија да ми ја копира личната карта?",
            "Како да побарам бришење на моите лични податоци?",
            "Каде се поднесува пријава за злоупотреба на лични податоци?",
        ],
        "Уставни права": [
            "Кои се моите права ако ме приведе полиција?",
            "Дали смее полиција да влезе во мојот дом без налог?",
            "Кога можам да се обратам до Народниот правобранител?",
        ],
        "Договори и долгови": [
            "За колку време застаруваат неплатени сметки за струја и вода?",
            "Како се поднесува приговор за застареност на долг?",
            "Колкав е рокот за барање отштета за причинета штета?",
        ],
        "Сообраќај и прекршоци": [
            "Во кој рок можам да платам половина (50%) од сообраќајната казна?",
            "Што ако не се согласувам со издадениот платен налог?",
            "Какви казни се предвидени за возење под дејство на алкохол?",
        ],
        "Семејно и наследно право": [
            "Која е разликата меѓу спогодбен развод и развод по тужба?",
            "Како се определува старателството и алиментацијата за дете?",
            "Какви итни мерки постојат при семејно насилство?",
        ],
        "Кривично и јавен интерес": [
            "Што да направам ако сум жртва на онлајн измама?",
            "Што претставува нужна одбрана според законот?",
            "Како сум заштитен ако пријавам корупција како укажувач?",
        ],
    }
    return suggestions_by_cat.get(
        top_cat,
        [
            f"Кои практични чекори ги предвидува {citations[0].law_title}?",
            "Дали има рокови на кои треба да внимавам?",
        ],
    )[:3]


def _build_extractive_fallback(
    question: str,
    scored: list[ScoredChunk],
    reason: str,
) -> tuple[str, str, GroundingReport]:
    if not scored:
        answer = (
            "**Краток одговор:** Во моментов во вчитаниот правен корпус не пронајдов одредба "
            "што директно одговара на вашето прашање.\n\n"
            "**Што можете да направите следно:**\n"
            "- Обидете се да го преформулирате прашањето со поконкретни зборови (на пр. „плата“, „рекламација“, „закуп“, „лична карта“).\n"
            "- Или додајте го соодветниот закон во папката `data/legal_corpus/` и кликнете „Освежи индекс“."
        )
        return (
            answer,
            "Не беа пронајдени соодветни законски одредби во вчитаниот корпус.",
            GroundingReport(
                total_citations_used=0,
                verified_citations=0,
                mode="extractive_fallback",
                note=reason,
            ),
        )

    top_items = scored[:3]
    lead = top_items[0].chunk
    lead_excerpt = _make_excerpt(lead.text, question, max_len=240)

    lines = [
        f"**Краток одговор:** Според **{lead.law_title}** ({lead.article}), {lead_excerpt} [1]",
        "",
        "**Што значи законот за вас (релевантни одредби):**",
    ]
    for idx, item in enumerate(top_items, 1):
        c = item.chunk
        title_part = f" — {c.article_title}" if c.article_title else ""
        excerpt = _make_excerpt(c.text, question, max_len=280)
        lines.append(f"- **{c.law_title}, {c.article}{title_part}:** {excerpt} [{idx}]")

    lines.extend(
        [
            "",
            "**Што можете да направите следно:**",
            "- Кликнете на ознаките `[1]`, `[2]` за да го прочитате целиот текст на секој законски член во страничниот панел.",
            "- Чувајте писмени докази (договор, фискална сметка, е-пошта или пораки) кога ги остварувате вашите права.",
            "",
            "*Напомена: Ова е информативен приказ на пронајдените законски членови, а не формален правен совет.*",
        ]
    )
    answer = "\n".join(lines)
    report = GroundingReport(
        total_citations_used=len(top_items),
        verified_citations=len(top_items),
        mode="extractive_fallback",
        note=reason,
    )
    return answer, _extract_plain_summary(answer), report


def _polish_answer(
    client: OpenAI,
    model: str,
    answer: str,
    extra_kwargs: dict,
) -> str:
    """Repair Latin/English leakage and, when needed, ask the model to proofread.

    The deterministic repairs always run.  A second, language-only LLM pass is
    triggered only when suspicious Latin tokens remain, so normal answers keep
    their latency.  The rewrite is rejected if it loses citations, numbers or
    introduces more noise than it fixes.
    """
    repaired = repair_text(answer)
    # Always run the proofreading pass: it also catches pure-Cyrillic garbles
    # (e.g. "регулава", "вашниот") that deterministic checks cannot detect.
    try:
        completion = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": CLEANUP_PROMPT_MK},
                {"role": "user", "content": answer},
            ],
            temperature=0.0,
            max_tokens=1400,
            **extra_kwargs,
        )
        cleaned = (completion.choices[0].message.content or "").strip()
        cleaned = repair_text(cleaned)
        if is_cleanup_safe(answer, cleaned):
            return cleaned
    except Exception:
        # Never fail a request because the optional proofreading pass failed.
        pass
    return repaired


class LegalRAGService:
    def __init__(self, settings: Settings, retriever: HybridLegalRetriever) -> None:
        self.settings = settings
        self.retriever = retriever

    def answer_question(
        self,
        question: str,
        history: list[ChatMessageInput],
        category_filter: str | None = None,
        top_k: int | None = None,
    ) -> ChatResponse:
        k = top_k or self.settings.top_k_results
        scored = self.retriever.search(question, top_k=k, category_filter=category_filter)

        citations: list[Citation] = []
        context_blocks: list[str] = []
        for idx, item in enumerate(scored, 1):
            c = item.chunk
            citations.append(
                Citation(
                    index=idx,
                    chunk_id=c.chunk_id,
                    law_id=c.law_id,
                    law_title=c.law_title,
                    category=c.category,
                    source_type=c.source_type,
                    article=c.article,
                    article_title=c.article_title,
                    section=c.section,
                    excerpt=_make_excerpt(c.text, question),
                    full_text=c.text,
                    source_file=c.source_file,
                    score=item.score,
                    cited_in_answer=False,
                )
            )
            title_suffix = f" ({c.article_title})" if c.article_title else ""
            context_blocks.append(
                f"[{idx}] {c.law_title} | {c.source_type} | {c.article}{title_suffix}\n{c.text}"
            )

        if not scored:
            answer, summary, grounding = _build_extractive_fallback(
                question,
                scored,
                "Не се пронајдени соодветни одредби во корпусот.",
            )
            return ChatResponse(
                answer=answer,
                plain_summary=summary,
                citations=[],
                grounding=grounding,
                follow_up_questions=_suggest_follow_ups([]),
            )

        if not self.settings.is_llm_configured():
            answer, summary, grounding = _build_extractive_fallback(
                question,
                scored,
                "Работи во локален режим без API клуч. Поставете OPENAI_API_KEY во .env за целосни одговори со VEZILKA LLM.",
            )
            for idx in range(min(3, len(citations))):
                citations[idx].cited_in_answer = True
            return ChatResponse(
                answer=answer,
                plain_summary=summary,
                citations=citations,
                grounding=grounding,
                follow_up_questions=_suggest_follow_ups(citations),
            )

        # Call VEZILKA / OpenAI-compatible LLM endpoint
        context_str = "\n\n---\n\n".join(context_blocks)
        messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT_MK}]
        for turn in history[-4:]:
            messages.append({"role": turn.role, "content": turn.content})
        messages.append(
            {
                "role": "user",
                "content": (
                    f"Прашање на граѓанинот:\n{question}\n\n"
                    f"Законски извори од корпусот (цитирај со [1], [2], ...):\n\n{context_str}"
                ),
            }
        )

        try:
            client = OpenAI(
                base_url=self.settings.openai_base_url.strip(),
                api_key=self.settings.openai_api_key.strip(),
                timeout=45.0,
            )
            extra_kwargs = (
                {"extra_body": {"chat_template_kwargs": {"enable_thinking": False}}}
                if "qwen4" in self.settings.llm_model.lower()
                else {}
            )
            completion = client.chat.completions.create(
                model=self.settings.llm_model,
                messages=messages,
                temperature=0.1,
                max_tokens=1100,
                **extra_kwargs,
            )
            answer = (completion.choices[0].message.content or "").strip()
            if not answer:
                raise ValueError("Empty model response")

            answer = _polish_answer(
                client,
                self.settings.llm_model,
                answer,
                extra_kwargs,
            )

            raw_tags = [int(num) for num in CITATION_TAG_RE.findall(answer)]
            unique_tags = list(dict.fromkeys(raw_tags))
            verified = 0
            for tag in unique_tags:
                if 1 <= tag <= len(citations):
                    citations[tag - 1].cited_in_answer = True
                    verified += 1

            # Strip out-of-range hallucinated citation indices if any appeared
            invalid_tags = [tag for tag in unique_tags if tag < 1 or tag > len(citations)]
            if invalid_tags:
                for bad in invalid_tags:
                    answer = answer.replace(f"[{bad}]", "")

            grounding = GroundingReport(
                total_citations_used=len(unique_tags),
                verified_citations=verified,
                mode="llm_grounded",
                note=(
                    f"Верификувани {verified} од {len(unique_tags)} цитати директно од законскиот корпус."
                    if unique_tags
                    else "Одговорот е генериран врз основа на пронајдените законски членови."
                ),
            )
            return ChatResponse(
                answer=answer,
                plain_summary=_extract_plain_summary(answer),
                citations=citations,
                grounding=grounding,
                follow_up_questions=_suggest_follow_ups(citations),
            )
        except Exception as exc:
            answer, summary, grounding = _build_extractive_fallback(
                question,
                scored,
                f"LLM сервисот не е достапен ({type(exc).__name__}); прикажан е директен извадок од законите.",
            )
            for idx in range(min(3, len(citations))):
                citations[idx].cited_in_answer = True
            return ChatResponse(
                answer=answer,
                plain_summary=summary,
                citations=citations,
                grounding=grounding,
                follow_up_questions=_suggest_follow_ups(citations),
            )
