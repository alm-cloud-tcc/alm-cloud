import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { environment } from '../../../environments/environment';
import {
  BalanceInput,
  BalanceMetrics,
  DashboardQuery,
  DurationRequest,
  DurationResponse,
  PresentValueRequest,
  PresentValueResponse,
  SensitivityRequest,
  SensitivityRow,
} from '../models';

/** interest-rate risk endpoints. */
@Injectable({ providedIn: 'root' })
export class InterestRateService {
  private readonly http = inject(HttpClient);
  private readonly base = `${environment.apiBaseUrl}/interest-rate`;

  /** present value of a cash-flow stream on a yield curve. */
  presentValue(req: PresentValueRequest): Observable<PresentValueResponse> {
    return this.http.post<PresentValueResponse>(`${this.base}/present-value`, req);
  }

  /** duration and convexity of a schedule (analytical + effective). */
  duration(req: DurationRequest): Observable<DurationResponse> {
    return this.http.post<DurationResponse>(`${this.base}/duration`, req);
  }

  /** net (asset vs liability) duration/convexity of the balance. */
  balanceMetrics(req: BalanceInput): Observable<BalanceMetrics> {
    return this.http.post<BalanceMetrics>(`${this.base}/balance-metrics`, req);
  }

  /** balance metrics resolved from persisted portfolio/liability/assumption IDs. */
  persistedBalanceMetrics(query: DashboardQuery): Observable<BalanceMetrics> {
    return this.http.post<BalanceMetrics>(`${this.base}/balance-metrics/persisted`, query);
  }

  /** balance impact of parallel curve shifts. */
  sensitivity(req: SensitivityRequest): Observable<SensitivityRow[]> {
    return this.http.post<SensitivityRow[]>(`${this.base}/sensitivity`, req);
  }

  /** parallel sensitivity resolved from persisted IDs. */
  persistedSensitivity(query: DashboardQuery): Observable<SensitivityRow[]> {
    return this.http.post<SensitivityRow[]>(`${this.base}/sensitivity/persisted`, query);
  }

  /** balance impact of non-parallel (steepener/flattener) shifts. */
  nonparallelSensitivity(req: BalanceInput): Observable<SensitivityRow[]> {
    return this.http.post<SensitivityRow[]>(`${this.base}/sensitivity/nonparallel`, req);
  }

  /** non-parallel sensitivity resolved from persisted IDs. */
  persistedNonparallelSensitivity(query: DashboardQuery): Observable<SensitivityRow[]> {
    return this.http.post<SensitivityRow[]>(`${this.base}/sensitivity/nonparallel/persisted`, query);
  }
}
