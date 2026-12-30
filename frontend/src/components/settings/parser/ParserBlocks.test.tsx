import { useState } from 'react'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import { ParserBlocks } from './ParserBlocks'

const config = {
  blank_line_ends_message: true,
  speaker_tag: 'Talk.name',
  speaker_tag_export: false,
  speaker_tag_shown_after_slash: true,
  speaker_tag_keep: ['心の声'],
}

function renderBlocks(overrides: Partial<React.ComponentProps<typeof ParserBlocks>> = {}) {
  const onChange = vi.fn()
  const onEditJson = vi.fn()
  render(<ParserBlocks config={config} problems={{}} onChange={onChange} onEditJson={onEditJson} {...overrides} />)
  return { onChange, onEditJson }
}

describe('ParserBlocks', () => {
  test('renders configured blocks in schema order with their apply pills and hides extraction keys', () => {
    renderBlocks({ config: { ...config, siglus_font: 'ＭＳ ゴシック' } })
    const order = ['Blank line ends a message', 'Speaker tag', 'Write English into the speaker tag', 'Write the shown name after a slash', 'Names never written']
    expect(screen.getAllByRole('heading').map((element) => element.textContent)).toEqual(order)
    const blocks = Array.from(document.querySelectorAll('[data-testid^="parser-block-"]'))
    expect(within(blocks[0]).getByText('After a re-import')).toBeTruthy()
    expect(within(blocks[1]).getByText('After a re-import')).toBeTruthy()
    for (const block of blocks.slice(2)) expect(within(block).getByText('On the next Build')).toBeTruthy()
    expect(screen.queryByText('ＭＳ ゴシック')).toBeNull()
  })

  test('removing a block sends a new config without the key', async () => {
    const { onChange } = renderBlocks()
    await userEvent.click(document.querySelector('[data-parser-key="speaker_tag_keep"] button[title="Remove, back to the default"]')!)
    expect(onChange.mock.calls[0][0]).not.toHaveProperty('speaker_tag_keep')
    expect(onChange).toHaveBeenCalledWith({ blank_line_ends_message: true, speaker_tag: 'Talk.name', speaker_tag_export: false, speaker_tag_shown_after_slash: true })
  })

  test('toggle changes the configured boolean', async () => {
    const { onChange } = renderBlocks()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Write English into the speaker tag' }))
    expect(onChange).toHaveBeenCalledWith({ ...config, speaker_tag_export: true })
  })

  test('adds names on Enter without submitting, and ignores empty or duplicate values', async () => {
    const user = userEvent.setup()
    const submit = vi.fn((event: React.FormEvent) => event.preventDefault())
    const onChange = vi.fn()
    render(<form onSubmit={submit}><ParserBlocks config={config} problems={{}} onChange={onChange} onEditJson={vi.fn()} /></form>)
    await user.click(screen.getByRole('button', { name: '+ Name' }))
    const input = screen.getByRole('textbox', { name: '+ Name' })
    await user.type(input, '女子生徒Ａ・Ｂ{Enter}')
    expect(onChange).toHaveBeenCalledWith({ ...config, speaker_tag_keep: ['心の声', '女子生徒Ａ・Ｂ'] })
    expect(submit).not.toHaveBeenCalled()
    onChange.mockClear()
    await user.type(input, '{Enter}')
    await user.type(input, '心の声{Enter}')
    expect(onChange).not.toHaveBeenCalled()
  })

  test('removes a chip by its value', async () => {
    const { onChange } = renderBlocks()
    await userEvent.click(screen.getByRole('button', { name: 'Remove 心の声' }))
    expect(onChange).toHaveBeenCalledWith({ ...config, speaker_tag_keep: [] })
  })

  test('adds a pair on Enter in the second input', async () => {
    const { onChange } = renderBlocks({ config: { skip_blocks: [] } })
    await userEvent.click(screen.getByRole('button', { name: '+ Pair' }))
    await userEvent.type(screen.getByRole('textbox', { name: 'Start tag' }), 'iscript')
    await userEvent.type(screen.getByRole('textbox', { name: 'End tag' }), 'endscript')
    await userEvent.type(screen.getByRole('textbox', { name: 'Start tag' }), '{Enter}')
    expect(onChange).not.toHaveBeenCalled()
    await userEvent.type(screen.getByRole('textbox', { name: 'End tag' }), '{Enter}')
    expect(onChange).toHaveBeenCalledWith({ skip_blocks: [['iscript', 'endscript']] })
  })

  test('updates a tag attribute', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    function StatefulBlocks() {
      const [current, setCurrent] = useState(config)
      return <ParserBlocks config={current} problems={{}} onChange={(next) => { onChange(next); setCurrent(next) }} onEditJson={vi.fn()} />
    }
    render(<StatefulBlocks />)
    const attribute = screen.getByRole('textbox', { name: 'Attribute' })
    await user.clear(attribute)
    await user.type(attribute, 'id')
    expect(onChange).toHaveBeenLastCalledWith({ ...config, speaker_tag: 'Talk.id' })
  })

  test('shows a problem below its block', () => {
    renderBlocks({ problems: { speaker_tag: 'Fill in or remove the empty value.' } })
    expect(within(screen.getByTestId('parser-block-speaker_tag')).getByText('Fill in or remove the empty value.')).toBeTruthy()
    for (const name of ['Tag', 'Attribute']) {
      const field = screen.getByRole('textbox', { name })
      expect(field).toHaveClass('h-8', 'border-crimson')
      expect(field).not.toHaveClass('border-field') // it comes later in the built CSS and would win
    }
  })

  test('shows the tag class summary and opens JSON editing', async () => {
    const { onEditJson } = renderBlocks({ config: { tag_classes: { ruby: ['ruby'] } } })
    expect(screen.getByText('ruby: ruby')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: 'Edit as JSON' }))
    expect(onEditJson).toHaveBeenCalledOnce()
  })
})

test('uses monospace for pair tags but not names', () => {
  renderBlocks({ config: { skip_blocks: [['iscript', 'endscript']], speaker_tag_keep: ['心の声'] } })
  expect(screen.getByText('心の声').className).not.toContain('font-mono')
  expect(screen.getByText('iscript … endscript').className).toContain('font-mono')
})

test('meaningful macros show one row per tag and apply when saved', async () => {
  const { onChange } = renderBlocks({ config: { semantic_macros: { 一人称: 'first_person' } } })
  const block = screen.getByTestId('parser-block-semantic_macros')
  expect(within(block).getByRole('heading', { name: 'Meaningful macros' })).toBeTruthy()
  expect(within(block).getByText('On save')).toBeTruthy()
  expect(within(block).queryByText('After a re-import')).toBeNull()
  expect(within(block).queryByRole('button', { name: 'Edit as JSON' })).toBeNull()
  expect(within(block).getByRole('textbox', { name: 'Tag 1' })).toHaveValue('一人称')
  await userEvent.type(within(block).getByRole('textbox', { name: 'Tag 1' }), 'x')
  expect(onChange).toHaveBeenLastCalledWith({ semantic_macros: [['一人称x', 'first_person']] })
})
