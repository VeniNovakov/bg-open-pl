import { Component, inject, signal } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { Observable, switchMap } from 'rxjs';

import { AdminClaim, ApiService } from '../api';
import { Loaded, load, messageOf } from '../load';
import { AdminClubsComponent } from '../shared/admin-clubs';

@Component({
  selector: 'app-admin-page',
  imports: [RouterLink, AdminClubsComponent],
  template: `
    <h1>Lifter claims</h1>
    <p class="sub">Check that the person really is the lifter before approving. Names and results
      are public, so knowing them proves nothing.</p>
    @if (failure()) { <p class="state error">{{ failure() }}</p> }
    @let s = state();
    @switch (s.status) {
      @case ('loading') { <p class="state">Loading…</p> }
      @case ('error') { <p class="state error">{{ s.message }}</p> }
      @case ('ready') {
        @if (s.data.length) {
          <div class="wrap"><table>
            <tr><th>Status</th><th>Account</th><th>Lifter</th><th>Asked</th><th></th></tr>
            @for (c of s.data; track c.id) {
              <tr>
                <td><span class="badge" [class.warn]="c.status === 'pending'">{{ c.status }}</span></td>
                <td>{{ c.email }}</td>
                <td>
                  <a [routerLink]="['/athletes', c.sex, c.name]">{{ c.name }}</a>
                  @if (!c.found) {
                    <span class="badge bad">not in the results</span>
                    <input #newName type="search" placeholder="New name" aria-label="New name" />
                    <button type="button" class="btn" (click)="repoint(c, newName.value)">Re-point</button>
                  }
                </td>
                <td>{{ c.created_at.slice(0, 10) }}</td>
                <td>
                  @if (c.status === 'pending') {
                    <button type="button" class="btn" (click)="decide(c, 'approve')">Approve</button>
                  }
                  <button type="button" class="btn" (click)="decide(c, 'reject')">
                    {{ c.status === 'pending' ? 'Reject' : 'Revoke' }}
                  </button>
                </td>
              </tr>
            }
          </table></div>
        } @else {
          <p class="state">No claims.</p>
        }
      }
    }
    <app-admin-clubs />
  `,
})
export class AdminPage {
  private readonly api = inject(ApiService);
  private readonly changed = signal(0);
  protected readonly failure = signal('');

  protected readonly state = toSignal(
    toObservable(this.changed).pipe(switchMap(() => load(this.api.adminClaims()))),
    { initialValue: { status: 'loading' } as Loaded<AdminClaim[]> },
  );

  protected decide(claim: AdminClaim, action: 'approve' | 'reject'): void {
    this.run(this.api.decideClaim(claim.id, action));
  }

  protected repoint(claim: AdminClaim, name: string): void {
    if (name.trim()) this.run(this.api.repointClaim(claim.id, name.trim()));
  }

  private run(action: Observable<unknown>): void {
    this.failure.set('');
    action.subscribe({
      next: () => this.changed.update((n) => n + 1),
      error: (err) => {
        this.failure.set(messageOf(err));
        this.changed.update((n) => n + 1);
      },
    });
  }
}
