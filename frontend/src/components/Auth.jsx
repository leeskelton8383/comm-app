import { useState } from 'react'
import { signInWithPopup, GoogleAuthProvider } from 'firebase/auth'
import { auth } from '../firebase'

const provider = new GoogleAuthProvider()

export default function Auth() {
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function handleSignIn() {
    setError('')
    setLoading(true)
    try {
      await signInWithPopup(auth, provider)
      // onAuthStateChanged in App.jsx handles routing after sign-in
    } catch (e) {
      setError('Sign-in failed. Try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="screen screen-center">
      <div className="container" style={{ maxWidth: 360, textAlign: 'center' }}>
        <h1 style={{ marginBottom: 8 }}>Communication Practice</h1>
        <p className="text-secondary" style={{ marginBottom: 32 }}>
          Identify and close your communication gaps.
        </p>
        <button className="btn-primary" onClick={handleSignIn} disabled={loading} style={{ width: '100%' }}>
          {loading ? 'Signing in…' : 'Sign in with Google'}
        </button>
        {error && <p className="error-msg mt-8">{error}</p>}
      </div>
    </div>
  )
}
