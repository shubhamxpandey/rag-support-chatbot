import { DeploymentUnitOutlined } from '@ant-design/icons'

export default function AriaBrand({ href = '/' }) {
  return (
    <a className="site-brand aria-brand" href={href}>
      <span className="site-brand-icon" aria-hidden="true"><DeploymentUnitOutlined /></span>
      ARIA
    </a>
  )
}
