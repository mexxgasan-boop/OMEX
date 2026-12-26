/** Где остановился просмотр каждой записи: у многочасовой искать это место заново неудобно. */

const key = (projectId: number) => `position:${projectId}`

export const readPosition = (projectId: number): number => Number(localStorage.getItem(key(projectId))) || 0

export const savePosition = (projectId: number, ms: number): void =>
  localStorage.setItem(key(projectId), String(Math.round(ms)))

export const forgetPosition = (projectId: number): void => localStorage.removeItem(key(projectId))
