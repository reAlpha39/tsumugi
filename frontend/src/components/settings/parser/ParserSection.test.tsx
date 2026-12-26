import { beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import * as api from '../../../services/api'
import { project } from '../../../test/factories'
import { ParserSection } from './ParserSection'
import { findToast, mountToaster } from '../../../test/toast'

function renderSection(config: Record<string, unknown>, reads_ks = false) {
  const p = { ...project(), reads_ks, parser_config: config }
  vi.spyOn(api, 'getProject').mockResolvedValue(p)
  return render(<MemoryRouter><ParserSection project={p} onSaved={() => {}} /></MemoryRouter>)
}

test('lists missing parser settings and adds the schema default', async () => {
  renderSection({ speaker_tag_export: true, speaker_tag_shown_after_slash: false, speaker_tag_keep: [] })
  await userEvent.click(screen.getByRole('button', { name: '+ Add setting' }))
  const menu = screen.getByRole('menu', { name: 'Add a parser setting' })
  expect(within(menu).getByText('All are added.')).toBeInTheDocument()
  await userEvent.click(within(menu).getByRole('menuitem', { name: /Message ends/ }))
  expect(within(screen.getByTestId('parser-block-boundary_tags')).getByText('p')).toBeInTheDocument()
  expect(within(screen.getByTestId('parser-block-boundary_tags')).getByText('cm')).toBeInTheDocument()
  expect(within(screen.getByTestId('parser-block-boundary_tags')).getByText('er')).toBeInTheDocument()
})

test('removing and re-adding a key restores its default', async () => {
  renderSection({ speaker_tag_keep: ['Old name'] })
  await userEvent.click(screen.getByRole('button', { name: 'Remove, back to the default' }))
  await userEvent.click(screen.getByRole('button', { name: '+ Add setting' }))
  await userEvent.click(screen.getByRole('menuitem', { name: /Names never written/ }))
  expect(screen.queryByText('Old name')).not.toBeInTheDocument()
})

test('saves the full existing config unchanged, including hidden extraction keys', async () => {
  const config = { boundary_tags: ['p', 'cm', 'er'], blank_line_ends_message: false, skip_blocks: [['iscript', 'endscript'], ['macro', 'endmacro']], speaker_pattern: '^【(.+?)】', speaker_tag: null, speaker_tag_pattern: null, speaker_tag_export: true, speaker_tag_shown_after_slash: false, speaker_tag_keep: [], choice_pairs: [['link', 'endlink']], text_attrs: [], tag_classes: { keep: ['voice'], reflow: ['r'], ruby: ['ruby'] }, siglus_font: 'ＭＳ ゴシック' }
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), parser_config: config })
  renderSection(config)
  expect(screen.getAllByTestId(/^parser-block-/)).toHaveLength(12)
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: config }))
})

test('shows defaults when no parser override exists', () => {
  renderSection({})
  expect(screen.getByText('Every setting uses its default.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Save parser' })).toBeDisabled()
})

test('menu Escape restores focus and ArrowDown then Enter adds the second option', async () => {
  const user = userEvent.setup()
  renderSection({})
  const button = screen.getByRole('button', { name: '+ Add setting' })
  await user.click(button)
  await user.keyboard('{Escape}')
  expect(button).toHaveFocus()
  await user.click(button)
  await user.keyboard('{ArrowDown}{Enter}')
  expect(screen.getByTestId('parser-block-blank_line_ends_message')).toBeInTheDocument()
})

