"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { apiFetch, apiJson, jsonHeaders } from "@/lib/api";

interface Question {
  id: string;
  quiz_id: string;
  kind: "mcq" | "short";
  prompt: string;
  options: string[] | null;
  correct_index: number | null;
  rubric: { expected_points?: string[]; max_score?: number } | null;
  position: number;
}

interface Quiz {
  id: string;
  deck_id: string;
  title: string;
  status: "draft" | "published";
  questions: Question[];
}

export default function QuizReviewPage() {
  const { quizId } = useParams<{ quizId: string }>();
  const [quiz, setQuiz] = useState<Quiz | null>(null);
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [publishing, setPublishing] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const data = await apiJson<Quiz>(`/quizzes/${quizId}`);
        setQuiz(data);
      } catch (err) {
        setMessage(err instanceof Error ? err.message : "Could not load quiz.");
      } finally {
        setLoading(false);
      }
    }
    if (quizId) load();
  }, [quizId]);

  const updateLocal = (id: string, patch: Partial<Question>) => {
    setQuiz((prev) =>
      prev
        ? {
            ...prev,
            questions: prev.questions.map((q) => (q.id === id ? { ...q, ...patch } : q)),
          }
        : prev
    );
  };

  const handleSave = async (q: Question) => {
    setSavingId(q.id);
    setMessage("");
    try {
      await apiJson(`/questions/${q.id}`, {
        method: "PATCH",
        headers: jsonHeaders,
        body: JSON.stringify({
          prompt: q.prompt,
          options: q.kind === "mcq" ? q.options : null,
          correct_index: q.kind === "mcq" ? q.correct_index : null,
          rubric: q.kind === "short" ? q.rubric : null,
        }),
      });
      setMessage("Question saved.");
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not save question.");
    } finally {
      setSavingId(null);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Delete this question?")) return;
    try {
      const res = await apiFetch(`/questions/${id}`, { method: "DELETE" });
      if (!res.ok) throw new Error("Could not delete question.");
      setQuiz((prev) =>
        prev ? { ...prev, questions: prev.questions.filter((q) => q.id !== id) } : prev
      );
      setMessage("Question deleted.");
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not delete question.");
    }
  };

  const handleTogglePublish = async () => {
    if (!quiz) return;
    const nextStatus = quiz.status === "published" ? "draft" : "published";
    setPublishing(true);
    setMessage("");
    try {
      await apiJson(`/quizzes/${quiz.id}/status`, {
        method: "PATCH",
        headers: jsonHeaders,
        body: JSON.stringify({ status: nextStatus }),
      });
      setQuiz({ ...quiz, status: nextStatus });
      setMessage(
        nextStatus === "published"
          ? "Quiz published! Students can take it now."
          : "Quiz moved back to draft."
      );
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not update quiz status.");
    } finally {
      setPublishing(false);
    }
  };

  if (loading) return <div className="p-8 text-gray-600">Loading quiz...</div>;
  if (!quiz) return <div className="p-8 text-red-600">{message || "Quiz not found."}</div>;

  return (
    <main className="mx-auto max-w-3xl p-6 space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border bg-white/90 p-5 shadow-sm">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">{quiz.title}</h1>
          <span
            className={`mt-1 inline-block rounded-full px-3 py-0.5 text-xs font-semibold ${
              quiz.status === "published"
                ? "bg-green-100 text-green-800"
                : "bg-amber-100 text-amber-800"
            }`}
          >
            {quiz.status === "published" ? "Published" : "Draft"}
          </span>
        </div>
        <button
          onClick={handleTogglePublish}
          disabled={publishing || quiz.questions.length === 0}
          className="rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          {quiz.status === "published" ? "Unpublish (Set Draft)" : "Publish Quiz"}
        </button>
      </header>

      {message && (
        <div className="rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-2 text-sm text-indigo-800">
          {message}
        </div>
      )}

      <div className="space-y-4">
        {quiz.questions.map((q, idx) => (
          <section key={q.id} className="rounded-2xl border bg-white/90 p-5 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wide text-indigo-600">
                Q{idx + 1} · {q.kind === "mcq" ? "Multiple Choice" : "Short Answer"}
              </span>
              <button
                onClick={() => handleDelete(q.id)}
                className="text-xs font-semibold text-red-600 hover:underline"
              >
                Delete
              </button>
            </div>

            <textarea
              value={q.prompt}
              onChange={(e) => updateLocal(q.id, { prompt: e.target.value })}
              rows={2}
              className="w-full rounded-xl border p-3 text-sm text-gray-900 focus:border-indigo-500 focus:outline-none"
            />

            {q.kind === "mcq" && q.options && (
              <div className="space-y-2">
                {q.options.map((opt, optIdx) => (
                  <div key={optIdx} className="flex items-center gap-3">
                    <input
                      type="radio"
                      name={`correct-${q.id}`}
                      checked={q.correct_index === optIdx}
                      onChange={() => updateLocal(q.id, { correct_index: optIdx })}
                      className="h-4 w-4 accent-green-600"
                    />
                    <input
                      type="text"
                      value={opt}
                      onChange={(e) => {
                        const next = [...q.options!];
                        next[optIdx] = e.target.value;
                        updateLocal(q.id, { options: next });
                      }}
                      className="flex-1 rounded-lg border px-3 py-1.5 text-sm focus:border-indigo-500 focus:outline-none"
                    />
                  </div>
                ))}
                <p className="text-xs text-gray-500">Select the radio button next to the correct answer.</p>
              </div>
            )}

            {q.kind === "short" && (
              <div className="space-y-1">
                <label className="text-xs font-semibold text-gray-600">
                  Rubric expected points (one per line)
                </label>
                <textarea
                  value={(q.rubric?.expected_points || []).join("\n")}
                  onChange={(e) =>
                    updateLocal(q.id, {
                      rubric: {
                        ...(q.rubric || { max_score: 2 }),
                        expected_points: e.target.value.split("\n"),
                      },
                    })
                  }
                  rows={3}
                  className="w-full rounded-xl border p-3 text-sm text-gray-900 focus:border-indigo-500 focus:outline-none"
                />
              </div>
            )}

            <div className="flex justify-end">
              <button
                onClick={() => handleSave(q)}
                disabled={savingId === q.id}
                className="rounded-lg bg-gray-900 px-4 py-1.5 text-xs font-semibold text-white hover:bg-gray-800 disabled:opacity-50"
              >
                {savingId === q.id ? "Saving..." : "Save Changes"}
              </button>
            </div>
          </section>
        ))}
      </div>
    </main>
  );
}