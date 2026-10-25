import { render, screen } from '@testing-library/react'
import { Check } from 'lucide-react'
import { Pill, type PillTone } from './Pill'

const TONES: Record<PillTone, [string, string]> = {
  neutral: ['bg-paper', 'text-muted'],
  indigo: ['bg-indigo-tint', 'text-indigo'],
  moss: ['bg-moss-tint', 'text-moss-ink'],
  ochre: ['bg-ochre-tint', 'text-ochre-ink'],
  crimson: ['bg-crimson-tint', 'text-crimson'],
}

describe('Pill', () => {
  const toneEntries = Object.entries(TONES) as [PillTone, [string, string]][]

  test.each(toneEntries)(
    'for tone %s the element has exactly that tone classes and none of another tone',
    (tone, [bgClass, textClass]) => {
      render(<Pill tone={tone}>Pill Content</Pill>)
      const el = screen.getByText('Pill Content')

      expect(el).toHaveClass(bgClass)
      expect(el).toHaveClass(textClass)

      for (const [otherTone, [otherBg, otherText]] of toneEntries) {
        if (otherTone !== tone) {
          expect(el).not.toHaveClass(otherBg)
          expect(el).not.toHaveClass(otherText)
        }
      }
    },
  )

  test('default tone is neutral', () => {
    render(<Pill>Default</Pill>)
    const el = screen.getByText('Default')
    expect(el).toHaveClass('bg-paper')
    expect(el).toHaveClass('text-muted')

    for (const [otherTone, [otherBg, otherText]] of toneEntries) {
      if (otherTone !== 'neutral') {
        expect(el).not.toHaveClass(otherBg)
        expect(el).not.toHaveClass(otherText)
      }
    }
  })

  test('icon renders an svg with aria-hidden="true" before the text', () => {
    render(<Pill icon={Check}>Status</Pill>)
    const pill = screen.getByText('Status')
    const svg = pill.querySelector('svg')
    expect(svg).not.toBeNull()
    expect(svg).toHaveAttribute('aria-hidden', 'true')
    expect(svg).toHaveClass('size-3.5')
    expect(pill.firstChild).toBe(svg)
  })
})
