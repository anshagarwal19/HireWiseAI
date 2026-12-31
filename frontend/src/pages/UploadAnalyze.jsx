import React, { useState, useRef, useEffect, useCallback } from 'react';
import {
  FileUp,
  FileText,
  X,
  CheckCircle2,
  Check,
  ArrowLeft,
  ArrowRight,
  AlertCircle,
  Sparkles,
  Users,
  ExternalLink,
  RefreshCw,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { apiFetch } from '../api';

const STEPS = [
  'Create Job',
  'Analyze JD',
  'Upload Resumes',
  'Evaluate Candidates',
  'View Rankings',
];

function getId(item) {
  return item?.id || item?._id || '';
}

function hasBlockingReview(findings = []) {
  return findings.some((finding) => finding.blocks_evaluation);
}

function getErrorMessage(detail, fallback) {
  if (typeof detail === 'string') return detail;
  return detail?.message || fallback;
}

function getScoreBadgeClass(score) {
  if (score >= 75) return 'bg-sage-soft border-sage-border text-sage-deep';
  if (score >= 50) return 'bg-bronze-soft border-bronze-border text-bronze-deep';
  return 'bg-rust-soft border-rust-border text-rust';
}

function getRankBadgeClass(rank) {
  if (rank === 1) return 'bg-bronze-soft border-bronze-border text-bronze-deep';
  if (rank === 2) return 'bg-sage-soft border-sage-border text-sage-deep';
  if (rank === 3) return 'bg-stone border-muted/30 text-ink';
  return 'bg-canvas border-hairline text-muted';
}

export default function UploadAnalyze() {
  const navigate = useNavigate();
  const fileInputRef = useRef(null);

  const [step, setStep] = useState(1);
  const [job, setJob] = useState(null);
  const [jobTitle, setJobTitle] = useState('');
  const [jdText, setJdText] = useState('');
  const [existingJobs, setExistingJobs] = useState([]);
  const [existingCandidates, setExistingCandidates] = useState([]);
  const [selectedExistingIds, setSelectedExistingIds] = useState([]);

  const [files, setFiles] = useState([]);
  const [rankings, setRankings] = useState([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [uploadingFileId, setUploadingFileId] = useState(null);
  const [errors, setErrors] = useState({});
  const [successMessages, setSuccessMessages] = useState({});

  const activeJobId = getId(job);

  // Load real jobs & candidates for optional resume/reuse
  const fetchExistingData = useCallback(async () => {
    try {
      const [jobsRes, candsRes] = await Promise.all([
        apiFetch('/api/jobs'),
        apiFetch('/api/candidates'),
      ]);
      if (jobsRes.ok) {
        const jData = await jobsRes.json();
        setExistingJobs(Array.isArray(jData) ? jData : []);
      }
      if (candsRes.ok) {
        const cData = await candsRes.json();
        setExistingCandidates(Array.isArray(cData) ? cData : []);
      }
    } catch {
      // Non-fatal: workflow still works once backend is reachable
    }
  }, []);

  useEffect(() => {
    fetchExistingData();
  }, [fetchExistingData]);

  // All ready candidate IDs (uploaded in this session + selected existing)
  const readyUploadedCandidates = files
    .filter((f) => f.status === 'done' && f.candidateId && !hasBlockingReview(f.reviewFindings))
    .map((f) => ({
      id: f.candidateId,
      name: f.name,
      email: f.email,
      source: 'uploaded',
    }));

  const readyExistingCandidates = existingCandidates
    .filter((c) => selectedExistingIds.includes(getId(c)))
    .filter((c) => !hasBlockingReview(c.resume_review))
    .filter((c) => !readyUploadedCandidates.some((u) => u.id === getId(c)))
    .map((c) => ({
      id: getId(c),
      name: c.name,
      email: c.email,
      source: 'existing',
    }));

  const readyCandidates = [...readyUploadedCandidates, ...readyExistingCandidates];

  // Clear banners when moving between steps
  const goToStep = (targetStep) => {
    if (targetStep > 1 && !activeJobId) {
      setErrors({ form: 'Please create or select a job first to continue.' });
      return;
    }
    setErrors({});
    setSuccessMessages({});
    setStep(targetStep);
    if (targetStep === 5 && activeJobId) {
      loadRankings(activeJobId);
    }
  };

  // Pick an existing job from the database
  const handleSelectExistingJob = (e) => {
    const id = e.target.value;
    if (!id) {
      setJob(null);
      setJobTitle('');
      setJdText('');
      return;
    }
    const found = existingJobs.find((j) => getId(j) === id);
    if (found) {
      setJob(found);
      setJobTitle(found.title || '');
      setJdText(found.jd_text || '');
      setErrors({});
      setSuccessMessages({ form: `Loaded "${found.title}". You can now continue to any step.` });
    }
  };

  // Step 1: Create job
  const handleCreateJob = async (e) => {
    e.preventDefault();
    const trimmedTitle = jobTitle.trim();
    const trimmedJd = jdText.trim();

    if (!trimmedTitle || !trimmedJd) {
      setErrors({ form: 'Please enter both a job title and job description.' });
      return;
    }

    setIsProcessing(true);
    setErrors({});
    setSuccessMessages({});
    try {
      const res = await apiFetch('/api/jobs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: trimmedTitle, jd_text: trimmedJd }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `Failed to create job (HTTP ${res.status})`);
      }
      setJob(data);
      setExistingJobs((prev) => [data, ...prev.filter((j) => getId(j) !== getId(data))]);
      setSuccessMessages({ analyze: `Job "${data.title}" created. Run JD analysis below to extract skills.` });
      setStep(2);
    } catch (err) {
      setErrors({ form: err.message || 'Failed to create job. Please try again.' });
    } finally {
      setIsProcessing(false);
    }
  };

  // Step 2: Analyze JD
  const handleAnalyzeJd = async () => {
    if (!activeJobId) {
      setErrors({ analyze: 'Job not found. Please create or select a job first.' });
      return;
    }

    setIsProcessing(true);
    setErrors({});
    setSuccessMessages({});
    try {
      const res = await apiFetch(`/api/jobs/${activeJobId}/analyze`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `Failed to analyze JD (HTTP ${res.status})`);
      }
      const updated = data.updated_job || job;
      setJob(updated);
      setExistingJobs((prev) =>
        prev.map((j) => (getId(j) === getId(updated) ? updated : j))
      );
      setSuccessMessages({
        analyze: 'Job description analyzed successfully. Review extracted skills below and proceed to upload resumes.',
      });
    } catch (err) {
      setErrors({ analyze: err.message || 'Failed to analyze JD. Please try again.' });
    } finally {
      setIsProcessing(false);
    }
  };

  // Validate single file (.pdf / .docx, <= 5 MB)
  const validateFile = (file) => {
    if (file.size === 0) {
      return { valid: false, error: 'File is empty.' };
    }
    if (file.size > 5 * 1024 * 1024) {
      return { valid: false, error: 'File too large. Maximum 5 MB per file.' };
    }
    const ext = file.name.split('.').pop()?.toLowerCase() || '';
    if (ext !== 'pdf' && ext !== 'docx') {
      return { valid: false, error: 'Unsupported file type. Only .pdf and .docx are allowed.' };
    }
    return { valid: true, error: null };
  };

  // Step 3: Select resume files
  const handleFileChange = (e) => {
    const selectedFiles = Array.from(e.target.files || []);
    e.target.value = '';
    if (selectedFiles.length === 0) return;

    setErrors({});
    const remainingSlots = 10 - files.length;
    if (remainingSlots <= 0) {
      setErrors({ file: 'Maximum of 10 files allowed.' });
      return;
    }

    const toAdd = [];
    let firstError = null;
    for (const file of selectedFiles.slice(0, remainingSlots)) {
      const check = validateFile(file);
      if (!check.valid) {
        firstError = `${file.name}: ${check.error}`;
        continue;
      }
      const duplicateFile = files.some((f) => f.file?.name === file.name);
      if (duplicateFile) continue;

      // Pre-fill candidate name nicely from filename (editable by user)
      const guessedName = file.name
        .replace(/\.(pdf|docx)$/i, '')
        .replace(/[_-]+/g, ' ')
        .trim();

      toAdd.push({
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        file,
        name: guessedName,
        email: '',
        status: 'pending', // pending | uploading | done | duplicate | error
        error: null,
        candidateId: null,
      });
    }

    if (firstError) {
      setErrors({ file: firstError });
    }
    if (toAdd.length > 0) {
      setFiles((prev) => [...prev, ...toAdd]);
    }
  };

  const handleRemoveFile = (fileId) => {
    setFiles((prev) => prev.filter((f) => f.id !== fileId));
    setErrors({});
  };

  // Upload a single resume file to POST /api/candidates/upload
  const uploadSingleFile = async (fileItem) => {
    const trimmedName = (fileItem.name || '').trim();
    const trimmedEmail = (fileItem.email || '').trim().toLowerCase();

    if (!trimmedName || !trimmedEmail) {
      setFiles((prev) =>
        prev.map((f) =>
          f.id === fileItem.id
            ? { ...f, status: 'error', error: 'Enter both candidate name and email.' }
            : f
        )
      );
      return false;
    }

    setUploadingFileId(fileItem.id);
    setFiles((prev) =>
      prev.map((f) =>
        f.id === fileItem.id ? { ...f, status: 'uploading', error: null } : f
      )
    );

    try {
      const formData = new FormData();
      formData.append('file', fileItem.file);
      formData.append('name', trimmedName);
      formData.append('email', trimmedEmail);

      const res = await apiFetch('/api/candidates/upload', {
        method: 'POST',
        body: formData,
      });
      const data = await res.json().catch(() => ({}));

      if (res.status === 409) {
        setFiles((prev) =>
          prev.map((f) =>
            f.id === fileItem.id
              ? {
                  ...f,
                  status: 'duplicate',
                  error: data.detail || 'A candidate with this email already exists.',
                }
              : f
          )
        );
        return false;
      }

      if (!res.ok) {
        const error = new Error(
          getErrorMessage(data.detail, `Upload failed (HTTP ${res.status})`)
        );
        error.reviewFindings = Array.isArray(data.detail?.issues) ? data.detail.issues : [];
        throw error;
      }

      const cid = getId(data);
      setFiles((prev) =>
        prev.map((f) =>
          f.id === fileItem.id
            ? {
                ...f,
                status: 'done',
                error: null,
                candidateId: cid,
                reviewFindings: data.resume_review || [],
              }
            : f
        )
      );
      setExistingCandidates((prev) => [data, ...prev.filter((c) => getId(c) !== cid)]);
      return true;
    } catch (err) {
      setFiles((prev) =>
        prev.map((f) =>
          f.id === fileItem.id
            ? {
                ...f,
                status: 'error',
                error: err.message || 'Upload failed.',
                reviewFindings: err.reviewFindings || [],
              }
            : f
        )
      );
      return false;
    } finally {
      setUploadingFileId(null);
    }
  };

  const handleUploadAllPending = async () => {
    const pending = files.filter((f) => f.status === 'pending' || f.status === 'error');
    if (pending.length === 0) return;

    setIsProcessing(true);
    setErrors({});
    setSuccessMessages({});
    let uploadedCount = 0;
    for (const item of pending) {
      const ok = await uploadSingleFile(item);
      if (ok) uploadedCount += 1;
    }
    setIsProcessing(false);
    if (uploadedCount > 0) {
      setSuccessMessages({
        file: `${uploadedCount} resume${uploadedCount === 1 ? '' : 's'} uploaded and parsed.`,
      });
    }
  };

  // Resolve a 409 duplicate by selecting the existing candidate by email
  const handleUseExistingByEmail = async (fileItem) => {
    const emailLower = (fileItem.email || '').trim().toLowerCase();
    setUploadingFileId(fileItem.id);
    setFiles((prev) =>
      prev.map((f) =>
        f.id === fileItem.id ? { ...f, status: 'uploading', error: null } : f
      )
    );
    try {
      const res = await apiFetch('/api/candidates');
      if (!res.ok) {
        throw new Error(`Failed to load candidates (HTTP ${res.status})`);
      }
      const list = await res.json();
      const match = (Array.isArray(list) ? list : []).find(
        (c) => (c.email || '').toLowerCase() === emailLower
      );
      if (match) {
        const candidateId = getId(match);
        const reviewRes = await apiFetch(`/api/candidates/${candidateId}/review`, {
          method: 'POST',
        });
        const reviewed = await reviewRes.json().catch(() => ({}));
        if (!reviewRes.ok) {
          throw new Error(reviewed.detail || `Resume review failed (HTTP ${reviewRes.status})`);
        }
        setFiles((prev) =>
          prev.map((f) =>
            f.id === fileItem.id
              ? {
                  ...f,
                  status: 'done',
                  error: null,
                  candidateId,
                  name: match.name || f.name,
                  reviewFindings: reviewed.resume_review || [],
                }
              : f
          )
        );
        setExistingCandidates((prev) =>
          prev.map((candidate) =>
            getId(candidate) === candidateId ? reviewed : candidate
          )
        );
        setSuccessMessages({ file: `Linked and reviewed existing candidate "${match.name}".` });
      } else {
        setFiles((prev) =>
          prev.map((f) =>
            f.id === fileItem.id
              ? { ...f, status: 'duplicate', error: `Could not locate existing candidate for ${emailLower}.` }
              : f
          )
        );
        setErrors({ file: `Could not locate existing candidate for ${emailLower}.` });
      }
    } catch (err) {
      setFiles((prev) =>
        prev.map((f) =>
          f.id === fileItem.id
            ? { ...f, status: 'duplicate', error: err.message || 'Failed to review existing candidate.' }
            : f
        )
      );
      setErrors({ file: err.message || 'Failed to look up existing candidate.' });
    } finally {
      setUploadingFileId(null);
    }
  };

  const toggleExistingCandidate = (cid) => {
    setSelectedExistingIds((prev) =>
      prev.includes(cid) ? prev.filter((id) => id !== cid) : [...prev, cid]
    );
  };

  // Step 4: Evaluate candidates (raw JSON array body per FastAPI route)
  const handleEvaluate = async () => {
    if (!activeJobId) {
      setErrors({ evaluate: 'No active job selected.' });
      return;
    }
    const ids = readyCandidates.map((c) => c.id);
    if (ids.length === 0) {
      setErrors({
        evaluate: 'No evaluation-eligible candidates selected. Resolve blocking resume issues or select another candidate.',
      });
      return;
    }

    setIsProcessing(true);
    setErrors({});
    setSuccessMessages({});
    try {
      const res = await apiFetch(`/api/jobs/${activeJobId}/evaluate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(ids),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const error = new Error(
          getErrorMessage(data.detail, `Evaluation failed (HTTP ${res.status})`)
        );
        error.blockedCandidates = Array.isArray(data.detail?.blocked_candidates)
          ? data.detail.blocked_candidates
          : [];
        throw error;
      }

      const rankingRows = Array.isArray(data.rankings) ? data.rankings : [];
      if (rankingRows.length === 0) {
        throw new Error(data.message || 'Evaluation returned no candidate rankings.');
      }

      const enriched = enrichRankings(rankingRows);
      setRankings(enriched);
      setStep(5);
      const failedCount = enriched.filter((row) => row.status === 'failed').length;
      setSuccessMessages({
        rankings: `${enriched.length - failedCount} candidate${enriched.length - failedCount === 1 ? '' : 's'} scored successfully.${failedCount ? ` ${failedCount} evaluation${failedCount === 1 ? '' : 's'} failed; see each row for details.` : ''}`,
      });
    } catch (err) {
      const blockedById = new Map(
        (err.blockedCandidates || []).map((candidate) => [
          candidate.candidate_id,
          candidate.issues || [],
        ])
      );
      if (blockedById.size > 0) {
        setFiles((prev) =>
          prev.map((fileItem) =>
            blockedById.has(fileItem.candidateId)
              ? {
                  ...fileItem,
                  status: 'error',
                  candidateId: null,
                  error: 'Blocked resume removed from the database; it cannot be evaluated.',
                  reviewFindings: blockedById.get(fileItem.candidateId),
                }
              : fileItem
          )
        );
        setSelectedExistingIds((prev) =>
          prev.filter((candidateId) => !blockedById.has(candidateId))
        );
      }
      await fetchExistingData();
      setErrors({ evaluate: err.message || 'Failed to evaluate candidates.' });
    } finally {
      setIsProcessing(false);
    }
  };

  const enrichRankings = useCallback(
    (rawList) => {
      const allKnown = [
        ...existingCandidates,
        ...files
          .filter((f) => f.candidateId)
          .map((f) => ({ id: f.candidateId, name: f.name, email: f.email })),
      ];
      const map = new Map(allKnown.map((c) => [getId(c), c]));
      return rawList.map((row) => {
        const cand = map.get(row.candidate_id);
        return {
          ...row,
          candidate_name:
            cand?.name ||
            row.candidate_name ||
            `Candidate ${String(row.candidate_id || '').slice(-6)}`,
          candidate_email: cand?.email || row.candidate_email || '',
        };
      });
    },
    [existingCandidates, files]
  );

  // Step 5: Load saved rankings
  const loadRankings = async (jobIdToFetch) => {
    setIsProcessing(true);
    setErrors({});
    try {
      const res = await apiFetch(`/api/jobs/${jobIdToFetch}/rankings`);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `Failed to load rankings (HTTP ${res.status})`);
      }
      setRankings(enrichRankings(data.rankings || []));
    } catch (err) {
      setErrors({ rankings: err.message || 'Failed to load rankings.' });
    } finally {
      setIsProcessing(false);
    }
  };

  const hasPendingFiles = files.some((f) => f.status === 'pending' || f.status === 'error');
  const hasAnalyzedSkills =
    (job?.must_have_skills?.length || 0) > 0 ||
    (job?.nice_to_have_skills?.length || 0) > 0;

  return (
    <div className="max-w-4xl mx-auto space-y-8">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3 pb-6 border-b border-hairline">
        <div>
          <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted mb-1.5">
            Evaluation Workflow
          </p>
          <h1 className="font-display text-[28px] font-semibold tracking-[-0.025em] text-ink leading-tight">
            Upload &amp; Analyze
          </h1>
          <p className="text-sm text-muted mt-1.5">
            {job?.title
              ? `Active role: ${job.title}`
              : 'Create a job posting, analyze the JD, upload resumes, and rank candidates.'}
          </p>
        </div>
        {activeJobId && (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-sage-soft border border-sage-border text-xs font-medium text-sage-deep self-start sm:self-auto">
            <span className="w-1.5 h-1.5 rounded-full bg-sage" />
            Job Ready
          </span>
        )}
      </div>

      {/* Clickable Horizontal Stepper */}
      <div className="card-editorial px-6 py-6 overflow-x-auto">
        <div className="flex items-start min-w-[460px]">
          {STEPS.map((label, i) => {
            const stepNumber = i + 1;
            const isCompleted =
              step > stepNumber ||
              (stepNumber === 1 && Boolean(activeJobId)) ||
              (stepNumber === 2 && hasAnalyzedSkills && step !== 2) ||
              (stepNumber === 3 && readyCandidates.length > 0 && step !== 3) ||
              (stepNumber === 4 && rankings.length > 0 && step !== 4);
            const isCurrent = step === stepNumber;
            const canClick = stepNumber === 1 || Boolean(activeJobId);

            return (
              <React.Fragment key={label}>
                <button
                  type="button"
                  onClick={() => goToStep(stepNumber)}
                  disabled={!canClick}
                  className={`flex flex-col items-center shrink-0 min-w-[76px] sm:min-w-[96px] group transition-opacity ${
                    canClick ? 'cursor-pointer' : 'cursor-not-allowed opacity-60'
                  }`}
                >
                  <div
                    className={`w-9 h-9 rounded-full flex items-center justify-center font-metric text-xs font-semibold transition-all duration-200 ${
                      isCurrent
                        ? 'bg-forest text-[#FFFEF9] dark:text-[#101613] border border-forest ring-4 ring-gold/25 shadow-[0_2px_8px_rgba(23,60,50,0.2)]'
                        : isCompleted
                          ? 'bg-success text-[#FFFEF9] dark:text-[#101613] border border-success group-hover:bg-forest'
                          : 'bg-stone text-muted border border-hairline group-hover:border-forest/45 group-hover:text-forest'
                    }`}
                  >
                    {isCompleted && !isCurrent ? (
                      <Check className="w-4 h-4" strokeWidth={2} />
                    ) : (
                      `0${stepNumber}`
                    )}
                  </div>
                  <span
                    className={`mt-2.5 text-xs text-center leading-tight transition-colors ${
                      isCurrent
                        ? 'font-semibold text-ink'
                        : isCompleted
                          ? 'font-medium text-sage-deep'
                          : 'font-normal text-muted group-hover:text-ink'
                    }`}
                  >
                    {label}
                  </span>
                </button>

                {i < STEPS.length - 1 && (
                  <div
                    className={`flex-1 h-[1.5px] mt-[17px] mx-2 rounded-full transition-colors duration-200 ${
                      step > stepNumber || (stepNumber === 1 && activeJobId)
                        ? 'bg-sage'
                        : 'bg-hairline'
                    }`}
                  />
                )}
              </React.Fragment>
            );
          })}
        </div>
      </div>

      {/* Step Content Card */}
      <div className="card-editorial p-6 lg:p-8 animate-slide-up" key={step}>
        {/* STEP 1: CREATE OR SELECT JOB */}
        {step === 1 && (
          <div className="space-y-6">
            <div>
              <span className="font-metric text-[11px] font-medium uppercase tracking-[0.08em] text-bronze-deep">
                Step 01 of 05
              </span>
              <h2 className="font-display text-lg font-semibold text-ink mt-1">
                Create Job
              </h2>
              <p className="text-sm text-muted mt-1">
                Define the role title and paste the complete job description, or select an existing role to continue.
              </p>
            </div>

            {existingJobs.length > 0 && (
              <div className="p-4 rounded-card bg-canvas/70 border border-hairline">
                <label className="label-editorial mb-1.5">
                  Continue with existing job (optional)
                </label>
                <div className="flex flex-col sm:flex-row gap-3">
                  <select
                    value={activeJobId}
                    onChange={handleSelectExistingJob}
                    className="input-editorial py-2 text-xs flex-1"
                  >
                    <option value="">— Create a new job below —</option>
                    {existingJobs.map((j) => (
                      <option key={getId(j)} value={getId(j)}>
                        {j.title}
                      </option>
                    ))}
                  </select>
                  {activeJobId && (
                    <button
                      type="button"
                      onClick={() => goToStep(2)}
                      className="btn-secondary py-2 text-xs shrink-0"
                    >
                      <span>Continue</span>
                      <ArrowRight className="w-3.5 h-3.5" strokeWidth={1.75} />
                    </button>
                  )}
                </div>
              </div>
            )}

            <form onSubmit={handleCreateJob} className="space-y-5">
              <div>
                <label className="label-editorial">Job Title</label>
                <input
                  type="text"
                  value={jobTitle}
                  onChange={(e) => setJobTitle(e.target.value)}
                  placeholder="e.g. Senior Backend Engineer"
                  required
                  className="input-editorial"
                />
              </div>
              <div>
                <label className="label-editorial">Job Description</label>
                <textarea
                  value={jdText}
                  onChange={(e) => setJdText(e.target.value)}
                  placeholder="Paste the full job description including required skills and experience..."
                  rows={6}
                  required
                  className="input-editorial resize-y leading-relaxed"
                />
              </div>

              {errors.form && (
                <div className="flex items-start gap-2.5 p-3.5 rounded-control bg-rust-soft border border-rust-border text-sm text-rust">
                  <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" strokeWidth={1.75} />
                  <span>{errors.form}</span>
                </div>
              )}
              {successMessages.form && (
                <div className="p-3.5 rounded-control bg-sage-soft border border-sage-border text-sm text-sage-deep">
                  {successMessages.form}
                </div>
              )}

              <div className="pt-4 flex flex-col sm:flex-row items-center justify-end gap-3 border-t border-hairline/70">
                <button
                  type="submit"
                  disabled={isProcessing}
                  className="btn-primary w-full sm:w-auto px-6"
                >
                  {isProcessing ? 'Creating job...' : 'Create Job & Continue'}
                  {!isProcessing && <ArrowRight className="w-4 h-4" strokeWidth={1.75} />}
                </button>
              </div>
            </form>
          </div>
        )}

        {/* STEP 2: ANALYZE JD */}
        {step === 2 && (
          <div className="space-y-6">
            <div>
              <span className="font-metric text-[11px] font-medium uppercase tracking-[0.08em] text-bronze-deep">
                Step 02 of 05
              </span>
              <h2 className="font-display text-lg font-semibold text-ink mt-1">
                Analyze Job Description
              </h2>
              <p className="text-sm text-muted mt-1">
                Extract must-have skills, nice-to-have skills, and required years of experience using Gemini AI.
              </p>
            </div>

            {job && (
              <div className="p-5 rounded-card bg-canvas/80 border border-hairline text-sm space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-hairline">
                  <div>
                    <span className="text-[11px] font-medium uppercase tracking-[0.06em] text-muted block">
                      Active Role
                    </span>
                    <strong className="font-display text-[15px] font-semibold text-ink">
                      {job.title}
                    </strong>
                  </div>
                  {job.required_experience_minimum_years > 0 && (
                    <span className="inline-flex items-center px-2.5 py-1 rounded-full bg-bronze-soft border border-bronze-border font-metric text-xs font-medium text-bronze-deep">
                      {job.required_experience_minimum_years}+ yrs experience
                    </span>
                  )}
                </div>

                {hasAnalyzedSkills ? (
                  <div className="space-y-3">
                    {job.must_have_skills?.length > 0 && (
                      <div>
                        <span className="text-[11px] font-medium uppercase tracking-[0.06em] text-muted block mb-2">
                          Must-have skills ({job.must_have_skills.length})
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {job.must_have_skills.map((skill) => (
                            <span
                              key={skill}
                              className="inline-flex items-center px-2.5 py-1 rounded-full bg-sage-soft border border-sage-border text-xs font-medium text-sage-deep"
                            >
                              {skill}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                    {job.nice_to_have_skills?.length > 0 && (
                      <div>
                        <span className="text-[11px] font-medium uppercase tracking-[0.06em] text-muted block mb-2">
                          Nice-to-have skills ({job.nice_to_have_skills.length})
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {job.nice_to_have_skills.map((skill) => (
                            <span
                              key={skill}
                              className="inline-flex items-center px-2.5 py-1 rounded-full bg-stone border border-hairline text-xs font-medium text-ink/85"
                            >
                              {skill}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                    {job.required_experience_description && (
                      <p className="text-xs text-muted leading-relaxed pt-1">
                        {job.required_experience_description}
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="text-xs text-muted">
                    No skills extracted yet. Click <strong className="text-ink">Analyze JD</strong> below to extract requirements with Gemini AI.
                  </p>
                )}
              </div>
            )}

            {errors.analyze && (
              <div className="flex items-start gap-2.5 p-3.5 rounded-control bg-rust-soft border border-rust-border text-sm text-rust">
                <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" strokeWidth={1.75} />
                <span>{errors.analyze}</span>
              </div>
            )}
            {successMessages.analyze && (
              <div className="p-3.5 rounded-control bg-sage-soft border border-sage-border text-sm text-sage-deep">
                {successMessages.analyze}
              </div>
            )}

            <div className="pt-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-t border-hairline/70">
              <button
                type="button"
                onClick={() => goToStep(1)}
                className="btn-secondary px-4"
              >
                <ArrowLeft className="w-4 h-4" strokeWidth={1.75} />
                <span>Back</span>
              </button>
              <div className="flex flex-col sm:flex-row gap-3">
                <button
                  type="button"
                  disabled={isProcessing || !activeJobId}
                  onClick={handleAnalyzeJd}
                  className={hasAnalyzedSkills ? 'btn-secondary px-5' : 'btn-primary px-6'}
                >
                  <Sparkles className={`w-4 h-4 ${isProcessing ? 'animate-pulse' : ''}`} strokeWidth={1.75} />
                  <span>
                    {isProcessing
                      ? 'Analyzing JD...'
                      : hasAnalyzedSkills
                        ? 'Re-analyze JD'
                        : 'Analyze JD'}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => goToStep(3)}
                  className={hasAnalyzedSkills ? 'btn-primary px-6' : 'btn-secondary px-5'}
                >
                  <span>Next: Upload Resumes</span>
                  <ArrowRight className="w-4 h-4" strokeWidth={1.75} />
                </button>
              </div>
            </div>
          </div>
        )}

        {/* STEP 3: UPLOAD RESUMES */}
        {step === 3 && (
          <div className="space-y-6">
            <div>
              <span className="font-metric text-[11px] font-medium uppercase tracking-[0.08em] text-bronze-deep">
                Step 03 of 05
              </span>
              <h2 className="font-display text-lg font-semibold text-ink mt-1">
                Upload Resumes
              </h2>
              <p className="text-sm text-muted mt-1">
                Upload PDF or DOCX resumes (max 5 MB each, up to 10 files) and confirm each candidate&apos;s name and email.
              </p>
            </div>

            {/* File dropzone */}
            <div
              onClick={() => !isProcessing && fileInputRef.current?.click()}
              className={`border border-dashed rounded-card p-9 text-center cursor-pointer transition-all duration-200 ${
                isProcessing
                  ? 'opacity-50 cursor-not-allowed bg-stone/50 border-hairline'
                  : 'bg-surface border-muted/40 hover:bg-forest-soft/45 hover:border-forest/60'
              }`}
            >
              <div className="w-12 h-12 rounded-[10px] bg-forest-soft border border-forest-border flex items-center justify-center mx-auto mb-3.5 text-forest">
                <FileUp className="w-5 h-5" strokeWidth={1.65} />
              </div>
              <p className="text-sm font-medium text-ink">Click to browse resumes</p>
              <p className="text-xs text-muted mt-1 font-metric">
                Max 10 files · 5 MB each · .pdf, .docx
              </p>
              <input
                type="file"
                multiple
                accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                ref={fileInputRef}
                onChange={handleFileChange}
                className="hidden"
              />
            </div>

            {/* Selected files list */}
            {files.length > 0 && (
              <div className="space-y-3">
                <h4 className="label-editorial">
                  Resume Queue ({files.length})
                </h4>
                {files.map((fileItem) => (
                  <div
                    key={fileItem.id}
                    className={`p-4 rounded-card border transition-all duration-150 ${
                      fileItem.status === 'done'
                        ? hasBlockingReview(fileItem.reviewFindings)
                          ? 'bg-rust-soft/60 border-rust-border'
                          : fileItem.reviewFindings?.length
                          ? 'bg-gold-soft/50 border-gold-border'
                          : 'bg-forest-soft/55 border-forest-border'
                        : fileItem.status === 'error'
                          ? 'bg-rust-soft/60 border-rust-border'
                          : fileItem.status === 'duplicate'
                            ? 'bg-gold-soft/50 border-gold-border'
                            : 'bg-surface border-hairline'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className={`inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-control border ${
                            fileItem.status === 'error' || hasBlockingReview(fileItem.reviewFindings)
                              ? 'bg-rust-soft border-rust-border text-rust'
                              : fileItem.status === 'done' && !fileItem.reviewFindings?.length
                                ? 'bg-forest-soft border-forest-border text-forest'
                                : 'bg-stone border-hairline text-muted'
                          }`}>
                            <FileText className="w-3.5 h-3.5" strokeWidth={1.75} />
                          </span>
                          <p className="font-display text-sm font-semibold text-ink truncate">
                            {fileItem.file?.name || fileItem.name}
                          </p>
                          {fileItem.status === 'done' && !fileItem.reviewFindings?.length && (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-sage-soft border border-sage-border text-[11px] font-medium text-sage-deep">
                              <CheckCircle2 className="w-3 h-3" strokeWidth={2} />
                              Ready
                            </span>
                          )}
                          {fileItem.status === 'done' && hasBlockingReview(fileItem.reviewFindings) && (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-rust-soft border border-rust-border text-[11px] font-medium text-rust">
                              <AlertCircle className="w-3 h-3" strokeWidth={2} />
                              Blocked from evaluation
                            </span>
                          )}
                          {fileItem.status === 'done' && fileItem.reviewFindings?.length > 0 && !hasBlockingReview(fileItem.reviewFindings) && (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-bronze-soft border border-bronze-border text-[11px] font-medium text-bronze-deep">
                              <AlertCircle className="w-3 h-3" strokeWidth={2} />
                              Review needed
                            </span>
                          )}
                          {fileItem.status === 'uploading' && (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-stone border border-hairline text-[11px] font-medium text-muted">
                              <RefreshCw className="w-3 h-3 animate-spin" />
                              Parsing...
                            </span>
                          )}
                          {fileItem.status === 'pending' && (
                            <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-bronze-soft border border-bronze-border text-[11px] font-medium text-bronze-deep">
                              Ready to upload
                            </span>
                          )}
                          {fileItem.status === 'duplicate' && (
                            <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-bronze-soft border border-bronze-border text-[11px] font-medium text-bronze-deep">
                              Duplicate email
                            </span>
                          )}
                          {fileItem.status === 'error' && (
                            <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-rust-soft border border-rust-border text-[11px] font-medium text-rust">
                              Error
                            </span>
                          )}
                        </div>
                        {fileItem.error && (
                          <p className={`text-xs mt-1 ${fileItem.status === 'duplicate' ? 'text-bronze-deep' : 'text-rust'}`}>
                            {fileItem.error}
                          </p>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={() => handleRemoveFile(fileItem.id)}
                        className="text-muted hover:text-rust p-1.5 rounded-control hover:bg-rust-soft transition-colors shrink-0"
                        aria-label="Remove file"
                      >
                        <X className="w-4 h-4" strokeWidth={1.75} />
                      </button>
                    </div>

                    {(fileItem.status === 'done' || fileItem.status === 'error') && fileItem.reviewFindings?.length > 0 && (
                      <ul className="mt-3 space-y-2 border-t border-hairline pt-3">
                        {fileItem.reviewFindings.map((finding, index) => (
                          <li
                            key={`${finding.issue}-${index}`}
                            className={`text-xs ${finding.blocks_evaluation ? 'text-rust' : 'text-bronze-deep'}`}
                          >
                            <span className="font-medium">{finding.issue}</span>
                            {finding.blocks_evaluation && (
                              <span className="ml-1 font-medium">— evaluation blocked</span>
                            )}
                            {finding.evidence && (
                              <span className="block mt-0.5 text-muted">
                                Evidence: “{finding.evidence}”
                              </span>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}

                    {fileItem.status !== 'done' && (
                      <div className="mt-4 pt-4 border-t border-hairline grid grid-cols-1 sm:grid-cols-[1fr_1fr_auto] gap-3 items-end">
                        <div>
                          <label className="block text-[11px] font-medium uppercase tracking-[0.06em] text-muted mb-1.5">
                            Candidate Name
                          </label>
                          <input
                            type="text"
                            value={fileItem.name}
                            onChange={(e) =>
                              setFiles((prev) =>
                                prev.map((f) =>
                                  f.id === fileItem.id ? { ...f, name: e.target.value } : f
                                )
                              )
                            }
                            placeholder="Full name"
                            className="input-editorial py-2 text-xs"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] font-medium uppercase tracking-[0.06em] text-muted mb-1.5">
                            Email Address
                          </label>
                          <input
                            type="email"
                            value={fileItem.email}
                            onChange={(e) =>
                              setFiles((prev) =>
                                prev.map((f) =>
                                  f.id === fileItem.id ? { ...f, email: e.target.value } : f
                                )
                              )
                            }
                            placeholder="name@company.com"
                            className="input-editorial py-2 text-xs"
                          />
                        </div>
                        {fileItem.status === 'duplicate' ? (
                          <button
                            type="button"
                            disabled={uploadingFileId === fileItem.id}
                            onClick={() => handleUseExistingByEmail(fileItem)}
                            className="btn-secondary py-2 px-3 text-xs whitespace-nowrap"
                          >
                            {uploadingFileId === fileItem.id ? 'Reviewing...' : 'Use Existing'}
                          </button>
                        ) : (
                          <button
                            type="button"
                            disabled={isProcessing || uploadingFileId === fileItem.id}
                            onClick={() => uploadSingleFile(fileItem)}
                            className="btn-primary py-2 px-4 text-xs whitespace-nowrap"
                          >
                            {uploadingFileId === fileItem.id ? 'Uploading...' : 'Upload'}
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            {/* Existing candidates quick-select */}
            {existingCandidates.length > 0 && (
              <div className="p-4 rounded-card bg-canvas/70 border border-hairline space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Users className="w-4 h-4 text-sage-deep" strokeWidth={1.75} />
                    <span className="text-xs font-medium uppercase tracking-[0.06em] text-muted">
                      Or include existing candidates ({existingCandidates.length})
                    </span>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  {existingCandidates.map((cand) => {
                    const cid = getId(cand);
                    const blocked = hasBlockingReview(cand.resume_review);
                    const selected =
                      selectedExistingIds.includes(cid) ||
                      readyUploadedCandidates.some((u) => u.id === cid);
                    return (
                      <button
                        key={cid}
                        type="button"
                        disabled={blocked}
                        onClick={() => toggleExistingCandidate(cid)}
                        className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border text-xs font-medium transition-colors ${
                          selected
                            ? 'bg-sage-soft border-sage-border text-sage-deep'
                            : 'bg-surface border-hairline text-muted hover:text-ink hover:border-sage/50'
                        }`}
                      >
                        {selected && <Check className="w-3 h-3" strokeWidth={2.2} />}
                        <span>{cand.name}{blocked ? ' · blocked' : ''}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {Object.keys(errors).length > 0 && (
              <div className="flex items-start gap-2.5 p-3.5 rounded-control bg-rust-soft border border-rust-border text-sm text-rust">
                <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" strokeWidth={1.75} />
                <div className="space-y-1">
                  {Object.entries(errors).map(([key, message]) => (
                    <p key={key}>{message}</p>
                  ))}
                </div>
              </div>
            )}

            {Object.keys(successMessages).length > 0 && (
              <div className="p-3.5 rounded-control bg-sage-soft border border-sage-border text-sm text-sage-deep space-y-1">
                {Object.entries(successMessages).map(([key, message]) => (
                  <p key={key}>{message}</p>
                ))}
              </div>
            )}

            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-4 border-t border-hairline/70">
              <button
                type="button"
                onClick={() => goToStep(2)}
                className="btn-secondary px-4"
              >
                <ArrowLeft className="w-4 h-4" strokeWidth={1.75} />
                <span>Back</span>
              </button>
              <div className="flex flex-col sm:flex-row gap-3">
                {hasPendingFiles && (
                  <button
                    type="button"
                    disabled={isProcessing}
                    onClick={handleUploadAllPending}
                    className="btn-secondary px-5"
                  >
                    {isProcessing ? 'Uploading...' : 'Upload All Pending'}
                  </button>
                )}
                <button
                  type="button"
                  disabled={readyCandidates.length === 0}
                  onClick={() => goToStep(4)}
                  className="btn-primary px-6"
                >
                  <span>Next: Evaluate ({readyCandidates.length})</span>
                  <ArrowRight className="w-4 h-4" strokeWidth={1.75} />
                </button>
              </div>
            </div>
          </div>
        )}

        {/* STEP 4: EVALUATE CANDIDATES */}
        {step === 4 && (
          <div className="space-y-6">
            <div>
              <span className="font-metric text-[11px] font-medium uppercase tracking-[0.08em] text-bronze-deep">
                Step 04 of 05
              </span>
              <h2 className="font-display text-lg font-semibold text-ink mt-1">
                Evaluate Candidates
              </h2>
              <p className="text-sm text-muted mt-1">
                Score ready candidates against <strong className="text-ink">{job?.title}</strong> using the fixed <span className="font-metric">70 / 15 / 15</span> rubric (Must-Have / Nice-to-Have / Experience).
              </p>
            </div>

            {readyCandidates.length === 0 ? (
              <div className="p-6 rounded-card bg-canvas/70 border border-hairline text-center">
                <p className="text-sm font-medium text-ink">No candidates queued for evaluation</p>
                <p className="text-xs text-muted mt-1">
                  Go back to Step 03 to upload resumes or select existing candidates.
                </p>
              </div>
            ) : (
              <div className="rounded-card border border-hairline overflow-hidden">
                <div className="px-4 py-2.5 bg-stone/70 border-b border-hairline text-[11px] font-medium uppercase tracking-[0.06em] text-muted">
                  Ready to Evaluate ({readyCandidates.length})
                </div>
                <div className="divide-y divide-hairline">
                  {readyCandidates.map((cand) => (
                    <div key={cand.id} className="px-4 py-3 flex items-center justify-between gap-3 bg-surface">
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-ink truncate">{cand.name}</p>
                        <p className="text-xs text-muted truncate">{cand.email}</p>
                      </div>
                      <span className="px-2.5 py-0.5 rounded-full bg-sage-soft border border-sage-border text-[11px] font-medium text-sage-deep capitalize shrink-0">
                        {cand.source}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {isProcessing && (
              <div className="bg-canvas/80 border border-hairline rounded-card p-5 flex items-center gap-4">
                <div className="w-5 h-5 rounded-full border-2 border-sage border-t-transparent animate-spin shrink-0" />
                <div>
                  <p className="text-sm font-medium text-ink">Evaluating candidates...</p>
                  <p className="text-xs text-muted mt-0.5">
                    One failed candidate will not stop the others.
                  </p>
                </div>
              </div>
            )}

            {errors.evaluate && (
              <div className="flex items-start gap-2.5 p-3.5 rounded-control bg-rust-soft border border-rust-border text-sm text-rust">
                <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" strokeWidth={1.75} />
                <span>{errors.evaluate}</span>
              </div>
            )}

            <div className="pt-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-t border-hairline/70">
              <button
                type="button"
                onClick={() => goToStep(3)}
                className="btn-secondary px-4"
              >
                <ArrowLeft className="w-4 h-4" strokeWidth={1.75} />
                <span>Back</span>
              </button>
              <div className="flex flex-col sm:flex-row gap-3">
                <button
                  type="button"
                  onClick={() => goToStep(5)}
                  className="btn-secondary px-5"
                >
                  View Existing Rankings
                </button>
                <button
                  type="button"
                  onClick={handleEvaluate}
                  disabled={isProcessing || readyCandidates.length === 0}
                  className="btn-primary px-6"
                >
                  {isProcessing ? 'Evaluating...' : 'Run Evaluation'}
                  {!isProcessing && <ArrowRight className="w-4 h-4" strokeWidth={1.75} />}
                </button>
              </div>
            </div>
          </div>
        )}

        {/* STEP 5: VIEW RANKINGS */}
        {step === 5 && (
          <div className="space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div>
                <span className="font-metric text-[11px] font-medium uppercase tracking-[0.08em] text-bronze-deep">
                  Step 05 of 05
                </span>
                <h2 className="font-display text-lg font-semibold text-ink mt-1">
                  Candidate Rankings
                </h2>
                <p className="text-sm text-muted mt-1">
                  Live rankings for <strong className="text-ink">{job?.title}</strong> based on skill matching and experience.
                </p>
              </div>
              <button
                type="button"
                onClick={() => activeJobId && loadRankings(activeJobId)}
                className="btn-secondary px-3 py-2 text-xs self-start sm:self-auto"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isProcessing ? 'animate-spin' : ''}`} strokeWidth={1.75} />
                <span>Refresh</span>
              </button>
            </div>

            {errors.rankings && (
              <div className="flex items-start gap-2.5 p-3.5 rounded-control bg-rust-soft border border-rust-border text-sm text-rust">
                <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" strokeWidth={1.75} />
                <span>{errors.rankings}</span>
              </div>
            )}
            {successMessages.rankings && (
              <div className="p-3.5 rounded-control bg-sage-soft border border-sage-border text-sm text-sage-deep">
                {successMessages.rankings}
              </div>
            )}

            {isProcessing ? (
              <div className="p-10 text-center">
                <div className="w-6 h-6 border-2 border-sage border-t-transparent rounded-full animate-spin mx-auto mb-3" />
                <p className="text-sm text-muted">Loading rankings...</p>
              </div>
            ) : rankings.length === 0 ? (
              <div className="p-8 rounded-card bg-canvas/70 border border-hairline text-center">
                <p className="text-sm font-medium text-ink">No evaluations found yet for this job.</p>
                <p className="text-xs text-muted mt-1">
                  Go back to Step 04 and run evaluation to generate scores.
                </p>
              </div>
            ) : (
              <div className="rounded-card border border-hairline overflow-hidden">
                <div className="hidden sm:grid grid-cols-[52px_1fr_92px_210px] gap-4 px-5 py-3 bg-stone/70 border-b border-hairline text-[11px] font-medium uppercase tracking-[0.06em] text-muted">
                  <span>Rank</span>
                  <span>Candidate</span>
                  <span className="text-center">Score</span>
                  <span className="text-right">Breakdown (70/15/15)</span>
                </div>
                <div className="divide-y divide-hairline">
                  {rankings.map((row) => (
                    <div
                      key={row.candidate_id}
                      className="px-5 py-4 grid grid-cols-1 sm:grid-cols-[52px_1fr_92px_210px] gap-3 items-center bg-surface"
                    >
                      <span
                        className={`inline-flex items-center justify-center w-8 h-8 rounded-full border font-metric text-xs font-semibold ${getRankBadgeClass(row.rank)}`}
                      >
                        {row.rank}
                      </span>
                      <div className="min-w-0">
                        <p className="font-display text-sm font-semibold text-ink truncate">
                          {row.candidate_name}
                        </p>
                        {row.candidate_email && (
                          <p className="text-xs text-muted truncate">{row.candidate_email}</p>
                        )}
                        {row.status === 'failed' && row.failure_reason && (
                          <p className="text-[11px] text-rust mt-1">{row.failure_reason}</p>
                        )}
                        {row.not_found_skills?.length > 0 && (
                          <p className="text-[11px] text-rust mt-1 truncate">
                            Missing: {row.not_found_skills.join(', ')}
                          </p>
                        )}
                      </div>
                      <div className="sm:text-center">
                        <span
                          className={`inline-flex items-center px-2.5 py-1 rounded-full border font-metric text-xs font-semibold ${getScoreBadgeClass(row.match_score)}`}
                        >
                          {row.status === 'failed' ? 'Failed' : `${row.match_score}%`}
                        </span>
                      </div>
                      <div className="sm:text-right font-metric text-xs text-muted">
                        {row.status === 'failed' ? 'No score' : (
                          <>
                            <strong className="text-ink font-medium">{row.score_breakdown?.must_have_score ?? 0}</strong> /{' '}
                            <strong className="text-ink font-medium">{row.score_breakdown?.nice_to_have_score ?? 0}</strong> /{' '}
                            <strong className="text-ink font-medium">{row.score_breakdown?.experience_score ?? 0}</strong>
                          </>
                        )}
                      </div>
                      <details className="sm:col-span-4 pt-1">
                        <summary className="cursor-pointer text-xs font-medium text-sage-deep hover:text-ink">
                          Why this rank?
                        </summary>
                        <div className="mt-2 p-3 rounded-control bg-canvas/80 border border-hairline space-y-2 text-xs text-muted">
                          <p className="text-ink/85 leading-relaxed">{row.explanation}</p>
                          {row.comparison_with_above && (
                            <p>{row.comparison_with_above}</p>
                          )}
                          {row.must_have_evidence?.length > 0 && (
                            <p>
                              <strong className="text-ink font-medium">Required-skill evidence:</strong>{' '}
                              {row.must_have_evidence.join(' · ')}
                            </p>
                          )}
                          {row.nice_to_have_evidence?.length > 0 && (
                            <p>
                              <strong className="text-ink font-medium">Preferred-skill evidence:</strong>{' '}
                              {row.nice_to_have_evidence.join(' · ')}
                            </p>
                          )}
                          {row.partial_skills?.length > 0 && (
                            <p>
                              <strong className="text-bronze-deep font-medium">Partial skills:</strong>{' '}
                              {row.partial_skills.join(', ')}
                            </p>
                          )}
                          {row.not_found_skills?.length > 0 && (
                            <p className="text-rust">
                              <strong className="font-medium">Required skills not found:</strong>{' '}
                              {row.not_found_skills.join(', ')}
                            </p>
                          )}
                        </div>
                      </details>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="pt-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-t border-hairline/70">
              <button
                type="button"
                onClick={() => goToStep(3)}
                className="btn-secondary px-4"
              >
                <ArrowLeft className="w-4 h-4" strokeWidth={1.75} />
                <span>Upload More Candidates</span>
              </button>
              <div className="flex flex-col sm:flex-row gap-3">
                <button
                  type="button"
                  onClick={() => navigate('/')}
                  className="btn-secondary px-5"
                >
                  Open Dashboard
                </button>
                <button
                  type="button"
                  onClick={() => navigate(`/candidates?jobId=${activeJobId}`)}
                  className="btn-primary px-6"
                >
                  <span>Open Candidates</span>
                  <ExternalLink className="w-4 h-4" strokeWidth={1.75} />
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
