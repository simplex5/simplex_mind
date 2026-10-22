import React from 'react'
import ReactDOM from 'react-dom/client'
// Fonts are bundled with the page (no request leaves its own origin).
// JetBrains Mono in the three weights the stylesheets use.
import '@fontsource/jetbrains-mono/400.css'
import '@fontsource/jetbrains-mono/500.css'
import '@fontsource/jetbrains-mono/700.css'
import App from './App'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
