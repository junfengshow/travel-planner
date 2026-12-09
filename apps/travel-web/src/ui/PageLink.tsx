import type { ComponentProps, MouseEvent } from 'react'
import { pageHref, type AppNavigate, type AppPage } from '../routes'

export function followPage(event: MouseEvent<HTMLElement>, navigate: () => void) {
  if (
    event.defaultPrevented ||
    event.button !== 0 ||
    event.metaKey ||
    event.ctrlKey ||
    event.shiftKey ||
    event.altKey
  )
    return
  event.preventDefault()
  navigate()
}

export function PageLink({
  page,
  onNavigate,
  ...props
}: Omit<ComponentProps<'a'>, 'href' | 'onClick'> & { page: AppPage; onNavigate: AppNavigate }) {
  return (
    <a
      {...props}
      href={pageHref(page)}
      onClick={(event) => followPage(event, () => onNavigate(page))}
    />
  )
}
