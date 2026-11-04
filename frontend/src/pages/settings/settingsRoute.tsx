import { Route } from 'react-router'
import { SettingsPage } from '../SettingsPage'
import { AccessPage } from './AccessPage'
import { AssistantPage } from './AssistantPage'
import { BaseStyleGuidePage } from './BaseStyleGuidePage'
import { CharactersPage } from './CharactersPage'
import { GamePage } from './GamePage'
import { GlossaryPage } from './GlossaryPage'
import { PromptsPage } from './PromptsPage'
import { PipelinePage } from './PipelinePage'
import { SettingsIndex } from './SettingsIndex'
import { SpeakersPage } from './SpeakersPage'
import { StyleGuidePage } from './StyleGuidePage'
import { TextBoxPage } from './TextBoxPage'

export const settingsRoute = (
  <Route path="settings" element={<SettingsPage />}>
    <Route index element={<SettingsIndex />} />
    <Route path="game" element={<GamePage />} />
    <Route path="text-box" element={<TextBoxPage />} />
    <Route path="pipeline" element={<PipelinePage />} />
    <Route path="style-guide" element={<StyleGuidePage />} />
    <Route path="prompts" element={<PromptsPage />} />
    <Route path="characters" element={<CharactersPage />} />
    <Route path="glossary" element={<GlossaryPage />} />
    <Route path="speakers" element={<SpeakersPage />} />
    <Route path="assistant" element={<AssistantPage />} />
    <Route path="base-style-guide" element={<BaseStyleGuidePage />} />
    <Route path="access" element={<AccessPage />} />
    <Route path="*" element={<SettingsIndex />} />
  </Route>
)
