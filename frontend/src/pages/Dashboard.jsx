import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Users,
  TrendingUp,
  Award,
  ThumbsUp,
  Download,
  Upload,
  Filter,
  RotateCcw,
  Search,
  RefreshCw,
  ArrowUpRight,
  AlertCircle,
  Mail,
  Briefcase,
  Trash2,
} from 'lucide-react';
import { useToast } from '../components/ui';
import { apiFetch } from '../api';

const SCORE_BUCKETS = [
  { label: '0–20', min: 0, max: 20 },
  { label: '21–40', min: 21, max: 40 },
  { label: '41–60', min: 41, max: 60 },
  { label: '61–80', min: 61, max: 80 },
  { label: '81–100', min: 81, max: 100 },
];

const RECOMMENDED_THRESHOLD = 70;

function getId(item) {
  return item?.id || item?._id || '';
}

function getInitials(name = '') {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return '—';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

function getScoreTone(score) {
  if (score >= 75) {
    return {
      stroke: 'rgb(var(--c-sage))',
      bar: 'bg-sage',
      text: 'text-sage-deep',
      badge: 'bg-sage-soft border-sage-border text-sage-deep',
    };
  }
  if (score >= 50) {
    return {
      stroke: 'rgb(var(--c-bronze))',
      bar: 'bg-bronze',
      text: 'text-bronze-deep',
      badge: 'bg-bronze-soft border-bronze-border text-bronze-deep',
    };
  }
  return {
    stroke: 'rgb(var(--c-rust))',
    bar: 'bg-rust',
    text: 'text-rust',
    badge: 'bg-rust-soft border-rust-border text-rust',
  };
}

function getRankBadgeClass(rank) {
  if (rank === 1) return 'bg-bronze-soft border-bronze-border text-bronze-deep';
  if (rank === 2) return 'bg-sage-soft border-sage-border text-sage-deep';
  if (rank === 3) return 'bg-stone border-muted/30 text-ink';
  return 'bg-canvas border-hairline text-muted';
}

function ScoreRing({ score, failed = false }) {
  const safeScore = Math.max(0, Math.min(100, Math.round(Number(score) || 0)));
  const radius = 26;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference - (safeScore / 100) * circumference;
  const tone = getScoreTone(safeScore);

  return (
    <div className="relative w-16 h-16 shrink-0 flex items-center justify-center">
      <svg className="w-16 h-16 -rotate-90" viewBox="0 0 64 64" aria-hidden="true">
        <circle
          cx="32"
          cy="32"
          r={radius}
          fill="none"
          stroke="rgb(var(--c-stone))"
          strokeWidth="5"
        />
        <circle
          cx="32"
          cy="32"
          r={radius}
          fill="none"
          stroke={tone.stroke}
          strokeWidth="5"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
          className="transition-all duration-300 ease-out"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center leading-none">
        <span className={`font-metric ${failed ? 'text-[10px]' : 'text-[13px]'} font-semibold ${failed ? 'text-rust' : tone.text}`}>
          {failed ? 'Failed' : `${safeScore}%`}
        </span>
        {!failed && (
          <span className="text-[9px] text-muted mt-0.5 tracking-[0.02em]">
            match
          </span>
        )}
      </div>
    </div>
  );
}

function CategoryBar({ label, value, max, barClass }) {
  const safeValue = Math.max(0, Number(value) || 0);
  const pct = max > 0 ? Math.min(100, Math.round((safeValue / max) * 100)) : 0;

  return (
    <div className="grid grid-cols-[96px_1fr_36px] items-center gap-2.5 text-xs">
      <span className="text-muted truncate">{label}</span>
      <div className="h-1.5 rounded-full bg-stone overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-300 ${barClass}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      <span className="font-metric text-ink/85 text-right">{pct}%</span>
    </div>
  );
}

function StatusDonut({ shortlisted, consider, belowThreshold, total }) {
  const segments = [
    { label: 'Shortlisted (≥75)', count: shortlisted, color: 'rgb(var(--c-sage))', dot: 'bg-sage' },
    { label: 'Consider (50–74)', count: consider, color: 'rgb(var(--c-bronze))', dot: 'bg-bronze' },
    { label: 'Below 50', count: belowThreshold, color: 'var(--chart-muted)', dot: 'bg-[var(--chart-muted)]' },
  ];

  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  let cumulative = 0;

  return (
    <div className="flex items-center gap-5">
      <div className="relative w-28 h-28 shrink-0 flex items-center justify-center">
        <svg className="w-28 h-28 -rotate-90" viewBox="0 0 112 112" aria-hidden="true">
          <circle
            cx="56"
            cy="56"
            r={radius}
            fill="none"
            stroke="rgb(var(--c-stone))"
            strokeWidth="12"
          />
          {total > 0 &&
            segments.map((seg) => {
              if (seg.count <= 0) return null;
              const fraction = seg.count / total;
              const dashLength = fraction * circumference;
              const dashOffset = -cumulative * circumference;
              cumulative += fraction;
              return (
                <circle
                  key={seg.label}
                  cx="56"
                  cy="56"
                  r={radius}
                  fill="none"
                  stroke={seg.color}
                  strokeWidth="12"
                  strokeDasharray={`${dashLength} ${circumference}`}
                  strokeDashoffset={dashOffset}
                  className="transition-all duration-300"
                />
              );
            })}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center leading-none">
          <span className="font-metric text-xl font-semibold text-ink">{total}</span>
          <span className="text-[10px] text-muted mt-1 uppercase tracking-[0.06em]">
            Total
          </span>
        </div>
      </div>

      <div className="flex-1 space-y-2.5 min-w-0">
        {segments.map((seg) => {
          const pct = total > 0 ? Math.round((seg.count / total) * 100) : 0;
          return (
            <div key={seg.label} className="flex items-center justify-between gap-2 text-xs">
              <span className="flex items-center gap-2 text-ink/85 truncate">
                <span className={`w-2 h-2 rounded-full shrink-0 ${seg.dot}`} />
                <span className="truncate">{seg.label}</span>
              </span>
              <span className="font-metric text-muted shrink-0">
                <strong className="text-ink font-medium">{seg.count}</strong> ({pct}%)
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function Dashboard() {
  const navigate = useNavigate();
  const { toast } = useToast();

  const [jobs, setJobs] = useState([]);
  const [candidates, setCandidates] = useState([]);
  const [evaluations, setEvaluations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState(null);
  const [candidateToDelete, setCandidateToDelete] = useState(null);
  const [isDeletingCandidate, setIsDeletingCandidate] = useState(false);

  // Filters
  const [selectedJobId, setSelectedJobId] = useState('all');
  const [minScore, setMinScore] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [skillFilter, setSkillFilter] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');

  const loadDashboardData = useCallback(async () => {
    setLoading(true);
    setFetchError(null);
    try {
      const [jobsRes, candsRes] = await Promise.all([
        apiFetch('/api/jobs'),
        apiFetch('/api/candidates'),
      ]);

      if (!jobsRes.ok && !candsRes.ok) {
        throw new Error('Unable to load recruitment data from the server.');
      }

      const jobsData = jobsRes.ok ? await jobsRes.json() : [];
      const candsData = candsRes.ok ? await candsRes.json() : [];

      const safeJobs = Array.isArray(jobsData) ? jobsData : [];
      const safeCandidates = Array.isArray(candsData) ? candsData : [];
      const hasCandidateList = candsRes.ok;

      setJobs(safeJobs);
      setCandidates(safeCandidates);

      const candidateMap = new Map(safeCandidates.map((c) => [getId(c), c]));

      // Fetch real saved rankings for each job
      const rankingResults = await Promise.all(
        safeJobs.map(async (job) => {
          const jid = getId(job);
          if (!jid) return [];
          try {
            const res = await apiFetch(`/api/jobs/${jid}/rankings`);
            if (!res.ok) return [];
            const data = await res.json();
            const list = Array.isArray(data?.rankings) ? data.rankings : [];
            return list
              .filter((item) => !hasCandidateList || candidateMap.has(item.candidate_id))
              .map((item) => {
                const cand = candidateMap.get(item.candidate_id);
                return {
                  ...item,
                  job_id: jid,
                  job_title: job.title || 'Untitled Role',
                  job_must_have_skills: job.must_have_skills || [],
                  candidate_name: cand?.name || `Candidate ${String(item.candidate_id || '').slice(-6)}`,
                  candidate_email: cand?.email || '',
                  candidate_skills: cand?.skills || [],
                  match_score: Number(item.match_score) || 0,
                  score_breakdown: {
                    must_have_score: Number(item.score_breakdown?.must_have_score) || 0,
                    nice_to_have_score: Number(item.score_breakdown?.nice_to_have_score) || 0,
                    experience_score: Number(item.score_breakdown?.experience_score) || 0,
                  },
                };
              });
          } catch {
            return [];
          }
        })
      );

      const merged = rankingResults
        .flat()
        .sort((a, b) => b.match_score - a.match_score);

      setEvaluations(merged);
    } catch (err) {
      setFetchError(err.message || 'Failed to load live dashboard data.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboardData();
  }, [loadDashboardData]);

  const confirmDeleteCandidate = async () => {
    if (!candidateToDelete?.id) return;

    setIsDeletingCandidate(true);
    try {
      const response = await apiFetch(`/api/candidates/${candidateToDelete.id}`, {
        method: 'DELETE',
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.detail || `Failed to delete candidate (HTTP ${response.status})`);
      }

      setCandidateToDelete(null);
      toast({
        title: 'Candidate deleted',
        description: `Removed the candidate and ${data.deleted_evaluations ?? 0} evaluation(s), plus linked interview and onboarding data.`,
      });
      await loadDashboardData();
    } catch (error) {
      toast({
        title: 'Could not delete candidate',
        description: error.message || 'The candidate and associated records were not deleted.',
        variant: 'destructive',
      });
    } finally {
      setIsDeletingCandidate(false);
    }
  };

  // Dynamic skill options extracted from real jobs & candidates
  const availableSkills = useMemo(() => {
    const skillSet = new Set();
    const scopedJobs =
      selectedJobId === 'all'
        ? jobs
        : jobs.filter((j) => getId(j) === selectedJobId);
    scopedJobs.forEach((j) => {
      (j.must_have_skills || []).forEach((s) => s && skillSet.add(s));
      (j.nice_to_have_skills || []).forEach((s) => s && skillSet.add(s));
    });
    evaluations.forEach((ev) => {
      (ev.candidate_skills || []).forEach((s) => s && skillSet.add(s));
    });
    return Array.from(skillSet).sort((a, b) => a.localeCompare(b));
  }, [jobs, evaluations, selectedJobId]);

  // Apply live filters
  const filteredRows = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return evaluations
      .filter((row) => {
        if (selectedJobId !== 'all' && row.job_id !== selectedJobId) return false;
        if (minScore !== 'all' && row.match_score < Number(minScore)) return false;
        if (statusFilter !== 'all' && (row.status || 'completed') !== statusFilter) return false;
        if (skillFilter !== 'all') {
          const allRowSkills = [
            ...(row.candidate_skills || []),
            ...(row.job_must_have_skills || []),
          ].map((s) => s.toLowerCase());
          const missing = (row.not_found_skills || []).map((s) => s.toLowerCase());
          const target = skillFilter.toLowerCase();
          if (!allRowSkills.includes(target) || missing.includes(target)) return false;
        }
        if (q) {
          const hay = `${row.candidate_name} ${row.candidate_email} ${row.job_title}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      })
      .sort((a, b) => b.match_score - a.match_score)
      .map((row, index) => ({ ...row, displayRank: index + 1 }));
  }, [evaluations, selectedJobId, minScore, statusFilter, skillFilter, searchQuery]);

  // KPI Metrics (100% derived from live data)
  const metrics = useMemo(() => {
    const scoredRows = filteredRows.filter((row) => row.status !== 'failed');
    const count = scoredRows.length;
    if (count === 0) {
      return {
        evaluatedCount: 0,
        highestScore: null,
        averageScore: null,
        recommendedCount: 0,
        avgMustHavePct: 0,
        avgNiceToHavePct: 0,
        avgExperiencePct: 0,
        shortlisted: 0,
        consider: 0,
        belowThreshold: 0,
        buckets: SCORE_BUCKETS.map((b) => ({ ...b, count: 0 })),
      };
    }

    const scores = scoredRows.map((r) => r.match_score);
    const highestScore = Math.round(Math.max(...scores));
    const averageScore = Math.round(scores.reduce((sum, s) => sum + s, 0) / count);
    const recommendedCount = scoredRows.filter((r) => r.match_score >= RECOMMENDED_THRESHOLD).length;

    const avgMustHave =
      scoredRows.reduce((s, r) => s + r.score_breakdown.must_have_score, 0) / count;
    const avgNiceToHave =
      scoredRows.reduce((s, r) => s + r.score_breakdown.nice_to_have_score, 0) / count;
    const avgExperience =
      scoredRows.reduce((s, r) => s + r.score_breakdown.experience_score, 0) / count;

    const shortlisted = scoredRows.filter((r) => r.match_score >= 75).length;
    const consider = scoredRows.filter((r) => r.match_score >= 50 && r.match_score < 75).length;
    const belowThreshold = scoredRows.filter((r) => r.match_score < 50).length;

    const buckets = SCORE_BUCKETS.map((bucket) => ({
      ...bucket,
      count:       scoredRows.filter(
        (r) => r.match_score >= bucket.min && r.match_score <= bucket.max
      ).length,
    }));

    return {
      evaluatedCount: count,
      highestScore,
      averageScore,
      recommendedCount,
      avgMustHavePct: Math.min(100, Math.round((avgMustHave / 70) * 100)),
      avgNiceToHavePct: Math.min(100, Math.round((avgNiceToHave / 15) * 100)),
      avgExperiencePct: Math.min(100, Math.round((avgExperience / 15) * 100)),
      shortlisted,
      consider,
      belowThreshold,
      buckets,
    };
  }, [filteredRows]);

  const scoredEvaluationCount = evaluations.filter((row) => row.status !== 'failed').length;
  const maxBucketCount = useMemo(
    () => Math.max(1, ...metrics.buckets.map((b) => b.count)),
    [metrics.buckets]
  );

  const selectedJob = useMemo(
    () => jobs.find((j) => getId(j) === selectedJobId),
    [jobs, selectedJobId]
  );

  const hasActiveFilters =
    selectedJobId !== 'all' ||
    minScore !== 'all' ||
    statusFilter !== 'all' ||
    skillFilter !== 'all' ||
    searchQuery.trim() !== '';

  const resetFilters = () => {
    setSelectedJobId('all');
    setMinScore('all');
    setStatusFilter('all');
    setSkillFilter('all');
    setSearchQuery('');
  };

  const handleExportCsv = () => {
    if (filteredRows.length === 0) return;
    const headers = [
      'Rank',
      'Candidate',
      'Email',
      'Role',
      'Match Score',
      'Must-Have (/70)',
      'Nice-to-Have (/15)',
      'Experience (/15)',
      'Status',
      'Failure Reason',
    ];
    const escapeCell = (val) => `"${String(val ?? '').replace(/"/g, '""')}"`;
    const csvRows = [
      headers.map(escapeCell).join(','),
      ...filteredRows.map((r) =>
        [
          r.displayRank,
          r.candidate_name,
          r.candidate_email,
          r.job_title,
          r.status === 'failed' ? '' : r.match_score,
          r.status === 'failed' ? '' : r.score_breakdown.must_have_score,
          r.status === 'failed' ? '' : r.score_breakdown.nice_to_have_score,
          r.status === 'failed' ? '' : r.score_breakdown.experience_score,
          r.status || 'completed',
          r.failure_reason || '',
        ]
          .map(escapeCell)
          .join(',')
      ),
    ];
    const blob = new Blob([csvRows.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `hirewise-candidates-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      {/* Editorial Header */}
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-4 pb-6 border-b border-hairline">
        <div>
          <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted mb-1.5">
            Overview
          </p>
          <h1 className="font-display text-[28px] font-semibold tracking-[-0.025em] text-ink leading-tight">
            Dashboard
          </h1>
          <p className="text-sm text-muted mt-1.5 font-metric">
            {selectedJob
              ? `${selectedJob.title} · ${metrics.evaluatedCount} scored`
              : `${jobs.length} ${jobs.length === 1 ? 'role' : 'roles'} · ${candidates.length} ${candidates.length === 1 ? 'candidate' : 'candidates'} · ${scoredEvaluationCount} scored`}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={loadDashboardData}
            className="btn-secondary px-3 py-2 text-xs"
            title="Refresh live data"
          >
            <RefreshCw
              className={`w-3.5 h-3.5 text-muted ${loading ? 'animate-spin' : ''}`}
              strokeWidth={1.75}
            />
            <span>Refresh</span>
          </button>
          <button
            type="button"
            onClick={handleExportCsv}
            disabled={filteredRows.length === 0}
            className="btn-secondary px-3.5 py-2 text-xs"
          >
            <Download className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} />
            <span>Export CSV</span>
          </button>
          <button
            type="button"
            onClick={() => navigate('/upload')}
            className="btn-primary px-4 py-2 text-xs"
          >
            <Upload className="w-3.5 h-3.5" strokeWidth={1.75} />
            <span>Upload &amp; Analyze</span>
          </button>
        </div>
      </div>

      {/* Live fetch warning (only shown if backend returns an error) */}
      {fetchError && (
        <div className="flex items-start gap-3 p-4 rounded-card bg-rust-soft/70 border border-rust-border text-sm text-rust">
          <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" strokeWidth={1.75} />
          <div className="flex-1">
            <p className="font-medium">Could not load live data</p>
            <p className="text-xs opacity-90 mt-0.5">{fetchError}</p>
          </div>
          <button
            type="button"
            onClick={loadDashboardData}
            className="text-xs font-medium underline underline-offset-2 shrink-0"
          >
            Retry
          </button>
        </div>
      )}

      {/* 4 KPI Cards Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="card-editorial-interactive p-5 flex items-center gap-4">
          <div className="w-11 h-11 rounded-[10px] bg-forest-soft border border-forest-border flex items-center justify-center text-forest shrink-0">
            <Users className="w-5 h-5" strokeWidth={1.65} />
          </div>
          <div className="min-w-0">
            <p className="font-display text-[10.5px] font-semibold uppercase tracking-[0.07em] text-muted truncate">
              Total Candidates
            </p>
            <h3 className="font-metric text-[27px] font-semibold tracking-[-0.025em] text-ink leading-tight mt-0.5">
              {loading ? '—' : hasActiveFilters ? filteredRows.length : candidates.length}
            </h3>
            <p className="text-[11px] text-muted mt-0.5 truncate">
              {hasActiveFilters ? `${metrics.evaluatedCount} scored matches` : `${scoredEvaluationCount} scored`}
            </p>
          </div>
        </div>

        <div className="card-editorial-interactive p-5 flex items-center gap-4">
          <div className="w-11 h-11 rounded-[10px] bg-sage-soft border border-sage-border flex items-center justify-center text-success shrink-0">
            <TrendingUp className="w-5 h-5" strokeWidth={1.65} />
          </div>
          <div className="min-w-0">
            <p className="font-display text-[10.5px] font-semibold uppercase tracking-[0.07em] text-muted truncate">
              Highest Score
            </p>
            <h3 className="font-metric text-[27px] font-semibold tracking-[-0.025em] text-ink leading-tight mt-0.5">
              {loading ? '—' : metrics.highestScore !== null ? `${metrics.highestScore}%` : '—'}
            </h3>
            <p className="text-[11px] text-muted mt-0.5 truncate">Top match score</p>
          </div>
        </div>

        <div className="card-editorial-interactive p-5 flex items-center gap-4">
          <div className="w-11 h-11 rounded-[10px] bg-gold-soft border border-gold-border flex items-center justify-center text-gold-deep shrink-0">
            <Award className="w-5 h-5" strokeWidth={1.65} />
          </div>
          <div className="min-w-0">
            <p className="font-display text-[10.5px] font-semibold uppercase tracking-[0.07em] text-muted truncate">
              Average Score
            </p>
            <h3 className="font-metric text-[27px] font-semibold tracking-[-0.025em] text-ink leading-tight mt-0.5">
              {loading ? '—' : metrics.averageScore !== null ? `${metrics.averageScore}%` : '—'}
            </h3>
            <p className="text-[11px] text-muted mt-0.5 truncate">Across evaluated</p>
          </div>
        </div>

        <div className="card-editorial-interactive p-5 flex items-center gap-4">
          <div className="w-11 h-11 rounded-[10px] bg-forest text-[#FFFEF9] dark:text-[#101613] flex items-center justify-center shrink-0 shadow-[0_2px_6px_rgba(23,60,50,0.16)]">
            <ThumbsUp className="w-5 h-5" strokeWidth={1.65} />
          </div>
          <div className="min-w-0">
            <p className="font-display text-[10.5px] font-semibold uppercase tracking-[0.07em] text-muted truncate">
              Recommended
            </p>
            <h3 className="font-metric text-[27px] font-semibold tracking-[-0.025em] text-ink leading-tight mt-0.5">
              {loading ? '—' : metrics.recommendedCount}
            </h3>
            <p className="text-[11px] text-muted mt-0.5 truncate">
              Match score ≥ {RECOMMENDED_THRESHOLD}%
            </p>
          </div>
        </div>
      </div>

      {/* Main 2-Column Workspace: Filter Panel + Ranked Candidates */}
      <div className="grid grid-cols-1 lg:grid-cols-[264px_1fr] gap-6 items-start">
        {/* Filter Sidebar Card */}
        <aside className="card-editorial p-5 space-y-5">
          <div className="flex items-center justify-between pb-3 border-b border-hairline">
            <div className="flex items-center gap-2 text-sm font-display font-semibold text-ink">
              <Filter className="w-4 h-4 text-sage-deep" strokeWidth={1.75} />
              <span>Filters</span>
            </div>
            {hasActiveFilters && (
              <button
                type="button"
                onClick={resetFilters}
                className="text-[11px] font-medium text-muted hover:text-ink transition-colors"
              >
                Clear
              </button>
            )}
          </div>

          <div className="space-y-4">
            <div>
              <label className="label-editorial mb-1.5">Search</label>
              <div className="relative">
                <Search
                  className="w-3.5 h-3.5 text-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                  strokeWidth={1.75}
                />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Name, email, role..."
                  className="input-editorial py-2 pl-9 text-xs"
                />
              </div>
            </div>

            <div>
              <label className="label-editorial mb-1.5">Job Position</label>
              <select
                value={selectedJobId}
                onChange={(e) => setSelectedJobId(e.target.value)}
                className="input-editorial py-2 text-xs bg-surface"
              >
                <option value="all">All Positions ({jobs.length})</option>
                {jobs.map((job) => (
                  <option key={getId(job)} value={getId(job)}>
                    {job.title}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="label-editorial mb-1.5">Minimum Score</label>
              <select
                value={minScore}
                onChange={(e) => setMinScore(e.target.value)}
                className="input-editorial py-2 text-xs bg-surface"
              >
                <option value="all">All Scores</option>
                <option value="80">80% and above</option>
                <option value="60">60% and above</option>
                <option value="40">40% and above</option>
              </select>
            </div>

            <div>
              <label className="label-editorial mb-1.5">Skill</label>
              <select
                value={skillFilter}
                onChange={(e) => setSkillFilter(e.target.value)}
                className="input-editorial py-2 text-xs bg-surface"
              >
                <option value="all">All Skills ({availableSkills.length})</option>
                {availableSkills.map((skill) => (
                  <option key={skill} value={skill}>
                    {skill}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="label-editorial mb-1.5">Evaluation Status</label>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="input-editorial py-2 text-xs bg-surface"
              >
                <option value="all">All Statuses</option>
                <option value="completed">Completed</option>
                <option value="provisional">Provisional</option>
                <option value="stale">Stale</option>
                <option value="failed">Failed</option>
              </select>
            </div>
          </div>

          <button
            type="button"
            onClick={resetFilters}
            disabled={!hasActiveFilters}
            className="btn-secondary w-full py-2 text-xs"
          >
            <RotateCcw className="w-3.5 h-3.5" strokeWidth={1.75} />
            <span>Reset Filters</span>
          </button>
        </aside>

        {/* Ranked Candidate List */}
        <section className="card-editorial overflow-hidden min-w-0">
          <div className="hidden md:grid grid-cols-[52px_minmax(190px,1.2fr)_80px_minmax(210px,1.2fr)_160px] gap-4 px-6 py-3 bg-stone/75 border-b border-hairline font-display text-[10.5px] font-semibold uppercase tracking-[0.07em] text-muted">
            <span>Rank</span>
            <span>Candidate</span>
            <span className="text-center">Match</span>
            <span>Score Breakdown</span>
            <span className="text-right">Action</span>
          </div>

          {loading ? (
            <div className="p-10 space-y-4">
              {[1, 2, 3].map((n) => (
                <div
                  key={n}
                  className="h-20 rounded-control bg-canvas animate-pulse border border-hairline/60"
                />
              ))}
            </div>
          ) : filteredRows.length === 0 ? (
            <div className="px-6 py-14 text-center">
              <div className="w-11 h-11 rounded-control bg-stone border border-hairline flex items-center justify-center mx-auto mb-3.5 text-ink/60">
                <Users className="w-5 h-5" strokeWidth={1.6} />
              </div>
              <h3 className="font-display text-[15px] font-semibold text-ink">
                {evaluations.length === 0
                  ? 'No evaluated candidates yet'
                  : 'No candidates match your filters'}
              </h3>
              <p className="text-xs text-muted mt-1.5 max-w-md mx-auto leading-relaxed">
                {evaluations.length === 0
                  ? candidates.length > 0
                    ? `${candidates.length} candidate${candidates.length === 1 ? '' : 's'} uploaded. Run an evaluation on Upload & Analyze to populate live rankings and analytics.`
                    : 'Create a job description, upload resumes, and run evaluation to see live rankings, match rings, and score breakdowns here.'
                  : 'Try loosening the minimum score, role, or skill filter to view more results.'}
              </p>
              <div className="mt-5 flex items-center justify-center gap-2.5">
                {hasActiveFilters && evaluations.length > 0 ? (
                  <button type="button" onClick={resetFilters} className="btn-secondary text-xs">
                    Reset Filters
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => navigate('/upload')}
                    className="btn-primary text-xs px-5"
                  >
                    <Upload className="w-3.5 h-3.5" strokeWidth={1.75} />
                    <span>Upload &amp; Analyze</span>
                  </button>
                )}
              </div>
            </div>
          ) : (
            <div className="divide-y divide-hairline">
              {filteredRows.map((row) => (
                <div
                  key={`${row.job_id}-${row.candidate_id}`}
                  className="px-6 py-4 grid grid-cols-1 md:grid-cols-[52px_minmax(190px,1.2fr)_80px_minmax(210px,1.2fr)_160px] gap-4 items-center transition-colors duration-150 hover:bg-canvas/60"
                >
                  {/* Rank */}
                  <div>
                    <span
                      className={`inline-flex items-center justify-center w-8 h-8 rounded-full border font-metric text-xs font-semibold ${getRankBadgeClass(row.displayRank)}`}
                    >
                      {row.displayRank}
                    </span>
                  </div>

                  {/* Candidate Info */}
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="w-10 h-10 rounded-full bg-forest text-[#FFFEF9] dark:text-[#101613] flex items-center justify-center font-display text-xs font-semibold shrink-0 ring-1 ring-gold/35">
                      {getInitials(row.candidate_name)}
                    </div>
                    <div className="min-w-0">
                      <p className="font-display text-sm font-semibold text-ink truncate">
                        {row.candidate_name}
                      </p>
                      <p className="text-xs text-muted flex items-center gap-1.5 mt-0.5 truncate">
                        <Briefcase className="w-3 h-3 shrink-0" strokeWidth={1.6} />
                        <span className="truncate">{row.job_title}</span>
                      </p>
                      {row.candidate_email && (
                        <p className="text-[11px] text-muted/90 flex items-center gap-1.5 mt-0.5 truncate">
                          <Mail className="w-3 h-3 shrink-0" strokeWidth={1.6} />
                          <span className="truncate">{row.candidate_email}</span>
                        </p>
                      )}
                    </div>
                  </div>

                  {/* Match Ring */}
                  <div className="flex md:justify-center">
                    <ScoreRing score={row.match_score} failed={row.status === 'failed'} />
                  </div>

                  {/* Breakdown Bars */}
                  <div className="space-y-1.5 min-w-0">
                    {row.status === 'failed' ? (
                      <p className="text-xs text-rust">{row.failure_reason || 'Evaluation failed; rerun evaluation.'}</p>
                    ) : (
                      <>
                        <CategoryBar
                          label="Must-Have"
                          value={row.score_breakdown.must_have_score}
                          max={70}
                          barClass="bg-sage"
                        />
                        <CategoryBar
                          label="Nice-to-Have"
                          value={row.score_breakdown.nice_to_have_score}
                          max={15}
                          barClass="bg-bronze"
                        />
                        <CategoryBar
                          label="Experience"
                          value={row.score_breakdown.experience_score}
                          max={15}
                          barClass="bg-muted-sage"
                        />
                      </>
                    )}
                  </div>

                  {/* Action */}
                  <div className="flex md:justify-end items-center gap-2">
                    <button
                      type="button"
                      onClick={() => navigate(`/candidates?jobId=${row.job_id}`)}
                      className="btn-secondary px-3 py-1.5 text-xs whitespace-nowrap"
                    >
                      <span>View Profile</span>
                      <ArrowUpRight className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} />
                    </button>
                    <button
                      type="button"
                      onClick={() => setCandidateToDelete({
                        id: row.candidate_id,
                        name: row.candidate_name,
                      })}
                      className="inline-flex items-center justify-center rounded-control border border-hairline bg-surface p-2 text-muted transition-colors hover:border-rust-border hover:bg-rust-soft hover:text-rust"
                      aria-label={`Delete ${row.candidate_name}`}
                      title="Delete candidate and all associated data"
                    >
                      <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Bottom 3 Analytics Cards Row */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Match Score Distribution */}
        <div className="card-editorial p-6 flex flex-col">
          <div className="flex items-center justify-between mb-5">
            <h3 className="font-display text-[15px] font-semibold text-ink">
              Match Score Distribution
            </h3>
            <span className="font-metric text-[11px] text-muted">Count</span>
          </div>

          <div className="flex-1 flex items-end justify-between gap-2.5 min-h-[132px] pt-4 border-b border-hairline pb-2">
            {metrics.buckets.map((bucket) => {
              const heightPct =
                metrics.evaluatedCount > 0
                  ? Math.max(bucket.count > 0 ? 12 : 3, Math.round((bucket.count / maxBucketCount) * 100))
                  : 3;
              return (
                <div key={bucket.label} className="flex-1 flex flex-col items-center gap-1.5 h-full justify-end">
                  <span className="font-metric text-[11px] font-medium text-ink/80">
                    {bucket.count}
                  </span>
                  <div
                    className={`w-full max-w-[34px] rounded-t-md transition-all duration-300 ${
                      bucket.count > 0
                        ? bucket.min >= 61
                          ? 'bg-sage'
                          : 'bg-bronze/80'
                        : 'bg-stone'
                    }`}
                    style={{ height: `${heightPct}%` }}
                  />
                </div>
              );
            })}
          </div>
          <div className="flex items-center justify-between gap-2.5 pt-2">
            {metrics.buckets.map((bucket) => (
              <span
                key={bucket.label}
                className="flex-1 text-center font-metric text-[10px] text-muted"
              >
                {bucket.label}
              </span>
            ))}
          </div>
        </div>

        {/* Average Score by Category */}
        <div className="card-editorial p-6 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-5">
            <h3 className="font-display text-[15px] font-semibold text-ink">
              Average by Category
            </h3>
            <span className="font-metric text-[11px] text-muted">70 / 15 / 15</span>
          </div>

          <div className="space-y-4 my-auto">
            {[
              { label: 'Must-Have Skills', pct: metrics.avgMustHavePct, bar: 'bg-forest', weight: '70 pts max' },
              { label: 'Nice-to-Have Skills', pct: metrics.avgNiceToHavePct, bar: 'bg-gold', weight: '15 pts max' },
              { label: 'Experience Match', pct: metrics.avgExperiencePct, bar: 'bg-muted-sage', weight: '15 pts max' },
            ].map((cat) => (
              <div key={cat.label} className="space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-ink/85 font-medium">{cat.label}</span>
                  <span className="font-metric text-ink">
                    {cat.pct}% <span className="text-muted text-[10px]">({cat.weight})</span>
                  </span>
                </div>
                <div className="h-2 rounded-full bg-stone overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${cat.bar}`}
                    style={{ width: `${cat.pct}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Candidate Status Donut */}
        <div className="card-editorial p-6 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-5">
            <h3 className="font-display text-[15px] font-semibold text-ink">
              Candidate Status
            </h3>
            <span className="font-metric text-[11px] text-muted">Live split</span>
          </div>

          <div className="my-auto">
            <StatusDonut
              shortlisted={metrics.shortlisted}
              consider={metrics.consider}
              belowThreshold={metrics.belowThreshold}
              total={metrics.evaluatedCount}
            />
          </div>
        </div>
      </div>

      {candidateToDelete && (
        <div className="fixed inset-0 bg-[#202622]/45 backdrop-blur-sm z-50 flex items-center justify-center p-6">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="delete-candidate-title"
            className="w-full max-w-lg bg-surface border border-hairline rounded-card p-6 shadow-popover"
          >
            <h2 id="delete-candidate-title" className="font-display text-lg font-semibold text-ink">
              Delete {candidateToDelete.name}?
            </h2>
            <p className="text-sm text-muted mt-2">
              This permanently deletes the candidate and their evaluations, interview guides, and onboarding records across all jobs.
            </p>
            <div className="flex justify-end gap-3 mt-6">
              <button
                type="button"
                onClick={() => setCandidateToDelete(null)}
                disabled={isDeletingCandidate}
                className="btn-secondary px-4"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmDeleteCandidate}
                disabled={isDeletingCandidate}
                className="btn-destructive px-4 bg-rust text-white border-rust hover:bg-rust-hover"
              >
                {isDeletingCandidate ? 'Deleting...' : 'Delete candidate'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
