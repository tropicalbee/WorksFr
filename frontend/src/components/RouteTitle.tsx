import { useEffect } from 'react'
import { useLocation } from 'react-router'
import site from '@/content/site.json'
import checks from '../../public/showcase/index.json'

export function RouteTitle() {
  const { pathname } = useLocation()
  useEffect(() => {
    const check = checks.find(item => pathname === `/checks/${item.id}`)
    const route = Object.values(site).find(item => item.path === pathname)
    document.title = check
      ? `${check.title || check.showcase_label || 'Check report'} \u2014 ${check.id} \u2014 WorksFr`
      : route?.title || (pathname.startsWith('/checks/')
        ? `Check report \u2014 ${pathname.slice('/checks/'.length)} \u2014 WorksFr`
        : site.check.title)
  }, [pathname])
  return null
}
