import { NavLink, Link } from "react-router-dom";
import { Sprout, ArrowUpRight, FlaskConical } from "lucide-react";

const navClass = ({ isActive }) =>
  `text-sm transition-colors duration-200 ${
    isActive
      ? "font-semibold text-[#244d37]"
      : "font-medium text-[#77776d] hover:text-[#244d37]"
  }`;

export function Layout({ title, subtitle, children }) {
  return (
    <div className="min-h-screen bg-[#f5f4ed] text-[#292e28]">
      <header className="sticky top-0 z-30 border-b border-[#deded2] bg-[#fbfaf5]">
        <div className="mx-auto flex min-h-[76px] max-w-[1440px] items-center justify-between gap-6 px-6 sm:px-10">

          <Link to="/" className="flex shrink-0 items-center gap-2.5">
            <Sprout className="h-6 w-6 text-[#315c40]" strokeWidth={1.8} />
            <span className="text-[19px] font-semibold tracking-[-0.7px]">
              MilletTrace
            </span>
          </Link>

          <nav className="flex items-center gap-7 sm:gap-10">
            <NavLink to="/" end className={navClass}>
              Overview
            </NavLink>

            <NavLink to="/batches" className={navClass}>
              Batches
            </NavLink>
          </nav>

          <Link
            to="/demo"
            className="inline-flex shrink-0 items-center gap-2 bg-[#294d37] px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-[#1e3c2a]"
          >
            <FlaskConical size={15} strokeWidth={1.8} />
            <span className="hidden sm:inline">Explore demo</span>
            <ArrowUpRight size={15} />
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-[1440px] px-5 py-8 sm:px-10 sm:py-10">
        <div className="mb-8 border-b border-[#deded2] pb-6">
          <p className="mb-2 text-[10px] font-semibold uppercase tracking-[2.4px] text-[#66806a]">
            Millet supply chain
          </p>
          <h1 className="text-[28px] font-semibold tracking-[-1.1px] text-[#292e28] sm:text-[32px]">
            {title}
          </h1>
          {subtitle && (
            <p className="mt-2 max-w-2xl text-sm leading-6 text-[#77776d]">
              {subtitle}
            </p>
          )}
        </div>

        <div className="space-y-7">
          {children}
        </div>
      </main>
    </div>
  );
}