test('form saves preserve hidden keys and refuse empty values', async () => {
  const config = { boundary_tags: ['p'], blank_line_ends_message: false, speaker_pattern: '^name$', siglus_const_profile: 2, siglus_font: 'ＭＳ ゴシック', siglus_game_font: 'Game font', advhd_reader: 'cp932-3' }
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), parser_config: config })
  renderSection(config)
  await userEvent.click(screen.getByRole('checkbox', { name: 'Blank line ends a message' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: { ...config, blank_line_ends_message: true } }))
  update.mockClear()
  await userEvent.clear(screen.getByRole('textbox', { name: 'Speaker in the text' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Fill in or remove the empty values first.')
  expect(update).not.toHaveBeenCalled()
})

test('server key refusals are shown on the corresponding block', async () => {
  vi.spyOn(api, 'updateProject').mockRejectedValue(new api.ApiError(422, { detail: 'invalid value for parser_config key: speaker_pattern' }))
  renderSection({ speaker_pattern: '^x' })
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(await within(screen.getByTestId('parser-block-speaker_pattern')).findByText('invalid value for parser_config key: speaker_pattern')).toBeInTheDocument()
})

test('switches between form and JSON without losing edits and adds ruby in JSON mode', async () => {
  renderSection({ blank_line_ends_message: false })
  await userEvent.click(screen.getByRole('checkbox', { name: 'Blank line ends a message' }))
  await userEvent.click(screen.getByRole('button', { name: 'Edit as JSON' }))
  expect((screen.getByLabelText('Parser settings') as HTMLTextAreaElement).value).toContain('"blank_line_ends_message": true')
  await userEvent.clear(screen.getByLabelText('Parser settings'))
  await userEvent.paste('{"speaker_tag_keep": "x"}')
  await userEvent.click(screen.getByRole('button', { name: 'Edit as form' }))
  expect(await screen.findByText('speaker_tag_keep must be a list of names')).toBeInTheDocument()
  await userEvent.clear(screen.getByLabelText('Parser settings'))
  await userEvent.paste('{')
  await userEvent.click(screen.getByRole('button', { name: 'Edit as form' }))
  expect(await screen.findByText('The parser settings are not valid JSON.')).toBeInTheDocument()
  await userEvent.clear(screen.getByLabelText('Parser settings'))
  await userEvent.paste('{"speaker_tag_keep": []}')
  await userEvent.click(screen.getByRole('button', { name: 'Edit as form' }))
  await userEvent.click(screen.getByRole('button', { name: '+ Add setting' }))
  await userEvent.click(screen.getByRole('menuitem', { name: /Ruby tag class/ }))
  expect((screen.getByLabelText('Parser settings') as HTMLTextAreaElement).value).toContain('"tag_classes"')
})

test('Detect speakers Apply merges into the form draft and saves once', async () => {
  vi.spyOn(api, 'detectSpeakers').mockResolvedValue({ applies: true, keys: { speaker_tag_pattern: '^【(.+)】$' }, messages: 2, named: 2, names: 1, summary: 'Found speakers.', skipped: 0, reason: null })
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), parser_config: { blank_line_ends_message: true, speaker_tag_pattern: '^【(.+)】$' } })
  renderSection({ blank_line_ends_message: false }, true)
  await userEvent.click(screen.getByRole('checkbox', { name: 'Blank line ends a message' }))
  await userEvent.click(screen.getByRole('button', { name: 'Detect speakers' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Apply' }))
  await waitFor(() => expect(update).toHaveBeenCalledOnce())
  expect(update).toHaveBeenCalledWith('s', { parser_config: { blank_line_ends_message: true, speaker_tag_pattern: '^【(.+)】$' } })
})

test('switching views keeps unsaved edits dirty until saved', async () => {
  const user = userEvent.setup()
  const onDirtyChange = vi.fn()
  const config = { blank_line_ends_message: false }
  render(<MemoryRouter><ParserSection project={{ ...project(), parser_config: config }} onSaved={() => {}} onDirtyChange={onDirtyChange} /></MemoryRouter>)
  await user.click(screen.getByRole('checkbox', { name: 'Blank line ends a message' }))
  await user.click(screen.getByRole('button', { name: 'Edit as JSON' }))
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await user.click(screen.getByRole('button', { name: 'Edit as form' }))
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
})

test('reopening the menu resets keyboard selection; the menu has no JSON item and the card one heading', async () => {
  const user = userEvent.setup()
  renderSection({})
  const button = screen.getByRole('button', { name: '+ Add setting' })
  await user.click(button)
  await user.keyboard('{ArrowDown}{Escape}')
  await user.click(button)
  await user.keyboard('{Enter}')
  expect(screen.getByTestId('parser-block-boundary_tags')).toBeInTheDocument()
  await user.click(button)
  expect(screen.queryByRole('menuitem', { name: 'Edit as JSON' })).not.toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Parser settings' })).not.toBeInTheDocument()
  expect(screen.queryByText('Everything else uses the defaults.')).not.toBeInTheDocument()
})


test('updates the open menu height when the viewport or its position changes', async () => {
  let top = 100
  const rect = vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(() => ({ top } as DOMRect))
  renderSection({})
  await userEvent.click(screen.getByRole('button', { name: '+ Add setting' }))
  const menu = screen.getByRole('menu', { name: 'Add a parser setting' })
  const height = window.innerHeight
  top = height - 108
  fireEvent.resize(window)
  expect(menu.style.maxHeight).toBe('100px')
  top = height - 58
  fireEvent.scroll(window)
  expect(menu.style.maxHeight).toBe('50px')
  rect.mockRestore()
})

test.each(['save', 'apply'])('preserves updated extraction keys on form %s', async (action) => {
  const initial = { blank_line_ends_message: false, siglus_font: 'old', advhd_reader: 'old' }
  const latest = { blank_line_ends_message: false, siglus_font: 'new', siglus_game_font: 'game', game_symbols: '❤' }
  const p = { ...project(), reads_ks: true, parser_config: initial }
  const update = vi.spyOn(api, 'updateProject').mockImplementation(async (_id, body) => ({ ...p, ...body }))
  vi.spyOn(api, 'detectSpeakers').mockResolvedValue({ applies: true, keys: { speaker_tag_pattern: 'x' }, messages: 2, named: 2, names: 1, summary: 'Found speakers.', skipped: 0, reason: null })
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...p, parser_config: latest })
  render(<MemoryRouter><ParserSection project={p} onSaved={() => {}} /></MemoryRouter>)
  await userEvent.click(screen.getByRole('checkbox', { name: 'Blank line ends a message' }))
  if (action === 'apply') { await userEvent.click(screen.getByRole('button', { name: 'Detect speakers' })); await userEvent.click(await screen.findByRole('button', { name: 'Apply' })) }
  else await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  await waitFor(() => expect(update).toHaveBeenCalled())
  expect(update).toHaveBeenCalledWith('s', { parser_config: { ...latest, blank_line_ends_message: true, ...(action === 'apply' ? { speaker_tag_pattern: 'x' } : {}) } })
})

