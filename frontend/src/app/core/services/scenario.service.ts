import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { environment } from '../../../environments/environment';
import { DashboardQuery, ScenarioRequest, ScenarioResult, SelicRequest, SelicRow } from '../models';

/** SELIC sensitivity and pre-defined adverse scenarios. */
@Injectable({ providedIn: 'root' })
export class ScenarioService {
  private readonly http = inject(HttpClient);
  private readonly base = `${environment.apiBaseUrl}/scenarios`;

  /** impact of SELIC moves (parallel curve shifts) on the balance. */
  selic(req: SelicRequest): Observable<SelicRow[]> {
    return this.http.post<SelicRow[]>(`${this.base}/selic`, req);
  }

  /** SELIC sensitivity resolved from persisted IDs. */
  persistedSelic(query: DashboardQuery): Observable<SelicRow[]> {
    return this.http.post<SelicRow[]>(`${this.base}/selic/persisted`, query);
  }

  /** evaluate the three catalogued adverse scenarios. */
  adverse(req: ScenarioRequest): Observable<ScenarioResult[]> {
    return this.http.post<ScenarioResult[]>(`${this.base}/adverse`, req);
  }

  /** adverse scenarios resolved from persisted IDs. */
  persistedAdverse(query: DashboardQuery): Observable<ScenarioResult[]> {
    return this.http.post<ScenarioResult[]>(`${this.base}/adverse/persisted`, query);
  }
}
