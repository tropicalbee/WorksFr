import { useEffect } from 'react'
import { useLocation } from 'react-router'
import { SiteHeader } from '@/components/SiteHeader'
import { EndScene } from '@/components/landing/EndScene'
import { LandingFooter } from '@/components/landing/LandingFooter'
import { ShowcaseStory } from '@/components/landing/ShowcaseStory'
import { StoryFaq } from '@/components/landing/StoryFaq'
import '@/components/landing/landing.css'

// The showcase home: the scroll scene, the call to action, the questions. Case studies and recent checks live on /proof.
export default function ShowcaseHome() {
  const { hash } = useLocation()

  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [hash])

  return (
    <>
      <SiteHeader />
      <ShowcaseStory />
      <EndScene />
      <div className="lp-page"><StoryFaq /></div>
      <div className="lp-page"><LandingFooter /></div>
    </>
  )
}
