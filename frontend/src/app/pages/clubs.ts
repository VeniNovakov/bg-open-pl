import { Component, computed, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { ApiService } from '../api';
import { load } from '../load';
import { matches } from '../text';

@Component({
  selector: 'app-clubs-page',
  imports: [RouterLink],
  template: `
    <h1>Clubs</h1>
    <p class="sub">A lifter is a current member of the club named on their latest result.</p>
    @let s = state();
    @switch (s.status) {
      @case ('loading') { <p class="state">Loading clubs…</p> }
      @case ('error') { <p class="state error">{{ s.message }}</p> }
      @case ('ready') {
        <div class="filters">
          <label>Search
            <input type="search" placeholder="Club name" [value]="query()"
              (input)="query.set($any($event.target).value)" />
          </label>
        </div>
        <p class="muted" aria-live="polite">{{ shown().length }} of {{ s.data.length }} clubs</p>
        <div class="cards">
          @for (c of shown(); track c.name) {
            <a class="card" routerLink="/club" [queryParams]="{ name: c.name }">
              <h2>{{ c.name }}</h2>
              <p>{{ c.members }} current · {{ c.lifters }} all time</p>
              <p class="muted">{{ c.meets }} meet{{ c.meets === 1 ? '' : 's' }} · last {{ c.last_meet }}</p>
            </a>
          } @empty {
            <p class="state">No club matches.</p>
          }
        </div>
      }
    }
  `,
})
export class ClubsPage {
  protected readonly state = toSignal(load(inject(ApiService).clubs()), {
    initialValue: { status: 'loading' } as const,
  });
  protected readonly query = signal('');
  protected readonly shown = computed(() => {
    const s = this.state();
    return s.status === 'ready' ? s.data.filter((c) => matches(c.name, this.query())) : [];
  });
}
