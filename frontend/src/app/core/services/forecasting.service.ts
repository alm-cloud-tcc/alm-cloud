import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { environment } from '../../../environments/environment';
import { ForecastResults, ForecastStatus } from '../models';

/** Reads the precomputed forecasting study and triggers its regeneration. */
@Injectable({ providedIn: 'root' })
export class ForecastingService {
  private readonly http = inject(HttpClient);
  private readonly base = `${environment.apiBaseUrl}/forecasting`;

  results(): Observable<ForecastResults> {
    return this.http.get<ForecastResults>(`${this.base}/results`);
  }

  status(): Observable<ForecastStatus> {
    return this.http.get<ForecastStatus>(`${this.base}/status`);
  }

  regenerate(): Observable<ForecastStatus> {
    return this.http.post<ForecastStatus>(`${this.base}/regenerate`, {});
  }
}
