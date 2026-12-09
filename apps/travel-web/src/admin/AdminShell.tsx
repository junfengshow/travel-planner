import { Button, Menu as AntMenu, type ButtonProps } from 'antd'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ArrowUpRight, BookOpen, ChevronRight, Compass, House, Menu, PanelTop } from 'lucide-react'
import { pageHref, type WorkspacePage } from '../routes'
import type { Health } from '../types'
import { followPage } from '../ui/PageLink'
import { navigationGroups, workspaceTitles } from './navigation'
import { adminAccentStyles } from './theme'
import './admin.css'

export type Navigate = (page: WorkspacePage) => void

export function WorkspaceLink({
  page,
  onNavigate,
  className,
  current,
  buttonType,
  children,
}: {
  page: WorkspacePage
  onNavigate: Navigate
  className?: string
  current?: boolean
  buttonType?: ButtonProps['type']
  children: ReactNode
}) {
  if (buttonType) {
    return (
      <Button
        type={buttonType}
        size={buttonType === 'link' ? 'small' : undefined}
        className={className}
        href={pageHref(page)}
        aria-current={current ? 'page' : undefined}
        onClick={(event) => followPage(event, () => onNavigate(page))}
      >
        {children}
      </Button>
    )
  }
  return (
    <a
      className={className}
      href={pageHref(page)}
      aria-current={current ? 'page' : undefined}
      onClick={(event) => followPage(event, () => onNavigate(page))}
    >
      {children}
    </a>
  )
}

export function AdminShell({
  page,
  onNavigate,
  onHome,
  health,
  children,
}: {
  page: WorkspacePage
  onNavigate: Navigate
  onHome: () => void
  health: Health | null | undefined
  children: ReactNode
}) {
  const [menuOpen, setMenuOpen] = useState(false)
  const menuButton = useRef<HTMLButtonElement | HTMLAnchorElement>(null)
  const sidebar = useRef<HTMLElement>(null)
  useEffect(() => {
    if (menuOpen)
      sidebar.current?.querySelector<HTMLAnchorElement>('[aria-current="page"]')?.focus()
  }, [menuOpen])
  const demo = health && Object.values(health.providers).every((mode) => mode === 'demo')
  const service = health
    ? demo
      ? '模拟数据'
      : '供应商已配置'
    : health === null
      ? '服务未连接'
      : '正在连接'
  const selected = page.name === 'trip' ? 'recent' : page.name

  function closeMenu() {
    setMenuOpen(false)
    menuButton.current?.focus()
  }

  function open(next: WorkspacePage) {
    if (menuOpen) closeMenu()
    onNavigate(next)
  }

  return (
    <div
      className="admin-shell"
      style={adminAccentStyles}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && menuOpen) closeMenu()
      }}
    >
      <aside className="admin-sidebar" id="admin-sidebar" data-open={menuOpen} ref={sidebar}>
        <WorkspaceLink page={{ name: 'create' }} onNavigate={open} className="admin-brand">
          <span className="brand-icon">
            <Compass size={23} />
          </span>
          <span>
            <strong>行间</strong>
            <small>旅行规划后台</small>
          </span>
        </WorkspaceLink>
        <nav className="flex-1" aria-label="后台导航">
          <AntMenu
            mode="inline"
            inlineIndent={12}
            selectedKeys={[selected]}
            style={{ borderInlineEnd: 0 }}
            items={navigationGroups.map((group) => ({
              key: group.label,
              type: 'group',
              label: group.label,
              children: group.items.map(({ label, icon: Icon, page: destination }) => ({
                key: destination?.name ?? label,
                icon: <Icon size={17} />,
                disabled: !destination,
                label: destination ? (
                  <WorkspaceLink
                    page={destination}
                    onNavigate={open}
                    current={selected === destination.name}
                  >
                    {label}
                  </WorkspaceLink>
                ) : (
                  <>
                    {label} <small>待接入</small>
                  </>
                ),
              })),
            }))}
            onClick={({ key, domEvent }) => {
              // 链接处理普通点击。菜单项保留键盘激活及点击图标的入口。
              if (
                domEvent.defaultPrevented ||
                domEvent.metaKey ||
                domEvent.ctrlKey ||
                domEvent.shiftKey ||
                domEvent.altKey
              )
                return
              const destination = navigationGroups
                .flatMap((group) => group.items)
                .find((item) => item.page?.name === key)?.page
              if (destination) open(destination)
            }}
          />
        </nav>
        <div className="admin-docs">
          <Button
            type="text"
            block
            icon={<BookOpen size={16} />}
            href="/api/docs"
            target="_blank"
            rel="noreferrer"
          >
            API 文档 <ArrowUpRight size={14} />
          </Button>
        </div>
      </aside>
      {menuOpen && (
        <Button className="menu-backdrop" type="text" aria-label="关闭导航" onClick={closeMenu} />
      )}

      <div className="min-w-0">
        <header className="admin-header">
          <div className="menu-toggle">
            <Button
              ref={menuButton}
              icon={<Menu size={20} />}
              aria-label={menuOpen ? '收起导航' : '展开导航'}
              aria-controls="admin-sidebar"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen(!menuOpen)}
            />
          </div>
          <a
            className="admin-home-link"
            href={pageHref({ name: 'home' })}
            aria-label="返回首页"
            onClick={(event) => followPage(event, onHome)}
          >
            <House size={16} aria-hidden="true" /> <span>首页</span>
          </a>
          <div className="admin-location">
            <PanelTop size={16} />
            <span>工作台</span>
            <ChevronRight size={13} />
            {page.name === 'trip' && (
              <>
                <WorkspaceLink page={{ name: 'recent' }} onNavigate={open}>
                  行程列表
                </WorkspaceLink>
                <ChevronRight size={13} />
              </>
            )}
            <strong>{workspaceTitles[page.name]}</strong>
          </div>
          <span
            className="service-indicator"
            data-state={health ? (demo ? 'demo' : 'ready') : 'offline'}
          >
            <span /> {service}
          </span>
        </header>
        <main className="admin-content">{children}</main>
      </div>
    </div>
  )
}
