import {
  Clapperboard,
  History,
  House,
  Radio,
  ScanSearch,
  Scissors,
  Settings,
  Shapes,
  Upload,
  type LucideIcon,
} from 'lucide-react'

export type SectionId =
  'home' | 'upload' | 'analysis' | 'clips' | 'studio' | 'live' | 'brands' | 'history' | 'settings'

/** Разделы, у которых уже есть своя страница. */
export type ReadySectionId = 'home' | 'upload' | 'history' | 'settings'
export type PlannedSectionId = Exclude<SectionId, ReadySectionId>

export type Stage = 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9

interface SectionLook {
  path: string
  icon: LucideIcon
}

type Section =
  | (SectionLook & { id: ReadySectionId; plannedFor: null })
  /** Этап, на котором раздел заработает. */
  | (SectionLook & { id: PlannedSectionId; plannedFor: Stage })

/** Этап, над которым идёт работа сейчас. */
export const CURRENT_STAGE: Stage = 2

/**
 * Единственный источник сведений о готовности разделов. По нему строятся навигация, пометки «в разработке»
 * и страницы-описания, поэтому недоделанный раздел не может выглядеть работающим.
 */
export const SECTIONS: readonly Section[] = [
  { id: 'home', path: '/', icon: House, plannedFor: null },
  { id: 'upload', path: '/upload', icon: Upload, plannedFor: null },
  { id: 'analysis', path: '/analysis', icon: ScanSearch, plannedFor: 3 },
  { id: 'clips', path: '/clips', icon: Clapperboard, plannedFor: 4 },
  { id: 'studio', path: '/studio', icon: Scissors, plannedFor: 5 },
  { id: 'live', path: '/live', icon: Radio, plannedFor: 7 },
  { id: 'brands', path: '/brands', icon: Shapes, plannedFor: 5 },
  { id: 'history', path: '/history', icon: History, plannedFor: null },
  { id: 'settings', path: '/settings', icon: Settings, plannedFor: null },
]
