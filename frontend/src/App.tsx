import { useCallback, useEffect, useRef, useState } from "react";
import {
  Briefcase,
  Car,
  FileText,
  Home,
  Loader2,
  SendHorizontal,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
} from "lucide-react";
import { fetchHealth, sendChatQuestion } from "./api";
import { ChatMessage } from "./components/ChatMessage";
import { CitationDrawer } from "./components/CitationDrawer";
import { Header } from "./components/Header";
import { LawBrowserModal } from "./components/LawBrowserModal";
import { SettingsModal } from "./components/SettingsModal";
import type { ChatMessageItem, Citation, HealthResponse } from "./types";

const STARTER_CARDS = [
  {
    icon: Briefcase,
    category: "Работни односи",
    title: "Доцнење со плата",
    question: "Работодавецот ми доцни со плата — кои се моите права и каде да пријавам?",
  },
  {
    icon: ShoppingBag,
    category: "Потрошувачки права",
    title: "Онлајн купување и враќање",
    question: "Нарачав производ преку интернет, дали можам да го вратам и за колку дена?",
  },
  {
    icon: Home,
    category: "Домување и закуп",
    title: "Отказен рок за стан",
    question: "Газдата сака да ме исели од станот — колкав отказен рок ми следува?",
  },
  {
    icon: ShieldCheck,
    category: "Лични податоци",
    title: "Копирање на лична карта",
    question: "Дали смее приватна компанија или хотел да ми ја фотокопира личната карта?",
  },
  {
    icon: Car,
    category: "Сообраќај и прекршоци",
    title: "Половина казна за 8 дена",
    question: "Добив сообраќајна казна — во кој рок можам да платам само 50% и што ако не се согласувам?",
  },
  {
    icon: FileText,
    category: "Договори и долгови",
    title: "Застарени сметки и долгови",
    question: "За колку време застаруваат неплатени сметки за струја, вода и кирија?",
  },
];

