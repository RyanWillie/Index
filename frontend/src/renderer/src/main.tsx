import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'
import { apiClient } from './services/api'

// Initialize API client
apiClient.initialize().then(() => {
  console.log('API client initialized')
})

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
)
