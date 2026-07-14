import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { environment } from '../../../environments/environment';
import { CalculationRun, DashboardQuery, AuditSummary } from '../models';

/** Consolidated dashboard and audit trail. */
@Injectable({ providedIn: 'root' })
export class DashboardService {
  private readonly http = inject(HttpClient);
  private readonly base = `${environment.apiBaseUrl}/dashboard`;

  /** Build the consolidated balance view and persist a calculation run. */
  build(query: DashboardQuery): Observable<CalculationRun> {
    return this.http.post<CalculationRun>(this.base, query);
  }

  /** Audit trail of previous calculation runs (most recent first). */
  listRuns(): Observable<CalculationRun[]> {
    return this.http.get<CalculationRun[]>(`${this.base}/runs`);
  }

  /** Machine-readable audit summary of calculation runs. */
  auditSummary(): Observable<AuditSummary> {
    return this.http.get<AuditSummary>(`${this.base}/audit-summary`);
  }
}
