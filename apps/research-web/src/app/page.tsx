export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-4xl flex-col justify-center px-6 py-16 sm:px-12">
      <header className="border-t-4 border-lime-300 pt-5">
        <p className="font-mono text-sm uppercase tracking-widest text-lime-300">qtrade-engine</p>
        <h1 className="mt-10 text-4xl font-semibold tracking-tight sm:text-6xl">
          Investigación local
        </h1>
        <p className="mt-5 max-w-lg text-lg leading-relaxed text-slate-300">
          Entorno de desarrollo para estrategias Python y experimentos reproducibles.
        </p>
      </header>
      <p className="mt-12 border-t border-slate-700 pt-5 text-sm text-slate-300">
        El primer caso de prueba se ejecuta desde la terminal con{' '}
        <code className="whitespace-nowrap font-mono text-lime-300">make reference</code>.
      </p>
    </main>
  );
}
