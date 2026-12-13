import { useState } from 'react'
import NewEngagement from './screens/NewEngagement'
import Workspace from './screens/Workspace'

export default function App() {
  const [engagement, setEngagement] = useState(null)

  return engagement
    ? <Workspace engagement={engagement} onBack={() => setEngagement(null)} />
    : <NewEngagement onCreate={setEngagement} />
}
