import { Component, inject, input, signal } from '@angular/core';

import { ApiService } from '../api';
import { messageOf } from '../load';

@Component({
  selector: 'app-welcome-page',
  template: `
    @if (error()) {
      <h1>Sign-in did not work</h1>
      <p><a href="/api/auth/google/login">Try again with Google</a></p>
    } @else {
      <h1>Create your account</h1>
      <p>We store your Google account ID and email address, so that you can sign in.</p>
      <p>
        <label>
          <input type="checkbox" [checked]="adult()" (change)="adult.set($any($event.target).checked)" />
          I am 14 or older
        </label>
      </p>
      <button type="button" class="btn" [disabled]="!adult() || busy()" (click)="create()">
        Create account
      </button>
      @if (failure()) {
        <p class="state error">{{ failure() }}
          <a href="/api/auth/google/login">Sign in with Google again</a></p>
      }
    }
  `,
})
export class WelcomePage {
  private readonly api = inject(ApiService);
  /** Bound from the ?error= query parameter. */
  readonly error = input<string>();

  protected readonly adult = signal(false);
  protected readonly busy = signal(false);
  protected readonly failure = signal('');

  protected create(): void {
    this.busy.set(true);
    this.api.register().subscribe({
      // A full load, so the header picks up the new session.
      next: () => window.location.assign('/app/'),
      error: (err) => {
        this.failure.set(messageOf(err));
        this.busy.set(false);
      },
    });
  }
}
