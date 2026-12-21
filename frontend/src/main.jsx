import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './support/support.css'

const Crm = lazy(() => import('./App.jsx'))
const Demo = lazy(() => import('./support/Demo.jsx'))
const Inbox = lazy(() => import('./support/Inbox.jsx'))
const Widget = lazy(() => import('./support/Widget.jsx'))
const Dashboard = lazy(() => import('./sites/Dashboard.jsx'))
const SiteWidget = lazy(() => import('./sites/SiteWidget.jsx'))

const views = { '/crm': Crm, '/inbox': Inbox, '/widget': Widget, '/site-widget': SiteWidget, '/demo': Demo }
const View = views[window.location.pathname.replace(/\/$/, '')] ?? Dashboard

if (View === Widget || View === SiteWidget) document.documentElement.classList.add('support-widget-page')

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Suspense fallback={null}>
      <View />
    </Suspense>
  </StrictMode>,
)
