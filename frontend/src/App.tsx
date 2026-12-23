import { useCallback, useEffect, useState } from 'react';
import { deleteMemory, fetchMetrics, listMemories } from './api';
import { AddMemoryView } from './components/AddMemoryView';
import { AskMemoriesView } from './components/AskMemoriesView';
import { Header } from './components/Header';
import { MemoryModal } from './components/MemoryModal';
import { MetricsView } from './components/MetricsView';
import { TimelineView } from './components/TimelineView';
import type { ActiveTab, Memory, MetricsResponse } from './types';

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('timeline');
  const [memories, setMemories] = useState<Memory[]>([]);
  const [allCount, setAllCount] = useState<number>(0);
  const [selectedOccasion, setSelectedOccasion] = useState<string>('All');
  const [loadingMemories, setLoadingMemories] = useState<boolean>(true);
  const [offlineDemo, setOfflineDemo] = useState<boolean>(false);

  const [metrics, setMetrics] = useState<MetricsResponse | null>(null);
  const [loadingMetrics, setLoadingMetrics] = useState<boolean>(false);

  const [activeMemory, setActiveMemory] = useState<Memory | null>(null);

  const loadMemories = useCallback(async (occasion: string) => {
    setLoadingMemories(true);
    try {
      const res = await listMemories({ occasion });
      setMemories(res.data);
      setOfflineDemo(res.offlineDemo);
      if (occasion === 'All') {
        setAllCount(res.data.length);
      }
    } finally {
      setLoadingMemories(false);
    }
  }, []);

  const loadMetrics = useCallback(async () => {
    setLoadingMetrics(true);
    try {
      const res = await fetchMetrics();
      setMetrics(res.data);
      setOfflineDemo(res.offlineDemo);
    } finally {
      setLoadingMetrics(false);
    }
  }, []);

  useEffect(() => {
    void loadMemories(selectedOccasion);
  }, [selectedOccasion, loadMemories]);

  useEffect(() => {
    if (activeTab === 'metrics') {
      void loadMetrics();
    }
  }, [activeTab, loadMetrics]);

  const handleMemoryCreated = (mem: Memory, wasOffline: boolean) => {
    setOfflineDemo(wasOffline);
    setAllCount((c) => c + 1);
    if (selectedOccasion === 'All' || selectedOccasion === mem.occasion) {
      setMemories((prev) => [mem, ...prev]);
    }
  };

  const handleDeleteMemory = async (id: number) => {
    if (!offlineDemo) {
      await deleteMemory(id);
    }
    setMemories((prev) => prev.filter((m) => m.id !== id));
    setAllCount((c) => Math.max(0, c - 1));
  };

  return (
    <div className="archive-backdrop min-h-screen bg-cream-100 text-slateink-800">
      <Header
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        totalMemories={allCount || memories.length}
        offlineDemo={offlineDemo}
      />

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
        {activeTab === 'timeline' && (
          <TimelineView
            memories={memories}
            loading={loadingMemories}
            selectedOccasion={selectedOccasion}
            onSelectOccasion={setSelectedOccasion}
            onOpenMemory={setActiveMemory}
            onGoAdd={() => setActiveTab('add')}
          />
        )}

        {activeTab === 'ask' && <AskMemoriesView onOpenMemory={setActiveMemory} />}

        {activeTab === 'add' && (
          <AddMemoryView
            onMemoryCreated={handleMemoryCreated}
            onViewMemory={(mem) => {
              setActiveMemory(mem);
              setActiveTab('timeline');
            }}
          />
        )}

        {activeTab === 'metrics' && <MetricsView metrics={metrics} loading={loadingMetrics} />}
      </main>

      <footer className="mt-12 border-t border-stonewarm-200/80 py-6 text-center text-xs text-stonewarm-500">
        Yaadein 1.0 · Preserving family photos &amp; voice stories with OpenCV, pgvector, Groq &amp; Gemini
      </footer>

      <MemoryModal
        memory={activeMemory}
        onClose={() => setActiveMemory(null)}
        onDelete={handleDeleteMemory}
      />
    </div>
  );
}
