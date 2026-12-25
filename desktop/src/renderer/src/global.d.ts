import type { MexeditBridge } from '../../shared/bridge'

declare global {
  interface Window {
    /** Мост к главному процессу, см. src/preload. */
    readonly mexedit: MexeditBridge
  }

  /** Версия из package.json, подставляется при сборке. */
  const __APP_VERSION__: string
}
