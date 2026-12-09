import type { CSSProperties } from 'react'
import type { ThemeConfig } from 'antd'

const accent = '#b5222b'
const accentHover = '#941a22'
const accentSoft = '#fff0f1'
const accentLine = '#efbcc1'

export const adminAccentStyles = {
  '--accent': accent,
  '--accent-hover': accentHover,
  '--accent-soft': accentSoft,
  '--accent-line': accentLine,
} as CSSProperties

export const antdTheme: ThemeConfig = {
  token: {
    colorPrimary: accent,
    colorPrimaryHover: accentHover,
    colorPrimaryBg: accentSoft,
    colorPrimaryBorder: accentLine,
    controlHeight: 42,
    borderRadius: 8,
  },
  components: {
    Select: {
      selectorBg: '#f7f8fb',
      optionSelectedBg: accentSoft,
      optionSelectedColor: accent,
    },
  },
}
