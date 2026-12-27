import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './aria-glass.css'

const Dashboard = lazy(() => import('./sites/Dashboard.jsx'))
const SiteWidget = lazy(() => import('./sites/SiteWidget.jsx'))
const AdminDashboard = lazy(() => import('./admin/AdminDashboard.jsx'))

const path = window.location.pathname.replace(/\/$/, '')
const views = { '/admin': AdminDashboard, '/site-widget': SiteWidget }
const View = views[path] ?? Dashboard

if (path && !Object.hasOwn(views, path)) window.location.replace('/')

if (path === '/site-widget') document.documentElement.classList.add('site-widget-page')

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Suspense fallback={null}>
      <View />
    </Suspense>
  </StrictMode>,
)
