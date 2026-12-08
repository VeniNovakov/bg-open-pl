import { Component, computed, effect, inject, signal } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { catchError, of, switchMap } from 'rxjs';

import { ApiService, RankingRow } from '../api';
import { athleteLink, kg, points } from '../format';
import { Loaded, load } from '../load';
import { fold, matches, yearOf } from '../text';
import { queryParamSignals } from '../url-state';

/** The API returns at most this many rows; name, club and year are filtered in the browser. */
const FETCH_LIMIT = 500;
const PAGE = 50;

type SortKey =
  | 'rank' | 'name' | 'club' | 'class' | 'bw' | 'squat' | 'bench' | 'deadlift' | 'total' | 'points' | 'meet';

const SORT_VALUE: Record<SortKey, (r: RankingRow) => string | number> = {
  rank: (r) => r.rank,
  name: (r) => r.lifter.name,
  club: (r) => r.lifter.club,
  class: (r) => parseFloat(r.lifter.weight_class ?? '0') + (r.lifter.weight_class?.endsWith('+') ? 1000 : 0),
  bw: (r) => r.lifter.body_weight_kg ?? 0,
  squat: (r) => r.lifter.squat.best_kg ?? 0,
  bench: (r) => r.lifter.bench.best_kg ?? 0,
  deadlift: (r) => r.lifter.deadlift.best_kg ?? 0,
  total: (r) => r.lifter.total_kg ?? 0,
  points: (r) => r.lifter.points ?? 0,
  meet: (r) => r.lifter.meet,
};

