import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { 
  LayoutDashboard, Users, ClipboardCheck, Flag, Loader2, 
  Mail, Shield, Clock, LogOut, Eye, RefreshCw,
  Users2, MapPin
} from 'lucide-react';
import { Button, useToast } from '../components/ui';
import { apiFetch } from '../api';

export default function Candidates() {
  const [searchParams, setSearchParams] = useSearchParams();
  const jobId = searchParams.get('jobId') || '';
  const [selectedJobId, setSelectedJobId] = useState(jobId || '');
  const [jobs, setJobs] = useState([]);
  const [rankings, setRankings] = useState([]);
  const [isLoading, setIsLoading] = useState(Boolean(jobId));
  const [error, setError] = useState(null);
  const [comparing, setComparing] = useState(false);
  const [selectedCandidates, setSelectedCandidates] = useState([]);
  const [showComparison, setShowComparison] = useState(false);
  const [showDecisionDialog, setShowDecisionDialog] = useState(false);
  const [decisionStatus, setDecisionStatus] = useState(null);
  const [showOnboarding, setShowOnboarding] = useState(false);
  const [hiredStatus, setHiredStatus] = useState(null);
  const [showInterviewDialog, setShowInterviewDialog] = useState(false);
  const [interviewQuestions, setInterviewQuestions] = useState([]);
  const [showRegenerateConfirm, setShowRegenerateConfirm] = useState(false);
  const [wasRegenerating, setWasRegenerating] = useState(false);
  const [isBulkProcessing, setIsBulkProcessing] = useState(false);
  const [showBulkOnboardingConfirm, setShowBulkOnboardingConfirm] = useState(false);

  const navigate = useNavigate();
  const { name } = useParams();

  // Toast setup
  const { toast } = useToast();

  // Fetch rankings for a job
  const fetchRankings = async (jobId) => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await apiFetch(`/api/jobs/${jobId}/rankings`);
      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || 'Failed to fetch rankings');
      }
      const data = await res.json();
      const rows = Array.isArray(data.rankings) ? data.rankings : [];
      setRankings(rows.map((row) => ({
        ...row,
        candidateId: row.candidate_id,
        candidateName:
          row.candidate_name || `Candidate ${String(row.candidate_id || '').slice(-6)}`,
        matchScore: row.match_score,
        evaluation: { status: row.status },
        failureReason: row.failure_reason,
        scoreBreakdown: row.score_breakdown,
        whyThisRank: row.explanation,
        matchedSkills: row.must_have_evidence || [],
        partialSkills: row.partial_skills || [],
        notFoundSkills: row.not_found_skills || [],
        gapReason: row.not_found_skills?.length
          ? `Missing required skills: ${row.not_found_skills.join(', ')}`
          : 'No required skills were missing.',
      })));
      setSelectedJobId(jobId);
    } catch (err) {
      setError(err.message);
      toast({
        title: 'Error',
        description: err.message,
        variant: 'destructive',
      });
    } finally {
      setIsLoading(false);
    }
  };

  const handleJobChange = (e) => {
    const id = e.target.value;
    setSelectedCandidates([]);
    setComparing(false);
    setSearchParams(id ? { jobId: id } : {});
  };

  const jobSelector = (
    <div className="card-editorial p-5 flex flex-col sm:flex-row sm:items-center gap-4">
      <label htmlFor="candidate-job-select" className="font-display text-[11px] font-semibold uppercase tracking-[0.07em] text-muted shrink-0">
        Active Job
      </label>
      <select
        id="candidate-job-select"
        value={selectedJobId || ''}
        onChange={handleJobChange}
        className="input-editorial sm:max-w-md py-2 bg-surface"
      >
        <option value="">-- Select a Job --</option>
        {jobs.map((job) => (
          <option key={job.id} value={job.id}>{job.title}</option>
        ))}
      </select>
    </div>
  );

  // Fetch hired status for a candidate
  const fetchHiredStatus = async (candidateId) => {
    try {
      const res = await apiFetch(`/api/jobs/${selectedJobId}/candidates/${candidateId}/decision`);
      if (!res.ok) return null;
      const data = await res.json();
      return data.decision || null;
    } catch (e) {
      return null;
    }
  };

  // Set hired status
  const handleSetHired = async (candidateId, status) => {
    setShowDecisionDialog(true);
    setDecisionStatus(status);
  };

  // Confirm decision
  const confirmDecision = async (candidateId) => {
    setShowDecisionDialog(false);
    setIsLoading(true);
    try {
      const res = await apiFetch(`/api/jobs/${selectedJobId}/candidates/${candidateId}/decision`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: decisionStatus }),
      });
      if (!res.ok) throw new Error('Failed to set decision');
      
      // Refresh hired status
      const status = await fetchHiredStatus(candidateId);
      setHiredStatus(status);
      
      toast({
        title: 'Success',
        description: 'Hiring decision updated',
      });
      
      // Close dialog
      setShowDecisionDialog(false);
    } catch (err) {
      toast({
        title: 'Error',
        description: err.message,
        variant: 'destructive',
      });
    } finally {
      setIsLoading(false);
    }
  };

  // Generate or open interview questions
  const handleInterviewQuestions = async (candidateId) => {
    setShowInterviewDialog(true);
    setInterviewQuestions([]);
    
    try {
      const res = await apiFetch(`/api/jobs/${selectedJobId}/candidates/${candidateId}/interview`, {
        method: 'POST',
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || 'Failed to load or generate interview questions.');
      }
      setInterviewQuestions(data.questions || []);
    } catch (err) {
      toast({
        title: 'Error',
        description: err.message,
        variant: 'destructive',
      });
    }
  };

  const generateSelectedInterviewGuides = async () => {
    if (!selectedJobId || selectedCandidates.length === 0) return;

    setIsBulkProcessing(true);
    const succeeded = [];
    const failures = [];
    const emailIssues = [];
    for (const candidateId of selectedCandidates) {
      const candidateName =
        rankings.find((candidate) => candidate.candidateId === candidateId)?.candidateName || candidateId;
      try {
        const response = await apiFetch(
          `/api/jobs/${selectedJobId}/candidates/${candidateId}/interview`,
          { method: 'POST' }
        );
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
          throw new Error(data.detail || `HTTP ${response.status}`);
        }
        succeeded.push(candidateId);
        if (!data.email_sent) {
          emailIssues.push(`${candidateName}: ${data.email_error || 'Invitation email was not sent.'}`);
        }
      } catch (err) {
        failures.push(`${candidateName}: ${err.message}`);
      }
    }

    setIsBulkProcessing(false);
    const hasIssues = failures.length > 0 || emailIssues.length > 0;
    toast({
      title: failures.length
        ? 'Interview guide generation partially completed'
        : emailIssues.length
          ? 'Interview guides ready; some emails were not sent'
          : 'Interview guides and invitation emails ready',
      description: `${succeeded.length} of ${selectedCandidates.length} guide(s) ready.${failures.length ? ` Guide errors: ${failures.join('; ')}` : ''}${emailIssues.length ? ` Email errors: ${emailIssues.join('; ')}` : ''}`,
      variant: hasIssues ? 'destructive' : 'default',
    });
    if (succeeded.length > 0) {
      setSelectedCandidates([]);
      navigate(`/interviews?jobId=${selectedJobId}`);
    }
  };

  const createSelectedOnboarding = async () => {
    setShowBulkOnboardingConfirm(false);
    if (!selectedJobId || selectedCandidates.length === 0) return;

    setIsBulkProcessing(true);
    const succeeded = [];
    const failures = [];
    for (const candidateId of selectedCandidates) {
      try {
        const decisionResponse = await apiFetch(
          `/api/jobs/${selectedJobId}/candidates/${candidateId}/decision`,
          {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status: 'hired' }),
          }
        );
        const decisionData = await decisionResponse.json().catch(() => ({}));
        if (!decisionResponse.ok) {
          throw new Error(decisionData.detail || `Hiring decision failed (HTTP ${decisionResponse.status})`);
        }

        const onboardingResponse = await apiFetch(
          `/api/jobs/${selectedJobId}/candidates/${candidateId}/onboarding`,
          { method: 'PUT' }
        );
        const onboardingData = await onboardingResponse.json().catch(() => ({}));
        if (!onboardingResponse.ok) {
          throw new Error(onboardingData.detail || `Checklist creation failed (HTTP ${onboardingResponse.status})`);
        }
        succeeded.push(candidateId);
      } catch (err) {
        failures.push(
          `${rankings.find((candidate) => candidate.candidateId === candidateId)?.candidateName || candidateId}: ${err.message}`
        );
      }
    }

    setIsBulkProcessing(false);
    toast({
      title: failures.length ? 'Onboarding setup partially completed' : 'Onboarding checklists ready',
      description: `${succeeded.length} of ${selectedCandidates.length} candidate(s) processed.${failures.length ? ` ${failures.join('; ')}` : ''}`,
      variant: failures.length ? 'destructive' : 'default',
    });
    if (succeeded.length > 0) {
      setSelectedCandidates([]);
      navigate(`/onboarding?jobId=${selectedJobId}`);
    }
  };

  // Generate onboarding checklist
  const handleOnboarding = async (candidateId) => {
    setShowOnboarding(true);
  };

  // Regenerate with confirmation
  const handleRegenerate = async (candidateId) => {
    setShowRegenerateConfirm(true);
  };

  // Confirm regenerate
  const confirmRegenerate = async (candidateId) => {
    setShowRegenerateConfirm(false);
    setIsLoading(true);
    try {
      const res = await apiFetch(
        `/api/jobs/${selectedJobId}/candidates/${candidateId}/interview?force=true`,
        {
        method: 'POST',
        }
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || 'Failed to regenerate interview questions.');
      }
      setInterviewQuestions(data.questions || []);
      toast({
        title: 'Success',
        description: 'Interview questions regenerated',
      });
    } catch (err) {
      toast({
        title: 'Error',
        description: err.message,
        variant: 'destructive',
      });
    } finally {
      setIsLoading(false);
    }
  };

  // Initialize - fetch rankings if jobId provided
  useEffect(() => {
    if (jobId) fetchRankings(jobId);
    else {
      setSelectedJobId('');
      setRankings([]);
      setIsLoading(false);
    }
  }, [jobId]);

  useEffect(() => {
    let active = true;
    apiFetch('/api/jobs')
      .then(async (response) => {
        const data = await response.json().catch(() => []);
        if (!response.ok) {
          throw new Error(data.detail || `Failed to load jobs (HTTP ${response.status})`);
        }
        return data;
      })
      .then((data) => {
        if (active) setJobs(Array.isArray(data) ? data : []);
      })
      .catch((err) => {
        if (active) {
          toast({
            title: 'Unable to load jobs',
            description: err.message || 'Failed to load available jobs.',
            variant: 'destructive',
          });
        }
      });
    return () => {
      active = false;
    };
  }, []);

  // Compare candidates
  const toggleCandidateSelection = (candidateId) => {
    if (selectedCandidates.includes(candidateId)) {
      setSelectedCandidates(prev => prev.filter(id => id !== candidateId));
    } else {
      setSelectedCandidates(prev => [...prev, candidateId]);
    }
  };

  // Download comparison
  const handleDownloadComparison = () => {
    // Would implement download functionality
    toast({
      title: 'Info',
      description: 'Comparison data available',
    });
  };

  // Card title based on status
  const getStatusInfo = (evaluation) => {
    if (!evaluation) return { label: 'No evaluation', badgeClass: 'bg-stone border-hairline text-muted' };

    const status = evaluation.status || 'completed';

    if (status === 'failed') return { label: 'Failed', badgeClass: 'bg-rust-soft border-rust-border text-rust' };
    if (status === 'provisional') return { label: 'Provisional', badgeClass: 'bg-bronze-soft border-bronze-border text-bronze-deep' };
    if (status === 'stale') return { label: 'Stale', badgeClass: 'bg-stone border-hairline text-muted' };

    return { label: 'Completed', badgeClass: 'bg-sage-soft border-sage-border text-sage-deep' };
  };

  // Format match score with Ivory & Forest palette
  const getScoreStyle = (score) => {
    if (score >= 75) return 'text-forest bg-forest-soft border-forest-border';
    if (score >= 50) return 'text-gold-deep bg-gold-soft border-gold-border';
    return 'text-rust bg-rust-soft border-rust-border';
  };

  if (isLoading) {
    return (
      <div className="space-y-8">
        <div className="pb-6 border-b border-hairline">
          <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted mb-1.5">
            Talent Pipeline
          </p>
          <h1 className="font-display text-[28px] font-semibold tracking-[-0.025em] text-ink leading-tight">
            Candidates
          </h1>
        </div>
        {jobSelector}
        <div className="card-editorial p-12 flex flex-col items-center justify-center text-center">
          <div className="w-6 h-6 border-2 border-sage border-t-transparent rounded-full animate-spin mb-4" />
          <p className="text-sm font-medium text-ink">Loading rankings...</p>
          <p className="text-xs text-muted mt-1">Retrieving candidate evaluation scores and explanations.</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-8">
        <div className="pb-6 border-b border-hairline">
          <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted mb-1.5">
            Talent Pipeline
          </p>
          <h1 className="font-display text-[28px] font-semibold tracking-[-0.025em] text-ink leading-tight">
            Candidates
          </h1>
        </div>
        {jobSelector}
        <div className="card-editorial p-8 max-w-xl">
          <p className="text-sm font-medium text-rust">Error: {error}</p>
          <button
            type="button"
            onClick={() => fetchRankings(selectedJobId || '')}
            className="btn-primary mt-5"
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  if (rankings.length === 0 && !selectedJobId) {
    return (
      <div className="space-y-8">
        <div className="pb-6 border-b border-hairline">
          <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted mb-1.5">
            Talent Pipeline
          </p>
          <h1 className="font-display text-[28px] font-semibold tracking-[-0.025em] text-ink leading-tight">
            Candidates
          </h1>
          <p className="text-sm text-muted mt-1.5">
            Compare ranked applicants, inspect scoring rationales, and record hiring decisions.
          </p>
        </div>
        {jobSelector}
        <div className="card-editorial p-12 text-center">
          <div className="w-11 h-11 rounded-[10px] bg-stone border border-hairline flex items-center justify-center mx-auto mb-4 text-ink/60">
            <Users className="w-5 h-5" strokeWidth={1.6} />
          </div>
          <p className="text-sm font-medium text-ink">
            Select a job from the dropdown above to view candidate rankings.
          </p>
          <p className="text-xs text-muted mt-1.5">
            Rankings show candidate match scores, skills, and gaps analysis.
          </p>
        </div>
      </div>
    );
  }

  if (rankings.length === 0 && selectedJobId) {
    return (
      <div className="space-y-8">
        <div className="pb-6 border-b border-hairline">
          <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted mb-1.5">
            Talent Pipeline
          </p>
          <h1 className="font-display text-[28px] font-semibold tracking-[-0.025em] text-ink leading-tight">
            Candidates
          </h1>
          <p className="text-sm text-muted mt-1.5">
            Compare ranked applicants, inspect scoring rationales, and record hiring decisions.
          </p>
        </div>
        {jobSelector}
        <div className="card-editorial p-12 text-center">
          <div className="w-11 h-11 rounded-[10px] bg-stone border border-hairline flex items-center justify-center mx-auto mb-4 text-ink/60">
            <Users className="w-5 h-5" strokeWidth={1.6} />
          </div>
          <p className="text-sm font-medium text-ink">
            No candidates evaluated yet for this job.
          </p>
          <p className="text-xs text-muted mt-1.5">
            Use the Upload &amp; Analyze page to add candidates and evaluate them.
          </p>
        </div>
      </div>
    );
  }

  // Render comparison view if 2-3 candidates selected
  if (selectedCandidates.length >= 2 && comparing) {
    return (
      <div className="space-y-6">
        {jobSelector}
        <div className="card-editorial p-6 lg:p-8">
          <div className="flex justify-between items-start gap-4 pb-5 mb-6 border-b border-hairline">
            <div>
              <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted mb-1">
                Side-by-Side Review
              </p>
              <h2 className="font-display text-xl font-semibold text-ink">Comparison</h2>
            </div>
            <button
              type="button"
              onClick={() => setShowComparison(false)}
              className="btn-secondary px-3 py-1.5 text-xs"
            >
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {selectedCandidates.map((candidateId) => {
              const candidate = rankings.find(r => r.candidateId === candidateId);
              if (!candidate) return null;
              return (
                <div key={candidateId} className="p-5 rounded-card bg-canvas/80 border border-hairline space-y-3">
                  <div className="flex justify-between items-start gap-3">
                    <span className="font-display font-semibold text-ink text-[15px]">
                      {candidate.candidateName || `Candidate ${candidate.candidateId}`}
                    </span>
                    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full border font-metric text-xs font-medium ${getScoreStyle(candidate.matchScore)}`}>
                      {candidate.matchScore}
                    </span>
                  </div>
                  <p className="text-xs text-muted truncated-line leading-relaxed">
                    {candidate.gapReason || 'No gap reason available'}
                  </p>
                  <details className="pt-3 border-t border-hairline">
                    <summary className="cursor-pointer text-xs font-medium text-sage-deep hover:text-ink transition-colors">
                      Why this rank?
                    </summary>
                    <p className="text-xs text-ink/80 mt-2 leading-relaxed">
                      {candidate.whyThisRank || 'No explanation available'}
                    </p>
                  </details>
                </div>
              );
            })}
          </div>
          <div className="mt-6 p-4 rounded-control bg-sage-soft/60 border border-sage-border">
            <p className="text-xs text-sage-deep">
              Side-by-side comparison. Scores are recommendations only; a person makes the final decision.
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {/* Page Header */}
      <div className="pb-6 border-b border-hairline">
        <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted mb-1.5">
          Talent Pipeline
        </p>
        <h1 className="font-display text-[28px] font-semibold tracking-[-0.025em] text-ink leading-tight">
          Candidates
        </h1>
        <p className="text-sm text-muted mt-1.5">
          Review ranked evaluations, inspect skill coverage, and guide human hiring decisions.
        </p>
      </div>

      {jobSelector}

      {/* Leaderboard */}
      <div className="card-editorial overflow-hidden">
        <div className="px-6 py-5 border-b border-hairline flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="font-display text-[17px] font-semibold text-ink">
              {selectedJobId ? `Rankings for Job ${selectedJobId}` : 'Candidate Rankings'}
            </h2>
            <p className="text-xs text-muted mt-0.5 font-metric">
              {rankings.length} evaluated {rankings.length === 1 ? 'candidate' : 'candidates'}
            </p>
          </div>

          {rankings.length > 0 && (
            <button
              type="button"
              onClick={() => {
                // Re-evaluate all candidates
                setIsLoading(true);
              }}
              className="btn-primary px-4 py-2 text-xs self-start sm:self-auto"
            >
              <RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} />
              Re-evaluate All
            </button>
          )}
        </div>

        {isLoading ? (
          <div className="p-12 text-center">
            <div className="w-6 h-6 border-2 border-sage border-t-transparent rounded-full animate-spin mx-auto mb-3" />
            <p className="text-sm text-muted">Loading rankings...</p>
          </div>
        ) : rankings.length === 0 ? (
          <div className="p-10 text-center">
            <p className="text-sm text-muted">No candidates evaluated yet for this job.</p>
          </div>
        ) : (
          <div>
            <label className="sm:hidden flex items-center gap-2 px-6 py-3 bg-stone/60 border-b border-hairline text-xs text-muted">
              <input
                type="checkbox"
                aria-label="Select all candidates"
                checked={rankings.length > 0 && rankings.every((candidate) => selectedCandidates.includes(candidate.candidateId))}
                onChange={(event) => {
                  setSelectedCandidates(
                    event.target.checked ? rankings.map((candidate) => candidate.candidateId) : []
                  );
                }}
                className="h-4 w-4 accent-forest"
              />
              Select all candidates
            </label>
            {/* Table-like Header Row (desktop) */}
            <div className="hidden sm:grid grid-cols-[32px_1fr_110px_120px] px-6 py-3 bg-stone/60 border-b border-hairline text-[11px] font-medium uppercase tracking-[0.06em] text-muted">
              <input
                type="checkbox"
                aria-label="Select all candidates"
                checked={rankings.length > 0 && rankings.every((candidate) => selectedCandidates.includes(candidate.candidateId))}
                onChange={(event) => {
                  setSelectedCandidates(
                    event.target.checked ? rankings.map((candidate) => candidate.candidateId) : []
                  );
                }}
                className="h-4 w-4 accent-forest"
              />
              <span>Candidate</span>
              <span className="text-right">Match Score</span>
              <span className="text-right">Status</span>
            </div>

            <div className="divide-y divide-hairline">
              {rankings.map((candidate) => {
                const statusInfo = getStatusInfo(candidate.evaluation);

                return (
                  <div
                    key={candidate.candidateId}
                    className="px-6 py-5 transition-colors duration-150 hover:bg-canvas/70"
                  >
                    <div className="grid grid-cols-[28px_1fr] sm:grid-cols-[32px_1fr_110px_120px] gap-3 items-center">
                      <input
                        type="checkbox"
                        checked={selectedCandidates.includes(candidate.candidateId)}
                        onChange={() => toggleCandidateSelection(candidate.candidateId)}
                        aria-label={`Select ${candidate.candidateName}`}
                        className="h-4 w-4 accent-forest"
                      />
                      <div className="min-w-0">
                        <div className="flex items-center gap-2.5">
                          <span className={`inline-flex items-center justify-center font-metric text-xs font-semibold w-7 h-7 rounded-full border shrink-0 ${
                            candidate.rank === 1
                              ? 'bg-gold-soft border-gold-border text-gold-deep'
                              : candidate.rank === 2
                                ? 'bg-forest-soft border-forest-border text-forest'
                                : 'bg-stone border-hairline text-muted'
                          }`}>
                            {candidate.rank ? `#${candidate.rank}` : '—'}
                          </span>
                          <span className="font-display text-[15px] font-semibold text-ink truncate">
                            {candidate.candidateName || `Candidate ${candidate.candidateId}`}
                          </span>
                        </div>
                        <p className="text-xs text-muted truncated-line mt-1.5 sm:pl-8 leading-relaxed">
                          {candidate.gapReason || 'No gap reason available'}
                        </p>
                        {candidate.failureReason && (
                          <p className="text-xs text-rust mt-1.5 sm:pl-8">{candidate.failureReason}</p>
                        )}
                      </div>

                      <div className="col-span-2 sm:col-span-1 sm:text-right pl-8 sm:pl-0">
                        <span className={`inline-flex items-center px-2.5 py-1 rounded-full border font-metric text-xs font-medium ${getScoreStyle(candidate.matchScore)}`}>
                          {candidate.evaluation?.status === 'failed' ? 'Failed' : candidate.matchScore}
                        </span>
                      </div>

                      <div className="col-span-2 sm:col-span-1 sm:text-right pl-8 sm:pl-0">
                        <span className={`inline-flex items-center px-2.5 py-1 rounded-full border text-[11px] font-medium ${statusInfo.badgeClass}`}>
                          {statusInfo.label}
                        </span>
                      </div>
                    </div>

                    {/* Expandable "Why this rank?" section */}
                    <details className="mt-3 sm:pl-8 group">
                      <summary className="cursor-pointer inline-flex items-center gap-1.5 font-display text-xs font-medium text-forest hover:text-gold-deep transition-colors">
                        <span className="inline-block w-1.5 h-1.5 rounded-full bg-gold transition-transform group-open:scale-125" aria-hidden="true" />
                        <span>Why this rank?</span>
                      </summary>
                      <div className="mt-3 p-4 rounded-[10px] bg-canvas border border-hairline space-y-2.5 animate-fade-in">
                        <p className="text-xs text-ink/85 leading-relaxed">
                          {candidate.whyThisRank || 'No explanation available'}
                        </p>
                        {candidate.scoreBreakdown && candidate.evaluation?.status !== 'failed' && (
                          <div className="pt-2.5 border-t border-hairline flex flex-wrap items-center gap-x-4 gap-y-1 font-metric text-xs text-muted">
                            <span>Must-have: <strong className="text-ink font-medium">{candidate.scoreBreakdown.must_have_score}</strong></span>
                            <span>Nice-to-have: <strong className="text-ink font-medium">{candidate.scoreBreakdown.nice_to_have_score}</strong></span>
                            <span>Experience: <strong className="text-ink font-medium">{candidate.scoreBreakdown.experience_score}</strong></span>
                            <span>Total: <strong className="text-ink font-semibold">{candidate.matchScore}</strong></span>
                          </div>
                        )}
                        {candidate.matchedSkills && (
                          <p className="text-xs text-sage-deep">
                            <span className="font-medium">Matched:</span> {candidate.matchedSkills.join(', ')}
                          </p>
                        )}
                        {candidate.partialSkills && (
                          <p className="text-xs text-bronze-deep">
                            <span className="font-medium">Partial:</span> {candidate.partialSkills.join(', ')}
                          </p>
                        )}
                        {candidate.notFoundSkills && (
                          <p className="text-xs text-rust">
                            <span className="font-medium">Not found in resume:</span> {candidate.notFoundSkills.join(', ')}
                          </p>
                        )}
                      </div>
                    </details>
                  </div>
                );
              })}
            </div>

            {/* Action buttons footer */}
            <div className="px-6 py-4 bg-canvas/60 border-t border-hairline flex flex-wrap items-center gap-2.5">
              {selectedCandidates.length > 0 && (
                <Button
                  variant="secondary"
                  disabled={isBulkProcessing}
                  onClick={generateSelectedInterviewGuides}
                >
                  {isBulkProcessing ? 'Preparing...' : `Generate Interview Guides (${selectedCandidates.length})`}
                </Button>
              )}

              {selectedCandidates.length > 0 && (
                <Button
                  variant="primary"
                  disabled={isBulkProcessing}
                  onClick={() => setShowBulkOnboardingConfirm(true)}
                >
                  Create Onboarding ({selectedCandidates.length})
                </Button>
              )}

              {selectedCandidates.length >= 2 && (
                <button
                  type="button"
                  onClick={() => setShowComparison(true)}
                  className="btn-secondary ml-auto border-gold-border bg-gold-soft text-gold-deep hover:bg-gold hover:text-[#FFFEF9]"
                >
                  Compare Selected (<span className="font-metric">{selectedCandidates.length}</span>)
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      {showBulkOnboardingConfirm && (
        <div className="fixed inset-0 bg-[#202622]/45 backdrop-blur-sm z-50 flex items-center justify-center p-6">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="bulk-onboarding-title"
            className="w-full max-w-lg bg-surface border border-hairline rounded-card p-6 shadow-popover"
          >
            <h2 id="bulk-onboarding-title" className="font-display text-lg font-semibold text-ink">
              Confirm hire and onboarding setup
            </h2>
            <p className="text-sm text-muted mt-2">
              This will mark the {selectedCandidates.length} selected candidate(s) as hired and create a 30-day onboarding checklist for each.
            </p>
            <p className="text-xs text-rust mt-2">
              Continue only if this is your hiring decision.
            </p>
            <div className="flex justify-end gap-3 mt-6">
              <button
                type="button"
                onClick={() => setShowBulkOnboardingConfirm(false)}
                className="btn-secondary px-4"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={createSelectedOnboarding}
                disabled={isBulkProcessing}
                className="btn-primary px-4"
              >
                Confirm and create
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Comparison view overlay */}
      {showComparison && selectedCandidates.length >= 2 && (
        <div className="fixed inset-0 bg-[#202622]/45 backdrop-blur-sm z-50 flex items-center justify-center p-6 animate-fade-in">
          <div className="relative w-full max-w-4xl bg-surface border border-hairline rounded-card p-6 lg:p-8 shadow-popover animate-slide-up">
            <div className="flex items-center justify-between pb-5 mb-6 border-b border-hairline">
              <div>
                <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted mb-1">
                  Evaluation Comparison
                </p>
                <h3 className="font-display text-lg font-semibold text-ink">
                  Selected Candidates
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setShowComparison(false)}
                aria-label="Close comparison"
                className="btn-secondary p-2 text-muted hover:text-ink"
              >
                <Eye className="w-4 h-4" strokeWidth={1.75} />
              </button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {selectedCandidates.map((candidateId) => {
                const candidate = rankings.find(r => r.candidateId === candidateId);
                if (!candidate) return null;
                return (
                  <div
                    key={candidateId}
                    className={`p-5 rounded-card bg-canvas/70 border border-hairline border-l-4 ${
                      selectedCandidates[0] === candidateId ? 'border-l-sage' : 'border-l-bronze'
                    }`}
                  >
                    <h4 className="font-display text-[15px] font-semibold text-ink">
                      {candidate.candidateName || `Candidate ${candidate.candidateId}`}
                    </h4>
                    <p className="font-metric text-xs text-muted mt-1 mb-3">
                      Rank: #{candidate.rank} · Score: {candidate.matchScore}
                    </p>
                    <p className="text-xs text-ink/80 mb-3 leading-relaxed">
                      Gap reason: {candidate.gapReason || 'N/A'}
                    </p>
                    <details className="pt-3 border-t border-hairline">
                      <summary className="cursor-pointer text-xs font-medium text-sage-deep">
                        Why this rank?
                      </summary>
                      <p className="text-xs text-muted mt-2 leading-relaxed">
                        {candidate.whyThisRank || 'No explanation available'}
                      </p>
                    </details>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
