import { Link } from 'react-router-dom'
import { ArrowRight, Sparkles } from 'lucide-react'
import { PublicHeader } from '@/layouts/AppLayout'
import { DOMAIN_NAMES, DomainChip } from '@/components/visual'

export default function Landing() {
  return (
    <div className="flex min-h-screen flex-col bg-white">
      <PublicHeader />

      <section className="relative isolate overflow-hidden text-white" style={{ backgroundImage: 'linear-gradient(120deg, #002f75 0%, #0056d2 55%, #2f8cff 100%)' }}>
        <span className="absolute -right-24 -top-24 -z-10 h-96 w-96 rounded-full bg-white/10" />
        <span className="absolute -bottom-40 left-1/3 -z-10 h-96 w-96 rounded-full bg-sky-300/20" />
        <div className="mx-auto max-w-7xl px-6 py-20 lg:py-28">
          <span className="inline-flex items-center gap-2 rounded-full bg-white/15 px-3 py-1 text-[13px] font-semibold ring-1 ring-white/25"><Sparkles className="h-4 w-4" />AI course recommendations</span>
          <h1 className="mt-5 max-w-3xl text-[40px] font-extrabold leading-[1.08] tracking-tight sm:text-[54px]">
            Learn what fits <span className="text-sky-200">you</span> next.
          </h1>
          <p className="mt-5 max-w-lg text-lg text-white/85">Personalized, explainable course picks powered by semantic AI.</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/register" className="inline-flex h-12 items-center gap-2 rounded-md bg-white px-6 text-[15px] font-bold text-brand-700 shadow-lift transition-colors hover:bg-brand-50">Join for free<ArrowRight className="h-4 w-4" /></Link>
            <Link to="/login" className="inline-flex h-12 items-center rounded-md px-6 text-[15px] font-bold text-white ring-1 ring-white/60 transition-colors hover:bg-white/10">Try a demo account</Link>
          </div>
        </div>
      </section>

      <section className="flex-1 py-12">
        <div className="mx-auto max-w-7xl px-6">
          <h2 className="text-2xl font-bold tracking-tight text-ink">Explore by domain</h2>
          <div className="mt-5 flex flex-wrap gap-2.5">
            {DOMAIN_NAMES.map((d) => <Link key={d} to={`/courses?domain=${encodeURIComponent(d)}`}><DomainChip domain={d} /></Link>)}
          </div>
        </div>
      </section>

      <footer className="bg-brand-950 py-8 text-center text-xs text-white/70">
        Graduation Thesis · Personalized Course Recommendation System Based on Semantic Representation
      </footer>
    </div>
  )
}
