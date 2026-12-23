import { BarChart3, Clock, PlusCircle, Sparkles, BookHeart } from 'lucide-react';
import type { ActiveTab } from '../types';

interface HeaderProps {
  activeTab: ActiveTab;
  onSelectTab: (tab: ActiveTab) => void;
  totalMemories: number;
  offlineDemo: boolean;
}

const NAV_ITEMS: { id: ActiveTab; label: string; icon: typeof Clock }[] = [
  { id: 'timeline', label: 'Timeline', icon: Clock },
  { id: 'ask', label: 'Ask Memories', icon: Sparkles },
  { id: 'add', label: 'Add Memory', icon: PlusCircle },
  { id: 'metrics', label: 'Metrics', icon: BarChart3 },
];

export function Header({ activeTab, onSelectTab, totalMemories, offlineDemo }: HeaderProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-stonewarm-200/80 bg-cream-100/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
        {/* Brand */}
        <button
          type="button"
          onClick={() => onSelectTab('timeline')}
          className="group flex items-center gap-3 text-left focus:outline-none"
        >
          <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-slateink-800 text-cream-50 shadow-card transition group-hover:bg-terracotta-600">
            <BookHeart className="h-5 w-5" />
          </span>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-display text-xl font-semibold tracking-tight text-slateink-900">
                Yaadein 1.0
              </span>
              <span className="rounded-full bg-terracotta-100 px-2.5 py-0.5 text-[11px] font-medium text-terracotta-700">
                {totalMemories} {totalMemories === 1 ? 'memory' : 'memories'}
              </span>
            </div>
            <p className="text-[11px] text-stonewarm-500">
              Living Family Archive &amp; Storyteller
              {offlineDemo && (
                <span className="ml-2 rounded bg-stonewarm-200/80 px-1.5 py-0.5 text-[10px] font-medium text-stonewarm-700">
                  Preview Mode
                </span>
              )}
            </p>
          </div>
        </button>

        {/* Navigation */}
        <nav aria-label="Primary" className="flex items-center gap-1 rounded-2xl border border-stonewarm-200 bg-cream-50 p-1 shadow-card">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = activeTab === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => onSelectTab(id)}
                className={`flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-medium transition sm:text-sm ${
                  active
                    ? 'bg-slateink-800 text-cream-50 shadow-sm'
                    : 'text-stonewarm-600 hover:bg-cream-200 hover:text-slateink-800'
                }`}
              >
                <Icon className="h-4 w-4" />
                <span className="hidden sm:inline">{label}</span>
              </button>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
