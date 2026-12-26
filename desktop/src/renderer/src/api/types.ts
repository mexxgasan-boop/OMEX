import type { components } from './schema'

type Schemas = components['schemas']

export type Settings = Schemas['Settings']
export type SettingsView = Schemas['SettingsView']
export type SectionName = keyof Settings
export type SignalWeights = Schemas['SignalWeights']
export type StorageState = Schemas['StorageState']
export type FolderState = Schemas['FolderState']
export type Dashboard = Schemas['Dashboard']
export type SystemInfo = Schemas['SystemInfo']
export type SystemMetrics = Schemas['SystemMetrics']
export type Check = Schemas['Check']
export type ErrorInfo = Schemas['ErrorInfo']
export type Project = Schemas['ProjectView']
export type Recording = Schemas['Recording']
export type Damage = Schemas['Damage']
export type Job = Schemas['JobView']

/** Частичное изменение раздела: backend объединяет его с текущими значениями. */
export type SettingsPatch<S extends SectionName> = {
  [K in keyof Settings[S]]?: Settings[S][K] extends SignalWeights ? Partial<SignalWeights> : Settings[S][K]
}

export type BackendEvent =
  | { type: 'system.metrics'; data: SystemMetrics }
  | { type: 'settings.changed'; data: Settings }
  | { type: 'job.updated'; data: Job }
  | { type: 'project.changed'; data: Schemas['ProjectChanged'] }