test('JSON edits to hidden keys are respected', async () => {
  const p = { ...project(), parser_config: { siglus_font: 'old', advhd_reader: 'old' } }
  const update = vi.spyOn(api, 'updateProject').mockImplementation(async (_id, body) => ({ ...p, ...body }))
  render(<MemoryRouter><ParserSection project={p} onSaved={() => {}} /></MemoryRouter>)
  await userEvent.click(screen.getByRole('button', { name: 'Edit as JSON' }))
  fireEvent.change(screen.getByLabelText('Parser settings'), { target: { value: '{"advhd_reader":"edited"}' } })
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...p, parser_config: { siglus_font: 'new', advhd_reader: 'new' } })
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: { advhd_reader: 'edited' } }))
})

test('speaker export changes do not ask for reimport', async () => {
  vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), parser_config: { speaker_tag_export: false } })
  renderSection({ speaker_tag_export: true })
  await userEvent.click(screen.getByRole('checkbox', { name: 'Write English into the speaker tag' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  await waitFor(() => expect(screen.getByRole('status')).toBeInTheDocument())
  expect(screen.queryByText(/Import again below/)).not.toBeInTheDocument()
})

test('adding speaker tag uses null and allows saving the default', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), parser_config: { speaker_tag: null } })
  renderSection({})
  await userEvent.click(screen.getByRole('button', { name: '+ Add setting' }))
  await userEvent.click(screen.getByRole('menuitem', { name: /The tag and attribute that name the speaker/  }))
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: { speaker_tag: null } }))
})

test('JSON preserves newer hidden keys that were not edited', async () => {
  const p = { ...project(), parser_config: { siglus_font: 'old', blank_line_ends_message: false } }
  const update = vi.spyOn(api, 'updateProject').mockImplementation(async (_id, body) => ({ ...p, ...body }))
  render(<MemoryRouter><ParserSection project={p} onSaved={() => {}} /></MemoryRouter>)
  await userEvent.click(screen.getByRole('button', { name: 'Edit as JSON' }))
  fireEvent.change(screen.getByLabelText('Parser settings'), { target: { value: '{"siglus_font":"old","blank_line_ends_message":true}' } })
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...p, parser_config: { ...p.parser_config, siglus_font: 'new' } })
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: { siglus_font: 'new', blank_line_ends_message: true } }))
})

