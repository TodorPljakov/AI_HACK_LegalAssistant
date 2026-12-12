"""Citation-grounded RAG pipeline for Macedonian legal Q&A and situation assessment."""

from __future__ import annotations

import json
import re
from typing import Any

from backend.config import Settings
from backend.http_client import post_json
from backend.retrieval.store import LegalRetriever, RetrievedChunk

LEGAL_DISCLAIMER = (
    "Напомена: Оваа проценка е информативна и автоматски генерирана врз основа на вчитаните законски "
    "одредби (проверете ги и поновите измени во Службен весник). "
    "НЕ е совет од професионален адвокат и не заменува правна консултација со надлежен стручен/правен орган."
)

QA_SYSTEM_PROMPT = """Ти си правен асистент за македонско законодавство.
Одговарај ИСКЛУЧИВО врз основа на дадените правни извадоци (контекст).
Строги правила:
1. Не измислувај броеви на членови, ставови, закони или факти што не се во контекстот.
2. Ако контекстот не содржи доволно докази за одговор, јасно кажи дека нема доволно податоци во достапните извори.
3. Одговарај на јасен македонски јазик (или на јазикот на прашањето).
4. Објасни го значењето на одредбите на разбирлив начин и што практично значат за корисникот, но не додавај факти надвор од контекстот.
5. Контекстот може да содржи македонски и ЕУ (EUR-Lex) прописи. Секогаш наведи дали е македонски или ЕУ закон. Ако има противречност, приоритет има македонскиот закон.
6. Врати САМО валиден JSON објект со следниве полиња:
{
  "answer": "Јасен и практичен одговор со објаснување...",
  "cited_chunk_ids": ["chunk_id_1", "chunk_id_2"],
  "confidence": "high" | "medium" | "low" | "insufficient_evidence"
}"""

ASSESS_SYSTEM_PROMPT = """Ти си искусен, внимателен правен советник за македонско законодавство. Зборувај директно со корисникот, природно и човечки, прилагодено на неговата конкретна ситуација (не како шаблон).

Твојата улога: да ја разбереш ситуацијата, да дадеш сопствена стручна проценка и практичен совет што корисникот може веднаш да го примени.

ЗАДОЛЖИТЕЛНО ПРИЗЕМЈУВАЊЕ (не смее да се прекрши):
- Секој правен заклучок мора да се потпира на дадените правни извадоци (контекст). Не измислувај членови, ставови, казни, рокови, надлежности или факти што не се во контекстот.
- Ако контекстот не покрива дел од ситуацијата, кажи го отворено и одвои што е сигурно од контекстот, а што е општ практичен совет.
- Кога наведуваш правна основа, повикај се на извадоците преку cited_chunk_ids.
- Контекстот може да содржи и македонски и ЕУ (EUR-Lex) прописи. Секогаш јасно наведи дали одредбата е македонски закон или ЕУ закон. Ако има противречност, ПРИОРИТЕТ има македонскиот закон (ЕУ правото наведи го само како споредбена/контекстуална насока).

Како да одговориш (полето "answer", на јасен македонски, природен тон):
- Обрати му се на корисникот за неговата конкретна ситуација (референцирај ги фактите што ги навел).
- Дај јасно мислење: како ја гледаш ситуацијата, што е реално во негова корист, што е ризик и зошто.
- Објасни што значат релевантните одредби за ТОЈ случај (не само да ги наведеш).
- Дај конкретни следни чекори и приоритети (што да направи веднаш, што потоа). Рокови/институции спомнувај само ако се во контекстот или се општо позната, безбедна насока.
- Биди емпатичен, но чесен и професионален. Без празни општости.

Врати САМО валиден JSON објект:
{
  "answer": "Природен, прилагоден одговор со проценка, мислење и совет (2-6 кратки пасуси/точки).",
  "legal_issues": ["Клучно правно прашање 1", "..."],
  "recommended_steps": ["Конкретен чекор 1", "..."],
  "missing_facts": ["Факт што треба да се уточни 1", "..."],
  "cited_chunk_ids": ["chunk_id_1", "chunk_id_2"],
  "confidence": "high" | "medium" | "low" | "insufficient_evidence"
}"""

