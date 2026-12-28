import { Route } from 'react-router'
import { SettingsPage } from '../SettingsPage'
import { AccessPage } from './AccessPage'
import { AssistantPage } from './AssistantPage'
import { BaseStyleGuidePage } from './BaseStyleGuidePage'
import { GamePage } from './GamePage'
import { MovedToReference } from './MovedToReference'
import { PromptsPage } from './PromptsPage'
import { PipelinePage } from './PipelinePage'
import { RoutesPage } from './RoutesPage'
import { RunnersPage } from './RunnersPage'
import { SettingsIndex } from './SettingsIndex'
import { TextBoxPage } from './TextBoxPage'

export const settingsRoute = (
  <Route path="settings" element={<SettingsPage />}>
    <Route index element={<SettingsIndex />} />
    <Route path="game" element={<GamePage />} />
    <Route path="text-box" element={<TextBoxPage />} />
    <Route path="pipeline" element={<PipelinePage />} />
    <Route path="routes" element={<RoutesPage />} />
    <Route path="style-guide" element={<MovedToReference search="?tab=style-guide" />} />
    <Route path="prompts" element={<PromptsPage />} />
    <Route path="characters" element={<MovedToReference search="?tab=characters" />} />
    <Route path="glossary" element={<MovedToReference search="" />} />
    <Route path="speakers" element={<MovedToReference search="?tab=characters&filter=unnamed" />} />
    <Route path="runners" element={<RunnersPage />} />
    <Route path="assistant" element={<AssistantPage />} />
    <Route path="base-style-guide" element={<BaseStyleGuidePage />} />
    <Route path="access" element={<AccessPage />} />
    <Route path="*" element={<SettingsIndex />} />
  </Route>
)
