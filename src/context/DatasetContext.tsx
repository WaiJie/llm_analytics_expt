import { createContext, useContext, useState } from 'react'
import type { ReactNode } from 'react'

export interface Dataset {
  id: string
  name: string
  engine: string
  readOnly: boolean
}

// The dataset registry. The app is wired for many datasets, but the backend
// currently serves a single SQLite database, so the selector lists one entry.
export const DATASETS: Dataset[] = [
  { id: 'superstore', name: 'Superstore orders dataset', engine: 'SQLite', readOnly: true },
]

interface DatasetContextValue {
  datasets: Dataset[]
  dataset: Dataset
  selectDataset: (id: string) => void
}

const DatasetContext = createContext<DatasetContextValue | null>(null)

export function useDataset(): DatasetContextValue {
  const value = useContext(DatasetContext)
  if (!value) throw new Error('useDataset must be used inside DatasetProvider')
  return value
}

export function DatasetProvider({ children }: { children: ReactNode }) {
  const [datasetId, setDatasetId] = useState(DATASETS[0].id)
  const dataset = DATASETS.find((item) => item.id === datasetId) ?? DATASETS[0]

  return (
    <DatasetContext.Provider
      value={{ datasets: DATASETS, dataset, selectDataset: setDatasetId }}
    >
      {children}
    </DatasetContext.Provider>
  )
}
