import { Component, computed, inject, input } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { combineLatest, map, switchMap } from 'rxjs';

import { ApiService, Club, MeetSummary } from '../api';
import { SEX_LABEL, athleteLink, kg, points } from '../format';
import { Loaded, load } from '../load';
import { ClubBoxComponent } from '../shared/club-box';

@Component({
  selector: 'app-club-page',
  imports: [RouterLink, ClubBoxComponent],
  template: `
    <p><a routerLink="/clubs">← All clubs</a></p>
    @let s = state();
    @switch (s.status) {
      @case ('loading') { <p class="state">Loading club…</p> }
      @case ('error') { <p class="state error">{{ s.message }}</p> }
      @case ('ready') {
        <div class="hero"><h1>{{ s.data.club.name }}</h1>
          <p class="sub">{{ current().length }} current · {{ s.data.club.members.length }} all time
            · {{ s.data.club.meets.length }} meet{{ s.data.club.meets.length === 1 ? '' : 's' }}</p>
          @if (s.data.club.also.length) {
            <p class="sub">Also listed as {{ s.data.club.also.join(', ') }}</p>
          }
          <app-club-box [name]="s.data.club.name" />
        </div>

        @for (g of s.data.club.best; track g.sex + g.equipment) {
          <h2>Best {{ sexLabel[g.sex].toLowerCase() }}
            <span class="sub">· {{ g.equipment }} · full power, lifting for this club</span></h2>
          <div class="wrap"><table>
            <tr><th>#</th><th>Name</th><th class="n">Class</th><th class="n">Total</th>
              <th class="n">Points</th><th>Meet</th></tr>
            @for (r of g.rows; track r.rank) {
              <tr>
                <td class="rk" [attr.data-r]="r.rank">{{ r.rank }}</td>
                <td><a [routerLink]="link(r.lifter)">{{ r.lifter.name }}</a></td>
                <td class="n">{{ r.lifter.weight_class ?? '-' }}</td>
                <td class="n"><strong>{{ kg(r.lifter.total_kg) }}</strong></td>
                <td class="n">{{ points(r.lifter.points) }}</td>
                <td><a [routerLink]="['/meets', r.lifter.meet]">{{ r.lifter.meet }}</a></td>
              </tr>
            }
          </table></div>
        }

        @for (list of lists(); track list.title) {
          <h2>{{ list.title }}</h2>
          <div class="wrap"><table>
            <tr><th>Name</th><th>Sex</th><th class="n">Results</th><th class="n">Best points</th>
              <th>Last for this club</th></tr>
            @for (m of list.members; track m.sex + m.name) {
              <tr>
                <td><a [routerLink]="['/athletes', m.sex ?? 'U', m.name]">{{ m.name }}</a></td>
                <td>{{ m.sex ? sexLabel[m.sex] : '-' }}</td>
                <td class="n">{{ m.results }}</td>
                <td class="n">{{ points(m.best_points) }}</td>
                <td>
                  @if (m.last_meet) {
                    <a [routerLink]="['/meets', m.last_meet]">{{ m.last_meet }}</a>
                  } @else {
                    <span class="muted">moved here</span>
                  }
                </td>
              </tr>
            }
          </table></div>
        }

        <h2>Meets</h2>
        <div class="wrap"><table>
          <tr><th>Meet</th><th>Date</th><th class="n">Results</th></tr>
          @for (m of meets(); track m.slug) {
            <tr>
              <td><a [routerLink]="['/meets', m.slug]">{{ m.title }}</a></td>
              <td>{{ m.date }}</td>
              <td class="n">{{ m.lifters }}</td>
            </tr>
          }
        </table></div>
      }
    }
  `,
})
export class ClubPage {
  private readonly api = inject(ApiService);
  /** Bound from the ?name= query parameter. */
  readonly name = input('');

  protected readonly state = toSignal(
    toObservable(this.name).pipe(
      switchMap((name) =>
        load(
          combineLatest([this.api.club(name), this.api.meets()]).pipe(
            map(([club, meets]) => ({ club, meets })),
          ),
        ),
      ),
    ),
    { initialValue: { status: 'loading' } as Loaded<{ club: Club; meets: MeetSummary[] }> },
  );

  private readonly data = computed(() => {
    const s = this.state();
    return s.status === 'ready' ? s.data : null;
  });
  protected readonly current = computed(() => this.data()?.club.members.filter((m) => m.current) ?? []);
  protected readonly lists = computed(() => {
    const former = this.data()?.club.members.filter((m) => !m.current) ?? [];
    return [
      { title: 'Current members', members: this.current() },
      { title: 'Former members', members: former },
    ].filter((l) => l.members.length);
  });
  protected readonly meets = computed(() => {
    const d = this.data();
    if (!d) return [];
    const bySlug = new Map(d.meets.map((m) => [m.slug, m]));
    return d.club.meets.map((m) => ({
      ...m,
      title: bySlug.get(m.slug)?.title ?? m.slug,
      date: bySlug.get(m.slug)?.date ?? '',
    }));
  });

  protected readonly sexLabel = SEX_LABEL;
  protected readonly link = athleteLink;
  protected readonly kg = kg;
  protected readonly points = points;
}
