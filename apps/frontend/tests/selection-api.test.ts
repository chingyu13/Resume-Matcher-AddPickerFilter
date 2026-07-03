import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  applySelection,
  distillProfile,
  selectContent,
  type HiringProfile,
  type SelectionProposal,
} from '@/lib/api/selection';

const sampleProfile: HiringProfile = {
  competencies: ['end-to-end ownership'],
  hard_skills: ['Python'],
  domain: 'payments',
  seniority_level: 'senior',
  experience_years: 5,
  emphasis_notes: '',
};

const sampleSelection: SelectionProposal = {
  experiences: [{ index: 0, decision: 'keep', relevance: 5, kept_bullets: [0], reason: 'Match' }],
  projects: [],
  summary_focus: '',
  warnings: [],
};

describe('selection api', () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('distillProfile posts the job id and unwraps the profile', async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ profile: sampleProfile }), { status: 200 })
    );
    const profile = await distillProfile('job-1');

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/selection/profile');
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body as string)).toEqual({ job_id: 'job-1' });
    expect(profile.hard_skills).toEqual(['Python']);
  });

  it('selectContent posts resume id, profile, and budget', async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ selection: sampleSelection }), { status: 200 })
    );
    const selection = await selectContent('res-1', sampleProfile, 12);

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/selection/select');
    const body = JSON.parse(init.body as string);
    expect(body.resume_id).toBe('res-1');
    expect(body.bullet_budget).toBe(12);
    expect(body.profile.competencies).toEqual(['end-to-end ownership']);
    expect(selection.experiences[0].decision).toBe('keep');
  });

  it('applySelection returns the curated resume id', async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ resume_id: 'curated-1', curated_data: {} }), {
        status: 200,
      })
    );
    const resumeId = await applySelection('res-1', sampleSelection, 'My title');

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/selection/apply');
    const body = JSON.parse(init.body as string);
    expect(body.title).toBe('My title');
    expect(resumeId).toBe('curated-1');
  });

  it('throws on non-OK responses', async () => {
    fetchMock.mockResolvedValue(new Response('nope', { status: 500 }));
    await expect(distillProfile('job-1')).rejects.toThrow(/500/);
    fetchMock.mockResolvedValue(new Response('nope', { status: 404 }));
    await expect(selectContent('res-1', sampleProfile)).rejects.toThrow(/404/);
    fetchMock.mockResolvedValue(new Response('nope', { status: 400 }));
    await expect(applySelection('res-1', sampleSelection)).rejects.toThrow(/400/);
  });
});
