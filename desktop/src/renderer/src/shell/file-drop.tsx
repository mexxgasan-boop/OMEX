import i18n from 'i18next'
import { Upload } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { addRecordings } from '../state/imports'
import { showProblem } from '../state/toasts'

const carriesFiles = (event: DragEvent) => event.dataTransfer?.types.includes('Files') ?? false

/** Принимает файлы, которые перетащили в любое место окна. */
export function FileDrop() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [over, setOver] = useState(false)

  useEffect(() => {
    function onOver(event: DragEvent) {
      // Без этого браузер открыл бы брошенный файл вместо приложения.
      event.preventDefault()
      if (event.dataTransfer) event.dataTransfer.dropEffect = carriesFiles(event) ? 'copy' : 'none'
      setOver(carriesFiles(event))
    }
    function onLeave(event: DragEvent) {
      // Внутри окна курсор всегда переходит с одного элемента на другой.
      if (!event.relatedTarget) setOver(false)
    }
    function onDrop(event: DragEvent) {
      event.preventDefault()
      setOver(false)
      const paths = [...(event.dataTransfer?.files ?? [])].map((file) => window.mexedit.pathOf(file))
      if (paths.length === 0) return
      // У файла, который перетащили прямо из браузера или почты, пути на диске нет.
      if (paths.includes('')) showProblem(i18n.t('upload.notOnDisk'))
      addRecordings(paths)
      void navigate('/upload')
    }
    // Над новым элементом первым приходит dragenter, а dragover — только со следующим движением мыши.
    window.addEventListener('dragenter', onOver)
    window.addEventListener('dragover', onOver)
    window.addEventListener('dragleave', onLeave)
    window.addEventListener('drop', onDrop)
    return () => {
      window.removeEventListener('dragenter', onOver)
      window.removeEventListener('dragover', onOver)
      window.removeEventListener('dragleave', onLeave)
      window.removeEventListener('drop', onDrop)
    }
  }, [navigate])

  if (!over) return null
  // Файлы принимает сама подсказка, а не страница под ней: та может смениться в любой момент,
  // и событие ушло бы элементу, которого на ней уже нет.
  return (
    <div className="fixed inset-0 z-50 animate-fade bg-canvas/90 p-6">
      <div className="flex h-full flex-col items-center justify-center gap-4 rounded-2xl border-2 border-dashed border-accent-hover">
        <Upload className="size-10 text-accent-ink" aria-hidden />
        <p className="text-lg font-semibold">{t('upload.dropHere')}</p>
      </div>
    </div>
  )
}
