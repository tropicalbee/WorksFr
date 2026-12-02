import { isShowcase } from '@/api/checkSource'
import { LegalLayout } from '@/components/LegalLayout'
import legal from '@/content/legal.json'

type Block = {
  tag: string
  text?: string
  code?: string
  after?: string
  href?: string
  label?: string
  items?: string[]
}

export function LegalPage({ page, title }: { page: keyof typeof legal; title: string }) {
  return (
    <LegalLayout title={title}>
      {(legal[page] as Block[]).map((block, index) => {
        if (block.tag === 'showcase') return isShowcase ? <p key={index}>{block.text}</p> : null
        if (block.tag === 'h2') return <h2 key={index}>{block.text}</h2>
        if (block.tag === 'ul') {
          return <ul key={index}>{block.items?.map(item => <li key={item}>{item}</li>)}</ul>
        }
        if (block.tag === 'p-code') {
          return <p key={index}>{block.text}<code>{block.code}</code>{block.after}</p>
        }
        if (block.tag === 'link') {
          return (
            <p key={index}>
              {block.text}<a href={block.href} target="_blank" rel="noopener noreferrer">{block.label}</a>{block.after}
            </p>
          )
        }
        return <p key={index}>{block.text}</p>
      })}
    </LegalLayout>
  )
}
