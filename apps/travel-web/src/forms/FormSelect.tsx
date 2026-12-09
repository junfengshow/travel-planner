import { useId, type ReactNode } from 'react'
import { Select } from 'antd'

export type SelectOption<Value extends string> = { label: string; value: Value }

export function textOptions(values: readonly string[]): SelectOption<string>[] {
  return values.map((value) => ({ label: value, value }))
}

export function FormSelect<Value extends string>({
  label,
  value,
  options,
  onChange,
  placeholder,
  searchable,
  clearable,
  required,
  disabled,
  error,
}: {
  label: ReactNode
  value: Value | null
  options: SelectOption<Value>[]
  onChange: (value: Value | null) => void
  placeholder?: string
  searchable?: boolean
  clearable?: boolean
  required?: boolean
  disabled?: boolean
  error?: string
}) {
  const id = useId()
  const labelId = id + '-label'
  const errorId = id + '-error'

  return (
    <div className="min-w-0">
      <label id={labelId} htmlFor={id}>
        {label}
      </label>
      <Select<Value | null, SelectOption<Value>>
        id={id}
        className="form-select"
        aria-labelledby={labelId}
        aria-required={required || undefined}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        status={error ? 'error' : undefined}
        value={value}
        options={options}
        placeholder={placeholder}
        disabled={disabled}
        allowClear={clearable}
        showSearch={searchable ? { optionFilterProp: 'label' } : false}
        onChange={(next) => onChange(next ?? null)}
      />
      {error && (
        <span className="error-text" id={errorId}>
          {error}
        </span>
      )}
    </div>
  )
}
