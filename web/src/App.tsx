import { useEffect, useState } from "react";
import { Curadoria } from "./curadoria";
import { href, parse, type Route } from "./route";
import { Busca, Cultivar, Cultivares, Gate, Grafo, Hipoteses, Inicio, Publicacao } from "./views";

const NAV: { label: string; route: Route }[] = [
  { label: "Início", route: { name: "inicio" } },
  { label: "Busca", route: { name: "busca", q: "", mode: "hybrid" } },
  { label: "Cultivares", route: { name: "cultivares", cursor: "", genotype: "" } },
  { label: "Grafo", route: { name: "grafo", entities: [] } },
  { label: "Gate e lacunas", route: { name: "gate" } },
  { label: "Hipóteses", route: { name: "hipoteses" } },
  { label: "Curadoria", route: { name: "curadoria" } },
];

function useRoute(): Route {
  const [route, setRoute] = useState(() => parse(window.location.hash));
  useEffect(() => {
    const on = () => setRoute(parse(window.location.hash));
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

function View({ route }: { route: Route }) {
  switch (route.name) {
    case "inicio":
      return <Inicio />;
    case "busca":
      return <Busca key={`${route.q}|${route.mode}`} q={route.q} mode={route.mode} />;
    case "cultivares":
      return <Cultivares cursor={route.cursor} genotype={route.genotype} />;
    case "cultivar":
      return <Cultivar cultivarKey={route.key} />;
    case "publicacao":
      return <Publicacao id={route.id} />;
    case "grafo":
      return <Grafo key={route.entities.join(",")} entities={route.entities} />;
    case "gate":
      return <Gate />;
    case "hipoteses":
      return <Hipoteses />;
    case "curadoria":
      return <Curadoria />;
    case "desconhecida":
      return (
        <section>
          <h2>Página não encontrada</h2>
          <p>
            <a href="#/">Voltar ao início</a>
          </p>
        </section>
      );
  }
}

export function App() {
  const route = useRoute();
  return (
    <>
      <header>
        <h1>Bronk's BioGen AI — SuperCana</h1>
        <nav aria-label="Seções">
          <ul>
            {NAV.map((n) => (
              <li key={n.label}>
                <a href={href(n.route)} aria-current={n.route.name === route.name ? "page" : undefined}>
                  {n.label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      </header>
      <main>
        <View route={route} />
      </main>
    </>
  );
}
