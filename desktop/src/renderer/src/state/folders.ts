import i18n from 'i18next'
import type { FolderTarget } from '../../../shared/bridge'
import { showProblem } from './toasts'

/** Открывает папку в Проводнике; о неудаче сообщает всплывающим сообщением. */
export async function openFolder(target: FolderTarget): Promise<void> {
  if (!(await window.mexedit.openFolder(target))) showProblem(i18n.t('error.openFolder'))
}
