import { Component, inject } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { catchError, of, switchMap } from 'rxjs';

import { ApiService } from './api';
import { SearchBox } from './shared/search-box';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, SearchBox],
  template: `
    <header>
      <div class="bar">
        <a class="brand" routerLink="/">BG Open Powerlifting</a>
        <nav>
          <a routerLink="/" routerLinkActive="active" [routerLinkActiveOptions]="{ exact: true }"
            >Meets</a
          >
          <a routerLink="/rankings" routerLinkActive="active">Rankings</a>
          <a routerLink="/records" routerLinkActive="active">Records</a>
          <a routerLink="/clubs" routerLinkActive="active">Clubs</a>
          <a href="/docs">API</a>
        </nav>
        <app-search-box />
        @if (me()?.enabled) {
          <div class="account">
            @if (me()?.user; as user) {
              @if (user.lifter; as l) {
                <a class="btn" [routerLink]="['/athletes', l.sex, l.name]">My profile</a>
              }
              @if (user.is_admin) { <a class="btn" routerLink="/admin">Admin</a> }
              <button type="button" class="btn" [title]="user.email" (click)="signOut()">Sign out</button>
            } @else {
              <a class="btn" href="/api/auth/google/login" title="Sign in with Google">Sign in</a>
            }
          </div>
        }
      </div>
    </header>
    <main><router-outlet /></main>
    <footer>
      <div class="bar">
        Results from the Bulgarian Powerlifting Federation (БФСТ) protocols, shown as published.
        Request removal of your data: {{ info()?.contact ?? '(contact address not set)' }}.
      </div>
    </footer>
  `,
})
export class App {
  private readonly api = inject(ApiService);
  protected readonly info = toSignal(this.api.info().pipe(catchError(() => of(null))));
  protected readonly me = toSignal(
    toObservable(this.api.claimsChanged).pipe(
      switchMap(() => this.api.me().pipe(catchError(() => of(null)))),
    ),
  );

  protected signOut(): void {
    this.api.logout().subscribe(() => window.location.reload());
  }
}
