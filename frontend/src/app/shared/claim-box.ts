import { Component, inject, input, signal } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { Observable, catchError, combineLatest, map, of, switchMap } from 'rxjs';

import { ApiService } from '../api';
import { messageOf } from '../load';

/** On the athlete page: whether the profile is claimed, and the button to claim it. */
@Component({
  selector: 'app-claim-box',
  template: `
    @if (view(); as v) {
      <p class="claim">
        @if (v.status.mine === 'approved') {
          <span class="badge">✓ Your profile</span>
          <button type="button" class="btn" (click)="withdraw()">Unlink</button>
        } @else if (v.status.mine === 'pending') {
          <span class="badge warn">Your claim is waiting for approval</span>
          <button type="button" class="btn" (click)="withdraw()">Withdraw</button>
        } @else if (v.status.claimed) {
          <span class="badge">✓ Claimed</span>
        } @else if (v.status.can_claim) {
          <button type="button" class="btn" (click)="claim()">This is me</button>
        } @else if (!v.signedIn) {
          <a href="/api/auth/google/login">Sign in to claim this profile</a>
        }
        @if (failure()) { <span class="state error">{{ failure() }}</span> }
      </p>
    }
  `,
})
export class ClaimBoxComponent {
  private readonly api = inject(ApiService);
  readonly sex = input.required<string>();
  readonly name = input.required<string>();

  private readonly changed = signal(0);
  protected readonly failure = signal('');

  /** Null when the server has no accounts, so nothing shows. */
  protected readonly view = toSignal(
    combineLatest([toObservable(this.sex), toObservable(this.name), toObservable(this.changed)]).pipe(
      switchMap(([sex, name]) =>
        this.api.me().pipe(
          switchMap((me) =>
            me.enabled
              ? this.api.claimStatus(sex, name).pipe(map((status) => ({ status, signedIn: !!me.user })))
              : of(null),
          ),
          catchError(() => of(null)),
        ),
      ),
    ),
  );

  protected claim(): void {
    this.run(this.api.claim(this.sex(), this.name()));
  }

  protected withdraw(): void {
    this.run(this.api.withdrawClaim());
  }

  private run(action: Observable<unknown>): void {
    this.failure.set('');
    action.subscribe({
      next: () => this.changed.update((n) => n + 1),
      error: (err) => this.failure.set(messageOf(err)),
    });
  }
}
