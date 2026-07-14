import { Routes } from '@angular/router';

import { authGuard, roleGuard } from './core/guards/auth.guard';

export const routes: Routes = [
  {
    path: 'login',
    title: 'Entrar · ALM',
    loadComponent: () => import('./features/auth/login').then((m) => m.Login),
  },
  {
    path: '',
    canActivate: [authGuard],
    loadComponent: () => import('./layout/main-layout').then((m) => m.MainLayout),
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
      {
        path: 'dashboard',
        title: 'Dashboard · ALM',
        loadComponent: () => import('./features/dashboard/dashboard').then((m) => m.Dashboard),
      },
      {
        path: 'interest-rate',
        title: 'Risco de taxa de juros · ALM',
        loadComponent: () =>
          import('./features/interest-rate/interest-rate').then((m) => m.InterestRate),
      },
      {
        path: 'scenarios',
        title: 'Cenários e sensibilidade · ALM',
        loadComponent: () => import('./features/scenarios/scenarios').then((m) => m.Scenarios),
      },
      {
        path: 'optimization',
        title: 'Otimização de carteiras · ALM',
        loadComponent: () =>
          import('./features/optimization/optimization').then((m) => m.Optimization),
      },
      {
        path: 'immunization',
        title: 'Imunização (ALM) · ALM',
        loadComponent: () =>
          import('./features/immunization/immunization').then((m) => m.Immunization),
      },
      {
        path: 'liquidity',
        title: 'Liquidez · ALM',
        loadComponent: () => import('./features/liquidity/liquidity').then((m) => m.Liquidity),
      },
      {
        path: 'forecasting',
        title: 'Modelos preditivos · ALM',
        loadComponent: () => import('./features/forecasting/forecasting').then((m) => m.Forecasting),
      },
      {
        path: 'portfolios',
        title: 'Carteiras · ALM',
        loadComponent: () =>
          import('./features/catalog/portfolios/portfolios').then((m) => m.Portfolios),
      },
      {
        path: 'liabilities',
        title: 'Passivos · ALM',
        loadComponent: () =>
          import('./features/catalog/liabilities/liabilities').then((m) => m.Liabilities),
      },
      {
        path: 'assumptions',
        title: 'Premissas · ALM',
        loadComponent: () =>
          import('./features/catalog/assumptions/assumptions').then((m) => m.Assumptions),
      },
      { path: 'market-data', redirectTo: 'assumptions', pathMatch: 'full' },
      {
        path: 'reports',
        title: 'Relatórios e auditoria · ALM',
        canActivate: [roleGuard('viewer')],
        loadComponent: () => import('./features/reports/reports').then((m) => m.Reports),
      },
    ],
  },
  { path: '**', redirectTo: '' },
];
