'use client';

import { AlertTriangle, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Textarea } from '@/components/ui/textarea';
import { useTranslations } from '@/lib/i18n';
import type { HiringProfile, SelectionEntry, SelectionProposal } from '@/lib/api/selection';

interface MasterEntry {
  title?: string;
  company?: string;
  name?: string;
  years?: string;
  description?: string[] | string;
}

export interface MasterResumeContent {
  workExperience?: MasterEntry[];
  personalProjects?: MasterEntry[];
}

export type SelectionWizardStep = 'profile' | 'selection';

interface SelectionWizardModalProps {
  isOpen: boolean;
  step: SelectionWizardStep;
  isBusy: boolean;
  profile: HiringProfile | null;
  selection: SelectionProposal | null;
  resumeContent: MasterResumeContent | null;
  errorMessage?: string;
  onProfileChange: (profile: HiringProfile) => void;
  onRunSelection: () => void;
  onSelectionChange: (selection: SelectionProposal) => void;
  onApply: () => void;
  onClose: () => void;
}

function entryBullets(entry: MasterEntry | undefined): string[] {
  if (!entry) return [];
  if (Array.isArray(entry.description)) return entry.description.map(String);
  if (typeof entry.description === 'string' && entry.description.trim()) return [entry.description];
  return [];
}

function entryLabel(entry: MasterEntry | undefined, fallback: string): string {
  if (!entry) return fallback;
  const name = entry.title || entry.name || fallback;
  return entry.company ? `${name} — ${entry.company}` : name;
}

