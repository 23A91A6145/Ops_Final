import { Link, useLocation } from "react-router-dom";
import { routeTrail } from "../lib/navigation";

export function Breadcrumbs() {
  const location = useLocation();
  const trail = routeTrail(location.pathname);
  if (trail.length < 2) {
    return null;
  }
  return (
    <nav aria-label="Breadcrumb" className="mb-4">
      <ol className="flex flex-wrap items-center gap-1.5 text-xs text-ops-muted">
        {trail.map((item, index) => {
          const last = index === trail.length - 1;
          return (
            <li key={`${item.label}-${index}`} className="flex items-center gap-1.5">
              {index > 0 ? <span aria-hidden="true">/</span> : null}
              {item.to && !last ? (
                <Link className="hover:text-ops-text hover:underline" to={item.to}>
                  {item.label}
                </Link>
              ) : (
                <span aria-current={last ? "page" : undefined} className={last ? "text-ops-text" : undefined}>
                  {item.label}
                </span>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
