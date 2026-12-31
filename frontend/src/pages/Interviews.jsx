import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  Calendar,
  CheckCircle2,
  Clock,
  FileText,
  RefreshCw,
  Users,
} from 'lucide-react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { apiFetch } from '../api';

function formatDate(value) {
  if (!value) return 'Date unavailable';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? 'Date unavailable'
    : date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
}

export default function Interviews() {
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedJobId = searchParams.get('jobId') || '';
  const [jobs, setJobs] = useState([]);
  const [interviews, setInterviews] = useState([]);
  const [isLoadingJobs, setIsLoadingJobs] = useState(true);
  const [isLoadingInterviews, setIsLoadingInterviews] = useState(false);
  const [jobsError, setJobsError] = useState('');
  const [interviewsError, setInterviewsError] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);
  const navigate = useNavigate();

  useEffect(() => {
    let active = true;

    const loadJobs = async () => {
      try {
        const response = await apiFetch('/api/jobs');
        const data = await response.json().catch(() => []);
        if (!response.ok) {
          throw new Error(data.detail || `Failed to load jobs (HTTP ${response.status})`);
        }
        if (active) setJobs(Array.isArray(data) ? data : []);
      } catch (error) {
        if (active) setJobsError(error.message || 'Failed to load available jobs.');
      } finally {
        if (active) setIsLoadingJobs(false);
      }
    };

    loadJobs();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!selectedJobId) {
      setInterviews([]);
      setInterviewsError('');
      setIsLoadingInterviews(false);
      return undefined;
    }

    let active = true;
    const loadInterviews = async () => {
      setIsLoadingInterviews(true);
      setInterviews([]);
      setInterviewsError('');
      try {
        const response = await apiFetch(`/api/jobs/${selectedJobId}/interviews`);
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
          throw new Error(data.detail || `Failed to load interviews (HTTP ${response.status})`);
        }
        if (active) {
          setInterviews(Array.isArray(data.interviews) ? data.interviews : []);
        }
      } catch (error) {
        if (active) {
          setInterviews([]);
          setInterviewsError(error.message || 'Failed to load interviews for this job.');
        }
      } finally {
        if (active) setIsLoadingInterviews(false);
      }
    };

    loadInterviews();
    return () => {
      active = false;
    };
  }, [selectedJobId, refreshKey]);

  const questionCounts = useMemo(() => {
    const questions = interviews.flatMap((interview) => interview.questions || []);
    return {
      total: questions.length,
      technical: questions.filter((question) => question.type === 'technical').length,
      behavioral: questions.filter((question) => question.type === 'behavioral').length,
    };
  }, [interviews]);

  const handleJobChange = (event) => {
    const jobId = event.target.value;
    setSearchParams(jobId ? { jobId } : {});
  };

  const selectedJob = jobs.find((job) => job.id === selectedJobId);

  return (
    <div className="space-y-8">
      <div className="pb-6 border-b border-hairline">
        <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted mb-1.5">
          Talent Pipeline
        </p>
        <h1 className="font-display text-[28px] font-semibold tracking-[-0.025em] text-ink leading-tight">
          Interviews
        </h1>
        <p className="text-sm text-muted mt-1.5">
          View generated interview guides for candidates under a selected job.
        </p>
      </div>

      <section className="card-editorial p-5 flex flex-col sm:flex-row sm:items-center gap-4">
        <label htmlFor="interview-job-select" className="font-display text-[11px] font-semibold uppercase tracking-[0.07em] text-muted shrink-0">
          Select Job
        </label>
        <select
          id="interview-job-select"
          value={selectedJobId}
          onChange={handleJobChange}
          disabled={isLoadingJobs}
          className="input-editorial sm:max-w-lg py-2 bg-surface"
        >
          <option value="">
            {isLoadingJobs ? 'Loading jobs...' : '-- Select a job --'}
          </option>
          {jobs.map((job) => (
            <option key={job.id} value={job.id}>{job.title}</option>
          ))}
        </select>
        {selectedJob && (
          <span className="text-xs text-muted">
            Filtering by <strong className="text-ink">{selectedJob.title}</strong>
          </span>
        )}
      </section>

      {jobsError && (
        <div className="p-4 rounded-control bg-rust-soft border border-rust-border text-sm text-rust flex gap-2">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{jobsError}</span>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        {[
          { label: 'Interview Guides', value: interviews.length, note: 'For this job', Icon: Calendar, iconClass: 'bg-forest-soft border-forest-border text-forest' },
          { label: 'Technical Questions', value: questionCounts.technical, note: 'Across generated guides', Icon: FileText, iconClass: 'bg-sage-soft border-sage-border text-success' },
          { label: 'Behavioral Questions', value: questionCounts.behavioral, note: 'Across generated guides', Icon: Users, iconClass: 'bg-gold-soft border-gold-border text-gold-deep' },
        ].map(({ label, value, note, Icon, iconClass }) => (
          <div key={label} className="card-editorial-interactive p-6 flex flex-col justify-between min-h-[144px]">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="font-display text-[10.5px] font-semibold uppercase tracking-[0.07em] text-muted">{label}</p>
                <h3 className="font-metric text-[30px] font-semibold tracking-[-0.025em] text-ink mt-2 leading-none">
                  {selectedJobId ? value : '—'}
                </h3>
              </div>
              <div className={`w-10 h-10 rounded-[10px] border flex items-center justify-center shrink-0 ${iconClass}`}>
                <Icon className="w-[18px] h-[18px]" strokeWidth={1.65} />
              </div>
            </div>
            <div className="mt-5 pt-3 border-t border-hairline/70">
              <span className="text-xs text-muted">{note}</span>
            </div>
          </div>
        ))}
      </div>

      {!selectedJobId ? (
        <div className="card-editorial p-10 text-center">
          <p className="text-sm font-medium text-ink">
            Select a job to see its interview guides.
          </p>
          <p className="text-xs text-muted mt-1.5">
            The job list is loaded from your saved jobs.
          </p>
        </div>
      ) : isLoadingInterviews ? (
        <div className="card-editorial p-10 text-center">
          <div className="w-6 h-6 border-2 border-sage border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-sm text-muted">Loading interviews for this job...</p>
        </div>
      ) : interviewsError ? (
        <div className="p-4 rounded-control bg-rust-soft border border-rust-border text-sm text-rust flex gap-2">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{interviewsError}</span>
        </div>
      ) : interviews.length === 0 ? (
        <div className="card-editorial p-10 text-center">
          <p className="text-sm font-medium text-ink">No interview guides found for this job.</p>
          <p className="text-xs text-muted mt-1.5">
            Evaluate candidates, then generate interview questions from the Candidates page.
          </p>
          <button
            type="button"
            onClick={() => navigate(`/candidates?jobId=${selectedJobId}`)}
            className="btn-primary mt-5 px-5"
          >
            View Candidates
          </button>
        </div>
      ) : (
        <section className="card-editorial overflow-hidden">
          <div className="px-5 py-4 border-b border-hairline flex items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-[17px] font-semibold text-ink">
                Interview guides · {selectedJob?.title || 'Selected job'}
              </h2>
              <p className="text-xs text-muted mt-0.5">
                {interviews.length} candidate{interviews.length === 1 ? '' : 's'} with generated questions
              </p>
            </div>
            <button
              type="button"
              onClick={() => setRefreshKey((key) => key + 1)}
              className="btn-secondary px-3 py-2 text-xs"
              aria-label="Refresh interviews"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Refresh</span>
            </button>
          </div>

          <div className="divide-y divide-hairline">
            {interviews.map((interview) => (
              <article key={interview.id} className="p-5">
                <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                  <div>
                    <h3 className="font-display text-sm font-semibold text-ink">
                      {interview.candidate_name || `Candidate ${interview.candidate_id.slice(-6)}`}
                    </h3>
                    {interview.candidate_email && (
                      <p className="text-xs text-muted mt-0.5">{interview.candidate_email}</p>
                    )}
                    <p className="text-xs text-muted mt-1 flex items-center gap-1.5">
                      <Clock className="w-3.5 h-3.5" />
                      Generated {formatDate(interview.created_at)}
                    </p>
                  </div>
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-sage-soft border border-sage-border text-xs text-sage-deep">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    {interview.questions.length} questions
                  </span>
                </div>

                <details className="mt-4">
                  <summary className="cursor-pointer inline-flex items-center gap-1.5 font-display text-xs font-medium text-forest hover:text-gold-deep transition-colors">
                    <span className="inline-block w-1.5 h-1.5 rounded-full bg-gold" aria-hidden="true" />
                    View interview questions
                  </summary>
                  <div className="mt-3 space-y-3">
                    {interview.questions.map((question, index) => (
                      <div key={`${interview.id}-${index}`} className="p-3 rounded-control bg-canvas/70 border border-hairline">
                        <div className="flex flex-wrap items-center gap-2 mb-2">
                          <span className={`inline-flex items-center px-2 py-0.5 rounded-full border font-display text-[10px] font-semibold uppercase tracking-[0.06em] ${
                            question.type === 'behavioral'
                              ? 'bg-gold-soft border-gold-border text-gold-deep'
                              : 'bg-forest-soft border-forest-border text-forest'
                          }`}>
                            {question.type || 'Question'}
                          </span>
                          {question.skill_tested && (
                            <span className="text-[11px] font-medium text-muted">{question.skill_tested}</span>
                          )}
                        </div>
                        <p className="text-sm text-ink">{question.question}</p>
                        {question.rationale && (
                          <p className="text-xs text-muted mt-1.5">{question.rationale}</p>
                        )}
                        {question.resume_evidence && (
                          <p className="text-xs text-muted mt-1">
                            Resume evidence: {question.resume_evidence}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </details>
              </article>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