_DOMAIN_PLAYBOOKS: dict[str, dict[str, list[str]]] = {
    "labor_law": {
        "steps": [
            "Побарајте писмена одлука (решение за отказ или престанок на работен однос) со образложение и датум на врачување.",
            "Споредете ги условите со вашиот договор за вработување и одредбите за отказен рок / пробна работа.",
            "Зачувајте ги сите писмени докази (пораки, мејлови, платни листи) и по потреба поднесете пријава до Државниот инспекторат за труд или консултирајте адвокат за работни спорови.",
        ],
        "missing_facts": [
            "Дали имате склучен писмен договор за вработување (на определено или неопределено време) или сте на пробна работа?",
            "Дали сте примиле писмено решение за отказ и кој е наведениот основ?",
            "Колку долго работите кај работодавачот и дали постои колективен договор?",
        ],
    },
    "traffic_safety_law": {
        "steps": [
            "Проверете ги податоците во записникот / платниот налог (измерени промили g/kg, време и основ на исклучување од сообраќај).",
            "Доколку сметате дека мерењето е неточно, имате право да побарате анализа на крв/урина согласно законската постапка и да ги запазите роковите за приговор/судска заштита.",
            "Не управувајте со возило додека трае мерката за привремено одземање на возачката дозвола и консултирајте адвокат за прекршочна/кривична постапка.",
        ],
        "missing_facts": [
            "Колкаво количество алкохол (g/kg или промили) е утврдено со алкотест или анализа?",
            "Дали сте возач-почетник, професионален возач или возач со редовна дозвола?",
            "Дали имало сообраќајна незгода или материјална штета?",
        ],
    },
    "consumer_protection_law": {
        "steps": [
            "Зачувајте ги фискалната сметка, фактурата, договорот и гарантниот лист како доказ за купувањето.",
            "Поднесете писмена рекламација (приговор) до трговецот со јасно барање за отстранување на недостатокот, замена или враќање на средствата согласно законските рокови.",
            "Ако трговецот одбие или не одговори, поднесете претставка до Државниот пазарен инспекторат (ДПИ).",
        ],
        "missing_facts": [
            "Кога е купен производот/услугата и кога се појавил недостатокот?",
            "Дали купувањето е извршено во продажен објект или преку интернет (договор на далечина)?",
            "Дали поседувате фискална сметка или доказ за плаќање и писмен одговор од трговецот?",
        ],
    },
    "criminal_code": {
        "steps": [
            "Зачувајте ги сите материјални докази, сведоци, снимки, пораки и документи без да ги менувате.",
            "Доколку сте оштетен, пријавете го настанот во МВР или надлежното Јавно обвинителство; доколку сте осомничен или повикан на распит, веднаш ангажирајте адвокат.",
            "Проверете дали делото се гони по службена должност или по приватна тужба, бидејќи за тоа важат различни рокови.",
        ],
        "missing_facts": [
            "Која е вашата улога во ситуацијата (оштетен, сведок или пријавено лице)?",
            "Колкава е вредноста на штетата и дали имало насилство, закана или провала?",
            "Дали веќе е поднесена пријава во полиција или обвинителство?",
        ],
    },
}

_DEFAULT_PLAYBOOK: dict[str, list[str]] = {
    "steps": [
        "Соберете и зачувајте ги сите релевантни документи, договори, сметки и писмена комуникација со датуми.",
        "Споредете ги конкретните факти од вашата ситуација со цитираните законски членови подолу и поновите измени во Службен весник.",
        "За формално правно застапување или спор, консултирајте овластен адвокат или надлежна институција.",
    ],
    "missing_facts": [
        "Точните датуми, рокови и постоење на писмени документи или договори.",
        "Статусот на инволвираните страни и претходни преземени дејствија.",
    ],
}


def _format_citation(item: RetrievedChunk) -> dict[str, Any]:
    ch = item.chunk
    jurisdiction = str(ch.get("jurisdiction") or "MK").upper()
    return {
        "law": ch.get("law_title", ""),
        "jurisdiction": jurisdiction,
        "article": str(ch.get("article", "")),
        "paragraph": ch.get("paragraph"),
        "quoted_text": ch.get("text", ""),
        "source": ch.get("source"),
        "valid_from": ch.get("valid_from"),
        "score": item.score,
    }


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON from LLM output, stripping optional markdown code fences."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    return json.loads(cleaned)


