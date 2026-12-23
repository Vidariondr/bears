import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider } from 'react-router'
import App from './app/App'
import './index.css'

// A data router, so a page can ask before it's left (`useBlocker`, the Audio editor's unsaved
// cut). App keeps its own <Routes> under one catch-all route.
const router = createBrowserRouter([{ path: '*', element: <App /> }])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
)
