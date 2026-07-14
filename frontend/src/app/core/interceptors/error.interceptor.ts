import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, throwError } from 'rxjs';

import { AuthService } from '../services/auth.service';
import { NotificationService } from '../services/notification.service';

/**
 * Guards against redirect/toast spam when several requests fail with 401 at
 * once (e.g. a page that fires a fan-out of calls with an expired token).
 */
let handlingSessionExpiry = false;

/**
 * Centralised error handling:
 *  - 401 → end the session **once** and return cleanly to the login page,
 *    preserving the current URL so the user comes back after re-authenticating
 *    (the access token is short-lived and there is no refresh flow).
 *  - network (status 0) and 5xx → surface a toast, since these are not tied to
 *    a specific form field. 4xx validation errors are re-thrown for components
 *    to render inline.
 */
export const errorInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  const notify = inject(NotificationService);

  return next(req).pipe(
    catchError((err: HttpErrorResponse) => {
      if (err.status === 401 && !req.url.includes('/auth/login')) {
        if (!handlingSessionExpiry) {
          handlingSessionExpiry = true;
          auth.logout();
          notify.info('Sua sessão expirou. Faça login novamente.');
          const current = router.url;
          const returnUrl = current && !current.startsWith('/login') ? current : '/dashboard';
          void router
            .navigate(['/login'], { queryParams: { returnUrl } })
            .finally(() => (handlingSessionExpiry = false));
        }
      } else if (err.status === 0) {
        notify.error('Sem conexão com o servidor. Verifique se a API está no ar.');
      } else if (err.status >= 500) {
        notify.error('Erro interno do servidor. Tente novamente em instantes.');
      }
      return throwError(() => err);
    }),
  );
};

/** Best-effort extraction of a human-readable message from an API error. */
export function extractApiError(err: unknown, fallback = 'Ocorreu um erro inesperado.'): string {
  if (err instanceof HttpErrorResponse) {
    const detail = err.error?.detail ?? err.error?.error?.message;
    if (typeof detail === 'string') {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      // FastAPI validation errors: [{ loc, msg, type }, ...]
      return detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join('; ') || fallback;
    }
  }
  return fallback;
}
