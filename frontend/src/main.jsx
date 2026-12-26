import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'

const Dashboard = lazy(() => import('./sites/Dashboard.jsx'))
const SiteWidget = lazy(() => import('./sites/SiteWidget.jsx'))

const path = window.location.pathname.replace(/\/$/, '')
if (path && path !== '/site-widget') window.location.replace('/')

if (path === '/site-widget') document.documentElement.classList.add('site-widget-page')

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Suspense fallback={null}>
      {path === '/site-widget' ? <SiteWidget /> : <Dashboard />}
    </Suspense>
  </StrictMode>,
)
