import { contextBridge, ipcRenderer, webUtils, type IpcRendererEvent } from 'electron'
import { CHANNELS, type BackendState, type MexeditBridge } from '../shared/bridge'

const bridge: MexeditBridge = {
  backend: {
    getState: () => ipcRenderer.invoke(CHANNELS.backendState) as Promise<BackendState>,
    onState: (listener) => {
      const forward = (_event: IpcRendererEvent, state: BackendState) => listener(state)
      ipcRenderer.on(CHANNELS.backendStateChanged, forward)
      return () => ipcRenderer.off(CHANNELS.backendStateChanged, forward)
    },
    restart: () => ipcRenderer.invoke(CHANNELS.backendRestart) as Promise<void>,
  },
  pickFolder: (options) => ipcRenderer.invoke(CHANNELS.pickFolder, options) as Promise<string | null>,
  openFolder: (target) => ipcRenderer.invoke(CHANNELS.openFolder, target) as Promise<boolean>,
  pickRecordings: (options) => ipcRenderer.invoke(CHANNELS.pickRecordings, options) as Promise<string[]>,
  pathOf: (file) => webUtils.getPathForFile(file),
  showRecording: (projectId) => ipcRenderer.invoke(CHANNELS.showRecording, projectId) as Promise<boolean>,
  log: (level, message) => ipcRenderer.send(CHANNELS.log, level, message),
}

contextBridge.exposeInMainWorld('mexedit', bridge)
