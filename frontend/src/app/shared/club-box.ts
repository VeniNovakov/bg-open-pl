import { Component, inject, input, signal } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { catchError, combineLatest, map, of, switchMap } from 'rxjs';

import { ApiService } from '../api';
import { messageOf } from '../load';

/** On the club page: whether you manage the club, and the button to ask for it. */
@Component({
  selector: 'app-club-box',
  imports: [RouterLink],
  template: `
    @if (view(); as v) {
      <p class="claim">
        @if (v.status.owner) {
          <span class="badge">✓ You manage this club</span>
          <a class="btn" routerLink="/my-clubs">Manage</a>
        } @else if (v.status.waiting) {
          <span class="badge warn">Waiting for an admin to approve you</span>
        } @else if (v.signedIn) {
          <button type="button" class="btn" (click)="ask()">I run this club</button>
        } @else {
          <a href="/api/auth/google/login">Run this club? Sign in</a>
        }
        @if (failure()) { <span class="state error">{{ failure() }}</span> }
      </p>
    }
  `,
})
export class ClubBoxComponent {
  private readonly api = inject(ApiService);
  readonly name = input.required<string>();

  private readonly changed = signal(0);
  protected readonly failure = signal('');

  /** Null when the server has no accounts, so nothing shows. */
  protected readonly view = toSignal(
    combineLatest([toObservable(this.name), toObservable(this.changed)]).pipe(
      switchMap(([name]) =>
        this.api.me().pipe(
          switchMap((me) =>
            me.enabled
              ? this.api.clubStatus(name).pipe(map((status) => ({ status, signedIn: !!me.user })))
              : of(null),
          ),
          catchError(() => of(null)),
        ),
      ),
    ),
  );

  protected ask(): void {
    this.failure.set('');
    this.api.askForClub('own', this.name()).subscribe({
      next: () => this.changed.update((n) => n + 1),
      error: (err) => this.failure.set(messageOf(err)),
    });
  }
}
