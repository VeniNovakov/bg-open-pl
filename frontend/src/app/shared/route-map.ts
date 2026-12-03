import { Component, computed, input } from '@angular/core';

import { BG_HEIGHT, BG_OUTLINE, BG_WIDTH, City, distanceKm, project } from '../geo';

export interface Stop {
  city: City;
  date: string;
  title: string;
}

interface Node {
  city: City;
  x: number;
  y: number;
  visits: number;
  numbers: number[];
  label: string;
  left: boolean;
  tip: string;
}

interface Leg {
  path: string;
  width: number;
  opacity: number;
  tip: string;
}

/**
 * Where an athlete competed in Bulgaria: the meet towns on a map, joined in date order. Distances
 * are straight lines between towns, not roads. The map is plain SVG, so it needs no map service.
 */
@Component({
  selector: 'app-route-map',
  template: `
    <div class="tiles">
      <div class="tile"><div class="k">Meets placed</div><div class="v">{{ stops().length }}</div></div>
      <div class="tile"><div class="k">Towns</div><div class="v">{{ nodes().length }}</div></div>
      <div class="tile">
        <div class="k">Travelled</div>
        <div class="v">{{ total() }} km</div>
        <div class="s">straight line</div>
      </div>
      @if (farthest(); as f) {
        <div class="tile">
          <div class="k">Longest trip</div>
          <div class="v">{{ f.km }} km</div>
          <div class="s">{{ f.from }} → {{ f.to }}</div>
        </div>
      }
    </div>
    <svg [attr.viewBox]="'0 0 ' + w + ' ' + h" role="img" aria-label="Map of the towns where this athlete competed">
      <defs>
        <marker id="rm-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M0 0 L8 4 L0 8 z" class="arrow" />
        </marker>
      </defs>
      <path [attr.d]="outline" class="land" />
      @for (l of legs(); track $index) {
        <path [attr.d]="l.path" class="leg" [attr.stroke-width]="l.width" [attr.opacity]="l.opacity"
              marker-end="url(#rm-arrow)"><title>{{ l.tip }}</title></path>
      }
      @for (n of nodes(); track n.city.names[0]) {
        <g class="node">
          <circle [attr.cx]="n.x" [attr.cy]="n.y" [attr.r]="6 + Math.min(n.visits - 1, 4) * 1.6" class="dot">
            <title>{{ n.tip }}</title>
          </circle>
          <text [attr.x]="n.x" [attr.y]="n.y + 3.5" text-anchor="middle" class="num">{{ n.numbers[0] }}</text>
          <text [attr.x]="n.left ? n.x - 11 : n.x + 11" [attr.y]="n.y + 4"
                [attr.text-anchor]="n.left ? 'end' : 'start'" class="name">{{ n.label }}</text>
        </g>
      }
    </svg>
    @if (trips().length) {
      <ol class="trips">
        @for (t of trips(); track $index) {
          <li><strong>{{ t.from }} → {{ t.to }}</strong> <span class="muted">· {{ t.km }} km · {{ t.date }}</span></li>
        }
      </ol>
    }
    @if (skipped() > 0) {
      <p class="muted">{{ skipped() }} meet{{ skipped() === 1 ? '' : 's' }} in a town that is not on the map yet.</p>
    }
  `,
  styles: `
    svg { width: 100%; max-width: 640px; height: auto; display: block; margin: 12px 0; }
    .land { fill: var(--card, transparent); stroke: var(--muted); stroke-width: 1.2; stroke-linejoin: round; }
    .leg { fill: none; stroke: var(--accent); stroke-linecap: round; stroke-dasharray: 5 4;
      animation: flow 1.6s linear infinite; }
    .arrow { fill: var(--accent); }
    .dot { fill: var(--accent); stroke: var(--bg, #fff); stroke-width: 2; }
    .num { fill: var(--bg, #fff); font-size: 8.5px; font-weight: 700; pointer-events: none; }
    .name { fill: var(--text, currentColor); font-size: 10px; font-weight: 600;
      paint-order: stroke; stroke: var(--bg, #fff); stroke-width: 3px; stroke-linejoin: round; }
    .trips { margin: 4px 0 0; padding-left: 20px; }
    .trips li { margin: 2px 0; }
    @keyframes flow { to { stroke-dashoffset: -18; } }
    @media (prefers-reduced-motion: reduce) { .leg { animation: none; } }
  `,
})
export class RouteMapComponent {
  /** Meets in any order; they are sorted by date here. */
  readonly meets = input.required<Stop[]>();
  /** Meets that could not be placed on the map. */
  readonly skipped = input(0);

