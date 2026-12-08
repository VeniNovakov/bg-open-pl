import { Component, inject, signal } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { Observable, switchMap } from 'rxjs';

import { AdminClubs, ApiService } from '../api';
import { Loaded, load, messageOf } from '../load';

/** On the admin page: ownership and new-club requests, owners, moves and the change log. */
@Component({
  selector: 'app-admin-clubs',
  template: `
    @if (failure()) { <p class="state error">{{ failure() }}</p> }
    @let s = state();
    @switch (s.status) {
      @case ('error') { <p class="state error">{{ s.message }}</p> }
      @case ('ready') {
        <h2>Club requests</h2>
        <p class="sub">Check that the person really runs the club before approving.</p>
        @if (s.data.requests.length) {
          <div class="wrap"><table>
            <tr><th>Account</th><th>Asks to</th><th>Club</th><th></th></tr>
            @for (r of s.data.requests; track r.id) {
              <tr>
                <td>{{ r.email }}</td>
                <td>{{ r.new ? 'add and manage' : 'manage' }}</td>
                <td>{{ r.name }}</td>
                <td>
                  <button type="button" class="btn" (click)="decide(r.id, 'approve')">Approve</button>
                  <button type="button" class="btn" (click)="decide(r.id, 'reject')">Reject</button>
                </td>
              </tr>
            }
          </table></div>
        } @else {
          <p class="state">No club requests.</p>
        }

        @if (s.data.owners.length) {
          <h2>Club owners</h2>
          <div class="wrap"><table>
            <tr><th>Club</th><th>Account</th><th></th></tr>
            @for (o of s.data.owners; track o.club_id + '-' + o.user_id) {
              <tr>
                <td>{{ o.club }}</td>
                <td>{{ o.email }}</td>
                <td><button type="button" class="btn" (click)="remove(o.club_id, o.user_id)">Remove</button></td>
              </tr>
            }
          </table></div>
        }

        @if (s.data.moves.length) {
          <h2>Moves</h2>
          <div class="wrap"><table>
            <tr><th>Status</th><th>Lifter</th><th>From</th><th>To</th><th>Date</th><th></th></tr>
            @for (m of s.data.moves; track m.id) {
              <tr>
                <td><span class="badge" [class.warn]="m.status === 'pending'">{{ m.status }}</span></td>
                <td>{{ m.lifter }}</td>
                <td>{{ m.from }}</td>
                <td>{{ m.to }}</td>
                <td>{{ m.moved_on }}</td>
                <td>
                  @if (m.status === 'pending') {
                    <button type="button" class="btn" (click)="decideMove(m.id, 'approve')">Approve</button>
                  }
                  <button type="button" class="btn" (click)="decideMove(m.id, 'reject')">
                    {{ m.status === 'pending' ? 'Reject' : 'Undo' }}
                  </button>
                </td>
              </tr>
            }
          </table></div>
        }

        @if (s.data.log.length) {
          <h2>Latest club changes</h2>
          <div class="wrap"><table>
            <tr><th>When</th><th>Account</th><th>Change</th></tr>
            @for (e of s.data.log; track $index) {
              <tr><td>{{ e.at.slice(0, 10) }}</td><td>{{ e.email ?? '-' }}</td><td>{{ e.action }}</td></tr>
            }
          </table></div>
        }
      }
    }
  `,
})
export class AdminClubsComponent {
  private readonly api = inject(ApiService);
  private readonly changed = signal(0);
  protected readonly failure = signal('');

  protected readonly state = toSignal(
    toObservable(this.changed).pipe(switchMap(() => load(this.api.adminClubs()))),
    { initialValue: { status: 'loading' } as Loaded<AdminClubs> },
  );

  protected decide(id: number, action: 'approve' | 'reject'): void {
    this.run(this.api.decideClubRequest(id, action));
  }

  protected decideMove(id: number, action: 'approve' | 'reject'): void {
    this.run(this.api.decideMove(id, action));
  }

  protected remove(clubId: number, userId: number): void {
    this.run(this.api.removeClubOwner(clubId, userId));
  }

  private run(action: Observable<unknown>): void {
    this.failure.set('');
    action.subscribe({
      next: () => this.changed.update((n) => n + 1),
      error: (err) => this.failure.set(messageOf(err)),
    });
  }
}
