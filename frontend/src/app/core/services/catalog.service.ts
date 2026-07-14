import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { environment } from '../../../environments/environment';
import {
  Assumption,
  AssumptionIn,
  Liability,
  LiabilityIn,
  Portfolio,
  PortfolioIn,
} from '../models';

/**
 * Catalog endpoints: portfolios (assets), liability cohorts and versioned
 * assumption sets - the persisted, versioned source of truth for calculations.
 */
@Injectable({ providedIn: 'root' })
export class CatalogService {
  private readonly http = inject(HttpClient);
  private readonly base = environment.apiBaseUrl;

  // --- Portfolios (assets) ------------------------------------------------ //
  listPortfolios(): Observable<Portfolio[]> {
    return this.http.get<Portfolio[]>(`${this.base}/portfolios`);
  }

  getPortfolio(id: number): Observable<Portfolio> {
    return this.http.get<Portfolio>(`${this.base}/portfolios/${id}`);
  }

  createPortfolio(payload: PortfolioIn): Observable<Portfolio> {
    return this.http.post<Portfolio>(`${this.base}/portfolios`, payload);
  }

  updatePortfolio(id: number, payload: PortfolioIn): Observable<Portfolio> {
    return this.http.put<Portfolio>(`${this.base}/portfolios/${id}`, payload);
  }

  deletePortfolio(id: number): Observable<void> {
    return this.http.delete<void>(`${this.base}/portfolios/${id}`);
  }

  // --- Liability cohorts -------------------------------------------------- //
  listLiabilities(): Observable<Liability[]> {
    return this.http.get<Liability[]>(`${this.base}/liabilities`);
  }

  getLiability(id: number): Observable<Liability> {
    return this.http.get<Liability>(`${this.base}/liabilities/${id}`);
  }

  createLiability(payload: LiabilityIn): Observable<Liability> {
    return this.http.post<Liability>(`${this.base}/liabilities`, payload);
  }

  updateLiability(id: number, payload: LiabilityIn): Observable<Liability> {
    return this.http.put<Liability>(`${this.base}/liabilities/${id}`, payload);
  }

  deleteLiability(id: number): Observable<void> {
    return this.http.delete<void>(`${this.base}/liabilities/${id}`);
  }

  // --- Assumption sets (versioned) --------------------------------------- //
  listAssumptions(): Observable<Assumption[]> {
    return this.http.get<Assumption[]>(`${this.base}/assumptions`);
  }

  getAssumption(id: number): Observable<Assumption> {
    return this.http.get<Assumption>(`${this.base}/assumptions/${id}`);
  }

  createAssumption(payload: AssumptionIn): Observable<Assumption> {
    return this.http.post<Assumption>(`${this.base}/assumptions`, payload);
  }

  deleteAssumption(id: number): Observable<void> {
    return this.http.delete<void>(`${this.base}/assumptions/${id}`);
  }
}
