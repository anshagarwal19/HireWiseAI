import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ClipboardList,
  RefreshCw,
  UserCheck,
} from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { apiFetch } from '../api';

function formatDate(value) {
  if (!value) return 'Date unavailable';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? 'Date unavailable'
    : date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
}

export default function Onboarding() {
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedJobId = searchParams.get('jobId') || '';
  const [jobs, setJobs] = useState([]);
  const [checklists, setChecklists] = useState([]);
  const [isLoadingJobs, setIsLoadingJobs] = useState(true);
  const [isLoadingChecklists, setIsLoadingChecklists] = useState(false);
  const [jobsError, setJobsError] = useState('');
  const [checklistsError, setChecklistsError] = useState('');
  const [actionError, setActionError] = useState('');
  const [updatingTask, setUpdatingTask] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);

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
      setChecklists([]);
      setChecklistsError('');
      setIsLoadingChecklists(false);
      return undefined;
    }

    let active = true;
    const loadChecklists = async () => {
      setIsLoadingChecklists(true);
      setChecklists([]);
      setChecklistsError('');
      try {
        const response = await apiFetch(`/api/jobs/${selectedJobId}/onboarding`);
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
          throw new Error(data.detail || `Failed to load onboarding (HTTP ${response.status})`);
        }
        if (active) setChecklists(Array.isArray(data.checklists) ? data.checklists : []);
      } catch (error) {
        if (active) {
          setChecklists([]);
          setChecklistsError(error.message || 'Failed to load onboarding for this job.');
        }
      } finally {
        if (active) setIsLoadingChecklists(false);
      }
    };

    loadChecklists();
    return () => {
      active = false;
    };
  }, [selectedJobId, refreshKey]);

  const taskCounts = useMemo(() => {
    const tasks = checklists.flatMap((entry) => entry.checklist || []);
    return {
      total: tasks.length,
      completed: tasks.filter((task) => task.completed).length,
      completedPlans: checklists.filter(
        (entry) => entry.checklist?.length && entry.checklist.every((task) => task.completed)
      ).length,
    };
  }, [checklists]);

  const selectedJob = jobs.find((job) => job.id === selectedJobId);

  const handleJobChange = (event) => {
    const jobId = event.target.value;
    setSearchParams(jobId ? { jobId } : {});
  };

  const completeTask = async (entry, task) => {
    const taskKey = `${entry.candidate_id}-${task.due_day}`;
    setUpdatingTask(taskKey);
    setActionError('');

    try {
      const response = await apiFetch(
        `/api/jobs/${selectedJobId}/candidates/${entry.candidate_id}/onboarding/tasks/${task.due_day}`,
        { method: 'PATCH' }
      );
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.detail || `Failed to update task (HTTP ${response.status})`);
      }
      setChecklists((current) => current.map((item) => (
        item.candidate_id !== entry.candidate_id
          ? item
          : {
              ...item,
              checklist: item.checklist.map((checklistTask) => (
                checklistTask.due_day === task.due_day
                  ? { ...checklistTask, completed: true }
                  : checklistTask
              )),
            }
      )));
    } catch (error) {
      setActionError(error.message || 'Failed to update onboarding task.');
    } finally {
      setUpdatingTask('');
    }
  };

  return (
    <div className="space-y-8">
      <div className="pb-6 border-b border-hairline">
        <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted mb-1.5">
          Talent Pipeline
        </p>
        <h1 className="font-display text-[28px] font-semibold tracking-[-0.025em] text-ink leading-tight">
          Onboarding
        </h1>
        <p className="text-sm text-muted mt-1.5">
          Track new hires and their 30-day onboarding checklists.
        </p>
      </div>

      <section className="card-editorial p-5 flex flex-col sm:flex-row sm:items-center gap-4">
        <label htmlFor="onboarding-job-select" className="font-display text-[11px] font-semibold uppercase tracking-[0.07em] text-muted shrink-0">
          Select Job
        </label>
        <select
          id="onboarding-job-select"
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
          { label: 'New Hires', value: checklists.length, note: 'With an onboarding checklist', Icon: UserCheck, iconClass: 'bg-forest-soft border-forest-border text-forest' },
          { label: 'Tasks Completed', value: taskCounts.total ? `${taskCounts.completed}/${taskCounts.total}` : 0, note: 'Across active checklists', Icon: ClipboardList, iconClass: 'bg-gold-soft border-gold-border text-gold-deep' },
          { label: 'Plans Completed', value: taskCounts.completedPlans, note: 'Completed 30-day plan', Icon: CheckCircle2, iconClass: 'bg-sage-soft border-sage-border text-success' },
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

      {actionError && (
        <div className="p-4 rounded-control bg-rust-soft border border-rust-border text-sm text-rust flex gap-2">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{actionError}</span>
        </div>
      )}

      {!selectedJobId ? (
        <div className="card-editorial p-10 text-center">
          <p className="text-sm font-medium text-ink">Select a job to view onboarding checklists.</p>
          <p className="text-xs text-muted mt-1.5">Jobs are loaded from your saved jobs.</p>
        </div>
      ) : isLoadingChecklists ? (
        <div className="card-editorial p-10 text-center">
          <div className="w-6 h-6 border-2 border-sage border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-sm text-muted">Loading onboarding checklists...</p>
        </div>
      ) : checklistsError ? (
        <div className="p-4 rounded-control bg-rust-soft border border-rust-border text-sm text-rust flex gap-2">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{checklistsError}</span>
        </div>
      ) : checklists.length === 0 ? (
        <div className="card-editorial p-10 text-center">
          <p className="text-sm font-medium text-ink">No onboarding checklists found for this job.</p>
          <p className="text-xs text-muted mt-1.5">
            Select candidates on the Candidates page and create onboarding after confirming the hiring decision.
          </p>
        </div>
      ) : (
        <section className="card-editorial overflow-hidden">
          <div className="px-5 py-4 border-b border-hairline flex items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-[17px] font-semibold text-ink">
                New hires · {selectedJob?.title || 'Selected job'}
              </h2>
              <p className="text-xs text-muted mt-0.5">
                {checklists.length} checklist{checklists.length === 1 ? '' : 's'}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setRefreshKey((key) => key + 1)}
              className="btn-secondary px-3 py-2 text-xs"
              aria-label="Refresh onboarding checklists"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Refresh</span>
            </button>
          </div>

          <div className="divide-y divide-hairline">
            {checklists.map((entry) => {
              const completedCount = entry.checklist.filter((task) => task.completed).length;
              return (
                <article key={entry.id} className="p-5">
                  <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                    <div>
                      <h3 className="font-display text-sm font-semibold text-ink">
                        {entry.candidate_name || `Candidate ${entry.candidate_id.slice(-6)}`}
                      </h3>
                      {entry.candidate_email && (
                        <p className="text-xs text-muted mt-0.5">{entry.candidate_email}</p>
                      )}
                      <p className="text-xs text-muted mt-1">
                        Hired {formatDate(entry.hired_decision?.decided_at || entry.created_at)}
                      </p>
                    </div>
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-sage-soft border border-sage-border text-xs text-sage-deep">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      {completedCount}/{entry.checklist.length} tasks
                    </span>
                  </div>

                  <details className="mt-4">
                    <summary className="cursor-pointer inline-flex items-center gap-1.5 font-display text-xs font-medium text-forest hover:text-gold-deep transition-colors">
                      <span className="inline-block w-1.5 h-1.5 rounded-full bg-gold" aria-hidden="true" />
                      View 30-day checklist
                    </summary>
                    <div className="mt-3 space-y-2">
                      {entry.checklist.map((task) => {
                        const taskKey = `${entry.candidate_id}-${task.due_day}`;
                        return (
                          <label
                            key={taskKey}
                            className="flex items-start gap-3 p-3 rounded-control bg-canvas/70 border border-hairline"
                          >
                            <input
                              type="checkbox"
                              checked={Boolean(task.completed)}
                              disabled={Boolean(task.completed) || updatingTask === taskKey}
                              onChange={() => completeTask(entry, task)}
                              aria-label={`Mark ${task.title} complete`}
                              className="mt-0.5 h-4 w-4 accent-forest"
                            />
                            <span className="min-w-0 flex-1">
                              <span className={`block text-sm ${task.completed ? 'text-muted line-through' : 'text-ink'}`}>
                                Day {task.due_day}: {task.title}
                              </span>
                              {task.description && (
                                <span className="block text-xs text-muted mt-1">{task.description}</span>
                              )}
                              {task.success_criteria && (
                                <span className="block text-xs text-sage-deep mt-1">
                                  Success criteria: {task.success_criteria}
                                </span>
                              )}
                              {task.category && (
                                <span className="block text-[10px] uppercase tracking-wide text-muted mt-1">
                                  {task.category}
                                </span>
                              )}
                            </span>
                          </label>
                        );
                      })}
                    </div>
                  </details>
                </article>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}
