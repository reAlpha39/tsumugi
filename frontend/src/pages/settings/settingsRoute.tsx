import { Route } from 'react-router'
import { lazyPage } from '../../components/common/lazyPage'
import { SettingsPage } from '../SettingsPage'
import { MovedToReference } from './MovedToReference'
import { SettingsIndex } from './SettingsIndex'

const AccessPage = lazyPage(() => import('./AccessPage').then((m) => m.AccessPage))
const AssistantPage = lazyPage(() => import('./AssistantPage').then((m) => m.AssistantPage))
const BaseStyleGuidePage = lazyPage(() => import('./BaseStyleGuidePage').then((m) => m.BaseStyleGuidePage))
const GamePage = lazyPage(() => import('./GamePage').then((m) => m.GamePage))
const PromptsPage = lazyPage(() => import('./PromptsPage').then((m) => m.PromptsPage))
const PipelinePage = lazyPage(() => import('./PipelinePage').then((m) => m.PipelinePage))
const RunnersPage = lazyPage(() => import('./RunnersPage').then((m) => m.RunnersPage))
const TextBoxPage = lazyPage(() => import('./TextBoxPage').then((m) => m.TextBoxPage))

export const settingsRoute = (
  <Route path="settings" element={<SettingsPage />}>
    <Route index element={<SettingsIndex />} />
    <Route path="game" element={<GamePage />} />
    <Route path="text-box" element={<TextBoxPage />} />
    <Route path="pipeline" element={<PipelinePage />} />
    <Route path="routes" element={<MovedToReference search="?tab=routes" />} />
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