  protected readonly Math = Math;
  protected readonly w = BG_WIDTH;
  protected readonly h = BG_HEIGHT;
  protected readonly outline = BG_OUTLINE;

  protected readonly stops = computed(() =>
    [...this.meets()].sort((a, b) => a.date.localeCompare(b.date)));

  protected readonly nodes = computed<Node[]>(() => {
    const byCity = new Map<City, Node>();
    this.stops().forEach((s, i) => {
      const existing = byCity.get(s.city);
      const when = `${s.date} ${s.title}`;
      if (existing) {
        existing.visits++;
        existing.numbers.push(i + 1);
        existing.tip += `\n${when}`;
        return;
      }
      const p = project(s.city.lat, s.city.lon);
      byCity.set(s.city, {
        city: s.city, ...p, visits: 1, numbers: [i + 1], label: s.city.names[1] ?? s.city.names[0],
        left: p.x > this.w * 0.72, tip: `${s.city.names[0]}\n${when}`,
      });
    });
    return [...byCity.values()];
  });

  private readonly steps = computed(() => {
    const s = this.stops();
    const out: { from: City; to: City; date: string; km: number }[] = [];
    for (let i = 1; i < s.length; i++) {
      if (s[i].city === s[i - 1].city) continue;
      out.push({ from: s[i - 1].city, to: s[i].city, date: s[i].date, km: distanceKm(s[i - 1].city, s[i].city) });
    }
    return out;
  });

  protected readonly legs = computed<Leg[]>(() => {
    const steps = this.steps();
    return steps.map((t, i) => {
      const a = project(t.from.lat, t.from.lon);
      const b = project(t.to.lat, t.to.lon);
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const len = Math.hypot(dx, dy) || 1;
      // Stop the line short of the dots so the arrow head stays visible; bend it to one side.
      const trim = 9 / len;
      const sx = a.x + dx * trim, sy = a.y + dy * trim;
      const ex = b.x - dx * trim, ey = b.y - dy * trim;
      const cx = (a.x + b.x) / 2 - (dy / len) * len * 0.18;
      const cy = (a.y + b.y) / 2 + (dx / len) * len * 0.18;
      return {
        path: `M${sx.toFixed(1)} ${sy.toFixed(1)} Q${cx.toFixed(1)} ${cy.toFixed(1)} ${ex.toFixed(1)} ${ey.toFixed(1)}`,
        width: 1.6,
        // older trips fade, the latest is strongest
        opacity: steps.length < 2 ? 1 : 0.35 + (0.65 * i) / (steps.length - 1),
        tip: `${t.from.names[0]} → ${t.to.names[0]}, ${Math.round(t.km)} km, ${t.date}`,
      };
    });
  });

  protected readonly trips = computed(() =>
    this.steps().map((t) => ({
      from: t.from.names[0], to: t.to.names[0], km: Math.round(t.km), date: t.date,
    })));

  protected readonly total = computed(() => Math.round(this.steps().reduce((sum, t) => sum + t.km, 0)));

  protected readonly farthest = computed(() => {
    const best = [...this.steps()].sort((a, b) => b.km - a.km)[0];
    return best && this.steps().length > 1
      ? { km: Math.round(best.km), from: best.from.names[0], to: best.to.names[0] }
      : null;
  });
}
