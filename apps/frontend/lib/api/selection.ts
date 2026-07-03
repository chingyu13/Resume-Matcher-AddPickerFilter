/**
 * API client for the master-resume selection feature ("Tailor from Master").
 */

import { apiPost } from './client';

export interface HiringProfile {
  competencies: string[];
  hard_skills: string[];
  domain: string;
  seniority_level: string;
  experience_years: number;
  emphasis_notes: string;
}

export interface SelectionEntry {
  index: number;
  decision: 'keep' | 'drop';
  relevance: number;
  kept_bullets: number[];
  reason: string;
}

export interface SelectionProposal {
  experiences: SelectionEntry[];
  projects: SelectionEntry[];
  summary_focus: string;
  warnings: string[];
}

/** Distill a hiring profile from an uploaded job description. */
export async function distillProfile(jobId: string): Promise<HiringProfile> {
  const res = await apiPost('/selection/profile', { job_id: jobId });
  if (!res.ok) throw new Error(`Profile distillation failed with status ${res.status}`);
  const data = await res.json();
  return data.profile as HiringProfile;
}

/** Propose which experiences/projects/bullets to keep for a hiring profile. */
export async function selectContent(
  resumeId: string,
  profile: HiringProfile,
  bulletBudget = 16
): Promise<SelectionProposal> {
  const res = await apiPost('/selection/select', {
    resume_id: resumeId,
    profile,
    bullet_budget: bulletBudget,
  });
  if (!res.ok) throw new Error(`Content selection failed with status ${res.status}`);
  const data = await res.json();
  return data.selection as SelectionProposal;
}

/** Apply an approved selection: creates a curated copy of the resume. */
export async function applySelection(
  resumeId: string,
  selection: SelectionProposal,
  title?: string
): Promise<string> {
  const res = await apiPost('/selection/apply', {
    resume_id: resumeId,
    selection,
    title: title ?? null,
  });
  if (!res.ok) throw new Error(`Applying selection failed with status ${res.status}`);
  const data = await res.json();
  return data.resume_id as string;
}
