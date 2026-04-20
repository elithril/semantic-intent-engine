import { SearchBarHero } from './components/SearchBarHero';

export function App() {
  return (
    <main className="min-h-screen bg-white">
      <SearchBarHero />
      <footer className="py-8 text-center text-xs text-neutral-400">
        POC Recherche sémantique · RAG pipeline · 100 % local
      </footer>
    </main>
  );
}
