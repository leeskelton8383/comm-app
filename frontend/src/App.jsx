import { useState, useEffect } from 'react'
import { onAuthStateChanged } from 'firebase/auth'
import { auth } from './firebase'
import { api } from './api'
import Auth from './components/Auth'
import Setup from './components/Setup'
import Diagnostic from './components/Diagnostic'
import Reflection from './components/Reflection'
import Drill from './components/Drill'
import SessionReflection from './components/SessionReflection'
import Dashboard from './components/Dashboard'

export default function App() {
  const [firebaseUser, setFirebaseUser] = useState(null)
  const [authLoading, setAuthLoading] = useState(true)
  const [screen, setScreen] = useState('auth')
  // Shared application state passed between screens
  const [appState, setAppState] = useState({})

  useEffect(() => {
    const unsub = onAuthStateChanged(auth, async (user) => {
      if (user) {
        setFirebaseUser(user)
        try {
          const userData = await api.get('/api/user')
          if (userData.diagnostic_complete) {
            setAppState(userData)
            setScreen('drill')
          } else {
            setAppState(userData)
            setScreen('setup')
          }
        } catch (_) {
          setScreen('setup')
        }
      } else {
        setFirebaseUser(null)
        setScreen('auth')
      }
      setAuthLoading(false)
    })
    return unsub
  }, [])

  const goTo = (nextScreen, patch = {}) => {
    setAppState((prev) => ({ ...prev, ...patch }))
    setScreen(nextScreen)
  }

  if (authLoading) {
    return <div className="loading-screen">Loading…</div>
  }

  const props = { appState, goTo }

  switch (screen) {
    case 'auth':               return <Auth />
    case 'setup':              return <Setup {...props} />
    case 'diagnostic':         return <Diagnostic {...props} />
    case 'reflection':         return <Reflection {...props} />
    case 'drill':              return <Drill {...props} />
    case 'session-reflection': return <SessionReflection {...props} />
    case 'dashboard':          return <Dashboard {...props} />
    default:                   return <Auth />
  }
}
