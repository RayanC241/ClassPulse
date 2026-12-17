"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { apiJson, jsonHeaders } from "@/lib/api";

interface StudentQuestion {
  id: string;
  kind: "mcq" | "short";
  prompt: string;
  options: string[] | null;
  position: number;
}

interface StudentQuiz {
  id: string;
  title: string;
  questions: StudentQuestion[];
}

interface GradedItem {
  question_id: string;
  kind: "mcq" | "short";
  score: number;
  max_score: number;
  is_correct?: boolean;
  correct_index?: number;
  confidence: number;
  needs_review: boolean;
  feedback: string;
}

interface SubmitResult {
  total_score: number;
  total_possible: number;
  percentage: number;
  flagged_for_review: number;
  results: GradedItem[];
}

export default function TakeQuizPage() {
  const { quizId } = useParams<{ quizId: string }>();
  const [quiz, setQuiz] = useState<StudentQuiz | null>(null);
  const [mcqAnswers, setMcqAnswers] = useState<Record<string, number>>({});
  const [shortAnswers, setShortAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<SubmitResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const data = await apiJson<StudentQuiz>(`/student/quizzes/${quizId}`);
        setQuiz(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not load quiz.");
      } finally {
        setLoading(false);
      }
    }
    if (quizId) load();
  }, [quizId]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!quiz) return;
    setSubmitting(true);
    setError("");
    try {
      const answers = quiz.questions.map((q) => ({
        question_id: q.id,
        selected_index: q.kind === "mcq" ? (mcqAnswers[q.id] ?? null) : null,
        text_answer: q.kind === "short" ? (shortAnswers[q.id] ?? "") : null,
      }));
      const res = await apiJson<SubmitResult>(`/student/quizzes/${quizId}/submit`, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify({ answers }),
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit quiz.");
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) return <div className="p-8 text-gray-600">Loading quiz...</div>;
  if (!quiz) return <div className="p-8 text-red-600">{error || "Quiz not found."}</div>;

  const resultMap = new Map(result?.results.map((r) => [r.question_id, r]));

  return (
    <main className="mx-auto max-w-3xl p-6 space-y-6">
      <header className="rounded-2xl border bg-white/90 p-5 shadow-sm">
        <h1 className="text-2xl font-bold text-gray-900">{quiz.title}</h1>
        {result && (
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <span className="rounded-xl bg-indigo-600 px-4 py-1.5 text-sm font-bold text-white">
              Score: {result.total_score} / {result.total_possible} ({result.percentage}%)
            </span>
            {result.flagged_for_review > 0 && (
              <span className="rounded-xl bg-amber-100 px-3 py-1.5 text-xs font-semibold text-amber-800">
                {result.flagged_for_review} short answer(s) flagged for teacher review
              </span>
            )}
          </div>
        )}
      </header>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        {quiz.questions.map((q, idx) => {
          const graded = resultMap.get(q.id);
          return (
            <section key={q.id} className="rounded-2xl border bg-white/90 p-5 shadow-sm space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wide text-indigo-600">
                  Q{idx + 1} · {q.kind === "mcq" ? "Multiple Choice" : "Short Answer"}
                </span>
                {graded && (
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                      graded.needs_review
                        ? "bg-amber-100 text-amber-800"
                        : graded.score === graded.max_score
                        ? "bg-green-100 text-green-800"
                        : "bg-red-100 text-red-800"
                    }`}
                  >
                    {graded.score}/{graded.max_score}
                    {graded.needs_review ? " · Needs review" : ""}
                  </span>
                )}
              </div>

              <p className="text-sm font-medium text-gray-900">{q.prompt}</p>

              {q.kind === "mcq" && q.options && (
                <div className="space-y-2">
                  {q.options.map((opt, optIdx) => (
                    <label
                      key={optIdx}
                      className="flex cursor-pointer items-center gap-3 rounded-lg border px-3 py-2 text-sm hover:bg-gray-50"
                    >
                      <input
                        type="radio"
                        name={q.id}
                        disabled={!!result}
                        checked={mcqAnswers[q.id] === optIdx}
                        onChange={() =>
                          setMcqAnswers((prev) => ({ ...prev, [q.id]: optIdx }))
                        }
                        className="h-4 w-4 accent-indigo-600"
                      />
                      <span>{opt}</span>
                    </label>
                  ))}
                </div>
              )}

              {q.kind === "short" && (
                <textarea
                  disabled={!!result}
                  value={shortAnswers[q.id] || ""}
                  onChange={(e) =>
                    setShortAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))
                  }
                  rows={3}
                  placeholder="Write your answer here..."
                  className="w-full rounded-xl border p-3 text-sm focus:border-indigo-500 focus:outline-none disabled:bg-gray-50"
                />
              )}

              {graded && (
                <p className="rounded-lg bg-gray-50 px-3 py-2 text-xs text-gray-700">
                  <strong>Feedback:</strong> {graded.feedback}
                  {graded.kind === "short" && ` (AI confidence: ${Math.round(graded.confidence * 100)}%)`}
                </p>
              )}
            </section>
          );
        })}

        {!result && (
          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-xl bg-indigo-600 py-3 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {submitting ? "Grading your answers..." : "Submit Quiz"}
          </button>
        )}
      </form>
    </main>
  );
}