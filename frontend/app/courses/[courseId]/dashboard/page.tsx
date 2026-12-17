"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import { apiJson } from "@/lib/api";

interface ConceptMastery {
  concept_id: string;
  concept_name: string;
  mastery_pct: number;
  attempts: number;
}

interface MasteryResponse {
  course_id: string;
  concepts: ConceptMastery[];
}

interface InsightResponse {
  summary: string;
  weak_concepts: string[];
  recommended_action: string;
}

export default function TeacherDashboardPage() {
  const { courseId } = useParams<{ courseId: string }>();
  const [concepts, setConcepts] = useState<ConceptMastery[]>([]);
  const [insight, setInsight] = useState<InsightResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingInsight, setLoadingInsight] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const data = await apiJson<MasteryResponse>(`/courses/${courseId}/mastery`);
        setConcepts(data.concepts);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not load mastery data.");
      } finally {
        setLoading(false);
      }
    }
    if (courseId) load();
  }, [courseId]);

  const handleGenerateInsight = async () => {
    setLoadingInsight(true);
    setError("");
    try {
      const data = await apiJson<InsightResponse>(
        `/courses/${courseId}/mastery/insight`,
        { method: "POST" }
      );
      setInsight(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate AI insight.");
    } finally {
      setLoadingInsight(false);
    }
  };

  const getBarColor = (pct: number) => {
    if (pct >= 70) return "#16a34a"; // green
    if (pct >= 50) return "#f59e0b"; // amber
    return "#dc2626"; // red
  };

  if (loading) return <div className="p-8 text-gray-600">Loading mastery dashboard...</div>;

  return (
    <main className="mx-auto max-w-4xl p-6 space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border bg-white/90 p-5 shadow-sm">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Class Mastery Dashboard</h1>
          <p className="text-sm text-gray-500">
            Average student score (%) per extracted concept
          </p>
        </div>
        <button
          onClick={handleGenerateInsight}
          disabled={loadingInsight || concepts.every((c) => c.attempts === 0)}
          className="rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          {loadingInsight ? "Analyzing..." : "Generate AI Insight"}
        </button>
      </header>

      {error && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-amber-800">
          {error}
        </div>
      )}

      {/* 5.1: Mastery Bar Chart */}
      <section className="rounded-2xl border bg-white/90 p-6 shadow-sm">
        <h2 className="mb-4 text-lg font-semibold text-gray-900">Concept Mastery (%)</h2>
        {concepts.length === 0 ? (
          <p className="py-12 text-center text-sm text-gray-500">
            No concepts found for this course yet. Upload a deck and extract concepts first.
          </p>
        ) : (
          <div className="h-80 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={concepts} margin={{ top: 10, right: 20, left: 0, bottom: 40 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis
                  dataKey="concept_name"
                  angle={-20}
                  textAnchor="end"
                  interval={0}
                  tick={{ fontSize: 12 }}
                />
                <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 12 }} />
                <Tooltip
                  formatter={(value: number) => [`${value}%`, "Mastery"]}
                />
                <Bar dataKey="mastery_pct" radius={[8, 8, 0, 0]}>
                  {concepts.map((entry) => (
                    <Cell key={entry.concept_id} fill={getBarColor(entry.mastery_pct)} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      {/* 5.2: AI Insight Summary */}
      <section className="rounded-2xl border border-indigo-100 bg-indigo-50/60 p-6 shadow-sm space-y-3">
        <h2 className="text-lg font-semibold text-indigo-950">AI Insight Summary</h2>
        {!insight ? (
          <p className="text-sm text-indigo-900/70">
            Click <strong>Generate AI Insight</strong> above to analyze weak concepts and get a next-lecture recommendation.
          </p>
        ) : (
          <div className="space-y-3 text-sm text-gray-800">
            <p>{insight.summary}</p>
            {insight.weak_concepts.length > 0 && (
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-gray-900">Needs attention:</span>
                {insight.weak_concepts.map((name) => (
                  <span
                    key={name}
                    className="rounded-full bg-red-100 px-3 py-0.5 text-xs font-semibold text-red-800"
                  >
                    {name}
                  </span>
                ))}
              </div>
            )}
            <p className="rounded-xl bg-white p-3 border border-indigo-100">
              <strong className="text-indigo-700">Next lecture action:</strong>{" "}
              {insight.recommended_action}
            </p>
          </div>
        )}
      </section>
    </main>
  );
}