import { Route } from 'react-router'
import { lazyPage } from '../../components/common/lazyPage'
import { SettingsPage } from '../SettingsPage'
import { MovedToReference } from './MovedToReference'
import { SettingsIndex } from './SettingsIndex'

const AccessPage = lazyPage(() => import('./AccessPage').then((m) => m.AccessPage), '/p/:slug/settings/access')
const AssistantPage = lazyPage(() => import('./AssistantPage').then((m) => m.AssistantPage), '/p/:slug/settings/assistant')
const BaseStyleGuidePage = lazyPage(() => import('./BaseStyleGuidePage').then((m) => m.BaseStyleGuidePage), '/p/:slug/settings/base-style-guide')
const GamePage = lazyPage(() => import('./GamePage').then((m) => m.GamePage), '/p/:slug/settings/game')
const PromptsPage = lazyPage(() => import('./PromptsPage').then((m) => m.PromptsPage), '/p/:slug/settings/prompts')
const PipelinePage = lazyPage(() => import('./PipelinePage').then((m) => m.PipelinePage), '/p/:slug/settings/pipeline')
const RunnersPage = lazyPage(() => import('./RunnersPage').then((m) => m.RunnersPage), '/p/:slug/settings/runners')
const TextBoxPage = lazyPage(() => import('./TextBoxPage').then((m) => m.TextBoxPage), '/p/:slug/settings/text-box')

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
    <Route path="glossary" element={<MovedToReference search="?tab=glossary" />} />
    <Route path="speakers" element={<MovedToReference search="?tab=characters&filter=unnamed" />} />
    <Route path="runners" element={<RunnersPage />} />
    <Route path="assistant" element={<AssistantPage />} />
    <Route path="base-style-guide" element={<BaseStyleGuidePage />} />
    <Route path="access" element={<AccessPage />} />
    <Route path="*" element={<SettingsIndex />} />
  </Route>
)
