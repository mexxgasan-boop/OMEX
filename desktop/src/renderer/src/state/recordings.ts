import i18n from 'i18next'
import { showProblem } from './toasts'

/** Системный диалог выбора видеофайлов. */
export function pickRecordings(options: {
  title: string
  multiple: boolean
  current?: string
}): Promise<string[]> {
  const filters = { video: i18n.t('upload.filterVideo'), all: i18n.t('upload.filterAll') }
  return window.mexedit.pickRecordings({ ...options, filters })
}

/** Показывает файл записи в Проводнике; о неудаче сообщает всплывающим сообщением. */
export async function showRecording(projectId: number): Promise<void> {
  if (!(await window.mexedit.showRecording(projectId))) showProblem(i18n.t('error.showRecording'))
}