export default function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [input, setInput] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<string>("Сите");
  const [sending, setSending] = useState(false);

  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);
  const [lawBrowserOpen, setLawBrowserOpen] = useState(false);
  const [lawBrowserInitialId, setLawBrowserInitialId] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);

  const bottomRef = useRef<HTMLDivElement | null>(null);

  const loadHealth = useCallback(() => {
    fetchHealth()
      .then(setHealth)
      .catch(() => {
        // backend may still be starting
      });
  }, []);

  useEffect(() => {
    loadHealth();
  }, [loadHealth]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const handleSubmit = async (questionText?: string) => {
    const trimmed = (questionText ?? input).trim();
    if (!trimmed || sending) return;

    const userMsg: ChatMessageItem = {
      id: `u-${Date.now()}`,
      role: "user",
      content: trimmed,
    };

    const history = messages.slice(-6).map((m) => ({
      role: m.role,
      content: m.content,
    }));

    setMessages((prev) => [...prev, userMsg]);
    if (!questionText) setInput("");
    setSending(true);

    try {
      const resp = await sendChatQuestion({
        question: trimmed,
        history,
        categoryFilter: selectedCategory,
      });

      const assistantMsg: ChatMessageItem = {
        id: `a-${Date.now()}`,
        role: "assistant",
        content: resp.answer,
        citations: resp.citations,
        grounding: resp.grounding,
        followUps: resp.follow_up_questions,
      };
      setMessages((prev) => [...prev, assistantMsg]);
      if (resp.citations.length > 0) {
        setActiveCitation(resp.citations[0]);
      }
    } catch (err) {
      const errorMsg: ChatMessageItem = {
        id: `e-${Date.now()}`,
        role: "assistant",
        content: "",
        error:
          err instanceof Error
            ? `Не можев да се поврзам со серверот: ${err.message}`
            : "Настана грешка при пребарувањето.",
      };
      setMessages((prev) => [...prev, errorMsg]);
    } finally {
      setSending(false);
    }
  };

  const categories = ["Сите", ...(health?.categories ?? [])];
  const latestAssistantId = [...messages]
    .reverse()
    .find((m) => m.role === "assistant")?.id;

  return (
    <div className="flex min-h-screen flex-col bg-white text-zinc-950">
      <Header
        health={health}
        hasMessages={messages.length > 0}
        onOpenLaws={() => {
          setLawBrowserInitialId(null);
          setLawBrowserOpen(true);
        }}
        onOpenSettings={() => setSettingsOpen(true)}
        onNewChat={() => {
          setMessages([]);
          setActiveCitation(null);
        }}
      />

      {/* Category pill bar */}
      <div className="border-b border-zinc-200 bg-zinc-50/80">
        <div className="mx-auto flex max-w-6xl items-center gap-2 overflow-x-auto px-4 py-2.5 sm:px-6">
          <span className="shrink-0 text-xs font-semibold text-zinc-500">
            Област:
          </span>
          {categories.map((cat) => {
            const active = selectedCategory === cat;
            return (
              <button
                key={cat}
                type="button"
                onClick={() => setSelectedCategory(cat)}
                className={`shrink-0 rounded-full px-3 py-1 text-xs font-semibold transition ${
                  active
                    ? "bg-zinc-950 text-sky-300 shadow-xs"
                    : "bg-white text-zinc-700 ring-1 ring-zinc-200 hover:border-sky-300 hover:bg-sky-50 hover:text-zinc-950"
                }`}
              >
                {cat}
              </button>
            );
          })}
        </div>
      </div>

      {/* Main workspace */}
      <main className="mx-auto flex w-full max-w-6xl flex-1 gap-5 px-4 py-5 sm:px-6">
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="flex-1 space-y-5 pb-4">
            {messages.length === 0 ? (
              <div className="mx-auto max-w-3xl py-4 sm:py-6">
                <div className="rounded-3xl border border-zinc-200 bg-white p-6 shadow-xs sm:p-8">
                  <div className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-700 ring-1 ring-sky-200">
                    <Sparkles className="h-3.5 w-3.5 text-sky-500" />
                    <span>Едноставно објаснување со точни законски членови</span>
                  </div>
                  <h2 className="mt-3 text-2xl font-extrabold tracking-tight text-zinc-950 sm:text-3xl">
                    Разберете ги вашите права без правен жаргон
                  </h2>
                  <p className="mt-2 text-sm leading-relaxed text-zinc-600 sm:text-base">
                    Опишете ја вашата ситуација со секојдневни зборови на македонски.
                    Асистентот ги пребарува законите, ви ги објаснува правата разбирливо и
                    го посочува точниот член што можете веднаш да го проверите.
                  </p>

                  <div className="mt-6 grid gap-3 sm:grid-cols-2">
                    {STARTER_CARDS.map((card) => {
                      const Icon = card.icon;
                      return (
                        <button
                          key={card.title}
                          type="button"
                          onClick={() => handleSubmit(card.question)}
                          className="group flex flex-col items-start rounded-2xl border border-zinc-200 bg-zinc-50/70 p-4 text-left transition hover:border-sky-400 hover:bg-sky-50/40"
                        >
                          <div className="flex items-center gap-2">
                            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-zinc-950 text-sky-400 transition group-hover:bg-sky-500 group-hover:text-white">
                              <Icon className="h-4 w-4" />
                            </span>
                            <span className="text-xs font-bold uppercase tracking-wide text-sky-700">
                              {card.category}
                            </span>
                          </div>
                          <p className="mt-2.5 text-sm font-bold text-zinc-950">
                            {card.title}
                          </p>
                          <p className="mt-1 text-xs leading-relaxed text-zinc-600">
                            {card.question}
                          </p>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <ChatMessage
                  key={msg.id}
                  message={msg}
                  activeCitationId={activeCitation?.chunk_id ?? null}
                  onSelectCitation={setActiveCitation}
                  onSelectFollowUp={(q) => handleSubmit(q)}
                  isLatestAssistant={msg.id === latestAssistantId}
                />
              ))
            )}

            {sending && (
              <div className="flex items-center gap-3 rounded-2xl border border-sky-200 bg-sky-50/50 px-4 py-3.5 text-sm text-zinc-700">
                <Loader2 className="h-4 w-4 animate-spin text-sky-600" />
                <span>Ги пребарувам релевантните закони и членови...</span>
              </div>
            )}

            <div ref={bottomRef} />
          </div>

          {/* Sticky composer */}
          <div className="sticky bottom-0 bg-gradient-to-t from-white via-white to-transparent pt-3 pb-2">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSubmit();
              }}
              className="flex items-end gap-2 rounded-2xl border border-zinc-300 bg-white p-2 shadow-sm focus-within:border-sky-500 focus-within:ring-2 focus-within:ring-sky-100"
            >
              <textarea
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    handleSubmit();
                  }
                }}
                placeholder="Напишете го вашето прашање (на пр. „Дали имам право на отпремнина ако ме прогласат за технолошки вишок?“)"
                className="max-h-36 min-h-[44px] flex-1 resize-none bg-transparent px-3 py-2.5 text-sm text-zinc-950 placeholder:text-zinc-400 focus:outline-none"
              />
              <button
                type="submit"
                disabled={!input.trim() || sending}
                className="inline-flex h-11 shrink-0 items-center gap-2 rounded-xl bg-zinc-950 px-4 text-sm font-semibold text-white transition hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-45"
              >
                <span className="hidden sm:inline">Прашај</span>
                <SendHorizontal className="h-4 w-4 text-sky-400" />
              </button>
            </form>
            <p className="mt-2 text-center text-[11px] text-zinc-500">
              Информативен водич за граѓани · Одговорите се темелат на вчитаниот правен корпус и не заменуваат правен совет од адвокат.
            </p>
          </div>
        </div>

        <CitationDrawer
          citation={activeCitation}
          onClose={() => setActiveCitation(null)}
          onOpenLaw={(lawId) => {
            setLawBrowserInitialId(lawId);
            setLawBrowserOpen(true);
          }}
        />
      </main>

      <LawBrowserModal
        open={lawBrowserOpen}
        initialLawId={lawBrowserInitialId}
        onClose={() => setLawBrowserOpen(false)}
        onCorpusUpdated={loadHealth}
      />

      <SettingsModal
        open={settingsOpen}
        health={health}
        onClose={() => setSettingsOpen(false)}
        onCorpusUpdated={loadHealth}
      />
    </div>
  );
}
