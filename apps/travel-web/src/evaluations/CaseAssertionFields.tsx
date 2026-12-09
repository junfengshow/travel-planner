import { Button, Input, Select } from 'antd'
import { Plus, Trash2 } from 'lucide-react'
import type { CaseAssertion, CaseField, CaseOptions } from './types'

function newAssertion(field: CaseField): CaseAssertion {
  return {
    field,
    operator: 'eq',
    expected: field === 'status' ? 'ready' : field === 'has_stay' ? true : 0,
  }
}

export default function CaseAssertionFields({
  assertions,
  fields,
  disabled,
  onChange,
}: {
  assertions: CaseAssertion[]
  fields: CaseOptions['assertions']
  disabled: boolean
  onChange: (value: CaseAssertion[]) => void
}) {
  function update(index: number, value: CaseAssertion) {
    onChange(assertions.map((assertion, position) => (index === position ? value : assertion)))
  }

  return (
    <fieldset className="case-assertions" disabled={disabled}>
      <legend>自定义断言</legend>
      {assertions.map((assertion, index) => (
        <div className="case-assertion-row" key={index}>
          <Select<CaseField>
            aria-label={`断言 ${index + 1} 字段`}
            value={assertion.field}
            onChange={(field) => update(index, newAssertion(field))}
            disabled={disabled}
            options={fields.map((field) => ({ value: field.field, label: field.label }))}
          />
          <Select<CaseAssertion['operator']>
            aria-label={`断言 ${index + 1} 比较方式`}
            value={assertion.operator}
            onChange={(operator) => update(index, { ...assertion, operator })}
            disabled={disabled || assertion.field === 'status' || assertion.field === 'has_stay'}
            options={[
              { value: 'eq', label: '等于' },
              { value: 'gte', label: '至少' },
              { value: 'lte', label: '最多' },
            ]}
          />
          {assertion.field === 'status' ? (
            <Select<string>
              aria-label={`断言 ${index + 1} 预期状态`}
              value={String(assertion.expected)}
              onChange={(expected) => update(index, { ...assertion, expected })}
              disabled={disabled}
              options={[
                { value: 'ready', label: '可用' },
                { value: 'partial', label: '部分结果' },
                { value: 'conflict', label: '存在冲突' },
              ]}
            />
          ) : assertion.field === 'has_stay' ? (
            <Select<string>
              aria-label={`断言 ${index + 1} 预期住宿`}
              value={String(assertion.expected)}
              onChange={(value) => update(index, { ...assertion, expected: value === 'true' })}
              disabled={disabled}
              options={[
                { value: 'true', label: '有住宿' },
                { value: 'false', label: '无住宿' },
              ]}
            />
          ) : (
            <Input
              aria-label={`断言 ${index + 1} 预期值`}
              type="number"
              min={0}
              step={1}
              required
              value={String(assertion.expected)}
              onChange={(event) =>
                update(index, {
                  ...assertion,
                  expected: event.target.value === '' ? '' : event.target.valueAsNumber,
                })
              }
            />
          )}
          <Button
            type="text"
            size="small"
            aria-label={`删除断言 ${index + 1}`}
            icon={<Trash2 size={15} />}
            disabled={disabled}
            onClick={() => onChange(assertions.filter((_, position) => index !== position))}
          />
        </div>
      ))}
      <Button
        type="link"
        size="small"
        disabled={disabled || assertions.length >= 20}
        onClick={() => onChange([...assertions, newAssertion(fields[0].field)])}
      >
        <Plus size={15} /> 添加断言
      </Button>
    </fieldset>
  )
}