@Component({
  selector: 'app-rankings-page',
  imports: [RouterLink],
  template: `
    <h1>Rankings</h1>
    <p class="sub">Each lifter's best IPF GL result (bench-press-only meets are ranked separately, on their own coefficients), with the lifts that made the total. Type a name, filter by club or year, click a column to sort.</p>
    <div class="filters">
      <label>Name
        <input type="search" placeholder="Search lifters" autocomplete="off" [value]="f.q()"
          (input)="f.q.set(val($event))" />
      </label>
      <label>Sex
        <select [value]="f.sex()" (change)="setScope(f.sex, val($event))">
          <option value="M">Men</option>
          <option value="F">Women</option>
          <option value="">Both</option>
        </select>
      </label>
      <label>Event
        <select [value]="f.event()" (change)="setScope(f.event, val($event))">
          <option value="SBD">Full power</option>
          <option value="B">Bench press</option>
        </select>
      </label>
      <label>Equipment
        <select [value]="f.equipment()" (change)="setScope(f.equipment, val($event))">
          <option value="classic">Classic</option>
          <option value="equipped">Equipped</option>
        </select>
      </label>
      <label>Division
        <select [value]="f.division()" (change)="setScope(f.division, val($event))">
          <option value="">All</option>
          @for (d of divisions; track d) { <option [value]="d">{{ d }}</option> }
        </select>
      </label>
      <label>Weight class
        <select (change)="setScope(f.wc, val($event))">
          <option value="" [selected]="f.wc() === ''">All</option>
          @for (c of classes(); track c) {
            <option [value]="c" [selected]="c === f.wc()">{{ c }}</option>
          }
        </select>
      </label>
      <label>Year
        <select (change)="setView(f.year, val($event))">
          <option value="" [selected]="f.year() === ''">All</option>
          @for (y of years(); track y) {
            <option [value]="y" [selected]="y === f.year()">{{ y }}</option>
          }
        </select>
      </label>
      <label>Club
        <select (change)="setView(f.club, val($event))">
          <option value="" [selected]="f.club() === ''">All</option>
          @for (c of clubs(); track c.name) {
            <option [value]="c.name" [selected]="c.name === f.club()">{{ c.name }} ({{ c.count }})</option>
          }
        </select>
      </label>
      @if (isFiltered()) {
        <button type="button" class="btn" (click)="reset()">Reset</button>
      }
    </div>
    @let s = state();
    @switch (s.status) {
      @case ('loading') { <p class="state">Loading…</p> }
      @case ('error') { <p class="state error">{{ s.message }}</p> }
      @case ('ready') {
        <p class="muted" aria-live="polite">
          @if (rows().length === 0) { No lifters match. }
          @else { {{ rows().length }} {{ rows().length === 1 ? 'lifter' : 'lifters' }}@if (shownRows().length < rows().length) { , showing the first {{ shownRows().length }} } }
          @if (s.data.length >= fetchLimit) {
            · Only the top {{ fetchLimit }} of this selection are loaded; pick a weight class or division to see further down.
          }
        </p>
        <div class="wrap"><table>
          <tr>
            @for (c of columns; track c.key) {
              <th [class.n]="c.numeric" [attr.data-k]="c.key" [attr.aria-sort]="ariaSort(c.key)">
                <button type="button" (click)="sortBy(c.key)">{{ c.label }}{{ arrow(c.key) }}</button>
              </th>
            }
          </tr>
          @for (r of shownRows(); track r.lifter.name + r.lifter.meet) {
            <tr>
              <td class="rk" [attr.data-r]="r.rank">{{ r.rank }}</td>
              <td><a [routerLink]="link(r.lifter)">{{ r.lifter.name }}</a></td>
              <td>@if (r.lifter.club) { <a routerLink="/club" [queryParams]="{ name: r.lifter.club }">{{ r.lifter.club }}</a> }</td>
              <td>{{ r.lifter.weight_class }}</td>
              <td class="n">{{ kg(r.lifter.body_weight_kg) }}</td>
              <td class="n">{{ kg(r.lifter.squat.best_kg) }}</td>
              <td class="n">{{ kg(r.lifter.bench.best_kg) }}</td>
              <td class="n">{{ kg(r.lifter.deadlift.best_kg) }}</td>
              <td class="n"><strong>{{ kg(r.lifter.total_kg) }}</strong></td>
              <td class="n"><strong>{{ points(r.lifter.points) }}</strong></td>
              <td><a [routerLink]="['/meets', r.lifter.meet]">{{ r.lifter.meet }}</a></td>
            </tr>
          } @empty {
            <tr><td [attr.colspan]="columns.length" class="state">No results for this selection.</td></tr>
          }
        </table></div>
        @if (shownRows().length < rows().length) {
          <p class="more">
            <button type="button" class="btn" (click)="showMore()">Show {{ pageSize }} more</button>
            <button type="button" class="btn" (click)="limit.set(rows().length)">Show all {{ rows().length }}</button>
          </p>
        }
      }
    }
  `,
})
export class RankingsPage {
  private readonly api = inject(ApiService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  protected readonly fetchLimit = FETCH_LIMIT;
  protected readonly pageSize = PAGE;
  protected readonly divisions = ['Open', 'SJR', 'JR', 'M1', 'M2', 'M3', 'M4'];
  protected readonly columns: { key: SortKey; label: string; numeric: boolean }[] = [
    { key: 'rank', label: '#', numeric: false },
    { key: 'name', label: 'Name', numeric: false },
    { key: 'club', label: 'Club', numeric: false },
    { key: 'class', label: 'Class', numeric: false },
    { key: 'bw', label: 'BW', numeric: true },
    { key: 'squat', label: 'Squat', numeric: true },
    { key: 'bench', label: 'Bench', numeric: true },
    { key: 'deadlift', label: 'Deadlift', numeric: true },
    { key: 'total', label: 'Total', numeric: true },
    { key: 'points', label: 'IPF GL', numeric: true },
    { key: 'meet', label: 'Meet', numeric: false },
  ];

  /** Every filter lives in the URL (?q=&sex=&equipment=&division=&wc=&year=&club=). */
  protected readonly f = queryParamSignals(this.route, this.router, {
    q: '', sex: 'M', event: 'SBD', equipment: 'classic', division: '', wc: '', year: '', club: '',
  }, { sex: ['M', 'F', ''], event: ['SBD', 'B'], equipment: ['classic', 'equipped'] });

  protected readonly limit = signal(PAGE);
  protected readonly sort = signal<{ key: SortKey; dir: 1 | -1 }>({ key: 'rank', dir: 1 });

  /** The filters the server applies (a class only makes sense per sex and equipment). */
  private readonly scope = computed(() => ({
    sex: this.f.sex() as 'F' | 'M' | '', event: this.f.event(), equipment: this.f.equipment(),
    division: this.f.division(),
  }));

  private readonly query = computed(() => ({
    ...this.scope(), weight_class: this.f.wc(), limit: FETCH_LIMIT,
  }));

  protected readonly classes = toSignal(
    toObservable(this.scope).pipe(
      switchMap((q) => this.api.weightClasses(q).pipe(catchError(() => of([] as string[])))),
    ),
    { initialValue: [] as string[] },
  );

  protected readonly state = toSignal(
    toObservable(this.query).pipe(switchMap((q) => load(this.api.rankings(q)))),
    { initialValue: { status: 'loading' } as Loaded<RankingRow[]> },
  );

  private readonly loaded = computed(() => {
    const s = this.state();
    return s.status === 'ready' ? s.data : [];
  });

  /** Years and clubs that exist in the loaded selection, so no option leads to an empty table. */
  protected readonly years = computed(() =>
    [...new Set(this.loaded().map((r) => yearOf(r.lifter.meet)).filter(Boolean))].sort().reverse());

  protected readonly clubs = computed(() => {
    const count = new Map<string, number>();
    for (const r of this.loaded()) {
      const club = r.lifter.club.trim();
      if (club) count.set(club, (count.get(club) ?? 0) + 1);
    }
    return [...count].map(([name, n]) => ({ name, count: n }))
      .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
  });

  protected readonly isFiltered = computed(() => {
    const f = this.f;
    return !!(f.q() || f.division() || f.wc() || f.year() || f.club()
      || f.sex() !== 'M' || f.event() !== 'SBD' || f.equipment() !== 'classic');
  });

  /** Rows after the browser-side filters. Ranks stay the global rank within the selection. */
  protected readonly rows = computed(() => {
    const q = this.f.q(), year = this.f.year(), club = fold(this.f.club());
    const { key, dir } = this.sort();
    const value = SORT_VALUE[key];
    return this.loaded()
      .filter((r) => (!q || matches(r.lifter.name, q))
        && (!year || yearOf(r.lifter.meet) === year)
        && (!club || fold(r.lifter.club) === club))
      .sort((a, b) => {
        const x = value(a), y = value(b);
        return (typeof x === 'string' ? x.localeCompare(y as string) : x - (y as number)) * dir;
      });
  });

  protected readonly shownRows = computed(() => this.rows().slice(0, this.limit()));

  protected readonly kg = kg;
  protected readonly points = points;
  protected readonly link = athleteLink;

  constructor() {
    // A new filter starts again from the first page.
    effect(() => {
      this.f.q(); this.f.year(); this.f.club(); this.query();
      this.limit.set(PAGE);
    });
  }

  protected val(event: Event): string {
    return (event.target as HTMLInputElement | HTMLSelectElement).value;
  }

  /** A change to a server-side filter also clears the weight class, which may not exist any more. */
  protected setScope(filter: { set(value: string): void }, value: string): void {
    filter.set(value);
    if (filter !== this.f.wc) this.f.wc.set('');
  }

  protected setView(filter: { set(value: string): void }, value: string): void {
    filter.set(value);
  }

  protected showMore(): void {
    this.limit.update((n) => n + PAGE);
  }

  protected reset(): void {
    this.f.q.set(''); this.f.sex.set('M'); this.f.event.set('SBD'); this.f.equipment.set('classic');
    this.f.division.set(''); this.f.wc.set(''); this.f.year.set(''); this.f.club.set('');
  }

  protected sortBy(key: SortKey): void {
    this.sort.update((s) =>
      s.key === key
        ? { key, dir: s.dir === 1 ? -1 : 1 }
        : { key, dir: key === 'name' || key === 'club' || key === 'rank' ? 1 : -1 },
    );
  }

  protected arrow(key: SortKey): string {
    const s = this.sort();
    return s.key === key ? (s.dir === 1 ? ' ▲' : ' ▼') : '';
  }

  protected ariaSort(key: SortKey): 'ascending' | 'descending' | 'none' {
    const s = this.sort();
    return s.key !== key ? 'none' : s.dir === 1 ? 'ascending' : 'descending';
  }
}
