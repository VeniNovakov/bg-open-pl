import { Component, computed, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

import { ApiService, MeetSummary } from '../api';
import { load } from '../load';
import { matches, yearOf } from '../text';
import { queryParamSignals } from '../url-state';

@Component({
  selector: 'app-meets-page',
  imports: [RouterLink],
  template: `
    <h1>Meets</h1>
    <p class="sub">Results of the national championship rounds, as published by the federation.</p>
    @let s = state();
    @switch (s.status) {
      @case ('loading') { <p class="state">Loading meets…</p> }
      @case ('error') { <p class="state error">{{ s.message }}</p> }
      @case ('ready') {
        @if (s.data.length === 0) {
          <p class="state">No meets loaded. Put normalised .xlsx files in the data folder.</p>
        } @else {
          <div class="filters">
            <label>Search
              <input type="search" placeholder="Title, city or date" [value]="f.q()"
                (input)="f.q.set(val($event))" />
            </label>
            <label>Order
              <select [value]="f.order()" (change)="f.order.set(val($event))">
                <option value="new">Newest first</option>
                <option value="old">Oldest first</option>
              </select>
            </label>
            @if (f.q() || f.year() || f.order() !== 'new') {
              <button type="button" class="btn" (click)="reset()">Reset</button>
            }
          </div>
          <div class="jump" role="group" aria-label="Year">
            <button type="button" [attr.aria-pressed]="f.year() === ''" (click)="f.year.set('')">All years</button>
            @for (y of years(); track y) {
              <button type="button" [attr.aria-pressed]="f.year() === y" (click)="f.year.set(y)">{{ y }}</button>
            }
          </div>
          <p class="muted" aria-live="polite">
            {{ shown().length }} of {{ s.data.length }} meets@if (lifterCount() > 0) { · {{ lifterCount() }} results }
          </p>
          <div class="cards">
            @for (m of shown(); track m.slug) {
              <a class="card" [routerLink]="['/meets', m.slug]">
                <h2>{{ m.title ?? m.slug }}</h2>
                <p class="muted">{{ m.date }}@if (m.city) { · {{ m.city }} }</p>
                <p>
                  {{ m.lifters }} lifters
                  @if (m.errors) { <span class="badge bad">{{ m.errors }} errors</span> }
                  @if (m.warnings) { <span class="badge warn">{{ m.warnings }} warnings</span> }
                </p>
              </a>
            } @empty {
              <p class="state">No meet matches. <button type="button" class="btn" (click)="reset()">Reset filters</button></p>
            }
          </div>
        }
      }
    }
  `,
})
export class MeetsPage {
  protected readonly state = toSignal(load(inject(ApiService).meets()), {
    initialValue: { status: 'loading' } as const,
  });

  protected readonly f = queryParamSignals(inject(ActivatedRoute), inject(Router),
    { q: '', year: '', order: 'new' }, { order: ['new', 'old'] });

  private readonly all = computed<MeetSummary[]>(() => {
    const s = this.state();
    return s.status === 'ready' ? s.data : [];
  });

  protected readonly years = computed(() =>
    [...new Set(this.all().map((m) => yearOf(m.date ?? m.slug)).filter(Boolean))].sort().reverse());

  protected readonly shown = computed(() => {
    const q = this.f.q(), year = this.f.year(), dir = this.f.order() === 'old' ? 1 : -1;
    return this.all()
      .filter((m) => (!year || yearOf(m.date ?? m.slug) === year)
        && (!q || matches(`${m.title ?? ''} ${m.city ?? ''} ${m.date ?? ''} ${m.slug}`, q)))
      .sort((a, b) => (a.slug < b.slug ? -1 : a.slug > b.slug ? 1 : 0) * dir);
  });

  protected readonly lifterCount = computed(() => this.shown().reduce((n, m) => n + m.lifters, 0));

  protected val(event: Event): string {
    return (event.target as HTMLInputElement).value;
  }

  protected reset(): void {
    this.f.q.set('');
    this.f.year.set('');
    this.f.order.set('new');
  }
}
