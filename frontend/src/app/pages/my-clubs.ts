import { Component, inject, signal } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { Observable, catchError, map, of, switchMap } from 'rxjs';

import { ApiService, ClubMember, MyClubs } from '../api';
import { Loaded, load, messageOf } from '../load';

@Component({
  selector: 'app-my-clubs-page',
  imports: [RouterLink],
  template: `
    <h1>My clubs</h1>
    <p class="sub">Merges and moves change the club pages only. Meet results stay as they were
      published, and everything here can be undone.</p>
    @if (failure()) { <p class="state error">{{ failure() }}</p> }
    @if (done()) { <p class="state" aria-live="polite">{{ done() }}</p> }
    @let s = state();
    @switch (s.status) {
      @case ('loading') { <p class="state">Loading…</p> }
      @case ('error') { <p class="state error">{{ s.message }}</p> }
      @case ('ready') {
        @let d = s.data;
        @if (!d.clubs.length) {
          <p class="state">You don't manage a club yet. Open your club on the
            <a routerLink="/clubs">Clubs</a> page and press “I run this club”.</p>
        } @else {
          <div class="cards">
            @for (c of d.clubs; track c.name) {
              <div class="card">
                <h2><a routerLink="/club" [queryParams]="{ name: c.name }">{{ c.name }}</a></h2>
                @for (m of c.merged; track m) {
                  <p class="claim">Includes {{ m }}
                    <button type="button" class="btn" (click)="split(m)">Split off</button></p>
                }
              </div>
            }
          </div>

          @if (d.clubs.length > 1) {
            <h2>Merge two of your clubs</h2>
            <div class="filters">
              <label>Spelling to absorb
                <select #absorb>
                  @for (c of d.clubs; track c.name) { <option>{{ c.name }}</option> }
                </select>
              </label>
              <label>Into
                <select #keep>
                  @for (c of d.clubs; track c.name; let i = $index) {
                    <option [selected]="i === 1">{{ c.name }}</option>
                  }
                </select>
              </label>
              <button type="button" class="btn" (click)="merge(keep.value, absorb.value)">Merge</button>
            </div>
          }

          <h2>Move a lifter</h2>
          <p class="sub">If you don't manage both clubs, the other owner or an admin has to accept.</p>
          <div class="filters">
            <label>From
              <select #from (change)="source.set(from.value)">
                <option value="">Choose a club</option>
                @for (c of d.all_clubs; track c) { <option>{{ c }}</option> }
              </select>
            </label>
            <label>Lifter
              <select #who>
                @for (m of members(); track m.sex + m.name; let i = $index) {
                  <option [value]="i">{{ m.name }}</option>
                }
              </select>
            </label>
            <label>To
              <select #to>
                @for (c of d.all_clubs; track c) { <option>{{ c }}</option> }
              </select>
            </label>
            <label>Date <input #when type="date" [value]="today" [max]="today" /></label>
            <button type="button" class="btn" [disabled]="!members().length"
              (click)="move(members()[+who.value], to.value, when.value)">Move</button>
          </div>

          <h2>Ask for a new club</h2>
          <div class="filters">
            <label>Name <input #newName type="search" maxlength="100" /></label>
            <button type="button" class="btn" (click)="ask(newName.value)">Ask an admin</button>
          </div>
          @for (n of d.waiting_new; track n) {
            <p><span class="badge warn">{{ n }} is waiting for an admin</span></p>
          }
        }

        @if (d.moves.length) {
          <h2>Moves</h2>
          <div class="wrap"><table>
            <tr><th>Status</th><th>Lifter</th><th>From</th><th>To</th><th>Date</th><th></th></tr>
            @for (m of d.moves; track m.id) {
              <tr>
                <td><span class="badge" [class.warn]="m.status === 'pending'">{{ m.status }}</span></td>
                <td>{{ m.lifter }}</td>
                <td>{{ m.from }}</td>
                <td>{{ m.to }}</td>
                <td>{{ m.moved_on }}</td>
                <td>
                  @if (m.status === 'pending' && m.can_accept) {
                    <button type="button" class="btn" (click)="decide(m.id, 'approve')">Accept</button>
                  }
                  <button type="button" class="btn" (click)="decide(m.id, 'reject')">
                    {{ m.status === 'pending' ? 'Reject' : 'Undo' }}
                  </button>
                </td>
              </tr>
            }
          </table></div>
        }
      }
    }
  `,
})
export class MyClubsPage {
  private readonly api = inject(ApiService);
  private readonly changed = signal(0);
  protected readonly failure = signal('');
  protected readonly done = signal('');
  protected readonly source = signal('');
  /** YYYY-MM-DD in the viewer's time zone. */
  protected readonly today = new Date().toLocaleDateString('sv');

  protected readonly state = toSignal(
    toObservable(this.changed).pipe(switchMap(() => load(this.api.myClubs()))),
    { initialValue: { status: 'loading' } as Loaded<MyClubs> },
  );

  /** Current members of the club chosen under "From". */
  protected readonly members = toSignal(
    toObservable(this.source).pipe(
      switchMap((name) =>
        name
          ? this.api.club(name).pipe(
              map((club) => club.members.filter((m) => m.current)),
              catchError(() => of<ClubMember[]>([])),
            )
          : of<ClubMember[]>([]),
      ),
    ),
    { initialValue: [] as ClubMember[] },
  );

  protected merge(keep: string, absorb: string): void {
    this.run(this.api.mergeClubs(keep, absorb), `${absorb} now counts as ${keep}.`);
  }

  protected split(name: string): void {
    this.run(this.api.splitClub(name), `${name} is a separate club again.`);
  }

  protected move(member: ClubMember, to: string, movedOn: string): void {
    this.run(
      this.api.moveLifter(member.sex ?? 'U', member.name, to, movedOn),
      `Move of ${member.name} to ${to} saved. It is listed below.`,
    );
  }

  protected decide(id: number, action: 'approve' | 'reject'): void {
    this.run(this.api.decideMove(id, action), 'Saved.');
  }

  protected ask(name: string): void {
    if (name.trim()) this.run(this.api.askForClub('new', name.trim()), 'Sent to the admins.');
  }

  private run(action: Observable<unknown>, message: string): void {
    this.failure.set('');
    this.done.set('');
    action.subscribe({
      next: () => {
        this.done.set(message);
        this.source.set('');
        this.changed.update((n) => n + 1);
      },
      error: (err) => this.failure.set(messageOf(err)),
    });
  }
}
