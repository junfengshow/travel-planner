import { useEffect, useRef } from 'react'

interface Props {
  title: string
  pending: boolean
  error: string
  onCancel: () => void
  onDelete: () => void
}

export function SessionDeleteDialog({ title, pending, error, onCancel, onDelete }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => element?.close()
  }, [])

  return (
    <dialog
      ref={dialog}
      className="assistant-delete-dialog"
      aria-labelledby="assistant-delete-title"
      aria-describedby="assistant-delete-description"
      onCancel={(event) => {
        event.preventDefault()
        if (!pending) onCancel()
      }}
    >
      <h2 id="assistant-delete-title">删除「{title}」？</h2>
      <p id="assistant-delete-description">聊天记录与执行过程将一并删除，删除后无法恢复。</p>
      {error && (
        <p className="assistant-delete-error" role="alert">
          {error}
        </p>
      )}
      <div className="assistant-delete-actions">
        <button type="button" autoFocus disabled={pending} onClick={onCancel}>
          取消
        </button>
        <button type="button" disabled={pending} onClick={onDelete}>
          {pending ? '正在删除' : '删除会话'}
        </button>
      </div>
    </dialog>
  )
}
