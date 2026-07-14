import {
  AfterViewInit,
  afterNextRender,
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  inject,
  Injector,
  NgZone,
  signal,
  viewChild,
} from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';

import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';

import { AuthService } from '../../core/services/auth.service';
import { extractApiError } from '../../core/interceptors/error.interceptor';

/** Minimal typing for the Google Identity Services global (loaded at runtime). */
declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize(config: {
            client_id: string;
            callback: (response: { credential: string }) => void;
          }): void;
          renderButton(parent: HTMLElement, options: Record<string, unknown>): void;
        };
      };
    };
  }
}

const GSI_SRC = 'https://accounts.google.com/gsi/client';

@Component({
  selector: 'app-login',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressSpinnerModule,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './login.html',
  styleUrl: './login.scss',
})
export class Login implements AfterViewInit {
  private readonly fb = inject(FormBuilder);
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly zone = inject(NgZone);
  private readonly injector = inject(Injector);

  protected readonly hidePassword = signal(true);
  protected readonly loading = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly googleEnabled = signal(false);

  private readonly googleBtn = viewChild<ElementRef<HTMLDivElement>>('googleBtn');

  protected readonly form = this.fb.nonNullable.group({
    email: ['admin@example.com', [Validators.required, Validators.email]],
    password: ['admin123', [Validators.required]],
  });

  ngAfterViewInit(): void {
    this.auth.getAuthConfig().subscribe({
      next: (cfg) => {
        if (cfg.google_enabled && cfg.google_client_id) {
          this.googleEnabled.set(true);
          // Wait for @if to render #googleBtn before initializing GSI.
          afterNextRender(() => this.loadGoogleScript(cfg.google_client_id!), {
            injector: this.injector,
          });
        }
      },
      error: () => {
        // Config endpoint unavailable: silently keep Google sign-in hidden.
      },
    });
  }

  protected submit(): void {
    if (this.form.invalid || this.loading()) {
      this.form.markAllAsTouched();
      return;
    }
    this.loading.set(true);
    this.error.set(null);
    const { email, password } = this.form.getRawValue();
    this.auth.login(email, password).subscribe({
      next: () => this.onSignedIn(),
      error: (err) => {
        this.loading.set(false);
        this.error.set(extractApiError(err, 'E-mail ou senha incorretos.'));
      },
    });
  }

  private onSignedIn(): void {
    this.loading.set(false);
    const returnUrl = this.route.snapshot.queryParamMap.get('returnUrl') ?? '/dashboard';
    void this.router.navigateByUrl(returnUrl);
  }

  private loadGoogleScript(clientId: string): void {
    const init = () => this.initGoogle(clientId);
    if (window.google?.accounts?.id) {
      init();
      return;
    }
    const existing = document.getElementById('gsi-client') as HTMLScriptElement | null;
    if (existing) {
      existing.addEventListener('load', init);
      return;
    }
    const script = document.createElement('script');
    script.id = 'gsi-client';
    script.src = GSI_SRC;
    script.async = true;
    script.defer = true;
    script.onload = init;
    document.head.appendChild(script);
  }

  private initGoogle(clientId: string): void {
    const g = window.google;
    const el = this.googleBtn()?.nativeElement;
    if (!g || !el) {
      return;
    }
    g.accounts.id.initialize({
      client_id: clientId,
      callback: (response) =>
        this.zone.run(() => this.onGoogleCredential(response.credential)),
    });
    g.accounts.id.renderButton(el, {
      type: 'standard',
      theme: 'outline',
      size: 'large',
      text: 'signin_with',
      shape: 'rectangular',
      logo_alignment: 'left',
      width: 320,
      locale: 'pt-BR',
    });
  }

  private onGoogleCredential(credential: string): void {
    this.loading.set(true);
    this.error.set(null);
    this.auth.loginWithGoogle(credential).subscribe({
      next: () => this.onSignedIn(),
      error: (err) => {
        this.loading.set(false);
        this.error.set(extractApiError(err, 'Falha ao entrar com o Google.'));
      },
    });
  }
}
