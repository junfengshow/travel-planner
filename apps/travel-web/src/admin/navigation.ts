import {
  ClipboardCheck,
  List,
  PlusSquare,
  ScrollText,
  Settings,
  type LucideIcon,
} from 'lucide-react'
import type { WorkspacePage } from '../routes'

export const workspaceTitles: Record<WorkspacePage['name'], string> = {
  create: '新建行程',
  recent: '行程列表',
  trip: '行程详情',
  evaluations: '评测集',
  logs: '运行日志',
  settings: '配置',
}

type NavigationItem = {
  label: string
  icon: LucideIcon
  page?: Exclude<WorkspacePage, { name: 'trip' }>
}

export const navigationGroups: { label: string; items: NavigationItem[] }[] = [
  {
    label: '行程管理',
    items: [
      { label: workspaceTitles.create, icon: PlusSquare, page: { name: 'create' } },
      { label: workspaceTitles.recent, icon: List, page: { name: 'recent' } },
    ],
  },
  {
    label: '评测与运维',
    items: [
      { label: workspaceTitles.evaluations, icon: ClipboardCheck, page: { name: 'evaluations' } },
      { label: workspaceTitles.logs, icon: ScrollText, page: { name: 'logs' } },
      { label: workspaceTitles.settings, icon: Settings, page: { name: 'settings' } },
    ],
  },
]
