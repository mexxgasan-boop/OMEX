import i18n from 'i18next'
import { describe, expect, it } from 'vitest'
import { ApiError } from '../../src/renderer/src/api/client'
import type { Check, ErrorInfo, FolderState } from '../../src/renderer/src/api/types'
import { describeError, describeFailure } from '../../src/renderer/src/i18n/errors'
import { ru } from '../../src/renderer/src/i18n/ru'

const error = (info: Partial<ErrorInfo> & { code: string }) =>
  new ApiError({ message: 'исходное сообщение', details: {}, fields: [], ...info })

describe('описание ошибок', () => {
  it('подставляет подробности', () => {
    expect(describeError(i18n.t, error({ code: 'folder_missing', details: { path: 'D:\\Клипы' } }))).toBe(
      'Папка не найдена: D:\\Клипы',
    )
  })

  it('ошибка поля важнее общего кода', () => {
    const fields = [{ path: 'live', code: 'live_buffer_too_short', message: '', params: { needed: 145 } }]
    expect(describeError(i18n.t, error({ code: 'settings_invalid', fields }))).toBe(
      'Буфер должен вмещать весь клип с запасом: не меньше 145 с.',
    )
  })

  it('незнакомый код не прячет причину', () => {
    expect(describeError(i18n.t, error({ code: 'something_new' }))).toBe(
      'Действие не выполнено: исходное сообщение',
    )
    expect(describeFailure(i18n.t, { code: 'something_new', message: 'текст', details: {} })).toBe(
      'Причина: текст',
    )
  })

  it('у незнакомой ошибки поля есть понятный текст', () => {
    const fields = [{ path: 'video.fps', code: 'literal_error', message: 'Input should be 30', params: {} }]
    expect(describeError(i18n.t, error({ code: 'settings_invalid', fields }))).toBe('Недопустимое значение.')
  })
})

/** Коды, которые отправляет backend: system/checks.py, settings/folders.py, core/config.py, db/database.py. */
const CHECK_CODES: Record<Check['id'], string[]> = {
  os: ['ok', 'unsupported', 'outdated'],
  memory: ['ok', 'low'],
  gpu: ['nvidia', 'not_nvidia', 'none'],
  ffmpeg: ['ok', 'missing', 'broken'],
  nvenc: ['ok', 'unavailable'],
  storage: ['ok', 'low_space', 'missing', 'drive_missing', 'not_a_folder', 'not_writable', 'cloud'],
}
const FOLDER_PROBLEMS: Exclude<FolderState['status'], 'ready'>[] = [
  'missing',
  'drive_missing',
  'not_a_folder',
  'not_writable',
]

describe('у каждого кода backend есть текст', () => {
  it('проверки компьютера', () => {
    for (const [id, codes] of Object.entries(CHECK_CODES)) {
      expect(Object.keys(ru.checks.result[id as Check['id']]).sort()).toEqual(codes.sort())
    }
  })

  it('выбор папки', () => {
    for (const code of ['invalid', 'protected', ...FOLDER_PROBLEMS]) {
      expect(ru.error).toHaveProperty(`folder_${code}`)
    }
  })

  it('добавление записи и проекты', () => {
    for (const code of [
      ...['file_invalid', 'file_not_found', 'file_is_folder', 'file_empty', 'file_online_only', 'file_busy'],
      ...['file_access_denied', 'video_timeout', 'video_no_picture', 'video_undecodable', 'video_unfinished'],
      ...['video_format_unsupported', 'video_unreadable', 'ffmpeg_missing', 'source_missing'],
      ...['source_mismatch', 'project_not_found', 'job_not_found'],
    ]) {
      expect(ru.error).toHaveProperty(code)
    }
  })

  it('сбой запуска', () => {
    expect(Object.keys(ru.failure)).toEqual(
      expect.arrayContaining([
        'bad_launch',
        'data_dir_unavailable',
        'database_unavailable',
        'database_corrupted',
        'database_newer',
        'database_migration_failed',
        'not_installed',
        'not_started',
        'timeout',
        'crashed',
      ]),
    )
  })
})
