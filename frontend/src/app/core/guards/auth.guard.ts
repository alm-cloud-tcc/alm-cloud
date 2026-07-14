import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';

import { Role } from '../models';
import { AuthService } from '../services/auth.service';

/** Blocks unauthenticated access, redirecting to the login page. */
export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  return auth.isAuthenticated() ? true : router.createUrlTree(['/login']);
};

/** Requires a minimum role level; otherwise sends the user back to the dashboard. */
export const roleGuard =
  (min: Role): CanActivateFn =>
  () => {
    const auth = inject(AuthService);
    const router = inject(Router);
    return auth.hasAtLeast(min) ? true : router.createUrlTree(['/dashboard']);
  };
