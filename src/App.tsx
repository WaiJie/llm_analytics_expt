import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { ChatProvider } from './context/ChatContext'
import { DatasetProvider, useDataset } from './context/DatasetContext'
import { Dashboard } from './pages/Dashboard'
import { Chat } from './pages/Chat'
import { DataViewer } from './pages/DataViewer'

// The dashboard and the data viewer are views *of* the active dataset: keying
// them by dataset id remounts them (fresh data, filters and paging) when the
// dataset changes.
function DatasetViews() {
  const { dataset } = useDataset()
  return (
    <Routes>
      <Route path="/" element={<Dashboard key={dataset.id} />} />
      <Route path="/chat" element={<Chat />} />
      <Route path="/data" element={<DataViewer key={dataset.id} />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <ChatProvider>
      <DatasetProvider>
        <AppShell>
          <DatasetViews />
        </AppShell>
      </DatasetProvider>
    </ChatProvider>
  )
}
