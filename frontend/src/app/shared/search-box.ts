import { Component, ElementRef, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, forkJoin, of } from 'rxjs';

import { ApiService, MeetSummary, RankingRow } from '../api';
import { fold, matches } from '../text';

interface AthleteHit {
  kind: 'athlete';
  id: string;
  label: string;
  detail: string;
  link: string[];
  best: number;
}
interface MeetHit {
  kind: 'meet';
  id: string;
  label: string;
  detail: string;
  link: string[];
}
type Hit = AthleteHit | MeetHit;

/**
 * Search in the header: lifters and meets in one box. The lists load on first focus (the best
 * 500 classic and 500 equipped results of each event, plus all meets), then every keystroke filters in memory.
 */
@Component({
  selector: 'app-search-box',
  template: `
    <div class="search" role="search">
      <input
        type="search"
        placeholder="Search lifters and meets"
        aria-label="Search lifters and meets"
        role="combobox"
        aria-autocomplete="list"
        autocomplete="off"
        [attr.aria-expanded]="open()"
        aria-controls="search-results"
        [attr.aria-activedescendant]="open() && hits().length ? 'hit-' + active() : null"
        [value]="query()"
        (focus)="onFocus()"
        (input)="onInput($event)"
        (keydown)="onKey($event)"
      />
      @if (open() && fold(query()).length >= 2) {
        <ul id="search-results" role="listbox" (mousedown)="$event.preventDefault()">
          @for (h of hits(); track h.id; let i = $index) {
            <li role="option" [id]="'hit-' + i" [attr.aria-selected]="i === active()"
                [class.on]="i === active()" (click)="go(h)" (mouseenter)="active.set(i)">
              <span class="kind">{{ h.kind === 'athlete' ? 'Lifter' : 'Meet' }}</span>
              <span class="label">{{ h.label }}</span>
              <span class="muted">{{ h.detail }}</span>
            </li>
          } @empty {
            <li class="none">{{ loading() ? 'Loading…' : 'Nothing found' }}</li>
          }
        </ul>
      }
    </div>
  `,
  host: { '(document:click)': 'onDocumentClick($event)' },
})
export class SearchBox {
  private readonly api = inject(ApiService);
  private readonly router = inject(Router);
  private readonly el = inject(ElementRef<HTMLElement>);

  protected readonly fold = fold;
  protected readonly query = signal('');
  protected readonly open = signal(false);
  protected readonly active = signal(0);
  protected readonly loading = signal(false);
  private readonly rows = signal<RankingRow[]>([]);
  private readonly meets = signal<MeetSummary[]>([]);
  private started = false;

  private readonly athletes = computed(() => {
    const byPerson = new Map<string, AthleteHit>();
    for (const { lifter: l } of this.rows()) {
      const id = `${l.sex ?? 'U'}|${fold(l.name)}`;
      const seen = byPerson.get(id);
      if (seen && seen.best >= (l.points ?? 0)) continue;
      byPerson.set(id, {
        kind: 'athlete', id, label: l.name, link: ['/athletes', l.sex ?? 'U', l.name],
        detail: [l.club, l.sex === 'F' ? 'women' : l.sex === 'M' ? 'men' : ''].filter(Boolean).join(' · '),
        best: l.points ?? 0,
      });
    }
    return [...byPerson.values()];
  });

  protected readonly hits = computed<Hit[]>(() => {
    const q = this.query();
    if (fold(q).length < 2) return [];
    const first = fold(q);
    const people = this.athletes()
      .filter((a) => matches(a.label, q))
      .sort((a, b) => Number(!fold(b.label).startsWith(first)) - Number(!fold(a.label).startsWith(first))
        || a.label.localeCompare(b.label))
      .slice(0, 6);
    const meets: MeetHit[] = this.meets()
      .filter((m) => matches(`${m.title ?? ''} ${m.city ?? ''} ${m.date ?? ''} ${m.slug}`, q))
      .slice(0, 4)
      .map((m) => ({
        kind: 'meet' as const, id: `meet|${m.slug}`, label: m.title ?? m.slug,
        detail: [m.date, m.city].filter(Boolean).join(' · '), link: ['/meets', m.slug],
      }));
    return [...people, ...meets];
  });

  protected onFocus(): void {
    this.open.set(true);
    if (this.started) return;
    this.started = true;
    this.loading.set(true);
    forkJoin([
      this.api.rankings({ sex: '', equipment: 'classic', limit: 500 }).pipe(
        catchError(() => of([] as RankingRow[]))),
      this.api.rankings({ sex: '', equipment: 'equipped', limit: 500 }).pipe(
        catchError(() => of([] as RankingRow[]))),
      this.api.rankings({ sex: '', event: 'B', equipment: 'classic', limit: 500 }).pipe(
        catchError(() => of([] as RankingRow[]))),
      this.api.rankings({ sex: '', event: 'B', equipment: 'equipped', limit: 500 }).pipe(
        catchError(() => of([] as RankingRow[]))),
      this.api.meets().pipe(catchError(() => of([] as MeetSummary[]))),
    ]).subscribe(([classic, equipped, benchClassic, benchEquipped, meets]) => {
      this.rows.set([...classic, ...equipped, ...benchClassic, ...benchEquipped]);
      this.meets.set(meets);
      this.loading.set(false);
    });
  }

  protected onInput(event: Event): void {
    this.query.set((event.target as HTMLInputElement).value);
    this.active.set(0);
    this.open.set(true);
  }

  protected onKey(event: KeyboardEvent): void {
    const n = this.hits().length;
    if (event.key === 'ArrowDown' && n) {
      event.preventDefault();
      this.active.update((i) => (i + 1) % n);
    } else if (event.key === 'ArrowUp' && n) {
      event.preventDefault();
      this.active.update((i) => (i - 1 + n) % n);
    } else if (event.key === 'Enter' && n) {
      event.preventDefault();
      this.go(this.hits()[this.active()]);
    } else if (event.key === 'Escape') {
      this.open.set(false);
    }
  }

  protected go(hit: Hit): void {
    this.open.set(false);
    this.query.set('');
    void this.router.navigate(hit.link);
  }

  protected onDocumentClick(event: Event): void {
    if (!this.el.nativeElement.contains(event.target)) this.open.set(false);
  }
}
