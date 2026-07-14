import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { environment } from '../../../environments/environment';
import {
  ImmunizationRequest,
  ImmunizationResponse,
  OptimizationRequest,
  OptimizationResponse,
  PortfolioOptimizationRequest,
  PortfolioOptimizationResponse,
} from '../models';

/** Markowitz mean-variance optimisation. */
@Injectable({ providedIn: 'root' })
export class OptimizationService {
  private readonly http = inject(HttpClient);
  private readonly base = `${environment.apiBaseUrl}/optimization`;

  /** minimum-variance allocation for a target return with constraints. */
  markowitz(req: OptimizationRequest): Observable<OptimizationResponse> {
    return this.http.post<OptimizationResponse>(`${this.base}/markowitz`, req);
  }

  /** optimize a persisted portfolio with reproducible return assumptions. */
  markowitzPortfolio(req: PortfolioOptimizationRequest): Observable<PortfolioOptimizationResponse> {
    return this.http.post<PortfolioOptimizationResponse>(`${this.base}/markowitz/portfolio`, req);
  }

  /** ALM-native (liability-driven) surplus immunisation. */
  immunize(req: ImmunizationRequest): Observable<ImmunizationResponse> {
    return this.http.post<ImmunizationResponse>(`${this.base}/immunization`, req);
  }
}
