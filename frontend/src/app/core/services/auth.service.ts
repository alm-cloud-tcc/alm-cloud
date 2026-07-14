import { computed, inject, Injectable, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { catchError, map, Observable, of, switchMap, tap } from 'rxjs';

import { environment } from '../../../environments/environment';
import { AuthConfig, Role, ROLE_LEVELS, Token, User } from '../models';

const TOKEN_KEY = 'alm_access_token';

/**
 * Authentication state and operations (JWT fallback auth).
 *
 * State is exposed as signals so the (zoneless) UI reacts to login/logout
 * without manual change detection. The short-lived access token is kept in
 * `sessionStorage` (cleared when the tab closes) rather than `localStorage`;
 * the token is also mirrored into a signal that the HTTP interceptor reads on
 * every request.
 */
@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly base = environment.apiBaseUrl;

  private readonly _token = signal<string | null>(sessionStorage.getItem(TOKEN_KEY));
  private readonly _user = signal<User | null>(null);

  readonly token = this._token.asReadonly();
  readonly user = this._user.asReadonly();
  readonly isAuthenticated = computed(() => this._token() !== null);
  readonly role = computed<Role | null>(() => this._user()?.role ?? null);

  /** Authenticate with e-mail/password (OAuth2 password form) and load the user. */
  login(email: string, password: string): Observable<User> {
    const body = new URLSearchParams();
    body.set('username', email);
    body.set('password', password);
    return this.http
      .post<Token>(`${this.base}/auth/login`, body.toString(), {
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      })
      .pipe(
        tap((t) => this.setToken(t.access_token)),
        switchMap(() => this.fetchMe()),
      );
  }

  /** Public auth configuration (whether Google sign-in is available). */
  getAuthConfig(): Observable<AuthConfig> {
    return this.http.get<AuthConfig>(`${this.base}/auth/config`);
  }

  /** Authenticate with a Google ID token (GIS credential) and load the user. */
  loginWithGoogle(credential: string): Observable<User> {
    return this.http.post<Token>(`${this.base}/auth/google`, { credential }).pipe(
      tap((t) => this.setToken(t.access_token)),
      switchMap(() => this.fetchMe()),
    );
  }

  /** Fetch the authenticated user (`/auth/me`) and cache it. */
  fetchMe(): Observable<User> {
    return this.http.get<User>(`${this.base}/auth/me`).pipe(tap((u) => this._user.set(u)));
  }

  /** Re-hydrate the session at app start: validate a persisted token or clear it. */
  restore(): Observable<User | null> {
    if (this._token() === null) {
      return of(null);
    }
    return this.fetchMe().pipe(
      catchError(() => {
        this.logout();
        return of(null);
      }),
      map((u) => u),
    );
  }

  logout(): void {
    this._token.set(null);
    this._user.set(null);
    sessionStorage.removeItem(TOKEN_KEY);
  }

  /** True when the current user's role is at least `role` in the RBAC hierarchy. */
  hasAtLeast(role: Role): boolean {
    const current = this._user()?.role;
    return current !== undefined && ROLE_LEVELS[current] >= ROLE_LEVELS[role];
  }

  private setToken(token: string): void {
    this._token.set(token);
    sessionStorage.setItem(TOKEN_KEY, token);
  }
}
