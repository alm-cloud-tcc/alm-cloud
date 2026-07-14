import { ChangeDetectionStrategy, Component, computed, effect, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { BreakpointObserver, Breakpoints } from '@angular/cdk/layout';
import { map } from 'rxjs';

import { MatSidenavModule } from '@angular/material/sidenav';
import { MatToolbarModule } from '@angular/material/toolbar';
import { MatIconModule } from '@angular/material/icon';
import { MatButtonModule } from '@angular/material/button';
import { MatMenuModule } from '@angular/material/menu';
import { MatTooltipModule } from '@angular/material/tooltip';

import { AuthService } from '../core/services/auth.service';
import { ROLE_LABELS } from '../core/models';

interface NavItem {
  label: string;
  icon: string;
  link: string;
  tag?: string;
}
interface NavGroup {
  title: string;
  items: NavItem[];
}

@Component({
  selector: 'app-main-layout',
  imports: [
    RouterOutlet,
    RouterLink,
    RouterLinkActive,
    MatSidenavModule,
    MatToolbarModule,
    MatIconModule,
    MatButtonModule,
    MatMenuModule,
    MatTooltipModule,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './main-layout.html',
  styleUrl: './main-layout.scss',
})
export class MainLayout {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly breakpoints = inject(BreakpointObserver);

  readonly user = this.auth.user;
  readonly roleLabel = computed(() => {
    const r = this.user()?.role;
    return r ? ROLE_LABELS[r] : '';
  });
  readonly initials = computed(() => {
    const u = this.user();
    const base = u?.full_name?.trim() || u?.email || '';
    const parts = base.split(/[\s@.]+/).filter(Boolean);
    return ((parts[0]?.[0] ?? '') + (parts[1]?.[0] ?? '')).toUpperCase() || 'U';
  });

  readonly isHandset = toSignal(
    this.breakpoints.observe([Breakpoints.Handset, Breakpoints.TabletPortrait]).pipe(
      map((r) => r.matches),
    ),
    { initialValue: false },
  );
  readonly mode = computed<'over' | 'side'>(() => (this.isHandset() ? 'over' : 'side'));
  readonly opened = signal(true);

  readonly nav: NavGroup[] = [
    { title: 'Visão geral', items: [{ label: 'Dashboard', icon: 'dashboard', link: '/dashboard' }] },
    {
      title: 'Análises',
      items: [
        { label: 'Risco de juros', icon: 'trending_up', link: '/interest-rate' },
        { label: 'Cenários & SELIC', icon: 'crisis_alert', link: '/scenarios' },
        { label: 'Otimização', icon: 'donut_small', link: '/optimization' },
        { label: 'Imunização (ALM)', icon: 'shield', link: '/immunization' },
        { label: 'Liquidez', icon: 'water_drop', link: '/liquidity' },
        { label: 'Modelos preditivos', icon: 'query_stats', link: '/forecasting' },
      ],
    },
    {
      title: 'Cadastros',
      items: [
        { label: 'Carteiras', icon: 'account_balance_wallet', link: '/portfolios' },
        { label: 'Passivos', icon: 'groups', link: '/liabilities' },
        { label: 'Premissas', icon: 'rule', link: '/assumptions' },
      ],
    },
    {
      title: 'Evidências',
      items: [{ label: 'Relatórios & auditoria', icon: 'history', link: '/reports' }],
    },
  ];

  constructor() {
    // Collapse the drawer on handset viewports, expand it otherwise.
    effect(() => this.opened.set(!this.isHandset()));
  }

  toggle(): void {
    this.opened.update((v) => !v);
  }

  onNavigate(): void {
    if (this.isHandset()) {
      this.opened.set(false);
    }
  }

  logout(): void {
    this.auth.logout();
    void this.router.navigate(['/login']);
  }
}