test('meaningful macros survive JSON and blocks, other edits, removal and re-addition', async () => {
  const user = userEvent.setup()
  const mapping = { 一人称: 'first_person' }
  const config = { semantic_macros: mapping, speaker_tag_export: false }
  const update = vi.spyOn(api, 'updateProject').mockImplementation(async (_id, body) => ({ ...project(), engine: 'hibiki', ...body }))
  renderEngine('hibiki', config)
  await user.click(screen.getByRole('button', { name: 'Edit as JSON' }))
  expect(JSON.parse((screen.getByLabelText('Parser settings') as HTMLTextAreaElement).value)).toEqual(config)
  await user.click(screen.getByRole('button', { name: 'Edit as form' }))
  await user.click(screen.getByRole('checkbox', { name: 'Write English into the speaker tag' }))
  await user.click(screen.getByRole('button', { name: 'Edit as JSON' }))
  expect(JSON.parse((screen.getByLabelText('Parser settings') as HTMLTextAreaElement).value)).toEqual({ ...config, speaker_tag_export: true })
  await user.click(screen.getByRole('button', { name: 'Edit as form' }))
  await user.click(screen.getByRole('button', { name: 'Save parser' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: { ...config, speaker_tag_export: true } }))
  expect(screen.queryByText(/Import again below/)).not.toBeInTheDocument()
  const block = screen.getByTestId('parser-block-semantic_macros')
  await user.click(within(block).getByRole('button', { name: 'Remove, back to the default' }))
  await user.click(screen.getByRole('button', { name: '+ Add setting' }))
  await user.click(screen.getByRole('menuitem', { name: /Meaningful macros/ }))
  await user.click(screen.getByRole('button', { name: 'Edit as JSON' }))
  expect(JSON.parse((screen.getByLabelText('Parser settings') as HTMLTextAreaElement).value)).toEqual({ semantic_macros: {}, speaker_tag_export: true })
})

test('meaningful macro validation error identifies its block', async () => {
  const message = 'invalid value for parser_config key: semantic_macros (collision in a.ks, line 1: [一人称])'
  vi.spyOn(api, 'updateProject').mockRejectedValue(new api.ApiError(422, { detail: message }))
  renderSection({ semantic_macros: { 一人称: 'first_person' } })
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(await within(screen.getByTestId('parser-block-semantic_macros')).findByText(message)).toBeInTheDocument()
  expect(await findToast()).toHaveTextContent(message)
})

test('a structural tag refused by the server shows on the macros block', async () => {
  const message = 'semantic_macros conflicts with a tag class or structural tag'
  vi.spyOn(api, 'updateProject').mockRejectedValue(new api.ApiError(422, { detail: message }))
  renderEngine('hibiki', { semantic_macros: { r: 'first_person' } })
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(await within(screen.getByTestId('parser-block-semantic_macros')).findByText(message)).toBeInTheDocument()
})

function renderEngine(engine: string, config: Record<string, unknown>) {
  const p = { ...project(), engine, parser_config: config }
  vi.spyOn(api, 'getProject').mockResolvedValue(p)
  return render(<MemoryRouter><ParserSection project={p} onSaved={() => {}} /></MemoryRouter>)
}

test('offers the English row limit only on a Hibiki project', async () => {
  const { unmount } = renderEngine('kirikiri', {})
  await userEvent.click(screen.getByRole('button', { name: '+ Add setting' }))
  expect(screen.queryByRole('menuitem', { name: /English row limit/ })).not.toBeInTheDocument()
  expect(screen.queryByText('Game exe')).not.toBeInTheDocument()
  unmount()
  renderEngine('hibiki', {})
  await userEvent.click(screen.getByRole('button', { name: '+ Add setting' }))
  await userEvent.click(screen.getByRole('menuitem', { name: /English row limit/ }))
  expect(screen.getByRole('spinbutton', { name: 'English row limit' })).toHaveValue(null)
})

