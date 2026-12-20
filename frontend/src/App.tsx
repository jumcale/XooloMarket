// Placeholder shell for Prompt 1. i18n (t()), routing and layout arrive in Prompt 6; until then this
// page shows only the brand name, which is the same in both languages.
export default function App() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md items-center justify-center px-4">
      <div className="rounded-2xl border border-stone-200 bg-card p-6 text-center">
        <p className="section-label">XooloMarket</p>
        <h1 className="mt-2 text-2xl font-semibold text-primary">Suuqa Xoolaha</h1>
      </div>
    </main>
  );
}