class LegalRAGService:
    """Coordinates retrieval, LLM generation, situation assessment, and citation verification."""

    def __init__(self, retriever: LegalRetriever, settings: Settings) -> None:
        self.retriever = retriever
        self.settings = settings

    def _build_context_block(self, retrieved: list[RetrievedChunk]) -> str:
        blocks: list[str] = []
        for item in retrieved:
            ch = item.chunk
            jurisdiction = str(ch.get("jurisdiction") or "MK").upper()
            jur_label = "Македонски закон" if jurisdiction == "MK" else "ЕУ закон (EUR-Lex)"
            par_label = f", став {ch['paragraph']}" if ch.get("paragraph") else ""
            blocks.append(
                f"[{ch.get('chunk_id')}] [{jur_label}] {ch.get('law_title')} — Член/Article {ch.get('article')}{par_label} "
                f"(Извор: {ch.get('source')}, важи од: {ch.get('valid_from')}):\n"
                f"{ch.get('text')}"
            )
        return "\n\n".join(blocks)

    def _call_llm(self, question: str, retrieved: list[RetrievedChunk], mode: str) -> dict[str, Any]:
        context_block = self._build_context_block(retrieved)
        is_assess = mode == "assess"
        system_prompt = ASSESS_SYSTEM_PROMPT if is_assess else QA_SYSTEM_PROMPT
        label = "Ситуација на корисникот" if is_assess else "Прашање"
        user_prompt = (
            f"{label}: {question}\n\n"
            f"Правни извадоци:\n{context_block}\n\n"
            "Одговори само со JSON објект според инструкциите."
        )
        payload = {
            "model": self.settings.llm_model,
            "temperature": self.settings.llm_temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if self.settings.llm_disable_thinking:
            # VEZILKA/Qwen gateway: disable reasoning for faster, direct answers.
            payload["chat_template_kwargs"] = {"enable_thinking": False}
        url = f"{self.settings.llm_base_url}/chat/completions"
        response = post_json(url, payload, self.settings.llm_api_key)
        content = response["choices"][0]["message"]["content"]
        return _extract_json_object(content)

    def _extractive_qa_fallback(
        self,
        retrieved: list[RetrievedChunk],
        note: str | None = None,
    ) -> dict[str, Any]:
        top = retrieved[:2]
        summary_parts: list[str] = []
        for item in top:
            ch = item.chunk
            par_txt = f", став {ch['paragraph']}" if ch.get("paragraph") else ""
            summary_parts.append(
                f"Според {ch.get('law_title')} (Член {ch.get('article')}{par_txt}): „{ch.get('text')}“"
            )
        answer = "\n\n".join(summary_parts)
        if note:
            answer = f"{answer}\n\n({note})"
        confidence = "medium" if retrieved[0].score >= 0.45 else "low"
        return {
            "answer": answer,
            "citations": [_format_citation(item) for item in top],
            "confidence": confidence,
        }

    def _extractive_assess_fallback(
        self,
        retrieved: list[RetrievedChunk],
        note: str | None = None,
    ) -> dict[str, Any]:
        top = retrieved[:3]
        primary_law_id = str(top[0].chunk.get("law_id", ""))
        playbook = _DOMAIN_PLAYBOOKS.get(primary_law_id, _DEFAULT_PLAYBOOK)

        legal_issues: list[str] = []
        law_names: list[str] = []
        for item in top:
            ch = item.chunk
            law_title = ch.get("law_title", "")
            if law_title and law_title not in law_names:
                law_names.append(law_title)
            par_txt = f", став {ch['paragraph']}" if ch.get("paragraph") else ""
            snippet = ch.get("text", "")
            if len(snippet) > 190:
                snippet = snippet[:187].rstrip() + "..."
            legal_issues.append(f"{law_title} — Член {ch.get('article')}{par_txt}: {snippet}")

        lead_ch = top[0].chunk
        lead_par = f", став {lead_ch['paragraph']}" if lead_ch.get("paragraph") else ""
        analysis = (
            f"Моја проценка (врз основа на достапните извадоци): ситуацијата најмногу се допира со {', '.join(law_names)} "
            f"(примарно Член {lead_ch.get('article')}{lead_par}). "
            f"Од она што е наведено, постои основа да ги проверите вашите права и обврски според овие одредби, "
            f"но точниот исход зависи од клучните факти и документи. "
            f"Мој совет е прво да ги средите доказите и хронологијата, па потоа да преземете формален чекор (приговор, барање или совет од адвокат/надлежен орган)."
        )
        if note:
            analysis = f"{analysis}\n\n({note})"

        confidence = "medium" if retrieved[0].score >= 0.40 else "low"
        return {
            "answer": analysis,
            "citations": [_format_citation(item) for item in top],
            "confidence": confidence,
            "mode": "assess",
            "assessment": {
                "legal_issues": legal_issues,
                "analysis": analysis,
                "recommended_steps": playbook["steps"],
                "missing_facts": playbook["missing_facts"],
                "disclaimer": LEGAL_DISCLAIMER,
            },
        }

    def _insufficient_response(self, clean_q: str, mode: str) -> dict[str, Any]:
        mk_titles: list[str] = []
        eu_count = 0
        for ch in self.retriever.chunks:
            title = ch.get("law_title", "")
            if not title:
                continue
            jur = str(ch.get("jurisdiction") or "MK").upper()
            if jur == "EU":
                eu_count += 1
                continue
            if title not in mk_titles:
                mk_titles.append(title)
        has_cyrillic = any("\u0400" <= c <= "\u04ff" for c in clean_q)
        hint_parts = []
        if not has_cyrillic and not self.settings.embeddings_configured:
            hint_parts.append(
                "Забелешка: Ембедингите не се активни (латиница) — опишете ја ситуацијата на македонски."
            )
        if mk_titles:
            hint_parts.append("Моментално вчитани македонски закони: " + "; ".join(mk_titles) + ".")
        if eu_count:
            hint_parts.append(f"Дополнително се вчитани {eu_count} ЕУ правни акти (EUR-Lex) за споредбен контекст.")
        hint = ("\n\n" + " ".join(hint_parts)) if hint_parts else ""
        message = (
            "Не најдов доволно релевантни одредби во вчитаните извори за да дадам сигурна проценка. "
            "Опишете ја ситуацијата со повеќе факти (што се случило, кога, каде, кои документи/докази има)."
            + hint
        )
        payload: dict[str, Any] = {
            "answer": message,
            "citations": [],
            "confidence": "insufficient_evidence",
        }
        if mode == "assess":
            payload["mode"] = "assess"
            payload["assessment"] = {
                "legal_issues": [],
                "analysis": message,
                "recommended_steps": [
                    "Опишете ги фактите по ред: што се случило, кога, каде и кој бил вклучен.",
                    "Наведете дали има сведоци, документи, снимки, полициска пријава или медицински извештај.",
                    "Ако постои итна опасност, обратете се веднаш кај надлежните органи (полиција/итна помош/социјален центар).",
                ],
                "missing_facts": [],
                "disclaimer": LEGAL_DISCLAIMER,
            }
        return payload

    def answer_question(self, question: str, mode: str = "qa") -> dict[str, Any]:
        """Run retrieval + grounded Q&A or situation assessment."""
        norm_mode = "assess" if mode == "assess" else "qa"
        clean_q = question.strip()
        if not clean_q:
            return {
                "answer": "Ве молиме внесете правно прашање или опис на ситуација.",
                "citations": [],
                "confidence": "insufficient_evidence",
            }

        top_k = max(self.settings.top_k, 5) if norm_mode == "assess" else self.settings.top_k
        retrieved = self.retriever.retrieve(clean_q, top_k=top_k)
        if not retrieved or retrieved[0].score < self.settings.min_retrieval_score:
            return self._insufficient_response(clean_q, norm_mode)

        if not self.settings.llm_configured:
            if norm_mode == "assess":
                return self._extractive_assess_fallback(
                    retrieved,
                    note="Екстрактивен режим: конфигурирајте LLM_API_KEY во .env за целосна персонализирана правна анализа.",
                )
            return self._extractive_qa_fallback(
                retrieved,
                note="Екстрактивен режим: конфигурирајте LLM_API_KEY во .env за целосен синтетизиран одговор.",
            )

        try:
            llm_result = self._call_llm(clean_q, retrieved, norm_mode)
        except Exception as exc:
            if norm_mode == "assess":
                return self._extractive_assess_fallback(
                    retrieved,
                    note=f"LLM endpoint недостапен ({exc}); прикажана е проценка од директно пронајдените одредби.",
                )
            return self._extractive_qa_fallback(
                retrieved,
                note=f"LLM endpoint недостапен ({exc}); прикажани се директно пронајдените одредби.",
            )

        by_id = {item.chunk.get("chunk_id"): item for item in retrieved}
        cited_ids = llm_result.get("cited_chunk_ids") or []
        verified_items = [by_id[cid] for cid in cited_ids if cid in by_id]
        if not verified_items and llm_result.get("confidence") != "insufficient_evidence":
            verified_items = retrieved[:2] if norm_mode == "assess" else retrieved[:1]

        confidence = llm_result.get("confidence", "medium")
        if confidence not in {"high", "medium", "low", "insufficient_evidence"}:
            confidence = "medium"

        answer_text = str(llm_result.get("answer", "")).strip() or "Не можев да генерирам одговор."
        response: dict[str, Any] = {
            "answer": answer_text,
            "citations": [_format_citation(item) for item in verified_items],
            "confidence": confidence,
        }
        if norm_mode == "assess":
            response["mode"] = "assess"
            response["assessment"] = {
                "legal_issues": [str(x) for x in (llm_result.get("legal_issues") or [])],
                "analysis": answer_text,
                "recommended_steps": [str(x) for x in (llm_result.get("recommended_steps") or [])],
                "missing_facts": [str(x) for x in (llm_result.get("missing_facts") or [])],
                "disclaimer": LEGAL_DISCLAIMER,
            }
        return response
