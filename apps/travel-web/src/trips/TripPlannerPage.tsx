import { Pending } from '../ui/Pending'
import { Tabs } from 'antd'
import { ClipboardList, Workflow } from 'lucide-react'
import { lazy, Suspense, type ComponentProps } from 'react'
import TripForm from '../TripForm'

const WorkflowOverview = lazy(() => import('../workflow/WorkflowOverview'))

export default function TripPlannerPage(props: ComponentProps<typeof TripForm>) {
  return (
    <>
      <div className="page-heading">
        <h1>新建行程</h1>
      </div>
      <Tabs
        className="[font:inherit]! text-inherit!"
        defaultActiveKey="plan"
        destroyOnHidden={false}
        items={[
          {
            key: 'plan',
            label: '行程规划',
            icon: <ClipboardList size={16} aria-hidden="true" />,
            children: <TripForm {...props} />,
          },
          {
            key: 'workflow',
            label: 'Agent 工作流程',
            icon: <Workflow size={16} aria-hidden="true" />,
            children: (
              <Suspense fallback={<Pending>正在加载流程图</Pending>}>
                <WorkflowOverview />
              </Suspense>
            ),
          },
        ]}
      />
    </>
  )
}