export function SelectionWizardModal({
  isOpen,
  step,
  isBusy,
  profile,
  selection,
  resumeContent,
  errorMessage,
  onProfileChange,
  onRunSelection,
  onSelectionChange,
  onApply,
  onClose,
}: SelectionWizardModalProps) {
  const { t } = useTranslations();

  const updateEntry = (
    section: 'experiences' | 'projects',
    index: number,
    patch: Partial<SelectionEntry>
  ) => {
    if (!selection) return;
    const entries = selection[section].map((entry) =>
      entry.index === index ? { ...entry, ...patch } : entry
    );
    onSelectionChange({ ...selection, [section]: entries });
  };

  const toggleDecision = (
    section: 'experiences' | 'projects',
    entry: SelectionEntry,
    bullets: string[]
  ) => {
    if (entry.decision === 'keep') {
      updateEntry(section, entry.index, { decision: 'drop', kept_bullets: [] });
    } else {
      updateEntry(section, entry.index, {
        decision: 'keep',
        kept_bullets: bullets.map((_, i) => i),
      });
    }
  };

  const toggleBullet = (
    section: 'experiences' | 'projects',
    entry: SelectionEntry,
    bulletIndex: number
  ) => {
    const kept = entry.kept_bullets.includes(bulletIndex)
      ? entry.kept_bullets.filter((i) => i !== bulletIndex)
      : [...entry.kept_bullets, bulletIndex].sort((a, b) => a - b);
    updateEntry(section, entry.index, { kept_bullets: kept });
  };

  const renderSection = (
    section: 'experiences' | 'projects',
    entries: SelectionEntry[],
    masterEntries: MasterEntry[]
  ) => {
    if (entries.length === 0) return null;
    return (
      <div className="space-y-3">
        <h3 className="font-mono text-xs font-bold uppercase tracking-wider text-ink-soft">
          {t(`tailor.selection.sections.${section}`)}
        </h3>
        {entries.map((entry) => {
          const master = masterEntries[entry.index];
          const bullets = entryBullets(master);
          const isKept = entry.decision === 'keep';
          return (
            <div
              key={`${section}-${entry.index}`}
              className={`border-2 border-black p-3 ${isKept ? 'bg-white' : 'bg-red-50'}`}
            >
              <label className="flex items-start gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={isKept}
                  onChange={() => toggleDecision(section, entry, bullets)}
                  disabled={isBusy}
                  className="mt-1 h-4 w-4 accent-black"
                />
                <span className="flex-1">
                  <span
                    className={`font-sans text-sm font-bold ${isKept ? '' : 'line-through text-red-700'}`}
                  >
                    {entryLabel(master, `#${entry.index + 1}`)}
                  </span>
                  {master?.years && (
                    <span className="ml-2 font-mono text-xs text-steel-grey">{master.years}</span>
                  )}
                  <span className="ml-2 font-mono text-xs text-blue-700">
                    {t('tailor.selection.relevance', { score: entry.relevance })}
                  </span>
                  {entry.reason && (
                    <span className="block font-mono text-xs text-ink-soft mt-1">
                      {entry.reason}
                    </span>
                  )}
                </span>
              </label>
              {isKept && bullets.length > 0 && (
                <ul className="mt-2 ml-7 space-y-1">
                  {bullets.map((bullet, bulletIndex) => (
                    <li key={bulletIndex}>
                      <label className="flex items-start gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={entry.kept_bullets.includes(bulletIndex)}
                          onChange={() => toggleBullet(section, entry, bulletIndex)}
                          disabled={isBusy}
                          className="mt-0.5 h-3.5 w-3.5 accent-black"
                        />
                        <span
                          className={`font-mono text-xs ${
                            entry.kept_bullets.includes(bulletIndex)
                              ? 'text-ink'
                              : 'text-steel-grey line-through'
                          }`}
                        >
                          {bullet}
                        </span>
                      </label>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          );
        })}
      </div>
    );
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open && !isBusy) onClose();
      }}
    >
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-hidden flex flex-col p-6 bg-background border-2 border-black shadow-sw-lg">
        <DialogHeader className="border-b-2 border-black pb-4 bg-white -mx-6 -mt-6 px-6 pt-6">
          <DialogTitle className="font-serif text-2xl font-bold uppercase tracking-tight">
            {step === 'profile'
              ? t('tailor.selection.profileTitle')
              : t('tailor.selection.reviewTitle')}
          </DialogTitle>
        </DialogHeader>

        <div className="flex-1 overflow-y-auto mt-4 space-y-4">
          {step === 'profile' && profile && (
            <>
              <p className="font-mono text-xs text-ink-soft">{t('tailor.selection.profileHint')}</p>
              <div>
                <label className="font-mono text-xs font-bold uppercase tracking-wider block mb-1">
                  {t('tailor.selection.competencies')}
                </label>
                <Textarea
                  value={profile.competencies.join(', ')}
                  onChange={(e) =>
                    onProfileChange({
                      ...profile,
                      competencies: e.target.value
                        .split(',')
                        .map((s) => s.trim())
                        .filter(Boolean),
                    })
                  }
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') e.stopPropagation();
                  }}
                  disabled={isBusy}
                  className="min-h-[60px] font-mono text-xs border-2 border-black rounded-none"
                />
              </div>
              <div>
                <label className="font-mono text-xs font-bold uppercase tracking-wider block mb-1">
                  {t('tailor.selection.hardSkills')}
                </label>
                <Textarea
                  value={profile.hard_skills.join(', ')}
                  onChange={(e) =>
                    onProfileChange({
                      ...profile,
                      hard_skills: e.target.value
                        .split(',')
                        .map((s) => s.trim())
                        .filter(Boolean),
                    })
                  }
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') e.stopPropagation();
                  }}
                  disabled={isBusy}
                  className="min-h-[60px] font-mono text-xs border-2 border-black rounded-none"
                />
              </div>
              <div>
                <label className="font-mono text-xs font-bold uppercase tracking-wider block mb-1">
                  {t('tailor.selection.emphasisNotes')}
                </label>
                <Textarea
                  value={profile.emphasis_notes}
                  onChange={(e) => onProfileChange({ ...profile, emphasis_notes: e.target.value })}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') e.stopPropagation();
                  }}
                  disabled={isBusy}
                  className="min-h-[60px] font-mono text-xs border-2 border-black rounded-none"
                />
              </div>
              {(profile.domain || profile.seniority_level) && (
                <p className="font-mono text-xs text-steel-grey">
                  {profile.domain && <span>{profile.domain}</span>}
                  {profile.domain && profile.seniority_level && <span> · </span>}
                  {profile.seniority_level && <span>{profile.seniority_level}</span>}
                </p>
              )}
            </>
          )}

          {step === 'selection' && selection && (
            <>
              {selection.warnings.length > 0 && (
                <div className="border-2 border-amber-500 bg-amber-50 p-3">
                  <div className="flex items-start gap-2">
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                    <ul className="font-mono text-xs text-amber-800 space-y-1">
                      {selection.warnings.map((warning, i) => (
                        <li key={i}>{warning}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}
              {selection.summary_focus && (
                <p className="font-mono text-xs text-blue-700">
                  {'// '}
                  {selection.summary_focus}
                </p>
              )}
              {renderSection(
                'experiences',
                selection.experiences,
                resumeContent?.workExperience ?? []
              )}
              {renderSection('projects', selection.projects, resumeContent?.personalProjects ?? [])}
            </>
          )}

          {errorMessage && (
            <div className="p-3 bg-red-50 border border-red-200 text-red-700 text-xs font-mono">
              {errorMessage}
            </div>
          )}
        </div>

        <div className="flex justify-end items-center gap-3 pt-4 border-t-2 border-black bg-white -mx-6 -mb-6 px-6 py-4">
          <Button variant="outline" onClick={onClose} disabled={isBusy}>
            {t('common.cancel')}
          </Button>
          {step === 'profile' ? (
            <Button onClick={onRunSelection} disabled={isBusy || !profile} className="gap-2">
              {isBusy ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  {t('common.processing')}
                </>
              ) : (
                t('tailor.selection.runSelection')
              )}
            </Button>
          ) : (
            <Button onClick={onApply} disabled={isBusy || !selection} className="gap-2">
              {isBusy ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  {t('common.processing')}
                </>
              ) : (
                t('tailor.selection.applyAndTailor')
              )}
            </Button>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