test('the English row limit saves a number, and an empty field saves it off', async () => {
  const config = { semantic_macros: { 一人称: 'first_person' } }
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), engine: 'hibiki', parser_config: { ...config, hibiki_row_cap: 61 } })
  renderEngine('hibiki', config)
  await userEvent.click(screen.getByRole('button', { name: '+ Add setting' }))
  await userEvent.click(screen.getByRole('menuitem', { name: /English row limit/ }))
  await userEvent.type(screen.getByRole('spinbutton', { name: 'English row limit' }), '61')
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: { ...config, hibiki_row_cap: 61 } }))
  update.mockClear()
  await userEvent.clear(screen.getByRole('spinbutton', { name: 'English row limit' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: config }))
})

test('an English row limit out of range shows on its block and is not saved', async () => {
  const update = vi.spyOn(api, 'updateProject')
  renderEngine('hibiki', { hibiki_row_cap: 61 })
  const input = screen.getByRole('spinbutton', { name: 'English row limit' })
  await userEvent.clear(input)
  await userEvent.type(input, '300')
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(await within(screen.getByTestId('parser-block-hibiki_row_cap')).findByText('A whole number from 32 to 255.')).toBeInTheDocument()
  expect(await screen.findByRole('alert')).toHaveTextContent('Fix the values marked below first.')
  expect(update).not.toHaveBeenCalled()
})

test('offers meaningful macros only on a Hibiki project', async () => {
  const { unmount } = renderEngine('kirikiri', {})
  await userEvent.click(screen.getByRole('button', { name: '+ Add setting' }))
  expect(screen.queryByRole('menuitem', { name: /Meaningful macros/ })).not.toBeInTheDocument()
  unmount()
  renderEngine('hibiki', {})
  await userEvent.click(screen.getByRole('button', { name: '+ Add setting' }))
  expect(screen.getByRole('menuitem', { name: /Meaningful macros/ })).toHaveTextContent('I, me or my')
})

test('adding a macro tag starts with 一人称 and saves it as first person', async () => {
  const update = vi.spyOn(api, 'updateProject').mockImplementation(async (_id, body) => ({ ...project(), engine: 'hibiki', ...body }))
  renderEngine('hibiki', {})
  await userEvent.click(screen.getByRole('button', { name: '+ Add setting' }))
  await userEvent.click(screen.getByRole('menuitem', { name: /Meaningful macros/ }))
  const block = screen.getByTestId('parser-block-semantic_macros')
  await userEvent.click(within(block).getByRole('button', { name: '+ Add tag' }))
  expect(within(block).getByRole('textbox', { name: 'Tag 1' })).toHaveValue('一人称')
  expect(within(block).getByRole('combobox', { name: 'Meaning of tag 1' })).toHaveDisplayValue('First person')
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: { semantic_macros: { 一人称: 'first_person' } } }))
})

test('removing the last macro tag saves the setting off', async () => {
  const update = vi.spyOn(api, 'updateProject').mockImplementation(async (_id, body) => ({ ...project(), engine: 'hibiki', ...body }))
  renderEngine('hibiki', { semantic_macros: { 一人称: 'first_person' }, hibiki_row_cap: 61 })
  await userEvent.click(screen.getByRole('button', { name: 'Remove tag 一人称' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: { hibiki_row_cap: 61 } }))
})

test('a spaced or repeated macro tag shows on its block and is not saved', async () => {
  const update = vi.spyOn(api, 'updateProject')
  renderEngine('hibiki', { semantic_macros: { 一人称: 'first_person' } })
  const block = screen.getByTestId('parser-block-semantic_macros')
  await userEvent.click(within(block).getByRole('button', { name: '+ Add tag' }))
  expect(within(block).getByRole('textbox', { name: 'Tag 2' })).toHaveValue('')
  await userEvent.type(within(block).getByRole('textbox', { name: 'Tag 2' }), '一人称')
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(await within(block).findByText('Each tag can be listed once.')).toBeInTheDocument()
  expect(screen.getByRole('alert')).toHaveTextContent('Fix the values marked below first.')
  await userEvent.clear(within(block).getByRole('textbox', { name: 'Tag 2' }))
  await userEvent.type(within(block).getByRole('textbox', { name: 'Tag 2' }), '自 分')
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(await within(block).findByText('Write the tag name alone, with no spaces or brackets.')).toBeInTheDocument()
  expect(update).not.toHaveBeenCalled()
})

beforeEach(mountToaster)
